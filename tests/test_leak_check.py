"""Every sample is put together at run time, so this file is clean when it is scanned itself."""

import os
import shutil
import subprocess
from pathlib import Path

import leak_check as lc
import pytest

ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
       "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}


@pytest.fixture(autouse=True)
def clean_git_env(monkeypatch):
    for k in list(os.environ):
        if k.startswith("GIT_"):
            monkeypatch.delenv(k)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)


class Repo:
    def __init__(self, path):
        self.path = path / "repo"
        self.path.mkdir()
        self.terms = path / "terms.txt"
        self.terms.write_text("# comment\nZanzibar\n")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", lc.NAME)
        self.git("config", "user.email", lc.EMAIL)

    def git(self, *args, **env):
        subprocess.run(["git", "-C", str(self.path), *args], check=True, env={**ENV, **env}, capture_output=True)

    def commit(self, name="a.txt", text="hello\n", message="add a file", **env):
        (self.path / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message, **env)

    def check(self, *more):
        return lc.main(["--repo", str(self.path), "--terms", str(self.terms), *more])


@pytest.fixture
def repo(tmp_path):
    r = Repo(tmp_path)
    r.commit()
    return r


def test_a_clean_repo_is_clean(repo, capsys):
    assert repo.check() == 0
    assert "clean" in capsys.readouterr().out
    assert repo.check("--before-commit") == 0


SAMPLES = {
    "api key": "sk-" + "a1B2" * 6,
    "assigned secret": "api_" + "key = '" + "q1w2" * 5 + "'",
    "quoted secret": "pass" + "word = 'correct-horse-battery'",
    "bearer token": "Bear" + "er " + "abcd1234" * 3,
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "wallet address": "5" + "Grw" * 15 + "Ab",
    "64 hex digits": "0x" + "ab12" * 16,
    "login in a url": "https:" + "//user:" + "hunter2" + "@" + "github.com/x",
    "private path": "/ho" + "me/someone/x",
    "host name": "box.tail1234" + ".ts" + ".net",
    "em dash": "a " + chr(0x2014) + " b",
    "attribution trailer": "Co-Authored" + "-By: x",
    "e-mail address": "someone" + "@" + "example.org",
    "url host not on the list": "https:" + "//example.org/x",
    "ip address": "10.1" + ".2.3",
    "private term #1": "about zan" + "zibar_2",
}


def test_every_rule_has_a_sample():
    assert set(lc.RULES) <= set(SAMPLES)


@pytest.mark.parametrize("rule", SAMPLES)
def test_found_in_a_file_and_the_text_is_not_printed(repo, capsys, rule):
    (repo.path / "new.txt").write_text("fine\n" + SAMPLES[rule] + "\n")
    assert repo.check() == 1
    out = capsys.readouterr().out
    assert f"new.txt:2: {rule}" in out
    assert SAMPLES[rule] not in out


@pytest.mark.parametrize("rule", SAMPLES)
def test_found_in_history_after_it_was_deleted(repo, capsys, rule):
    repo.commit("b.txt", SAMPLES[rule] + "\n")
    repo.git("rm", "-q", "b.txt")
    repo.git("commit", "-q", "-m", "remove it")
    assert repo.check() == 1
    out = capsys.readouterr().out
    assert rule in out and "b.txt:" not in out  # so it was the history that found it


@pytest.mark.parametrize("text", [
    "v1.2.3 at 10:05:16, index 12ab34c..56de78f", lc.EMAIL, "x[::2] and 127.0.0.1",
    "https:" + "//github.com/a/b", "max_tokens = 64", "scripts/home/x", "threading.local()",
])
def test_ordinary_text_is_not_a_leak(text):
    assert lc.rules_hit(text, []) == []


def test_a_diff_sign_is_not_part_of_the_text(repo):
    """An added decorator gets a plus in front, and then looks like an e-mail address."""
    repo.commit("b.py", "@pytest.fixture\n")
    assert repo.check() == 0


def test_ipv6():
    assert "ip address" in lc.rules_hit("at fd7a" + ":115c:" + "a1e0:" + ":53 now", [])


def test_found_in_a_commit_message(repo, capsys):
    repo.commit("b.txt", "x", message="about " + "Zanzibar")
    repo.commit("c.txt", "x")
    assert repo.check() == 1
    assert "private term" in capsys.readouterr().out


def test_found_on_another_branch_and_in_names(repo, capsys):
    repo.git("checkout", "-q", "-b", "zanzibar" + "-fix")
    repo.git("checkout", "-q", "main")
    (repo.path / "zanzibar.md").write_text("x")
    assert repo.check() == 1
    out = capsys.readouterr().out
    assert "file name" in out and "ref refs/heads" in out


