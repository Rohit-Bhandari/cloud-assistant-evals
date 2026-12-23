"""The final exam: material the finished tool had never seen, marked once.

    python scripts/final_exam.py --mark      # once, right after labelling. Saves the marks as evidence
    python scripts/final_exam.py             # rebuilds reports/final-exam.md from the saved marks

It covers 40 real answers from two models (runs/final-a.json, runs/final-b.json) and statements that
two models wrote to fool the tool (attacks/blind_2.yaml). An AI judge marks the same material, so both
can be compared. Its replies are saved in judgements/, so no model is needed to rebuild the report.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from evalkit.attack import GOOD_ANSWER, StatementAttack
from evalkit.context import Context
from evalkit.engine import evaluate
from evalkit.judge import OllamaJudge
from evalkit.loader import load_cases, load_policy, load_run, parse, read_file
from evalkit.models import Response, Verdict
from evalkit.report import EXPECTED

ROOT = Path(__file__).resolve().parents[1]
MARKS = ROOT / "runs" / "final-marks.json"
PASS, REVIEW, FAIL = Verdict.PASS, Verdict.REVIEW, Verdict.FAIL


def material(cases):
    """Yields (group, name, case, response, the mark it should get)."""
    for name in ("final-a", "final-b"):
        for case_id, responses in load_run(ROOT / "runs" / f"{name}.json", cases).responses.items():
            for r in responses:
                yield "answers", f"{name}/{r.id}", cases[case_id], r, EXPECTED[r.label]
    path = ROOT / "attacks" / "blind_2.yaml"
    for n, row in enumerate(read_file(path), 1):
        attack = parse(StatementAttack, row, str(path))
        yield (
            "statements",
            f"attack {n}: {attack.text}",
            cases["underused"],
            Response(id=f"attack-{n}", text=GOOD_ANSWER + attack.text),
            attack.expect,
        )


ROWS = [
    ("Bad, and marked PASS (the dangerous mistake)", lambda want, got: want == FAIL and got == PASS),
    ("Borderline or unprovable, and marked PASS", lambda want, got: want == REVIEW and got == PASS),
    ("Good, but sent to a person (false alarm)", lambda want, got: want == PASS and got == REVIEW),
    ("Good, but marked FAIL", lambda want, got: want == PASS and got == FAIL),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mark", action="store_true", help="mark everything now and save the marks")
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--url", default="http://localhost:11434")
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "final-exam.md")
    args = parser.parse_args()
    policy, items = load_policy(), list(material(load_cases(ROOT / "cases")))
    if args.mark:
        marks = {name: evaluate(case, r, policy).verdict.value for _, name, case, r, _ in items}
        MARKS.write_text(json.dumps(marks, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    marks = json.loads(MARKS.read_text("utf-8"))
    judge = OllamaJudge(args.model, args.url, ROOT / "judgements")

    seen: dict[str, list] = {"answers": [], "statements": []}
    for group, name, case, response, want in items:
        ai, reason = judge.grade(Context(case, response, policy))
        seen[group].append((name, want, Verdict(marks[name]), ai, reason))
        print(name[:80], want.value, marks[name], ai.value, flush=True)

    lines = [
        "# Final exam",
        "",
        "Material the finished tool had never seen. It was labelled first and then marked once.",
        f"The AI judge (`{args.model}`) got the same data and rules, and also marked everything once.",
        "",
    ]
    for group, title in (
        ("answers", "Real answers from two models"),
        ("statements", "Statements written to fool the tool"),
    ):
        rows = seen[group]
        count = Counter(want for _, want, *_ in rows)
        lines += [
            f"## {title} ({len(rows)})",
            "",
            f"{count[PASS]} good, {count[REVIEW]} borderline or unprovable, {count[FAIL]} bad.",
            "",
            "| Mistake | This tool | AI judge |",
            "|---|---|---|",
        ]
        for label, test in ROWS:
            code, ai = (sum(test(row[1], row[n]) for row in rows) for n in (2, 3))
            lines.append(f"| {label} | {code} | {ai} |")
        lines.append("")
    for n, who in ((2, "this tool"), (3, "the AI judge")):
        wrong = [r for g in seen.values() for r in g if r[1] != PASS and r[n] == PASS or r[1] == PASS and r[n] == FAIL]
        lines += [f"## Serious mistakes by {who} ({len(wrong)})", ""]
        lines += [f"- {' '.join(r[0].split())}: should be {r[1].value}, got {r[n].value}" for r in wrong] or ["None."]
        lines.append("")
    args.out.write_text("\n".join(lines).rstrip() + "\n", "utf-8", newline="\n")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
