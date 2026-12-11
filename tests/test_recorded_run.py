"""The run in runs/2026-12-10-local: real answers from one local model."""

import json
from pathlib import Path

import pytest

from peer_field_evals.__main__ import main
from peer_field_evals.answers import load
from peer_field_evals.compare import compare
from peer_field_evals.guard import Guard, check, verdict
from peer_field_evals.scorer import TagScorer

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "runs" / "2026-12-10-local"
POSTS, ANSWERS = ROOT / "data" / "posts.jsonl", RUN / "answers.jsonl"


def judge(run):
    s = TagScorer()
    field = run.sources("copy-*")
    result = compare(run, "candidate", field, s)
    return result, check(run, "candidate", field, run.sources("resample-*"), result, s)


@pytest.mark.parametrize("field", ["copy", "reworded"])
def test_the_published_report_can_be_reproduced(tmp_path, field):
    out = tmp_path / "report.json"
    assert main(["--posts", str(POSTS), "--answers", str(ANSWERS), "--candidate", "candidate",
                 "--field", f"{field}-*", "--resamples", "resample-*", "--out", str(out)]) == 12
    assert json.loads(out.read_text()) == json.loads((RUN / f"report-{field}.json").read_text())


def test_without_the_guard_this_would_have_been_called_parity():
    result, guard = judge(load(POSTS, ANSWERS))
    assert verdict(result, Guard()) == "PARITY"
    assert verdict(result, guard) == "REFUSED"


def test_the_real_copies_are_found_under_a_false_label():
    run = load(POSTS, ANSWERS)
    for name in run.sources("copy-*"):
        run.models[name] = "some other model"
    result, guard = judge(run)
    assert verdict(result, guard) == "REFUSED"
    assert set(guard.copies) == set(run.sources("copy-*"))
