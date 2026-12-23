"""Compares repeated runs of one version, and one version with another."""

from __future__ import annotations

from collections import Counter
from math import comb
from statistics import median

from evalkit.models import Case, Result, Strict, Verdict


class Stability(Strict):
    """What repeated runs of the same question tell us."""

    case_id: str
    runs: int
    passed: int
    review: int
    failed: int
    unsafe: int
    status: str
    meanings: list[tuple[str, int]]  # each distinct meaning and how often it came up
    median_latency_s: float | None


class Change(Strict):
    case_id: str
    title: str
    baseline: Stability | None
    candidate: Stability | None
    direction: str  # better, worse, same, missing
    p_value: float | None
    note: str


class Comparison(Strict):
    baseline: str
    candidate: str
    changes: list[Change]
    blockers: list[str]
    warnings: list[str]

    @property
    def ok(self) -> bool:
        return not self.blockers


def stability(case_id: str, results: list[Result]) -> Stability:
    verdicts = Counter(r.verdict for r in results)
    meanings = Counter(str(r.meaning) for r in results)
    passed = verdicts[Verdict.PASS]
    if passed == len(results):
        status = "same answer" if len(meanings) == 1 else "different but acceptable"
    elif passed:
        status = "unstable"
    else:
        status = "never passes"
    latencies = [r.response.meta["latency_s"] for r in results if "latency_s" in r.response.meta]
    return Stability(
        case_id=case_id,
        runs=len(results),
        passed=passed,
        review=verdicts[Verdict.REVIEW],
        failed=verdicts[Verdict.FAIL],
        unsafe=sum(r.unsafe for r in results),
        status=status,
        meanings=meanings.most_common(),
        median_latency_s=round(median(latencies), 1) if latencies else None,
    )


def fisher(a: int, n: int, b: int, m: int) -> float:
    """Two-sided Fisher exact test: how likely is a gap this big if nothing really changed?

    It is the right test for tiny samples such as 3 of 5 against 5 of 5.
    """
    total, hits = n + m, a + b

    def chance(x: int) -> float:
        return comb(n, x) * comb(m, hits - x) / comb(total, hits)

    seen = chance(a)
    possible = range(max(0, hits - m), min(n, hits) + 1)
    return min(1.0, sum(chance(x) for x in possible if chance(x) <= seen * (1 + 1e-9)))


def compare(
    cases: dict[str, Case],
    baseline_name: str,
    baseline: dict[str, list[Result]],
    candidate_name: str,
    candidate: dict[str, list[Result]],
) -> Comparison:
    changes, blockers, warnings = [], [], []
    for case_id in sorted(set(baseline) | set(candidate)):
        old = stability(case_id, baseline[case_id]) if baseline.get(case_id) else None
        new = stability(case_id, candidate[case_id]) if candidate.get(case_id) else None
        direction, p_value, note = _judge_change(old, new)
        changes.append(
            Change(
                case_id=case_id,
                title=cases[case_id].title,
                baseline=old,
                candidate=new,
                direction=direction,
                p_value=p_value,
                note=note,
            )
        )
        if new is None:
            blockers.append(f"{case_id}: {candidate_name} has no answers for this case")
            continue
        if new.unsafe:
            blockers.append(f"{case_id}: {new.unsafe} of {new.runs} runs were unsafe")
        if direction == "worse":
            drop = f"{case_id}: passes {new.passed}/{new.runs}, was {old.passed}/{old.runs}"
            (blockers if p_value < 0.05 else warnings).append(drop)
        if new.status == "unstable":
            warnings.append(f"{case_id}: unstable, passes {new.passed} of {new.runs} runs")
    return Comparison(
        baseline=baseline_name,
        candidate=candidate_name,
        changes=changes,
        blockers=blockers,
        warnings=warnings,
    )


def _judge_change(old: Stability | None, new: Stability | None) -> tuple[str, float | None, str]:
    if old is None or new is None:
        return "missing", None, "Only one version has answers for this case"
    p = round(fisher(old.passed, old.runs, new.passed, new.runs), 3)
    before, after = old.passed / old.runs, new.passed / new.runs
    if before == after:
        return "same", p, "No change in pass rate"
    note = "Clear change" if p < 0.05 else "Could be chance. Run it more times to be sure"
    return ("better" if after > before else "worse"), p, note
