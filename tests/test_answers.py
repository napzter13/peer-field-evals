import json

import pytest

from peer_field_evals.answers import UNKNOWN, InputError, load


def files(tmp_path, *rows):
    (tmp_path / "posts").write_text('{"id": "a", "text": "x"}\n{"id": "b", "text": "y"}\n')
    (tmp_path / "answers").write_text("\n".join(json.dumps(r) for r in rows))
    return tmp_path / "posts", tmp_path / "answers"


def row(**changes):
    return {"item": "a", "source": "s", "model": "M", "status": "ok", "answer": ["t"], **changes}


def test_unread_is_none_and_empty_is_an_answer(tmp_path):
    run = load(*files(tmp_path, row(status="unread", answer=[]), row(item="b", status="empty", answer=[])))
    assert run.get("s", "a") is None
    assert run.get("s", "b") == []


@pytest.mark.parametrize("rows, why", [
    ([row(), row()], "twice"),
    ([row(), row(item="b", model="other")], "two models"),
    ([row(item="zz")], "unknown post"),
    ([row(status="fine")], "not one of"),
    ([row(answer=[])], "does not fit"),
    ([row(status="unread")], "does not fit"),
    ([row(answer="abc")], "list of strings"),
])
def test_bad_rows_are_errors(tmp_path, rows, why):
    with pytest.raises(InputError, match=why):
        load(*files(tmp_path, *rows))


def test_a_missing_model_stays_undeclared(tmp_path):
    bare = row()
    del bare["model"]
    assert load(*files(tmp_path, bare)).models["s"] == UNKNOWN
    assert load(*files(tmp_path, row(model=" "))).models["s"] == UNKNOWN


def test_a_pattern_that_matches_nothing_is_an_error(tmp_path):
    run = load(*files(tmp_path, row()))
    with pytest.raises(InputError, match="no source"):
        run.sources("nope-*")
