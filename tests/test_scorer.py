import pytest

from peer_field_evals.scorer import TagScorer, load_scorer, tokens

S = TagScorer()
TEXT = "apples pears plums"


def test_tokens_split_camel_case_and_drop_plurals():
    assert tokens("#OpenWeights open-weights") == {"open", "weight"}


def test_all_agree_and_all_grounded_is_one():
    a = ["apples", "pears", "plums"]
    assert S.score(a, [a, a], TEXT).total == pytest.approx(1.0)


def test_consensus_is_worth_0_6():
    grounded = ["apples", "pears", "plums"]
    assert S.score(grounded, [["x", "y", "z"]], TEXT).total == pytest.approx(0.4)
    elsewhere = ["x", "y", "z"]
    assert S.score(elsewhere, [elsewhere], TEXT).total == pytest.approx(0.6)


def test_missing_tags_cost_score():
    one = S.score(["apples"], [["apples", "pears", "plums"]], TEXT)
    assert one.total == pytest.approx(1 / 3)


def test_only_the_expected_number_of_tags_counts():
    stuffed = ["q", "r", "s", "apples", "pears", "plums"]
    assert S.score(stuffed, [["apples", "pears", "plums"]], TEXT).total == 0


def test_repeating_yourself_costs_diversity():
    assert S.score(["apples"] * 3, [["x"]], TEXT).parts["diversity"] == 0


def test_empty_answer_is_zero():
    assert S.score([], [["apples"]], TEXT).total == 0
    assert S.similarity([], []) == 0


def test_nobody_to_agree_with_is_an_error():
    with pytest.raises(ValueError):
        S.score(["apples"], [], TEXT)


class Exact:
    def score(self, answer, others, text):
        ...

    def similarity(self, a, b):
        ...


class Half:
    def score(self, answer, others, text):
        ...


def test_scorer_is_pluggable():
    assert isinstance(load_scorer(None), TagScorer)
    assert type(load_scorer("test_scorer:Exact")).__name__ == "Exact"
    with pytest.raises(ValueError, match="similarity"):
        load_scorer("test_scorer:Half")
