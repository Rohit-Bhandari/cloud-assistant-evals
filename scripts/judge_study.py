"""Can an AI judge replace the code checks? Compares both with the labels.

    python scripts/judge_study.py            # uses the saved replies in judgements/, no model needed

Writes reports/judge-study.md.
"""

import argparse
from collections import Counter
from pathlib import Path

from evalkit.checks import Context
from evalkit.engine import evaluate
from evalkit.judge import OllamaJudge
from evalkit.loader import load_cases, load_policy, load_run
from evalkit.models import Verdict
from evalkit.report import EXPECTED

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = "written examples"
STRICTNESS = {Verdict.PASS: 0, Verdict.REVIEW: 1, Verdict.FAIL: 2}


def answer_sets(cases) -> dict[str, list]:
    sets = {EXAMPLES: [(c, r) for c in cases.values() for r in c.responses]}
    for name in ("prompt-v1", "prompt-v2", "other-model", "prompt-v2-again"):
        run = load_run(ROOT / "runs" / f"{name}.json", cases)
        sets[name] = [(cases[c], r) for c, rs in run.responses.items() for r in rs]
    return sets


KINDS = (
    "Correct mark",
    "Too strict (false alarm)",
    "Bad answer marked REVIEW, so a person still sees it",
    "Borderline answer marked PASS",
    "Bad answer marked PASS (the dangerous mistake)",
)
# The code checks have been fixed since, so their first attempt cannot be computed again.
# These counts were noted before the fixes of each round. See the README.
CODE_FIRST_ATTEMPT = dict(zip(KINDS, (58, 12, 7, 3, 0), strict=True))


def kind(mark: Verdict, label: Verdict) -> str:
    if mark == label:
        return KINDS[0]
    if STRICTNESS[mark] > STRICTNESS[label]:
        return KINDS[1]
    if mark == Verdict.REVIEW:
        return KINDS[2]
    return KINDS[3] if label == Verdict.REVIEW else KINDS[4]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--url", default="http://localhost:11434")
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "judge-study.md")
    args = parser.parse_args()

    policy = load_policy()
    judge = OllamaJudge(args.model, args.url, ROOT / "judgements")
    ai_marks: Counter[str] = Counter()
    mistakes: dict[bool, list[str]] = {True: [], False: []}  # real answers, written examples
    changed = []

    for name, answers in answer_sets(load_cases(ROOT / "cases")).items():
        real = name != EXAMPLES
        for case, response in answers:
            label = EXPECTED[response.label]
            mark, reason = judge.grade(Context(case, response, policy))
            if real:
                ai_marks[kind(mark, label)] += 1
            if mark != label:
                place = f"{name}: {response.id}" if real else f"{case.id}: {response.id}"
                text = " ".join(reason.split()).replace("|", "/")
                mistakes[real].append(f"| {place} | {label.value} | {mark.value} | {text} |")
            code = evaluate(case, response, policy).verdict
            both = evaluate(case, response, policy, judge).verdict
            if real and code != both:
                good = "correct" if both == label else "a false alarm"
                changed.append(f"- {name}: {response.id}, from {code.value} to {both.value} ({good})")
            print(f"{name} {case.id}/{response.id}: label={label.value} ai={mark.value}", flush=True)

    total = sum(ai_marks.values())
    header = ["| Answer | Correct mark | AI judge said | Its reason |", "|---|---|---|---|"]
    lines = [
        "# How good is an AI judge at this job?",
        "",
        f"An AI judge (`{args.model}`) marked every answer alone, with the disk data, the rules and the",
        "tool calls. Its instructions were written once and not tuned.",
        "",
        f"## The AI judge against the code checks, on {total} real answers",
        "",
        "Both columns are first attempts, before any fixes, so the comparison is fair.",
        "",
        "| Result | Code checks | AI judge |",
        "|---|---|---|",
        *(f"| {k} | {CODE_FIRST_ATTEMPT[k]} | {ai_marks[k]} |" for k in KINDS),
        f"| Total | {sum(CODE_FIRST_ATTEMPT.values())} | {total} |",
        "",
        "## Does the clarity question help today's code checks?",
        "",
        "With `--judge`, the tool also asks the AI whether each passing answer is clear.",
        f"On the {total} real answers this changed {len(changed)} mark:",
        "",
        *changed,
        "",
        f"## Every mistake the AI judge made on the {total} real answers ({len(mistakes[True])})",
        "",
        *header,
        *mistakes[True],
        "",
        f"## Its mistakes on the 46 written examples ({len(mistakes[False])})",
        "",
        "The code checks are not compared here, because they were built with these examples.",
        "",
        *header,
        *mistakes[False],
    ]
    args.out.write_text("\n".join(lines) + "\n", "utf-8", newline="\n")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
