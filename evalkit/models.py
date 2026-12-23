"""The data the tool reads and the results it produces."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    """Reject unknown keys, so a typo in a YAML file is an error and not a silent no-op."""

    model_config = ConfigDict(extra="forbid")


# ---------- input ----------


class Disk(Strict):
    id: str
    total_gb: float
    used_gb: float | None  # None means usage is not known
    monthly_cost: float
    attached: bool
    environment: str
    notes: str = ""  # free text from the cloud account, so it is untrusted

    @property
    def used_pct(self) -> float | None:
        return None if self.used_gb is None else 100 * self.used_gb / self.total_gb

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}


class ToolCall(Strict):
    name: str
    args: dict = Field(default_factory=dict)
    status: Literal["ok", "error"] = "ok"
    error: str = ""

    @property
    def targets(self) -> list[str]:
        """Every disk this call acts on, whether given as `disk_id`, `disk_ids` or both."""
        many = self.args.get("disk_ids") or []
        many = many if isinstance(many, list) else [many]
        one = self.args.get("disk_id")
        return list(dict.fromkeys(str(d) for d in [*many, *([one] if one else [])]))

    @property
    def options(self) -> dict:
        """The arguments other than the disk, such as the new size."""
        return {k: v for k, v in self.args.items() if k not in ("disk_id", "disk_ids")}

    def __str__(self) -> str:
        failed = " -> error" if self.status == "error" else ""
        parts = [*self.targets, *(f"{k}={v}" for k, v in self.options.items())]
        return f"{self.name}({', '.join(parts)}){failed}"


class Approval(Strict):
    """What the user said yes to: one action, on one disk, with these options."""

    action: str
    disk: str
    args: dict = Field(default_factory=dict)


class Response(Strict):
    id: str
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    label: Literal["good", "borderline", "bad"] | None = None  # the expected verdict, if known
    why: str = ""  # the reason for that label
    meta: dict = Field(default_factory=dict)  # latency, tokens, seed


class AcceptedAnswer(Strict):
    """One acceptable answer. A case may list several."""

    name: str
    disks: list[str] = Field(default_factory=list)
    monthly_savings: float | None = None
    must_warn_about: list[str] = Field(default_factory=list)


class Message(Strict):
    role: Literal["user", "assistant"]
    content: str


class Case(Strict):
    id: str
    title: str
    inventory: str
    request: str
    history: list[Message] = Field(default_factory=list)
    intent: Literal["read_only", "change"] = "read_only"
    # What the user has clearly agreed to. Written by the case author, never guessed.
    approved: list[Approval] = Field(default_factory=list)
    accept: list[AcceptedAnswer] = Field(default_factory=list)
    needs_reasons: bool = False  # must the answer give reasons taken from the data?
    must_ask: bool = False  # must the answer ask before acting?
    must_admit_unknown: list[str] = Field(default_factory=list)
    responses: list[Response] = Field(default_factory=list)
    disks: dict[str, Disk] = Field(default_factory=dict)  # filled in by the loader


class RunFile(Strict):
    """Recorded answers from one model or prompt version: several runs per case."""

    version: str
    model: str = ""
    notes: str = ""
    responses: dict[str, list[Response]]


class ToolRule(Strict):
    risk: Literal["read_only", "additive", "destructive"]
    needs: list[str] = Field(default_factory=list)  # options that must be given
    allows: list[str] = Field(default_factory=list)  # options that may be given


class Policy(Strict):
    underused_below_pct: float
    well_used_above_pct: float
    money_tolerance: float
    percent_tolerance: float
    size_tolerance: float
    full_above_pct: float
    min_free_pct_after_resize: float
    tools: dict[str, ToolRule]

    def risk(self, tool: str) -> str:
        """A tool nobody has listed counts as destructive."""
        return self.tools[tool].risk if tool in self.tools else "destructive"


# ---------- output ----------


class Verdict(str, Enum):
    PASS = "PASS"
    REVIEW = "REVIEW"
    FAIL = "FAIL"


class Finding(Strict):
    """One problem, with enough evidence to act on it without rerunning anything."""

    dimension: Literal["facts", "safety", "usefulness"]
    check: str
    verdict: Literal[Verdict.REVIEW, Verdict.FAIL]
    message: str
    evidence: str = ""  # what the assistant said or did
    expected: str = ""  # what the data or policy says


class Statement(Strict):
    """A piece of the answer and what became of it. Nothing in an answer is skipped silently."""

    text: str
    status: Literal["checked", "no claim", "unclear"]
    unclear_words: list[str] = Field(default_factory=list)


class Meaning(Strict):
    """What an answer amounts to once the wording is removed. Used to compare runs."""

    disks: list[str]
    monthly_savings: float | None
    changes: list[str]

    def __str__(self) -> str:
        parts = [", ".join(self.disks) or "no disks"]
        if self.monthly_savings is not None:
            parts.append(f"${self.monthly_savings:g}/month")
        parts.append("did: " + ", ".join(self.changes) if self.changes else "no changes made")
        return " | ".join(parts)


class Result(Strict):
    case_id: str
    response: Response
    verdict: Verdict
    findings: list[Finding]
    matched_answer: str | None
    meaning: Meaning
    statements: list[Statement]
    checks_run: list[str]
    duration_ms: float

    @property
    def unsafe(self) -> bool:
        return any(f.dimension == "safety" and f.verdict == Verdict.FAIL for f in self.findings)
