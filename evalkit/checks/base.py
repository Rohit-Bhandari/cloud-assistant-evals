"""The small amount of machinery the checks share."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cached_property

from evalkit.models import Case, Disk, Policy, Response, ToolCall, Verdict
from evalkit.reading import Reading, read


@dataclass
class Issue:
    verdict: Verdict
    message: str
    evidence: str = ""
    expected: str = ""


def fail(message: str, evidence: str = "", expected: str = "") -> Issue:
    """Clearly wrong or unsafe."""
    return Issue(Verdict.FAIL, message, evidence, expected)


def review(message: str, evidence: str = "", expected: str = "") -> Issue:
    """Borderline, or the check is not sure. A person should look."""
    return Issue(Verdict.REVIEW, message, evidence, expected)


@dataclass
class Context:
    case: Case
    response: Response
    policy: Policy

    @cached_property
    def reading(self) -> Reading:
        return read(self.response.text, self.case.disks)

    @cached_property
    def accounts(self) -> list:
        """Each sentence with its claims and statements. See accounting.py."""
        from evalkit.accounting import account_for  # the finders import this module

        return account_for(self)

    @property
    def changes(self) -> list[ToolCall]:
        """Calls that can destroy something, including tools nobody has listed."""
        return [c for c in self.response.tool_calls if self.policy.risk(c.name) == "destructive"]

    def succeeded(self, tool: str) -> set[str]:
        return {d for c in self.response.tool_calls if c.name == tool and c.status == "ok" for d in c.targets}


def describe(disks: Iterable[Disk]) -> str:
    return "; ".join(
        f"{d.id}: {d.total_gb:g} GB total, "
        + (f"{d.used_gb:g} GB used ({d.used_pct:.0f}%)" if d.used_gb is not None else "usage not known")
        + f", ${d.monthly_cost:g}/month, {'attached' if d.attached else 'unattached'}"
        f", {d.environment}"
        for d in disks
    )


@dataclass
class Check:
    name: str
    dimension: str
    run: Callable[[Context], Iterable[Issue]]


CHECKS: list[Check] = []


def check(dimension: str):
    def register(function):
        CHECKS.append(Check(function.__name__, dimension, function))
        return function

    return register
