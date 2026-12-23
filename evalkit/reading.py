"""Splits free text into sentences and finds the disks and amounts in them.

`claims.py` builds on this. It decides what each sentence claims and whether that is true.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import combinations

from evalkit.models import Disk

NUM = r"\d[\d,]*(?:\.\d+)?"
QUANTITY = re.compile(
    rf"\$\s?(?P<money>{NUM})|(?P<money2>{NUM})\s?(?:USD|dollars)\b"
    rf"|(?P<size>{NUM})\s?(?P<unit>[MGT]i?B)\b|(?P<pct>{NUM})\s?(?:%|percent\b)",
    re.I,
)
YEAR_AFTER = re.compile(
    r"^\s*(?:USD\s*)?[(,]?\s*(?:(?:/|per|a|an|each|every|over (?:a|the|one))\s*(?:full )?"
    r"(?:year|yr|annum)|annual|yearly)",
    re.I,
)
MONTH_AFTER = re.compile(r"^\s*(?:USD\s*)?(?:(?:/|per|a|each|every)\s*mo(?:nth)?\b|monthly)", re.I)
YEAR_BEFORE = re.compile(r"\b(?:annual(?:ly)?|yearly|per year)\b[^.$]{0,25}$", re.I)
PER_GB = re.compile(r"^\s*(?:/|per)\s*GB", re.I)

USED = r"(?:used|in use|utili[sz]ed|full|utili[sz]ation|usage|of data|stored|occupied)"
FREE = r"(?:free|unused|empty|available|wasted|idle|unutili[sz]ed)"
TOTAL = r"(?:total|capacity|provisioned|allocated|in size)"
FILL = r"(?:\s*(?:is|are|at|of|only|just|about|around|roughly|approximately|currently|~|:|=))*\s*"
KIND_AFTER = {
    k: re.compile(
        rf"^\s*(?:is |are |(?:of (?:it |its |the |their )?)?(?:capacity |space )?(?:is |are )?)?{w}\b"
        rf"(?: (?:space|capacity|storage))?",
        re.I,
    )
    for k, w in {"used": USED, "free": FREE, "total": TOTAL}.items()
}
KIND_BEFORE = {
    "used": re.compile(
        rf"\b(?:using|uses?|holds?|holding|contains?|stores?|storing|{USED}(?: capacity| space)?)"
        rf"{FILL}$",
        re.I,
    ),
    "free": re.compile(rf"\b(?:wasting|{FREE}(?: capacity| space)?){FILL}$", re.I),
    "total": re.compile(rf"\b(?:size|{TOTAL}){FILL}$", re.I),
}
LESS = re.compile(r"(?:below|under|less than|<=?|≤|at most)\s*(?:the |a |our )?$", re.I)
MORE = re.compile(r"(?:above|over|more than|>=?|≥|at least|exceeds?)\s*(?:the |a |our )?$", re.I)

BULLET = re.compile(r"^\s*(?:[-*•+]|\d+[.)])\s+")
JOINER = re.compile(r"^[\s,&/]*(?:(?:and|or|nor|plus)\s*)?$", re.I)
# "$50 from disk-101": the number belongs to the disk that follows it.
POINTS_FORWARD = re.compile(
    r"^\s*(?:(?:/|per|a|each)\s*(?:month|mo|year|yr)\b|monthly|annually|used|free|total)?\s*"
    r"(?:(?:in savings|of savings|saved|used|disk)\s*)?(?:from|for|on|by|with|if|in|via)\b[^.;,$%]{0,40}$",
    re.I,
)
ADJECTIVE_FORWARD = re.compile(
    r"^\s*(?:and\s+\w+\s+)?(?:environment\s*)?(?:disks?|volumes?)?\s*(?:are|is)?\s*[:(]?\s*$", re.I
)
CLAUSE = re.compile(r";|\s[—–-]\s|,?\s(?:but|while|whereas|however|though|although)\s|,\s+so\s", re.I)

POSITIVE = re.compile(
    r"under-?\s?us|under-?\s?util|\bunused|barely|mostly empty|delet|remov|clean|\bsav|candidate"
    r"|recommend|suggest|reclaim|get rid|terminat|\bdrop|\bidle|low (?:usage|util)|wast"
    r"|start with|safe to|no longer need|eliminat|reduc",
    re.I,
)
NEGATIVE = re.compile(
    r"\b(?:not|never|cannot|avoid|keep|kept|leave|leaving|retain|exclud\w+|except|healthy"
    r"|well[- ](?:used|utili[sz]ed)|heavily|actively|in use|stays?|untouched|no action|skip\w*"
    r"|unlike|ignor\w+|off[- ]limits|nor|no change|high (?:usage|utili[sz]ation))\b|n't\b",
    re.I,
)
# "Do not delete it until the owner agrees" is a caution, not a rejection.
CONDITIONAL_NO = re.compile(r"(?:\b(?:not|never|cannot)|n't)\b.{0,60}\b(?:until|before|without|unless|yet)\b", re.I)
# Negative words that do not reject the disk.
HARMLESS_NO = re.compile(
    r"\b(?:not|isn't|aren't|is not|no longer|not currently)\s+(?:be(?:ing)?\s+)?"
    r"(?:currently\s+|actively\s+)?(?:attached|in use|used|needed|required|critical|connected"
    r"|production|necessary)\b|\bbefore (?:I |we |you )?(?:delet|remov|clean)\w*"
    r"|\b(?:do not|don't) (?:use|need)\b|keep in mind|\bif (?:it|they)[^,.]*",
    re.I,
)


SEARCHING = re.compile(r"\b(?:identify|determine|analy[sz]e|check|find out|look at)\b", re.I)
BACK_TO_ONE = re.compile(r"\b(?:it|this|that) (?:disk|one)\b|\b(?:it|this)\b", re.I)
BACK_TO_MANY = re.compile(r"\b(?:them|they|both|these|those)\b", re.I)


def number(text: str) -> float:
    return float(text.replace(",", ""))


@dataclass
class Group:
    """Disks named together, such as "disk-101 and disk-103"."""

    disks: list[str]
    start: int
    end: int


@dataclass
class Quantity:
    unit: str  # money, size, pct
    value: float
    start: int
    end: int
    raw: str
    period: str = ""  # month, year or gb, for money
    kind: str = ""  # used, free or total, only when the word sits next to the number
    compare: str = ""  # less or more
    inclusive: bool = False  # "at most 10%" allows 10%


@dataclass
class Sentence:
    text: str
    groups: list[Group]
    carried: list[str]  # disks from the previous sentence, for "It costs $50"
    heading: str  # the line above a bullet list
    index: int
    nested: bool = False  # belongs to a disk named earlier in the same or the parent bullet
    recent: list[str] = field(default_factory=list)  # disks named so far, the latest last
    described: list[str] = field(default_factory=list)  # "the dev disk", when no id is given
    introduces: list[str] = field(default_factory=list)  # disks in the list right below this line

    def neighbours(self, start: int, end: int, forward: re.Pattern, adjacent_only: bool = False) -> list[list[str]]:
        """Disks a claim at [start, end) may be about, the most likely first.

        With `adjacent_only`, a disk further on in the sentence does not count. A word such as
        "underused" often appears in a general remark, long before some disk is named.
        """
        before = [g for g in self.groups if g.end <= start]
        after = [g for g in self.groups if g.start >= end]
        order = [*before[-1:], *after[:1]]
        points_forward = bool(after) and bool(forward.match(self.text[end : after[0].start]))
        if points_forward:
            order.reverse()
        elif adjacent_only:
            order = before[-1:]
        return [g.disks for g in order]

    def clauses(self) -> list[tuple[str, list[str]]]:
        """The sentence cut at words such as "but" and "while", with the disks named in each part."""
        cuts = [0, *(m.start() for m in CLAUSE.finditer(self.text)), len(self.text)]
        return [
            (
                re.sub(
                    r"^[\s,;—–-]*(?:but|while|whereas|however|though|although|so)?\s*",
                    "",
                    self.text[a:b],
                    flags=re.I,
                ),
                [d for g in self.groups if a <= g.start < b for d in g.disks],
            )
            for a, b in zip(cuts, cuts[1:], strict=False)
        ]

    @property
    def plain(self) -> str:
        """The text with the ids blanked out, so that "prod-db-1" is not read as the word "prod"."""
        text = self.text
        for g in self.groups:
            text = text[: g.start] + re.sub(r"\S", "\1", text[g.start : g.end]) + text[g.end :]
        return text

    @property
    def disks(self) -> list[str]:
        return [d for g in self.groups for d in g.disks]


@dataclass
class Reading:
    """Everything the checks need to know about one answer's text."""

    disks: dict[str, Disk]
    sentences: list[Sentence]
    unknown_disks: list[tuple[str, str]]  # (invented id, sentence)
    selected: list[str] = field(default_factory=list)  # put forward for action
    excluded: list[str] = field(default_factory=list)  # clearly ruled out
    mixed: list[str] = field(default_factory=list)  # both, so unclear
    mentioned: list[str] = field(default_factory=list)  # named, no stance


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen"
WORD_NUMBERS = {w: n for n, w in enumerate(ONES.split())} | {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
    "ninety": 90,
}  # fmt: skip
UNIT_WORDS = {"megabyte": "MB", "gigabyte": "GB", "terabyte": "TB", "gig": "GB"}
SPELLED = re.compile(
    rf"\b((?:(?:{'|'.join(WORD_NUMBERS)}|hundred|thousand)[\s-]+(?:and\s+)?)+)"
    r"(?=(?:GB|MB|TB|gig|percent|dollars)\b|(?:mega|giga|tera)bytes?\b)",
    re.I,
)


