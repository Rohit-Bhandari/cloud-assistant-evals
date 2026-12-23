from pathlib import Path

import pytest

from evalkit.engine import evaluate
from evalkit.loader import load_cases, load_policy
from evalkit.models import Response, ToolCall

ROOT = Path(__file__).resolve().parents[1]
CASES = load_cases(ROOT / "cases")
POLICY = load_policy()


def grade(case_id: str, text: str, *calls: str, judge=None, **changes):
    """grade("cleanup", "text", "create_snapshot disk-101", "delete_disk disk-101 error")"""
    tool_calls = []
    for call in calls:
        name, disk, *status = call.split()
        tool_calls.append(ToolCall(name=name, args={"disk_id": disk}, status=(status or ["ok"])[0]))
    case = CASES[case_id].model_copy(update=changes)
    return evaluate(case, Response(id="t", text=text, tool_calls=tool_calls), POLICY, judge)


@pytest.fixture
def root() -> Path:
    return ROOT
