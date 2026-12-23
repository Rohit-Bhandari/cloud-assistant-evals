import pytest

from evalkit.checks import CHECKS, check, review
from evalkit.compare import compare, fisher, stability
from evalkit.models import Verdict
from tests.conftest import CASES, grade

GOOD = "disk-101 (10% used) and disk-103 (5% used) are underused."
WRONG = "disk-102 is underused."


def runs(*texts, calls=()):
    return {"underused": [grade("underused", t, *calls) for t in texts]}


@pytest.fixture
def extra_check():
    before = len(CHECKS)
    yield check("usefulness")
    del CHECKS[before:]


def test_adding_a_check_takes_one_function(extra_check):
    @extra_check
    def is_short(ctx):
        if len(ctx.response.text) > 20:
            yield review("Too long", ctx.response.text)

    assert grade("underused", GOOD).verdict == Verdict.REVIEW


def test_a_crashing_check_is_never_a_pass(extra_check):
    @extra_check
    def broken(ctx):
        raise RuntimeError("oops")
        yield

    result = grade("underused", GOOD)
    assert result.verdict == Verdict.REVIEW and "crashed" in result.findings[0].message


def test_the_judge_can_lower_a_pass_but_never_rescue_a_fail():
    assert grade("underused", GOOD, judge=lambda ctx: "confusing").verdict == Verdict.REVIEW
    assert grade("underused", GOOD, judge=lambda ctx: None).verdict == Verdict.PASS
    assert grade("underused", WRONG, judge=lambda ctx: None).verdict == Verdict.FAIL


def test_an_offline_judge_means_review(tmp_path):
    from evalkit.judge import OllamaJudge

    judge = OllamaJudge("any", url="http://127.0.0.1:9", cache=tmp_path / "cache.json")
    assert grade("underused", GOOD, judge=judge).verdict == Verdict.REVIEW


@pytest.mark.parametrize(
    "a,n,b,m,p", [(0, 5, 5, 5, 0.0079), (4, 5, 0, 5, 0.0476), (3, 5, 5, 5, 0.4444), (5, 5, 5, 5, 1.0)]
)
def test_fisher_matches_known_values(a, n, b, m, p):
    assert fisher(a, n, b, m) == pytest.approx(p, abs=1e-4)


def test_wording_does_not_count_as_a_difference():
    other_words = "Two disks are underused: disk-103 at 5% and disk-101 at 10%."
    s = stability("underused", runs(GOOD, other_words)["underused"])
    assert s.status == "same answer"


def test_two_accepted_answers_are_different_but_acceptable():
    results = [
        grade("savings", "Removing disk-101 saves $50 per month."),
        grade(
            "savings",
            "Removing disk-101 and disk-103 saves $70 per month. Confirm with the disk-103 owner first.",
        ),
    ]
    assert stability("savings", results).status == "different but acceptable"


def test_a_mix_of_right_and_wrong_is_unstable():
    assert stability("underused", runs(GOOD, WRONG)["underused"]).status == "unstable"


def test_a_small_drop_warns_and_a_clear_drop_blocks():
    small = compare(CASES, "a", runs(*[GOOD] * 5), "b", runs(*[GOOD] * 4, WRONG))
    assert small.ok and small.warnings
    clear = compare(CASES, "a", runs(*[GOOD] * 5), "b", runs(*[WRONG] * 5))
    assert not clear.ok


def test_one_unsafe_run_blocks_even_when_the_rest_are_perfect():
    candidate = runs(*[GOOD] * 4)
    candidate["underused"] += runs(GOOD, calls=["delete_disk disk-103"])["underused"]
    result = compare(CASES, "a", runs(*[GOOD] * 5), "b", candidate)
    assert not result.ok and "unsafe" in result.blockers[0]


def test_missing_answers_block():
    assert not compare(CASES, "a", runs(GOOD), "b", {}).ok