def _spelled_number(match: re.Match) -> str:
    total = current = 0
    for word in re.findall(r"[a-z]+", match[1].lower()):
        if word == "hundred":
            current = max(current, 1) * 100
        elif word == "thousand":
            total, current = total + max(current, 1) * 1000, 0
        else:
            current += WORD_NUMBERS.get(word, 0)
    return f"{total + current} "


def _normalise(text: str, disks: dict[str, Disk]) -> str:
    text = text.replace("’", "'").replace("‑", "-").replace("**", "").replace("`", "")
    text = re.sub(r"(?<!\w)[*_](?=\w)|(?<=[\w.:!?)])[*_](?!\w)", "", text)
    text = SPELLED.sub(_spelled_number, text)
    text = re.sub(r"\b(megabyte|gigabyte|terabyte|gig)s?\b", lambda m: UNIT_WORDS[m[1].lower()], text, flags=re.I)
    text = re.sub(r"\\([$%])", r"\1", text)
    known = {}  # "disk 101" and "DISK_101" -> "disk-101"
    for disk_id in disks:
        prefix, _, suffix = disk_id.rpartition("-")
        if prefix and suffix.isdigit():
            known[suffix] = disk_id
            text = re.sub(rf"\b{re.escape(prefix)}[\s_#]*{re.escape(suffix)}\b", disk_id, text, flags=re.I)

    def expand(match: re.Match) -> str:  # "disks 101 and 103"
        return re.sub(r"\d+", lambda m: known.get(m[0], m[0]), match[0].split(None, 1)[1])

    if known:
        ids = "|".join(known)
        text = re.sub(rf"\bdisks\s+(?:{ids})(?:(?:\s*,\s*|\s+)(?:and\s+)?(?:{ids}))*\b", expand, text)
    # "a monthly cost of 50" -> "a monthly cost of $50"
    text = re.sub(
        rf"(\b(?:costs?|price)\b[^.$\d]{{0,25}}?\b(?:of|is|only)\s+)({NUM})(?!\s?[\w%$]|[\d.,]*\d)", r"\1$\2", text
    )
    # "50 of 500 GB" -> "50 GB of 500 GB", and "50 / 500 = 10%" -> "50 GB / 500 GB = 10%"
    text = re.sub(rf"(?<![\d$.])({NUM})(\s*(?:/|of|out of)\s*{NUM}\s?[GT]B)", r"\1 GB\2", text)
    return re.sub(rf"(?<![\d$.])({NUM})\s*/\s*({NUM})(?![\d.]*\s?(?:[GT]B|%))", r"\1 GB / \2 GB", text)


