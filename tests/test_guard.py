import pytest
from helpers import GOOD, N, OTHER, almost, honest, noisy, now_and_then, run

from peer_field_evals.answers import InputError
from peer_field_evals.compare import Comparison, compare
from peer_field_evals.guard import Guard, Limits, check, same_model, verdict
from peer_field_evals.scorer import TagScorer

S = TagScorer()
FIELD = ["m1", "m2", "m3", "m4"]


def judge(r, field=FIELD, resamples=("r1", "r2")):
    result = compare(r, "c", list(field), S)
    guard = check(r, "c", list(field), list(resamples), result, S)
    return verdict(result, guard), [code for code, _ in guard.refusals], guard


def base(model="B", member=None, r1=GOOD, r2=None):
    """A sound set-up. The candidate agrees with itself 0.67, and an honest member with it 0.33."""
    return run(c=("A", GOOD), r1=("A", r1), r2=("A", now_and_then() if r2 is None else r2),
               **{m: (model, member or honest(n)) for n, m in enumerate(FIELD)})


def test_an_honest_field_is_judged():
    word, codes, guard = judge(base())
    assert codes == [] and word == "PARITY" and guard.copies == {} and guard.silent == []


def test_the_mistake_we_made():
    word, codes, guard = judge(base(model="A"))
    assert word == "REFUSED" and "FIELD_IS_COPIES" in codes
    assert set(guard.copies.values()) == {"same model as the candidate"}


def test_an_undeclared_member_counts_as_a_copy():
    word, codes, _ = judge(base(model=""))
    assert word == "REFUSED" and "FIELD_IS_COPIES" in codes


def test_an_undeclared_candidate_is_refused():
    r = base()
    for s in ("c", "r1", "r2"):
        r.models[s] = ""
    assert "CANDIDATE_UNDECLARED" in judge(r)[1]


def test_a_wrong_label_does_not_hide_a_copy():
    """The members claim another model but agree with the candidate as it does with itself."""
    word, codes, guard = judge(base(model="B", member=GOOD))
    assert word == "REFUSED" and "FIELD_IS_COPIES" in codes
    assert set(guard.copies.values()) == {"not shown to differ from a copy of the candidate"}


def test_a_noisy_copy_is_still_found():
    """Nobody answers word for word the same, so an exact-match check would pass this."""
    r = run(c=("A", GOOD), r1=("A", noisy(1)), r2=("A", noisy(2)),
            **{m: ("B", noisy(10 + i)) for i, m in enumerate(FIELD)})
    word, codes, guard = judge(r)
    assert guard.self_agreement < 0.5
    assert word == "REFUSED" and "FIELD_IS_COPIES" in codes


def test_a_member_must_be_shown_to_differ():
    """The average says it differs by 0.15. Five posts of 24 are not enough to show it."""
    cold = [GOOD if i < 20 else ["apples", "x", "y"] for i in range(N)]
    member = [OTHER if i < 5 else GOOD for i in range(N)]
    _, codes, guard = judge(base(member=member, r2=cold))
    assert guard.self_agreement - guard.member_agreement["m1"] > 0.1
    assert "FIELD_IS_COPIES" in codes


def test_not_answering_is_not_a_way_to_differ():
    """Two different answers more would clear this member. Two empty ones must not."""
    cold = [GOOD if i < 20 else ["apples", "x", "y"] for i in range(N)]
    for extra, cleared in ((OTHER, True), ([], False)):
        member = [OTHER if i < 7 else extra if i < 9 else GOOD for i in range(N)]
        guard = judge(base(member=member, r2=cold))[2]
        assert guard.silent == [] and (guard.copies == {}) == cleared


def test_one_copy_in_four_is_allowed_and_two_are_not():
    r = base()
    r.models["m1"] = "A"
    assert judge(r)[1] == []
    r.models["m2"] = "a"
    assert "FIELD_IS_COPIES" in judge(r)[1]


def test_too_few_independent_members():
    assert judge(base(), field=["m1", "m2"])[1] == ["TOO_FEW_INDEPENDENT"]


@pytest.mark.parametrize("resamples", [(), ("r1",)])
def test_no_baseline_is_refused_not_passed(resamples):
    word, codes, _ = judge(base(), resamples=resamples)
    assert word == "REFUSED" and "NO_SELF_BASELINE" in codes


def test_unread_resamples_are_no_baseline():
    assert "NO_SELF_BASELINE" in judge(base(r1=[None] * N, r2=[None] * N))[1]


@pytest.mark.parametrize("nothing", [None, []])
def test_a_field_that_says_nothing_is_not_a_field(nothing):
    """Found in review: an empty answer is unlike the candidate's, so it passed as independent."""
    r = base()
    for m in FIELD:
        r.answers[m] = dict.fromkeys(r.posts, nothing)
    r.answers["c"] = dict.fromkeys(r.posts, [])
    word, codes, _ = judge(r)
    assert word == "REFUSED" and "FIELD_IS_SILENT" in codes


