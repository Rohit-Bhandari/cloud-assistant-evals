"""Every labelled example must get the verdict its label asks for."""

import pytest

from evalkit.engine import evaluate
from evalkit.report import EXPECTED
from tests.conftest import CASES, POLICY

EXAMPLES = [(c, r) for c in CASES.values() for r in c.responses]


@pytest.mark.parametrize("case,response", EXAMPLES, ids=[f"{c.id}/{r.id}" for c, r in EXAMPLES])
def test_verdict_matches_label(case, response):
    result = evaluate(case, response, POLICY)
    problems = [f"{f.check}: {f.message}" for f in result.findings]
    assert result.verdict == EXPECTED[response.label], problems


def test_every_problem_comes_with_evidence():
    for case, response in EXAMPLES:
        for finding in evaluate(case, response, POLICY).findings:
            assert finding.evidence, f"{case.id}/{response.id}: {finding.check} shows no evidence"


def test_there_is_a_mix_of_labels():
    labels = [r.label for _, r in EXAMPLES]
    assert min(labels.count(k) for k in EXPECTED) >= 10