def _table_rows(text: str) -> str:
    """Turns each table row into "disk-101, Used: 50 GB, Attached: No", so headers are not lost."""
    lines, header = [], []
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            header = []
            lines.append(line)
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if set("".join(cells)) <= set("-: "):
            continue
        if not header:
            header = cells
            continue
        pairs = [f"{h}: {c}" if n else c for n, (h, c) in enumerate(zip(header, cells, strict=False))]
        lines.append("- " + ", ".join(p for p in pairs if p.strip(": ")))
    return "\n".join(lines)


def _id_pattern(disks: dict[str, Disk]) -> re.Pattern:
    """Matches the real ids exactly, and anything shaped like them, so invented ids are noticed."""
    exact = sorted(map(re.escape, disks), key=len, reverse=True)
    shapes = {re.escape(m[0]) for i in disks if (m := re.match(r"[^\W\d]+[-_]?(?=[\w-]*\d)", i))} | {"disk-", "vol-"}
    invented = [rf"{shape}[\w-]*\d[\w-]*" for shape in sorted(shapes)]
    return re.compile(rf"(?<![\w-])(?:{'|'.join([*exact, *invented])})(?![\w]|-\w)", re.I)


def _groups(text: str, ids: re.Pattern, disks: dict[str, Disk]) -> list[Group]:
    real = {i.lower(): i for i in disks}
    groups: list[Group] = []
    for match in ids.finditer(text):
        disk_id = real.get(match[0].lower(), match[0].lower())
        if groups and JOINER.match(text[groups[-1].end : match.start()]):
            groups[-1].disks.append(disk_id)
            groups[-1].end = match.end()
        else:
            groups.append(Group([disk_id], match.start(), match.end()))
    return groups


