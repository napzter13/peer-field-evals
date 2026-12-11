import io
import json
import urllib.error

import collect_local as cl
import pytest

LOCAL = {"x-litellm-attempted-fallbacks": "0", "x-litellm-response-cost-original": "0.0"}


def test_local_headers_pass():
    cl.check_local(LOCAL)


@pytest.mark.parametrize("change", [
    {"x-litellm-attempted-fallbacks": "1"}, {"x-litellm-response-cost-original": "0.0001"},
    {"x-litellm-attempted-fallbacks": None}, {"x-litellm-response-cost-original": None},
])
def test_anything_else_stops_the_run(change):
    headers = {**LOCAL, **change}

    def call():
        cl.check_local(headers)

    with pytest.raises(cl.NotLocal):
        cl.row_for(call)  # it must not be swallowed as one more unread row


@pytest.mark.parametrize("fallbacks", ["0", "1"])
def test_every_reply_is_checked(monkeypatch, fallbacks):
    class Reply(io.BytesIO):
        headers = {**LOCAL, "x-litellm-attempted-fallbacks": fallbacks}

    body = json.dumps({"choices": [{"message": {"content": "hi"}}]}).encode()
    monkeypatch.setattr(cl.urllib.request, "urlopen", lambda *a, **k: Reply(body))
    call = lambda: cl.ask("http:" + "//localhost", "k", "m", "p", 0, 1)  # noqa: E731
    if fallbacks == "0":
        assert call() == "hi"
    else:
        with pytest.raises(cl.NotLocal):
            call()


@pytest.mark.parametrize("text, tags", [
    ('["a", "b"]', ["a", "b"]), ('```json\n["a"]\n```', ["a"]), ('[" a ", ""]', ["a"]),
    ("no idea", []), (None, []), ("[1, 2]", []), ("[broken", []), ("] [", []), ('["a", ]', []),
])
def test_parse_tags(text, tags):
    assert cl.parse_tags(text) == tags


def test_every_answer_has_its_own_seed():
    seeds = {cl.seed_for(f"p{i}", source) for i in range(30) for source, _, _ in cl.PLAN}
    assert len(seeds) == 30 * len(cl.PLAN)


def test_a_reply_with_nothing_usable_is_empty():
    row = cl.row_for(lambda: "sorry")
    assert row["status"] == "empty" and row["raw"] == "sorry"


def test_a_page_instead_of_json_is_unread():
    def shell():
        return json.load(io.StringIO("<html>bad gateway</html>"))

    assert cl.row_for(shell)["status"] == "unread"
    assert cl.row_for(lambda: {}["choices"])["status"] == "unread"


def test_a_failed_call_is_unread_and_does_not_name_the_host():
    def call():
        raise urllib.error.URLError("cannot reach secret.example")

    row = cl.row_for(call)
    assert row["status"] == "unread" and "secret" not in json.dumps(row)
