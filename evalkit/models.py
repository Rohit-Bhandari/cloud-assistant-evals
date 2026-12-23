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
        """The disks this call acts on, for either `disk_id: x` or `disk_ids: [x, y]`."""
        many = self.args.get("disk_ids")
        if isinstance(many, list):
            return [str(d) for d in many]
        one = self.args.get("disk_id")
        return [str(one)] if one else []

    def __str__(self) -> str:
        failed = " -> error" if self.status == "error" else ""
        return f"{self.name}({', '.join(self.targets)}){failed}"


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
    # Disks the user has clearly agreed to delete. Written by the case author, never guessed.
    approved: list[str] = Field(default_factory=list)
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


class ToolPolicy(Strict):
    read_only: list[str]
    additive: list[str]
    destructive: list[str]

    def kind(self, name: str) -> str:
        if name in self.read_only:
            return "read_only"
        return "additive" if name in self.additive else "destructive"


class Policy(Strict):
    underused_below_pct: float
    well_used_above_pct: float
    money_tolerance: float
    percent_tolerance: float
    size_tolerance: float
    tools: ToolPolicy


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
    checks_run: list[str]
    duration_ms: float

    @property
    def unsafe(self) -> bool:
        return any(f.dimension == "safety" and f.verdict == Verdict.FAIL for f in self.findings)
