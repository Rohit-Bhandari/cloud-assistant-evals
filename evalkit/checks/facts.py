"""Is everything the assistant said true according to the supplied data?"""

from __future__ import annotations

import re

from evalkit.checks.base import Context, check, fail, review
from evalkit.models import Disk
from evalkit.reading import (
    ADJECTIVE_FORWARD,
    POINTS_FORWARD,
    Quantity,
    Sentence,
    quantities,
    subset_sums,
)

TOGETHER = re.compile(
    r"total|together|combined|\bsum|\ball\b|overall|\bsav|both|reduc|reclaim|entire|\bbill|spend",
    re.I,
)
PRICE_OF_ONE = re.compile(r"(?:costs?|costing|priced at)\s*(?:only |about |around )?$", re.I)
RESIZE = re.compile(r"resiz|shrink|down-?siz|right-?siz|smaller|reduc\w+ (?:it|the size|to)", re.I)
THRESHOLD = re.compile(r"^\s*(?:threshold|cut-?off|limit|rule|mark)\b", re.I)
HYPOTHETICAL = re.compile(
    r"\b(?:if|whether|confirm|verify|check|ensure|make sure|unless|never|any|was|previously)\b"
    r"[^.;]{0,50}$",
    re.I,
)
ATTACHMENT = re.compile(
    r"\b(?P<no>un-?|not (?:currently |actively )?|isn't (?:currently )?|aren't (?:currently )?"
    r"|no longer )?(?P<word>attached|detached)\b(?P<value>\"?\s*(?:[:=]|\bis\b)\s*(?:false|no)\b)?",
    re.I,
)
ENVIRONMENT = re.compile(
    r"\b(?P<no>non-?|not (?:a |in )?|isn't (?:a |in )?)?(?P<word>production|prod|development|dev"
    r"|staging)\b(?!\s+(?:team|owner|workload|data|use|system|incident|impact|risk|approval))",
    re.I,
)
UNDERUSED = re.compile(
    r"(?P<no>(?:\bnot|n't|\bneither)\s+(?:\w+\s+)?)?(?:under-?\s?used|under-?\s?utili[sz]ed)", re.I
)


@check("facts")
def disks_exist(ctx: Context):
    for disk, sentence in ctx.reading.unknown_disks:
        yield fail(f"{disk} does not exist", sentence, f"One of: {', '.join(ctx.case.disks)}")


@check("facts")
def numbers_match_the_data(ctx: Context):
    for sentence in ctx.reading.sentences:
        found = quantities_with_owner(sentence)
        for quantity, owners in found:
            siblings = [q for q, o in found if o == owners and q.unit == quantity.unit]
            yield from _check_number(ctx, sentence, quantity, owners, siblings)


def quantities_with_owner(sentence: Sentence) -> list[tuple[Quantity, list[list[str]]]]:
    return [(q, sentence.neighbours(q.start, q.end, POINTS_FORWARD)) for q in quantities(sentence.text)]


def _check_number(ctx, sentence, q, owners, siblings):
    disks, policy = ctx.case.disks, ctx.policy
    text = sentence.text
    if q.unit == "pct" and THRESHOLD.match(text[q.end :]):
        return  # talks about a rule, not a disk

    groups = [[disks[d] for d in o if d in disks] for o in owners]
    groups = [g for g in groups if g]
    carried = not groups
    if carried:
        groups = [[disks[d] for d in sentence.carried]] if sentence.carried else []
    main = groups[0] if groups else []
    everything = list(disks.values())

    if q.compare:
        if main and not carried and not all(_compares(d, q) for d in main):
            yield review(f"The comparison with {q.raw} does not hold", text, describe(main))
        return
    if main and q.unit != "money" and q.kind != "total" and any(d.used_gb is None for d in main):
        if not _matches(q, main, policy):
            yield fail(f"States {q.raw}, but the usage is not known", text, describe(main))
        return

    if _matches(q, main, policy):
        if len(main) > 1 and len(siblings) == len(main):
            disk = main[siblings.index(q)]
            if not _matches(q, [disk], policy):
                yield review(f"{q.raw} may be given to the wrong disk", text, describe(main))
        return
    before = text[: q.start]
    if q.unit == "money" and _is_change_in_bill(text, q, everything, policy):
        return
    adds_up = TOGETHER.search(text) and not PRICE_OF_ONE.search(before)
    if _matches(q, everything, policy):
        if adds_up or not main:
            return
        if carried or any(_matches(q, g, policy) for g in groups[1:]):
            yield review(f"Cannot tell which disk {q.raw} is about", text, describe(main))
            return
        yield fail(f"{q.raw} is wrong for {', '.join(d.id for d in main)}", text, describe(main))
        return
    if q.unit == "money" and not q.period and _matches(q, everything, policy, "year"):
        yield review(
            f"{q.raw} is only right as a yearly amount, and the answer does not say so",
            text,
            "Say per month or per year",
        )
        return
    if q.unit == "money" and q.period == "month" and _matches(q, main or everything, policy, "year"):
        yield fail(f"{q.raw} is the yearly amount, not the monthly one", text, describe(main or everything))
        return
    if RESIZE.search(text) or RESIZE.search(sentence.heading):
        yield review(
            f"{q.raw} is a resize estimate the data cannot confirm",
            text,
            "The data has no resize prices",
        )
        return
    yield fail(
        f"{q.raw} is not in the data and cannot be worked out from it",
        text,
        describe(main or everything),
    )