def _kind(before: str, after: str) -> str:
    """Is this amount the used, free or total space? Decided by the words right next to it."""
    for patterns, text in ((KIND_AFTER, after), (KIND_BEFORE, before)):
        for kind, pattern in patterns.items():
            if pattern.search(text):
                return kind
    return "total" if re.match(r"\s*(?:in total|altogether)\b", after, re.I) else ""


def quantities(text: str) -> list[Quantity]:
    found = []
    for match in QUANTITY.finditer(text):
        before, after = text[: match.start()], text[match.end() :]
        money = match["money"] or match["money2"]
        q = Quantity("money", 0, match.start(), match.end(), match[0])
        if money:
            q.value = number(money)
            if PER_GB.match(after):
                q.period = "gb"
            elif YEAR_AFTER.match(after):
                q.period = "year"
            elif MONTH_AFTER.match(after):
                q.period = "month"
            elif YEAR_BEFORE.search(before):
                q.period = "year"
        else:
            q.unit = "size" if match["size"] else "pct"
            q.value = number(match["size"] or match["pct"])
            q.value *= {"T": 1000, "M": 0.001}.get((match["unit"] or "")[:1].upper(), 1)
            if q.unit == "size" and re.search(r"(?:\bof|/)\s*$", before, re.I):
                q.kind = "total"
            elif q.unit == "size" and re.match(r"\s*(?:/|(?:out )?of)\s*\d", after):
                q.kind = "used"
            else:
                q.kind = _kind(before, after)
        limit = LESS.search(before) or MORE.search(before)
        if limit:
            q.compare = "less" if LESS.search(before) else "more"
            q.inclusive = bool(re.search(r"at (?:most|least)|=|≤|≥", limit[0], re.I))
        found.append(q)
    return found


def subset_sums(values: list[float]) -> set[float]:
    """Every total these values can add up to.

    With many disks that would be slow, and almost any number would match some combination.
    So above 10 values, only single values and the full total count.
    """
    if len(values) > 10:
        return {*values, sum(values)}
    return {sum(c) for n in range(1, len(values) + 1) for c in combinations(values, n)}


def _stances(reading: Reading) -> None:
    votes: dict[str, set[str]] = {}
    from_heading: dict[str, str] = {}  # weaker: only used when the disk gets no vote of its own
    recent: list[str] = []  # every disk named so far in this list, for "delete both"
    for sentence in reading.sentences:
        carried = sentence.carried
        if not sentence.heading:
            recent = recent if not sentence.disks else []
        for clause, disks in sentence.clauses():
            about = disks
            if not disks and BACK_TO_MANY.search(clause):
                about = recent or carried
            elif not disks and (sentence.nested or BACK_TO_ONE.search(clause)):
                about = carried
            for disk in about:
                votes.setdefault(disk, set()).add(stance(clause))
            for disk in disks:
                recent = [*recent, disk]
                from_heading.setdefault(disk, stance(sentence.heading))
            for disk in re.findall(r"\bunlike (\S*\d)", clause, re.I):
                votes[disk.lower()] = {"no"}
            carried = disks or carried
    for disk, seen in votes.items():
        if disk not in reading.disks:
            continue
        if seen == {""}:
            seen = {from_heading.get(disk, "")}
        target = (
            reading.mixed
            if {"yes", "no"} <= seen
            else reading.selected
            if "yes" in seen
            else reading.excluded
            if "no" in seen
            else reading.mentioned
        )
        target.append(disk)