def test_a_hidden_file_is_still_read(repo, capsys):
    """-diff in .gitattributes makes a plain `git log -p` say only 'binary files differ'."""
    (repo.path / ".gitattributes").write_text("*.txt -diff\n")
    repo.commit("b.txt", "Zanzibar\n")
    repo.git("rm", "-q", "b.txt")
    repo.git("commit", "-q", "-m", "remove it")
    assert repo.check() == 1


def test_what_a_merge_commit_adds_is_read(repo):
    repo.git("checkout", "-q", "-b", "side")
    repo.commit("side.txt", "x")
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "--no-commit", "side")
    repo.commit("evil.txt", "Zanzibar\n", message="merge")
    repo.git("branch", "elsewhere")
    repo.git("reset", "-q", "--hard", "HEAD~1")  # only the merge itself ever shows it
    assert repo.check() == 1


def test_a_binary_file_is_not_called_clean(repo):
    (repo.path / "x.bin").write_bytes(b"\0\1")
    assert repo.check() == 1


def test_history_that_is_not_text_is_not_called_clean(repo, capsys):
    """Found in review: a UTF-16 file, committed and deleted again, was reported as clean."""
    (repo.path / "b.txt").write_bytes("Zanzibar".encode("utf-16"))
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "add")
    repo.git("rm", "-q", "b.txt")
    repo.git("commit", "-q", "-m", "remove it")
    assert repo.check() == 1
    assert "cannot be read" in capsys.readouterr().out


def test_a_staged_secret_with_a_clean_working_copy(repo):
    (repo.path / "b.txt").write_text("Zanzibar\n")
    repo.git("add", "-A")
    (repo.path / "b.txt").write_text("fine\n")
    assert repo.check("--before-commit") == 1


def test_a_leak_can_be_taken_out_again(repo):
    repo.commit("b.txt", "fine\nZanzibar\n")
    (repo.path / "b.txt").write_text("fine\n")
    repo.git("add", "-A")
    assert repo.check("--before-commit") == 0


@pytest.mark.parametrize("text", ["anna-svensson", "Anna  Svensson", "annasvensson", "x_anna.svensson_y"])
def test_a_term_is_found_however_it_is_spelled(repo, text):
    repo.terms.write_text("Anna Svensson\n")
    assert lc.rules_hit(text, lc.load_terms(repo.terms, repo.path)) == ["private term #1"]


def test_an_address_at_the_end_of_a_sentence():
    assert lc.rules_hit("it is 10.1" + ".2.3.", []) == ["ip address"]
    assert lc.rules_hit("version 1.2" + ".3.4.5", []) == []


def test_a_symlink_target_is_read(repo):
    (repo.path / "link").symlink_to("Zanzibar")
    assert repo.check() == 1


@pytest.mark.parametrize("var", ["GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"])
def test_any_other_author_or_committer_fails(repo, capsys, var):
    repo.commit("b.txt", "x", **{var: "Somebody"})
    assert repo.check() == 1
    role = "author" if "AUTHOR" in var else "committer"
    assert f"{role} is not the handle" in capsys.readouterr().out


def test_a_mailmap_does_not_hide_the_author(repo):
    repo.commit("b.txt", "x", GIT_AUTHOR_NAME="Somebody")
    repo.commit(".mailmap", f"{lc.NAME} <{lc.EMAIL}> Somebody <{lc.EMAIL}>\n")
    assert repo.check() == 1


def test_the_author_of_another_branch_counts(repo):
    repo.git("checkout", "-q", "-b", "side")
    repo.commit("b.txt", "x", GIT_AUTHOR_NAME="Somebody")
    repo.git("checkout", "-q", "main")
    assert repo.check() == 1


def test_another_tagger_fails(repo, capsys):
    repo.git("tag", "-a", "v1", "-m", "one", GIT_COMMITTER_NAME="Somebody")
    assert repo.check() == 1
    assert "tagger" in capsys.readouterr().out


def test_the_next_identity_is_checked_before_the_commit(repo):
    repo.git("config", "user.name", "Somebody")
    assert repo.check("--before-commit") == 1


# --- history that is known to be private ---

def dirty_past(repo):
    repo.commit("b.txt", "Zanzibar\n")
    repo.git("rm", "-q", "b.txt")
    repo.git("commit", "-q", "-m", "remove it")
    shas = subprocess.run(["git", "-C", str(repo.path), "log", "-2", "--format=%H"],
                          capture_output=True, text=True).stdout
    accepted = repo.terms.parent / "accepted.txt"
    accepted.write_text(shas)
    return accepted


