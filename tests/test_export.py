import subprocess

import export_public as ex
import leak_check as lc
import pytest
from test_leak_check import Repo, clean_git_env  # noqa: F401


@pytest.fixture
def repo(tmp_path):
    r = Repo(tmp_path)
    r.commit("old.txt", "Zanzibar\n", message="the private past")
    r.git("rm", "-q", "old.txt")
    r.commit("kept.txt", "hello\n", message="clean now")
    return r


def export(repo, name="out"):
    dest = repo.path.parent / name
    code = ex.main([str(dest), "--repo", str(repo.path), "--terms", str(repo.terms)])
    return code, dest


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True).stdout.strip()


def test_one_clean_commit_and_none_of_the_past(repo):
    assert repo.check() == 1  # the past is not clean
    code, dest = export(repo)
    assert code == 0
    assert git(dest, "rev-list", "--all", "--count") == "1"
    assert git(dest, "log", "--format=%an %ae %cn %ce") == f"{lc.NAME} {lc.EMAIL} {lc.NAME} {lc.EMAIL}"
    assert git(dest, "rev-parse", "HEAD^{tree}") == git(repo.path, "rev-parse", "HEAD^{tree}")
    assert git(dest, "remote") == ""
    assert git(dest, "ls-files") == "kept.txt"


def test_another_identity_around_it_does_not_get_in(repo, monkeypatch):
    for var in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(var, "Somebody")
    repo.git("config", "user.name", "Somebody")
    code, dest = export(repo)
    assert code == 0 and git(dest, "log", "--format=%an %ce") == f"{lc.NAME} {lc.EMAIL}"


def test_a_leak_in_the_tree_leaves_no_export(repo):
    repo.commit("b.txt", "Zanzibar\n")
    code, dest = export(repo)
    assert code == 1 and not dest.exists()


def test_a_check_that_could_not_be_made_leaves_no_export(repo):
    repo.terms.unlink()
    code, dest = export(repo)
    assert code == 1 and not dest.exists()


@pytest.mark.parametrize("change", ["edit", "new file"])
def test_uncommitted_changes_are_refused(repo, change):
    (repo.path / ("kept.txt" if change == "edit" else "new.txt")).write_text("other\n")
    code, dest = export(repo)
    assert code == 1 and not dest.exists()


def test_an_existing_destination_is_left_alone(repo):
    dest = repo.path.parent / "out"
    dest.mkdir()
    (dest / "mine.txt").write_text("keep me")
    assert export(repo)[0] == 1
    assert (dest / "mine.txt").read_text() == "keep me"


def test_not_inside_the_repo(repo):
    assert export(repo, "repo/out")[0] == 1
    assert not (repo.path / "out").exists()