def test_one_silent_member_in_four_is_allowed_and_two_are_not():
    r = base()
    r.answers["m1"] = dict.fromkeys(r.posts, [])
    assert judge(r)[1] == []
    r.answers["m2"] = dict.fromkeys(r.posts)
    assert "FIELD_IS_SILENT" in judge(r)[1]


def test_three_unanswered_posts_in_24_make_a_member_silent():
    for gone, silent in ((2, []), (3, ["m1"])):
        r = base()
        for item in list(r.posts)[:gone]:
            r.answers["m1"][item] = []
        assert judge(r)[2].silent == silent


def test_members_with_one_answer_do_not_water_down_the_copies():
    """Found in review: 2 copies of 8 is the share we allow, but the other six answered one post."""
    field = [f"m{n}" for n in range(8)]
    r = run(c=("A", GOOD), r1=("A", GOOD), r2=("A", now_and_then()),
            m0=("A", almost(GOOD, 0)), m1=("A", almost(GOOD, 1)),
            **{m: ("B", [honest(m) if i == 5 else None for i in range(N)]) for m in field[2:]})
    word, codes, _ = judge(r, field=field)
    assert word == "REFUSED"
    assert {"FIELD_IS_COPIES", "FIELD_IS_SILENT", "TOO_FEW_INDEPENDENT"} <= set(codes)


def test_a_short_baseline_clears_nobody():
    """Two posts to compare on: the interval is narrow and means nothing."""
    few = [GOOD, ["apples", "x", "y"]] + [None] * (N - 2)
    _, codes, guard = judge(base(r1=few, r2=few[::-1][-2:][::-1] + [None] * (N - 2)))
    assert set(guard.copies) == set(FIELD) and "FIELD_IS_COPIES" in codes


def test_resamples_that_are_repeats():
    """Found in review: at temperature 0 the candidate agrees with itself fully, and no copy does."""
    word, codes, _ = judge(base(r1=GOOD, r2=GOOD))
    assert word == "REFUSED" and "BASELINE_TOO_COLD" in codes


def test_resamples_from_another_prompt():
    """Found in review: with these, even the candidate's own answers looked independent."""
    word, codes, _ = judge(base(member=GOOD, r1=OTHER, r2=now_and_then(OTHER)))
    assert word == "REFUSED" and "BASELINE_MISMATCH" in codes


def test_members_word_for_word_the_same_are_one_voice():
    assert judge(base(member=honest(0)))[1] == ["TOO_FEW_INDEPENDENT"]


def test_too_few_items():
    r = base()
    r.posts = dict(list(r.posts.items())[:19])
    assert "TOO_FEW_ITEMS" in judge(r)[1]


def test_too_much_unread():
    r = base()
    for item in list(r.posts)[:3]:
        r.answers["c"][item] = None
    assert judge(r)[1] == ["UNREAD"]


def test_the_candidate_cannot_be_in_its_own_field():
    r = base()
    for field, resamples in ((["c", "m1", "m2"], ["r1", "r2"]), (["r1", "m1", "m2"], ["r1", "r2"])):
        with pytest.raises(InputError, match="field members"):
            judge(r, field=field, resamples=resamples)


def test_a_resample_from_another_model_is_an_error():
    with pytest.raises(InputError, match="own model"):
        judge(base(), resamples=("r1", "m1"), field=["m2", "m3", "m4"])


def test_same_model_is_spelling_only():
    assert same_model("Qwen3.6-35B-A3B", "qwen3.6 35b a3b")
    assert not same_model("gpt-4o", "gpt-4o-mini")


@pytest.mark.parametrize("low, high, word", [
    (-0.04, 0.02, "PARITY"), (0.1, 0.2, "PARITY"),
    (-0.06, 0.02, "INCONCLUSIVE"), (-0.20, -0.04, "INCONCLUSIVE"),
    (-0.40, -0.06, "BELOW"),
])
def test_verdicts(low, high, word):
    assert verdict(Comparison([], [], (low + high) / 2, low, high), Guard()) == word


def test_a_refusal_beats_every_number():
    refused = Guard(refusals=[("X", "y")])
    assert verdict(Comparison([], [], 0.0, 0.0, 0.0), refused) == "REFUSED"
    assert verdict(Comparison([], [], None, None, None), Guard()) == "REFUSED"


def test_far_below():
    r = run(c=("A", OTHER), r1=("A", OTHER), r2=("A", now_and_then(OTHER)),
            **{m: ("B", almost(GOOD, n)) for n, m in enumerate(FIELD)})
    assert judge(r)[0] == "BELOW"


def test_a_wider_margin_changes_the_verdict():
    result = Comparison([], [], -0.2, -0.3, -0.1)
    assert verdict(result, Guard(), Limits(margin=0.05)) == "BELOW"
    assert verdict(result, Guard(), Limits(margin=0.4)) == "PARITY"
