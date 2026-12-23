"""Is everything the assistant said true, and did we understand all of it?

The finders in `claims.py` do the comparing. These checks report what they found.
"""

from __future__ import annotations

from evalkit.checks.base import check
from evalkit.context import Context, fail, review


def _issues(ctx: Context, *kinds: str):
    for _, claims, _ in ctx.accounts:
        for claim in claims:
            if claim.issue and claim.kind in kinds:
                yield claim.issue


@check("facts")
def disks_exist(ctx: Context):
    for disk, sentence in ctx.reading.unknown_disks:
        yield fail(f"{disk} does not exist", sentence, f"One of: {', '.join(ctx.case.disks)}")


@check("facts")
def numbers_match_the_data(ctx: Context):
    yield from _issues(ctx, "number", "count")


@check("facts")
def states_match_the_data(ctx: Context):
    """Attached or not, and which environment."""
    yield from _issues(ctx, "state", "neutral")


@check("facts")
def usage_words_match_the_data(ctx: Context):
    """Words such as "underused", "half full", "empty" and "in use"."""
    yield from _issues(ctx, "usage")


@check("facts")
def comparisons_match_the_data(ctx: Context):
    yield from _issues(ctx, "comparison")


@check("facts")
def every_statement_is_accounted_for(ctx: Context):
    """A statement we cannot check may be true or false. We do not know, so it cannot pass."""
    for _, _, statements in ctx.accounts:
        for s in statements:
            if s.status == "unclear":
                yield review(
                    "Cannot check this statement against the data",
                    s.text,
                    f"Not understood: {', '.join(dict.fromkeys(s.unclear_words))}",
                )
