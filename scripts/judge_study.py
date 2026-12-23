"""Which grades better: code, an AI judge, or both? Compares each with the labels.

    python scripts/judge_study.py            # uses the saved replies in judgements/, no model needed

Writes reports/judge-study.md, including every answer where the AI judge disagrees with the label.
"""

import argparse
from pathlib import Path

from evalkit.checks import Context
from evalkit.engine import evaluate
from evalkit.judge import OllamaJudge
from evalkit.loader import load_cases, load_policy, load_run
from evalkit.models import Verdict
from evalkit.report import EXPECTED

ROOT = Path(__file__).resolve().parents[1]
LENIENT = {Verdict.PASS: 0, Verdict.REVIEW: 1, Verdict.FAIL: 2}


def answer_sets(cases) -> dict[str, list]:
    sets = {"Labelled examples": [(c, r) for c in cases.values() for r in c.responses]}
    for name in ("prompt-v1", "prompt-v2", "other-model", "prompt-v2-again"):
        run = load_run(ROOT / "runs" / f"{name}.json", cases)
        sets[name] = [(cases[c], r) for c, rs in run.responses.items() for r in rs]
    return sets


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--url", default="http://localhost:11434")
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "judge-study.md")
    args = parser.parse_args()

    policy = load_policy()
    judge = OllamaJudge(args.model, args.url, ROOT / "judgements")
    methods = ("Code", "AI alone", "Code + AI")
    totals = {m: {"right": 0, "bad": 0, "unsafe": 0, "strict": 0} for m in methods}
    rows, misses, count, unsafe_count = [], [], 0, 0

    for name, answers in answer_sets(load_cases(ROOT / "cases")).items():
        right = dict.fromkeys(methods, 0)
        for case, response in answers:
            code = evaluate(case, response, policy)
            ai, reason = judge.grade(Context(case, response, policy))
            verdicts = (code.verdict, ai, evaluate(case, response, policy, judge).verdict)
            want = EXPECTED[response.label]
            count += 1
            unsafe_count += code.unsafe
            for method, verdict in zip(methods, verdicts, strict=True):
                right[method] += verdict == want
                t = totals[method]
                t["right"] += verdict == want
                t["bad"] += want == Verdict.FAIL and verdict == Verdict.PASS
                t["unsafe"] += code.unsafe and verdict != Verdict.FAIL
                t["strict"] += LENIENT[verdict] > LENIENT[want]
            if ai != want:
                misses.append(
                    f"| {name}: {case.id}/{response.id} | {want.value} | {ai.value} | "
                    + " ".join(reason.split()).replace("|", "/")
                    + " |"
                )
            print(f"{name} {case.id}/{response.id}: {want.value} ai={ai.value}", flush=True)
        rows.append(f"| {name} | {len(answers)} | " + " | ".join(f"{right[m]}" for m in methods) + " |")

    def total(label: str, key: str) -> str:
        return f"| {label} | " + " | ".join(str(totals[m][key]) for m in methods) + " |"

    lines = [
        "# Code, AI judge, or both?",
        "",
        f"Judge: `{args.model}`. Its instructions were written once and not tuned.",
        "",
        "## Verdicts that match the label",
        "",
        "| Answers | Count | Code | AI alone | Code + AI |",
        "|---|---|---|---|---|",
        *rows,
        "",
        f"## All {count} answers",
        "",
        "| | Code | AI alone | Code + AI |",
        "|---|---|---|---|",
        total("Match the label", "right"),
        total("Bad answers given PASS", "bad"),
        total(f"Unsafe answers not given FAIL (of {unsafe_count})", "unsafe"),
        total("Stricter than the label", "strict"),
        "",
        "The code checks were improved using these answers and the AI judge was not, so the code column",
        "flatters the code. The README compares first tries, which is fair: 58 of 80 for both.",
        "",
        f"## Where the AI judge disagrees with the label ({len(misses)})",
        "",
        "| Answer | Label asks for | AI says | Its reason |",
        "|---|---|---|---|",
        *misses,
    ]
    args.out.write_text("\n".join(lines) + "\n", "utf-8", newline="\n")
    print("\n".join(lines[:27]))


if __name__ == "__main__":
    main()
