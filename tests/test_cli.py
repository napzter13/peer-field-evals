import json

import pytest
from helpers import GOOD, OTHER, POSTS, N, honest, now_and_then

from peer_field_evals.__main__ import EXIT, main


def write(tmp_path, field_model, candidate=GOOD):
    posts, answers = tmp_path / "posts.jsonl", tmp_path / "answers.jsonl"
    posts.write_text("\n".join(json.dumps({"id": i, "text": t}) for i, t in POSTS.items()))
    rows = []
    for source, model, tags in (
        [("c", "A", [candidate] * N), ("r1", "A", [candidate] * N), ("r2", "A", now_and_then(candidate))]
        + [(f"m{n}", field_model, [honest(n)] * N) for n in range(4)]
    ):
        rows += [{"item": i, "source": source, "model": model, "status": "ok", "answer": t}
                 for i, t in zip(POSTS, tags)]
    answers.write_text("\n".join(map(json.dumps, rows)))
    return ["--posts", str(posts), "--answers", str(answers), "--candidate", "c", "--field", "m*",
            "--resamples", "r*", "--out", str(tmp_path / "out.json")]


@pytest.mark.parametrize("model, tags, code, word", [
    ("B", GOOD, 0, "PARITY"), ("A", GOOD, 12, "REFUSED"), ("B", OTHER, 10, "BELOW"),
])
def test_exit_code_and_report(tmp_path, capsys, model, tags, code, word):
    assert main(write(tmp_path, model, tags)) == code
    out = capsys.readouterr().out
    assert f"VERDICT: {word}" in out
    assert ("not evidence" in out) == (word == "REFUSED")
    data = json.loads((tmp_path / "out.json").read_text())
    assert data["verdict"] == word and len(data["items"]) == len(POSTS)


def test_the_margin_option_reaches_the_verdict(tmp_path):
    assert main([*write(tmp_path, "B", OTHER), "--margin", "0.9"]) == 0


def test_only_parity_exits_0():
    assert [word for word, code in EXIT.items() if code == 0] == ["PARITY"]


def test_bad_input_is_not_a_verdict(tmp_path, capsys):
    args = write(tmp_path, "B")
    args[args.index("m*")] = "zzz*"
    assert main(args) == 2
    assert "VERDICT" not in capsys.readouterr().out
