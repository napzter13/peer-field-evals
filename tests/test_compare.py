import pytest
from helpers import GOOD, N, OTHER, POSTS, run

from peer_field_evals.compare import bootstrap, compare, compare_item
from peer_field_evals.scorer import TagScorer

S = TagScorer()


def test_identical_answers_give_exactly_zero():
    """Holds only if candidate and member are scored against the same remaining field."""
    r = run(c=("A", GOOD), m1=("B", GOOD), m2=("B", GOOD), m3=("B", OTHER))
    item = compare_item(r, "p00", "c", ["m1", "m2"], S)
    assert item.delta == 0
    # With m3 in: c meets {m2,m3}, {m1,m3}, {m1,m2}; worked out by hand.
    item = compare_item(r, "p00", "c", ["m1", "m2", "m3"], S)
    assert item.candidate == pytest.approx(0.4 + 0.6 * (0.5 + 0.5 + 1) / 3)
    assert item.field == pytest.approx((2 * (0.4 + 0.6 * 0.5) + 0) / 3)


def test_candidate_and_member_meet_the_same_field():
    """The default scorer is linear and would hide a difference, so watch what it is given."""
    given = []

    class Spy(TagScorer):
        def score(self, answer, others, text):
            given.append(others)
            return super().score(answer, others, text)

    r = run(c=("A", GOOD), m1=("B", ["a"]), m2=("B", ["b"]), m3=("B", ["d"]))
    compare_item(r, "p00", "c", ["m1", "m2", "m3"], Spy())
    assert given == [[["b"], ["d"]]] * 2 + [[["a"], ["d"]]] * 2 + [[["a"], ["b"]]] * 2


def test_a_member_never_agrees_with_itself():
    r = run(c=("A", GOOD), m1=("B", OTHER), m2=("B", ["x", "y", "z"]))
    assert compare_item(r, "p00", "c", ["m1", "m2"], S).field == 0


def test_unread_is_not_a_zero():
    r = run(c=("A", GOOD), m1=("B", GOOD), m2=("B", GOOD))
    r.answers["c"]["p00"] = None
    result = compare(r, "c", ["m1", "m2"], S)
    assert result.unread == ["p00"] and len(result.items) == N - 1
    assert result.mean == 0


def test_an_item_with_one_field_answer_is_unread():
    r = run(c=("A", GOOD), m1=("B", GOOD), m2=("B", GOOD))
    r.answers["m2"]["p00"] = None
    assert compare(r, "c", ["m1", "m2"], S).unread == ["p00"]


def test_empty_is_a_zero():
    r = run(c=("A", []), m1=("B", GOOD), m2=("B", GOOD))
    result = compare(r, "c", ["m1", "m2"], S)
    assert result.unread == [] and result.mean == -1


def test_nothing_read_has_no_mean():
    r = run(c=("A", [None] * N), m1=("B", GOOD), m2=("B", GOOD))
    result = compare(r, "c", ["m1", "m2"], S)
    assert result.mean is None and len(result.unread) == len(POSTS)


def test_bootstrap():
    assert bootstrap([0.2] * 30) == pytest.approx((0.2, 0.2))
    values = [0.0, 1.0] * 50
    low, high = bootstrap(values)
    # normal theory: 0.5 +- 1.96 * 0.5 / 10
    assert low == pytest.approx(0.402, abs=0.02) and high == pytest.approx(0.598, abs=0.02)
    assert bootstrap(values) == (low, high)
    assert bootstrap(values, seed=2) != (low, high) or low == pytest.approx(0.4, abs=0.02)
