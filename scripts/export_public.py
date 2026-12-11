#!/usr/bin/env python3
"""Export the committed tree as a new repo with one commit and no past, then leak-check it.

    python scripts/export_public.py DEST

This repo's history is private and stays so. What gets published is an export of it. DEST must
not exist. The export has no remote, and nothing is pushed. If the leak check does not come
back clean, the export is removed again. Exit 0 means it is there and clean.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

import leak_check

MESSAGE = "An eval harness that refuses to call copies of a model its peers, and the case study behind it"
# no global identity, hooks or templates, and none from a surrounding git command
CLEAN_ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
             "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "TZ": "UTC"}


class Refused(Exception):
    pass


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=CLEAN_ENV)
    if done.returncode:
        raise Refused(f"git {args[0]}: {done.stderr.strip()}")
    return done.stdout.strip()


def build(repo: Path, dest: Path) -> None:
    git(repo, "checkout-index", "-a", f"--prefix={dest}/")
    git(dest, "init", "-q", "-b", "main", "--template=")
    git(dest, "config", "user.name", leak_check.NAME)
    git(dest, "config", "user.email", leak_check.EMAIL)
    git(dest, "add", "-A", "-f")
    git(dest, "commit", "-q", "-m", MESSAGE)
    if git(dest, "rev-parse", "HEAD^{tree}") != git(repo, "rev-parse", "HEAD^{tree}"):
        raise Refused("the export is not the committed tree")
    if git(dest, "rev-list", "--all", "--count") != "1":
        raise Refused("the export has a past")


def export(repo: Path, dest: Path, terms: Path) -> None:
    if dest.exists():
        raise Refused("the destination exists already")
    if dest.resolve().is_relative_to(repo.resolve()):
        raise Refused("the destination is inside this repo")
    if git(repo, "status", "--porcelain"):
        raise Refused("there are changes that are not committed")
    dest.mkdir(parents=True)
    try:
        build(repo, dest.resolve())
        if leak_check.main(["--repo", str(dest), "--terms", str(terms)]) != 0:
            raise Refused("the leak check is not clean")
    except BaseException:
        shutil.rmtree(dest)
        raise


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dest", type=Path)
    p.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent)
    p.add_argument("--terms", type=Path, default=leak_check.TERMS)
    args = p.parse_args(argv)
    try:
        export(args.repo, args.dest, args.terms)
    except Refused as exc:
        print(f"not exported: {exc}")
        return 1
    print(f"exported, one commit: {args.dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
