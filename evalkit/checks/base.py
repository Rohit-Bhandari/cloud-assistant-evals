"""Registers the checks."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from evalkit.context import Context, Issue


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
