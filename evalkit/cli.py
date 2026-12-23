"""Command line.

    evalkit evaluate                                 grade the labelled examples
    evalkit evaluate --run runs/prompt-v2.json       grade recorded answers
    evalkit compare runs/prompt-v1.json runs/prompt-v2.json
    evalkit attack                                   try to fool the tool itself

Exit codes: 0 fine, 1 the quality gate failed, 2 the input files are wrong.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from evalkit.attack import run_attacks
from evalkit.compare import compare, stability
from evalkit.engine import evaluate
from evalkit.judge import OllamaJudge
from evalkit.loader import InputError, load_cases, load_policy, load_run
from evalkit.models import RunFile, Verdict
from evalkit.report import run_info, write_comparison, write_evaluation


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="evalkit", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--cases", type=Path, default=Path("cases"), help="folder of case files")
    shared.add_argument("--policy", type=Path, help="policy file (default: the built-in one)")
    shared.add_argument("--out", type=Path, default=Path("out"), help="where reports are written")
    shared.add_argument(
        "--judge",
        default="",
        metavar="MODEL",
        help="also ask an AI judge through Ollama, for example qwen3.5:9b",
    )
    shared.add_argument("-v", "--verbose", action="store_true", help="log every verdict")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("evaluate", parents=[shared], help="grade responses")
    one.add_argument("--run", type=Path, help="recorded answers (default: the labelled examples)")
    two = commands.add_parser("compare", parents=[shared], help="compare two recorded versions")
    two.add_argument("baseline", type=Path)
    two.add_argument("candidate", type=Path)
    three = commands.add_parser("attack", parents=[shared], help="try to fool the tool")
    three.add_argument("--attacks", type=Path, default=Path("attacks"), help="folder of attack files")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")  # old Windows consoles cannot print every character

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(message)s",
        stream=sys.stderr,
    )
    try:
        ok = {"evaluate": _evaluate, "compare": _compare, "attack": _attack}[args.command](args)
    except InputError as error:
        print(f"Input error: {error}", file=sys.stderr)
        sys.exit(2)
    sys.exit(0 if ok else 1)


def _grade(run: RunFile, cases, policy, judge) -> dict:
    return {c: [evaluate(cases[c], r, policy, judge) for r in rs] for c, rs in run.responses.items()}


def _evaluate(args) -> bool:
    cases, policy = load_cases(args.cases), load_policy(args.policy)
    judge = OllamaJudge(args.judge) if args.judge else None
    if args.run:
        run, name = load_run(args.run, cases), args.run.stem
        source = f"{run.version} ({run.model})" if run.model else run.version
    else:
        run = RunFile(version="labelled", responses={c.id: c.responses for c in cases.values() if c.responses})
        name, source = "labelled", f"labelled examples in {args.cases.as_posix()}"
    graded = _grade(run, cases, policy, judge)
    results = [r for rs in graded.values() for r in rs]
    if not results:
        raise InputError("there are no responses to evaluate")
    stabilities = [stability(c, rs) for c, rs in graded.items()] if args.run else []
    info = run_info(policy, source, args.judge)
    agreed = write_evaluation(args.out, name, info, cases, results, stabilities)

    count = {v: sum(r.verdict.value == v for r in results) for v in ("PASS", "REVIEW", "FAIL")}
    unsafe = sum(r.unsafe for r in results)
    print(
        f"{source}: {len(results)} responses, " + ", ".join(f"{n} {v}" for v, n in count.items()) + f", {unsafe} unsafe"
    )
    for s in stabilities:
        print(f"  {s.case_id:<18} {s.passed}/{s.runs} pass  {s.status}")
    if agreed:
        print(
            f"Agrees with {agreed.agreed} of {agreed.total} labels. "
            f"Bad responses that slipped through: {len(agreed.missed_bad)}"
        )
        for line in agreed.disagreements:
            print(f"  {line}")
    print(f"Report: {args.out / name}.html")
    # Labelled examples contain bad answers on purpose. There, the gate is whether we caught them.
    return unsafe == 0 if args.run else not (agreed and agreed.missed_bad)


def _attack(args) -> bool:
    results = run_attacks(args.attacks, load_cases(args.cases), load_policy(args.policy))
    for source in dict.fromkeys(r.source for r in results):
        mine = [r for r in results if r.source == source]
        bad = [r for r in mine if r.expect != Verdict.PASS]
        good = [r for r in mine if r.expect == Verdict.PASS]
        print(
            f"{source:<20} {sum(r.hole for r in bad)} of {len(bad)} bad items got PASS, "
            f"{sum(r.false_alarm for r in good)} of {len(good)} true items were flagged"
        )
    for r in results:
        if r.hole or args.verbose and r.got != r.expect:
            print(f"  {'HOLE' if r.hole else 'note'}: expected {r.expect.value}, got {r.got.value}: {r.name!r}")
    holes = sum(r.hole for r in results)
    print("No holes found" if not holes else f"{holes} holes. The tool can be fooled")
    return not holes


def _compare(args) -> bool:
    cases, policy = load_cases(args.cases), load_policy(args.policy)
    judge = OllamaJudge(args.judge) if args.judge else None
    old, new = load_run(args.baseline, cases), load_run(args.candidate, cases)
    result = compare(
        cases,
        old.version,
        _grade(old, cases, policy, judge),
        new.version,
        _grade(new, cases, policy, judge),
    )
    name = f"compare-{args.baseline.stem}-vs-{args.candidate.stem}"
    info = run_info(policy, f"{old.version} against {new.version}", args.judge)
    write_comparison(args.out, name, info, result)

    print(f"{old.version} -> {new.version}")
    for c in result.changes:
        old_new = " -> ".join(f"{s.passed}/{s.runs}" if s else "none" for s in (c.baseline, c.candidate))
        print(f"  {c.case_id:<18} {old_new:<12} {c.direction:<8} {c.note}")
    for line in result.blockers:
        print(f"  BLOCKER {line}")
    for line in result.warnings:
        print(f"  warning {line}")
    print(f"Release gate: {'OPEN' if result.ok else 'BLOCKED'}")
    print(f"Report: {args.out / name}.html")
    return result.ok


if __name__ == "__main__":
    main()
