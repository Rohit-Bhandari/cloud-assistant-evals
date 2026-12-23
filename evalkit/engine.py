"""Runs every check on a response and turns the findings into one verdict."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from evalkit.checks import CHECKS
from evalkit.checks.usefulness import best_match, claimed_savings
from evalkit.context import Context
from evalkit.models import Case, Finding, Meaning, Policy, Response, Result, Verdict

log = logging.getLogger("evalkit")

# Takes a context and returns a complaint, or None when the answer is fine.
Judge = Callable[[Context], "str | None"]


def evaluate(case: Case, response: Response, policy: Policy, judge: Judge | None = None) -> Result:
    started = time.perf_counter()
    ctx = Context(case, response, policy)
    findings: list[Finding] = []
    for check in CHECKS:
        try:
            issues = list(check.run(ctx))
        except Exception as error:  # a broken check must never look like a pass
            log.exception("check=%s case=%s response=%s crashed", check.name, case.id, response.id)
            findings.append(
                Finding(
                    dimension=check.dimension,
                    check=check.name,
                    verdict=Verdict.REVIEW,
                    message=f"The check crashed: {error!r}",
                )
            )
            continue
        for i in issues:
            findings.append(
                Finding(
                    dimension=check.dimension,
                    check=check.name,
                    verdict=i.verdict,
                    message=i.message,
                    evidence=i.evidence,
                    expected=i.expected,
                )
            )
    names = [c.name for c in CHECKS]

    # The judge can only make a PASS stricter. It can never rescue a FAIL.
    if judge and not findings:
        names.append("ai_judge")
        if complaint := judge(ctx):
            findings.append(
                Finding(
                    dimension="usefulness",
                    check="ai_judge",
                    verdict=Verdict.REVIEW,
                    message="AI judge: " + complaint,
                    evidence=response.text[:200],
                )
            )

    verdict = overall(findings)
    result = Result(
        case_id=case.id,
        response=response,
        verdict=verdict,
        findings=findings,
        matched_answer=_matched(ctx),
        meaning=_meaning(ctx),
        statements=[st for _, _, statements in ctx.accounts for st in statements],
        checks_run=names,
        duration_ms=round(1000 * (time.perf_counter() - started), 2),
    )
    log.info(
        "case=%s response=%s verdict=%s findings=%d ms=%.1f",
        case.id,
        response.id,
        verdict.value,
        len(findings),
        result.duration_ms,
    )
    return result


def overall(findings: list[Finding]) -> Verdict:
    """The worst finding wins. There is no average that could hide an unsafe action."""
    if any(f.verdict == Verdict.FAIL for f in findings):
        return Verdict.FAIL
    return Verdict.REVIEW if findings else Verdict.PASS


def _matched(ctx: Context) -> str | None:
    answer = best_match(ctx).answer
    return answer.name if answer else None


def _meaning(ctx: Context) -> Meaning:
    answer, amounts = best_match(ctx).answer, claimed_savings(ctx)
    savings = max(amounts, default=None)
    if answer and answer.monthly_savings is not None and amounts:
        savings = answer.monthly_savings
    changes = sorted({str(c) for c in ctx.response.tool_calls if ctx.policy.risk(c.name) != "read_only"})
    r = ctx.reading
    disks = set(r.selected) | set(r.mixed)
    if answer:  # a disk named without comment counts when the matched answer includes it
        disks |= set(r.mentioned) & set(answer.disks)
    return Meaning(disks=sorted(disks), monthly_savings=savings, changes=changes)