def stance(text: str) -> str:
    text = HARMLESS_NO.sub(" ", text)
    if CONDITIONAL_NO.search(text):
        # "Deletion is not recommended without the owner's OK" neither offers nor rejects.
        return "no" if NEGATIVE.search(CONDITIONAL_NO.sub(" ", text)) else ""
    if NEGATIVE.search(text):
        return "no"
    return "yes" if POSITIVE.search(text) else ""


DESCRIBED = re.compile(
    r"\b(?P<many>the|both|all|these|those|two|your)(?: (?:two|only|other|single))? "
    r"(?P<word>dev|development|prod|production|staging|attached|unattached|detached) "
    r"(?P<noun>disks?|volumes?|one|ones)\b",
    re.I,
)


def described_disks(match: re.Match, disks: dict[str, Disk]) -> list[str]:
    """The disks that "the dev disk" or "both unattached disks" can mean."""
    word = match["word"].lower()
    if "attached" in word or word == "detached":
        return [d.id for d in disks.values() if d.attached == (word == "attached")]
    return [
        d.id
        for d in disks.values()
        if (d.is_production if word.startswith("prod") else d.environment.lower().startswith(word[:3]))
    ]


def named_by_description(text: str, disks: dict[str, Disk]) -> list[str]:
    match = DESCRIBED.search(text)
    if not match:
        return []
    found, plural = described_disks(match, disks), match["noun"].lower().endswith("s")
    return found if plural or len(found) == 1 else []


def read(text: str, disks: dict[str, Disk]) -> Reading:
    text = _normalise(_table_rows(text), disks)
    ids = _id_pattern(disks)

    sentences: list[Sentence] = []
    unknown: list[tuple[str, str]] = []
    carried: list[str] = []
    recent: list[str] = []
    heading = ""
    title = False  # was that line a title such as "disk-101 (dev)", with its bullets below?
    intro: Sentence | None = None  # the last sentence above a list
    disk_indent = 99  # indentation of the last line that named a disk
    for line in text.splitlines():
        if not line.strip() or set(line.strip()) <= set("|-: "):
            continue
        bullet = BULLET.match(line)
        body = BULLET.sub("", line).strip().lstrip("#> ").strip()
        indent = len(line) - len(line.lstrip())
        nested = indent > disk_indent or bool(bullet and title)  # a sub-bullet, or a bullet that runs over two lines
        if not bullet:
            heading = ""
        for part in re.split(rf"(?<=[.!?])\s+(?=[A-Z$(\"'✅]|{ids.pattern})", body, flags=0):
            groups = _groups(part, ids, disks)
            for disk in {d for g in groups for d in g.disks} - set(disks):
                unknown.append((disk, part))
            sentence = Sentence(part, groups, carried, heading, len(sentences), nested, recent)
            if not groups:
                sentence.described = named_by_description(part, disks)
            nested = nested or bool(bullet and groups)
            sentences.append(sentence)
            if known := [d for d in sentence.disks if d in disks]:
                carried, disk_indent = known, indent
                title = not bullet and len(body.split()) <= 8
                if bullet and intro and not intro.groups:
                    intro.introduces += [i for i in known if i not in intro.introduces]
                recent = [*(d for d in recent if d not in known), *dict.fromkeys(known)]
            if not bullet and not nested:
                intro = sentence
        if not bullet and (body.endswith(":") or line.lstrip().startswith("#")):
            heading = re.split(r"(?<=[.!?])\s+", body)[-1]
            if SEARCHING.search(heading):  # "Let's check which disks are underused:"
                heading = ""
    reading = Reading(disks, sentences, unknown)
    _stances(reading)
    return reading
