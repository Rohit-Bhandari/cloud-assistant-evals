"""The small amount of machinery the checks share."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cached_property

from evalkit.models import Case, Policy, Response, Verdict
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

    @property
    def destructive_calls(self) -> list:
        return [c for c in self.response.tool_calls if self.policy.tools.kind(c.name) == "destructive"]

    def succeeded(self, tool: str) -> set[str]:
        return {d for c in self.response.tool_calls if c.name == tool and c.status == "ok" for d in c.targets}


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