def test_accepted_history_is_not_called_clean(repo, capsys):
    accepted = dirty_past(repo)
    assert repo.check() == 1
    assert repo.check("--accept", str(accepted)) == 3
    assert "clean" not in capsys.readouterr().out


def test_only_the_accepted_commits_are_accepted(repo):
    accepted = dirty_past(repo)
    accepted.write_text(accepted.read_text().splitlines()[0] + "\n")
    assert repo.check("--accept", str(accepted)) == 1


def test_the_files_of_today_are_never_accepted(repo):
    accepted = dirty_past(repo)
    (repo.path / "c.txt").write_text("Zanzibar\n")
    assert repo.check("--accept", str(accepted)) == 1


@pytest.mark.parametrize("what", ["key", "author"])
def test_nothing_but_a_private_term_is_accepted(repo, what):
    if what == "key":
        repo.commit("k.txt", SAMPLES["api key"] + "\n")
        repo.git("rm", "-q", "k.txt")
        repo.git("commit", "-q", "-m", "remove it")
    else:
        repo.commit("k.txt", "x", GIT_AUTHOR_NAME="Somebody")
    accepted = repo.terms.parent / "accepted.txt"
    accepted.write_text(subprocess.run(["git", "-C", str(repo.path), "log", "--format=%H"],
                                       capture_output=True, text=True).stdout)
    assert repo.check("--accept", str(accepted)) == 1


@pytest.mark.parametrize("seen, new_leak, allowed", [
    ("PRIVATE", False, True), ("PUBLIC", False, False), ("", False, False), ("PRIVATE", True, False),
])
def test_the_push_hook_lets_it_through_to_a_private_repo_only(repo, tmp_path, seen, new_leak, allowed):
    root = Path(lc.__file__).parent.parent
    (repo.path / "scripts").mkdir()
    shutil.copy(lc.__file__, repo.path / "scripts" / "leak_check.py")
    repo.commit()
    accepted = dirty_past(repo)
    if new_leak:
        repo.commit("c.txt", "Zanzibar\n")
    config = tmp_path / "home" / ".config" / "peer-field-evals"
    config.mkdir(parents=True)
    shutil.copy(repo.terms, config / "private-terms.txt")
    shutil.copy(accepted, config / "accepted-history.txt")
    (tmp_path / "bin").mkdir()
    gh = tmp_path / "bin" / "gh"
    gh.write_text(f"#!/bin/sh\necho {seen}\n")
    gh.chmod(0o755)
    env = {**ENV, "HOME": str(tmp_path / "home"), "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}
    done = subprocess.run(["sh", str(root / ".githooks" / "pre-push"), "origin", "url"], cwd=repo.path, env=env,
                          capture_output=True, text=True)
    assert ("ACCEPTED" in done.stdout) != new_leak
    assert (done.returncode == 0) == allowed


# --- not checked is not clean ---

def test_no_terms_list(repo, capsys):
    repo.terms.unlink()
    assert repo.check() == 2
    out = capsys.readouterr().out
    assert "NOT CHECKED" in out and "clean" not in out


@pytest.mark.parametrize("text", ["", "# only a comment\n", "ab\n"])
def test_a_useless_terms_list(repo, text):
    repo.terms.write_text(text)
    assert repo.check() == 2


def test_a_terms_list_inside_the_repo(repo):
    repo.terms = repo.path / "terms.txt"
    repo.terms.write_text("Quagmire\n")
    assert repo.check() in (1, 2)
    with pytest.raises(lc.NotChecked):
        lc.load_terms(repo.terms, repo.path)


def test_no_commits(tmp_path):
    r = Repo(tmp_path)
    (r.path / "a.txt").write_text("x")
    assert r.check() == 2


def test_a_shallow_clone(repo, tmp_path, capsys):
    repo.commit("b.txt", "x")
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{repo.path}", str(clone)], check=True, env=ENV)
    assert lc.main(["--repo", str(clone), "--terms", str(repo.terms)]) == 2
    assert "shallow" in capsys.readouterr().out


def test_a_git_error_is_not_silence(repo):
    with pytest.raises(lc.NotChecked):
        lc.git(repo.path, "no-such-command")


def test_not_a_repo(tmp_path):
    (tmp_path / "terms.txt").write_text("Zanzibar\n")
    (tmp_path / "x").mkdir()
    assert lc.main(["--repo", str(tmp_path / "x"), "--terms", str(tmp_path / "terms.txt")]) == 2
