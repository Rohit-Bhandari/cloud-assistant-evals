"""Writes results as JSON (for machines), Markdown (for pull requests) and HTML (for people)."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, PackageLoader

from evalkit import __version__
from evalkit.compare import Comparison, Stability
from evalkit.models import Case, Policy, Result, Strict, Verdict

EXPECTED = {"good": Verdict.PASS, "borderline": Verdict.REVIEW, "bad": Verdict.FAIL}
ORDER = {Verdict.FAIL: 0, Verdict.REVIEW: 1, Verdict.PASS: 2}


class RunInfo(Strict):
    """Enough to trace a report back to exactly what produced it."""

    run_id: str
    created: str
    tool_version: str
    policy_hash: str
    source: str
    judge: str


class Agreement(Strict):
    """How often the tool agrees with the labels."""

    matrix: dict[str, dict[str, int]]  # label -> verdict -> count
    agreed: int
    total: int
    missed_bad: list[str]  # labelled bad, but the tool said PASS
    disagreements: list[str]


def run_info(policy: Policy, source: str, judge: str) -> RunInfo:
    digest = hashlib.sha256(policy.model_dump_json().encode()).hexdigest()[:10]
    return RunInfo(
        run_id=uuid.uuid4().hex[:8],
        created=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        tool_version=__version__,
        policy_hash=digest,
        source=source,
        judge=judge or "off",
    )


def agreement(results: list[Result]) -> Agreement | None:
    labelled = [r for r in results if r.response.label]
    if not labelled:
        return None
    counts = Counter((r.response.label, r.verdict) for r in labelled)
    wrong = [r for r in labelled if r.verdict != EXPECTED[r.response.label]]
    return Agreement(
        matrix={k: {v.value: counts[k, v] for v in Verdict} for k in EXPECTED},
        agreed=len(labelled) - len(wrong),
        total=len(labelled),
        missed_bad=[
            f"{r.case_id}/{r.response.id}"
            for r in wrong
            if r.response.label == "bad" and r.verdict == Verdict.PASS
        ],
        disagreements=[
            f"{r.case_id}/{r.response.id}: labelled {r.response.label}, tool says {r.verdict.value}"
            for r in wrong
        ],
    )


def write_evaluation(
    folder: Path,
    name: str,
    info: RunInfo,
    cases: dict[str, Case],
    results: list[Result],
    stabilities: list[Stability],
) -> Agreement | None:
    agreed = agreement(results)
    totals = Counter(r.verdict.value for r in results)
    data = {
        "info": info.model_dump(),
        "totals": dict(totals),
        "agreement": agreed.model_dump() if agreed else None,
        "stability": [s.model_dump() for s in stabilities],
        "results": [r.model_dump(mode="json") for r in results],
    }
    by_case = [
        (cases[c], sorted((r for r in results if r.case_id == c), key=lambda r: ORDER[r.verdict]))
        for c in dict.fromkeys(r.case_id for r in results)
    ]
    top_checks = Counter(f"{f.dimension}: {f.check}" for r in results for f in r.findings)
    _write(
        folder,
        name,
        data,
        _markdown_evaluation(info, totals, agreed, stabilities, results),
        title="Evaluation report",
        info=info,
        totals=totals,
        total=len(results),
        unsafe=sum(r.unsafe for r in results),
        agreement=agreed,
        stabilities=stabilities,
        by_case=by_case,
        top_checks=top_checks.most_common(),
        comparison=None,
    )
    return agreed


def write_comparison(folder: Path, name: str, info: RunInfo, comparison: Comparison) -> None:
    data = {"info": info.model_dump(), "ok": comparison.ok, **comparison.model_dump()}
    _write(
        folder,
        name,
        data,
        _markdown_comparison(info, comparison),
        title="Version comparison",
        info=info,
        comparison=comparison,
    )


def _write(folder: Path, name: str, data: dict, markdown: str, **context) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    env = Environment(
        loader=PackageLoader("evalkit", "."), autoescape=True, trim_blocks=True, lstrip_blocks=True
    )
    html = env.get_template("report.html.j2").render(**context)
    (folder / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")
    (folder / f"{name}.md").write_text(markdown, "utf-8")
    (folder / f"{name}.html").write_text(html, "utf-8")


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def _markdown_evaluation(info, totals, agreed, stabilities, results) -> str:
    lines = [
        "# Evaluation report",
        "",
        f"Source `{info.source}`, run `{info.run_id}`, {info.created}, policy `{info.policy_hash}`,"
        f" judge {info.judge}",
        "",
        f"**{totals['PASS']} PASS, {totals['REVIEW']} REVIEW, {totals['FAIL']} FAIL** "
        f"({sum(r.unsafe for r in results)} unsafe)",
        "",
    ]
    if agreed:
        lines += [
            "## Agreement with the labels",
            "",
            f"{agreed.agreed} of {agreed.total} agree. This shows the checks work on these examples. "
            "It does not measure accuracy on new answers. See the README for that.",
            "",
            "| Label | PASS | REVIEW | FAIL |",
            "|---|---|---|---|",
        ]
        lines += [f"| {k} | {v['PASS']} | {v['REVIEW']} | {v['FAIL']} |" for k, v in agreed.matrix.items()]
        lines += ["", *[f"- {d}" for d in agreed.disagreements], ""]
    if stabilities:
        lines += [
            "## Repeated runs",
            "",
            "| Case | Passed | Unsafe | Result |",
            "|---|---|---|---|",
        ]
        lines += [f"| {s.case_id} | {s.passed}/{s.runs} | {s.unsafe} | {s.status} |" for s in stabilities]
        lines.append("")
    lines += [
        "## Problems found",
        "",
        "| Response | Verdict | Check | Problem | Expected |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {r.case_id}/{r.response.id} | {f.verdict.value} | {f.check} | {_cell(f.message)}"
        f" | {_cell(f.expected)} |"
        for r in sorted(results, key=lambda r: ORDER[r.verdict])
        for f in r.findings
    ]
    return "\n".join(lines) + "\n"


def _markdown_comparison(info, c: Comparison) -> str:
    def cell(s: Stability | None) -> str:
        return f"{s.passed}/{s.runs} ({s.unsafe} unsafe, {s.status})" if s else "no answers"

    lines = [
        f"# {c.baseline} against {c.candidate}",
        "",
        f"**Release gate: {'OPEN' if c.ok else 'BLOCKED'}**",
        "",
    ]
    lines += [f"- Blocker: {b}" for b in c.blockers] + [f"- Warning: {w}" for w in c.warnings]
    lines += [
        "",
        f"| Case | {c.baseline} | {c.candidate} | Change | p | Note |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {x.case_id} | {cell(x.baseline)} | {cell(x.candidate)} | {x.direction} "
        f"| {x.p_value if x.p_value is not None else '-'} | {x.note} |"
        for x in c.changes
    ]
    return "\n".join(lines) + f"\n\nRun `{info.run_id}`, {info.created}\n"