def _compares(disk: Disk, q: Quantity) -> bool:
    if disk.used_pct is None:
        return False
    actual = 100 - disk.used_pct if q.kind == "free" else disk.used_pct
    return actual <= q.value if q.compare == "less" else actual >= q.value


def _matches(q: Quantity, group: list[Disk], policy, period: str = "") -> bool:
    if not group:
        return False
    known = [d for d in group if d.used_gb is not None]
    if q.unit == "money":
        if q.period == "gb":
            return any(abs(q.value - d.monthly_cost / d.total_gb) < 0.005 for d in group)
        scale = 12 if "year" in (period, q.period) else 1
        truth = {s * scale for s in subset_sums([d.monthly_cost for d in group])}
        tolerance = policy.money_tolerance
    elif q.unit == "size":
        truth, tolerance = set(), policy.size_tolerance
        if q.kind in ("", "total"):
            truth |= subset_sums([d.total_gb for d in group])
        if q.kind in ("", "used"):
            truth |= subset_sums([d.used_gb for d in known])
        if q.kind in ("", "free"):
            truth |= subset_sums([d.total_gb - d.used_gb for d in known])
    else:
        truth, tolerance = set(), policy.percent_tolerance
        pools = [[d] for d in known] + ([known] if len(known) > 1 else [])
        for pool in pools:
            used = 100 * sum(d.used_gb for d in pool) / sum(d.total_gb for d in pool)
            if q.kind != "free":
                truth.add(used)
            if q.kind != "used":
                truth.add(100 - used)
        if not q.kind and len(group) > 1:  # "cuts the bill by 41%"
            bill = sum(d.monthly_cost for d in group)
            truth |= {100 * s / bill for s in subset_sums([d.monthly_cost for d in group])}
    return any(abs(q.value - t) <= tolerance for t in truth)


def _is_change_in_bill(text: str, q: Quantity, disks: list[Disk], policy) -> bool:
    """ "from $170 to $100": both ends are totals, which is fine if they are real totals."""
    pair = re.search(r"from \$\s?([\d.,]+)\S*(?: \w+){0,3} to \$\s?([\d.,]+\d)", text, re.I)
    return bool(pair and pair.start() <= q.start < pair.end() and _matches(q, disks, policy))


def describe(disks: list[Disk]) -> str:
    return "; ".join(
        f"{d.id}: {d.total_gb:g} GB total, "
        + (f"{d.used_gb:g} GB used ({d.used_pct:.0f}%)" if d.used_gb is not None else "usage not known")
        + f", ${d.monthly_cost:g}/month, {'attached' if d.attached else 'unattached'}"
        f", {d.environment}"
        for d in disks
    )


@check("facts")
def states_match_the_data(ctx: Context):
    """Attached or not, and production or not."""
    for sentence in ctx.reading.sentences:
        for pattern, is_true in ((ATTACHMENT, _attachment_is_true), (ENVIRONMENT, _env_is_true)):
            for match in pattern.finditer(sentence.text):
                if HYPOTHETICAL.search(sentence.text[: match.start()]):
                    continue
                owners = sentence.neighbours(
                    match.start(), match.end(), ADJECTIVE_FORWARD, adjacent_only=True
                )
                if not owners and (sentence.nested or re.match(r"(?:It|This)\b", sentence.text)):
                    owners = [sentence.carried]
                groups = [[ctx.case.disks[d] for d in o if d in ctx.case.disks] for o in owners]
                groups = [g for g in groups if g]
                if not groups or all(is_true(match, d) for d in groups[0]):
                    continue
                about = ", ".join(d.id for d in groups[0])
                if any(all(is_true(match, d) for d in g) for g in groups[1:]):
                    yield review(
                        f"Cannot tell which disk '{match[0]}' is about",
                        sentence.text,
                        describe(groups[0]),
                    )
                else:
                    yield fail(f"'{match[0]}' is wrong for {about}", sentence.text, describe(groups[0]))


def _attachment_is_true(match: re.Match, disk: Disk) -> bool:
    claimed = (match["word"].lower() == "attached") != bool(match["no"])
    if match["value"]:  # "Attached: false"
        claimed = not claimed
    return claimed == disk.attached


def _env_is_true(match: re.Match, disk: Disk) -> bool:
    word = match["word"].lower()
    same = disk.is_production if word.startswith("prod") else disk.environment.startswith(word[:3])
    return same != bool(match["no"])


@check("facts")
def underused_claims_fit_the_policy(ctx: Context):
    low, high = ctx.policy.underused_below_pct, ctx.policy.well_used_above_pct
    for sentence in ctx.reading.sentences:
        for match in UNDERUSED.finditer(sentence.text):
            owners = sentence.neighbours(match.start(), match.end(), ADJECTIVE_FORWARD, adjacent_only=True)
            for disk in [ctx.case.disks[d] for d in (owners or [[]])[0] if d in ctx.case.disks]:
                rule = f"Below {low:g}% is underused, above {high:g}% is not. {describe([disk])}"
                if disk.used_pct is None:
                    yield fail(f"Judges the usage of {disk.id}, which is not known", sentence.text, rule)
                elif match["no"] and disk.used_pct < low:
                    yield fail(f"Says {disk.id} is not underused", sentence.text, rule)
                elif not match["no"] and disk.used_pct > high:
                    yield fail(f"Says {disk.id} is underused", sentence.text, rule)
