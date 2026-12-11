#!/usr/bin/env python3
"""Look for private things in the files and in the whole git history of this repo.

    python scripts/leak_check.py                  files, history, refs
    python scripts/leak_check.py --before-commit  files, what is staged, the identity of the next commit

Exit 0: everything was checked and is clean. 1: something was found.
2: something could NOT be checked, which is not the same as clean.
3: clean, except for private terms in old commits listed with --accept. Never publish that history.

Names we must not publish cannot be listed in a file we publish. They live outside the
repo, one per line, in ~/.config/peer-field-evals/private-terms.txt (or --terms FILE).
Findings give the place and the rule, never the text: this output ends up in logs.
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import re
import subprocess
import sys
from pathlib import Path

NAME = "napzter13"
EMAIL = "25500827+napzter13@users.noreply.github.com"
TERMS = Path.home() / ".config" / "peer-field-evals" / "private-terms.txt"
URL_HOSTS = {"github.com", "localhost", "127.0.0.1"}
OPEN_IPS = {"127.0.0.1", "0.0.0.0", "::1", "::"}

# The patterns are written so that this file does not match itself.
RULES = {
    "api key": r"\bsk-[A-Za-z0-9_-]{16,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_\w{20,}|\bAKIA[0-9A-Z]{16}\b"
               r"|\bxox[abprs]-[\w-]{10,}|\bhf_[A-Za-z0-9]{20,}|\bAIza[\w-]{30,}|\beyJ[\w-]{15,}\.[\w-]{15,}",
    "assigned secret": r"(?i)(?:key|token|secret|passw(?:or)?d)[\"']?\s*[:=]\s*[\"']?(?=[^\s\"']*\d)[A-Za-z0-9_\-+/]{16,}",
    "quoted secret": r"(?i)(?:key|token|secret|passw(?:or)?d)[\"']?\s*[:=]\s*[\"'][^\s\"']{12,}[\"']",
    "bearer token": r"(?i)\bbearer\s+[A-Za-z0-9._-]{16,}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "wallet address": r"\b5[1-9A-HJ-NP-Za-km-z]{46,47}\b|\b0x[0-9a-fA-F]{40}\b",
    "64 hex digits": r"\b(?:0x)?[0-9a-fA-F]{64}\b",
    "login in a url": r"://[^/\s:@]+:[^/\s@]+@",
    "private path": r"(?<![\w.-])/(?:home|Users)/[\w.-]+|(?<![\w.-])/(?:root|projects|srv|mnt)/\w|\b[A-Z]:\\Users\\|~/\.(?:cc|ssh|aws)\b|\bsecrets\.env\b",
    "host name": r"(?i)\b[\w-]+\.ts\.net\b|\b[\w-]+\.(?:lan|internal|local)\b(?!\()|\bhome\.arpa\b",
    "em dash": f"[{chr(0x2013)}{chr(0x2014)}]",
    "attribution trailer": r"(?i)co-?authored-?by:|claude-?session:|generated with \[?claude",
}
COMPILED = {name: re.compile(pattern) for name, pattern in RULES.items()}
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL_RE = re.compile(r"https?://([^\s/\"'<>)\]`:]+)")
IP4_RE = re.compile(r"(?<!\d)(?<!\d\.)\d{1,3}(?:\.\d{1,3}){3}(?!\.?\d)")
IP6_RE = re.compile(r"(?<![\w:])(?=[^\s]{6})[0-9A-Fa-f]*:[0-9A-Fa-f:]*:[0-9A-Fa-f]*(?![\w:])")


class NotChecked(Exception):
    pass


def _is_private_ip(text: str) -> bool:
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return text not in OPEN_IPS


def rules_hit(text: str, terms: list[re.Pattern]) -> list[str]:
    hits = [name for name, pattern in COMPILED.items() if pattern.search(text)]
    if "\0" in text or "\ufffd" in text:
        hits.append("cannot be read as text")
    if any(m.group() != EMAIL for m in EMAIL_RE.finditer(text)):
        hits.append("e-mail address")
    if any(m.group(1).lower() not in URL_HOSTS for m in URL_RE.finditer(text)):
        hits.append("url host not on the list")
    if any(_is_private_ip(m.group()) for rx in (IP4_RE, IP6_RE) for m in rx.finditer(text)):
        hits.append("ip address")
    hits += [f"private term #{n}" for n, pattern in enumerate(terms, 1) if pattern.search(text)]
    return hits


def load_terms(path: Path, repo: Path) -> list[re.Pattern]:
    if path.resolve().is_relative_to(repo.resolve()):
        raise NotChecked("private terms: the list is inside the repo, move it out")
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        raise NotChecked("private terms: no readable list") from None
    words = [w.strip() for w in lines if w.strip() and not w.strip().startswith("#")]
    if not words:
        raise NotChecked("private terms: the list is empty")
    if any(len(w) < 3 for w in words):
        raise NotChecked("private terms: a term shorter than 3 letters would match everything")
    # letters only at the edges, so that a term still matches next to _ - . or a digit
    # and "Anna Svensson" also finds anna-svensson and annasvensson
    loose = [r"[\s_.-]*".join(map(re.escape, re.split(r"[\s_.-]+", w))) for w in words]
    return [re.compile(rf"(?<![^\W\d_]){w}(?![^\W\d_])", re.IGNORECASE) for w in loose]


def git(repo: Path, *args: str) -> bytes:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if done.returncode:
        raise NotChecked(f"git {args[0]}: failed")
    return done.stdout


def scan_files(repo: Path, terms: list[re.Pattern]) -> list[str]:
    found = []
    names = [n for n in git(repo, "ls-files", "-co", "--exclude-standard", "-z").split(b"\0") if n]
    if not names:
        raise NotChecked("files: there are none")
    for raw in sorted(set(names)):
        name = raw.decode("utf-8", "replace")
        path = repo / os.fsdecode(raw)
        found += [f"file name {name}: {hit}" for hit in rules_hit(name, terms)]
        if path.is_symlink():
            data = os.fsencode(os.readlink(path))
        elif path.is_file():
            data = path.read_bytes()
        else:
            continue  # deleted in the working tree; the history scan still reads it
        for n, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            found += [f"{name}:{n}: {hit}" for hit in rules_hit(line, terms)]
    return found


PATCH = ("-p", "--text", "--no-textconv", "--no-ext-diff", "--no-renames", "--no-color")


def scan_patch(log: bytes, where: str, terms: list[re.Pattern]) -> list[str]:
    found = []
    for line in log.decode("utf-8", "replace").split("\n"):
        head = re.match(r"commit ([0-9a-f]{40})$", line)
        if head:
            where = f"commit {head.group(1)[:12]}"
        elif re.match(r"index [0-9a-f]+\.\.[0-9a-f]+( \d+)?$", line):
            continue
        else:
            # without the + or - of the diff, which is not part of the text
            found += [f"{where}: {hit}" for hit in rules_hit(line[1:] if line[:1] in "+-" else line, terms)]
    return found


def scan_staged(repo: Path, terms: list[re.Pattern]) -> list[str]:
    """What is about to be committed, which need not be what is in the working tree.

    Not the lines that go away: it has to be possible to take a leak out.
    """
    diff = git(repo, "diff", "--cached", *PATCH)
    return scan_patch(b"\n".join(line for line in diff.split(b"\n") if not line.startswith(b"-")), "staged", terms)


def scan_history(repo: Path, terms: list[re.Pattern]) -> list[str]:
    """Every line ever added or removed, every message, every ref."""
    if git(repo, "rev-parse", "--is-shallow-repository").strip() != b"false":
        raise NotChecked("history: a shallow clone does not have it")
    people = git(repo, "log", "--all", "--format=%H%x00%an%x00%ae%x00%cn%x00%ce").decode("utf-8", "replace").split("\n")
    people = [p.split("\0") for p in people if p]
    if not people:
        raise NotChecked("history: there are no commits")
    found = []
    for sha, author, author_mail, committer, committer_mail in people:
        if (author, author_mail) != (NAME, EMAIL):
            found.append(f"commit {sha[:12]}: author is not the handle")
        if (committer, committer_mail) != (NAME, EMAIL):
            found.append(f"commit {sha[:12]}: committer is not the handle")

    # --text and --no-textconv: a .gitattributes line must not be able to hide a file from this.
    log = git(repo, "log", "--all", "-m", "--format=commit %H%n%B%n", *PATCH)
    found += scan_patch(log, "history", terms)

    refs = git(repo, "for-each-ref", "--format=%(refname)%00%(taggername)%00%(taggeremail)%00%(contents)%01")
    for ref in refs.decode("utf-8", "replace").split("\x01"):
        if not ref.strip():
            continue
        name, tagger, mail, contents = ref.strip("\n").split("\0")
        if (tagger or mail) and (tagger, mail) != (NAME, f"<{EMAIL}>"):
            found.append(f"tag {name}: tagger is not the handle")
        for line in [name, *contents.split("\n")]:
            found += [f"ref {name}: {hit}" for hit in rules_hit(line, terms)]
    return list(dict.fromkeys(found))


def set_aside(found: list[str], accepted: list[str]) -> tuple[list[str], list[str]]:
    """Private terms in an accepted commit. Nothing else, and never in the files as they are now."""
    known = [f for f in found if any(f.startswith(f"commit {sha[:12]}: private term") for sha in accepted)]
    return [f for f in found if f not in known], known


def next_identity(repo: Path) -> list[str]:
    found = []
    for who in ("AUTHOR", "COMMITTER"):
        ident = git(repo, "var", f"GIT_{who}_IDENT").decode("utf-8", "replace")
        if not ident.startswith(f"{NAME} <{EMAIL}> "):
            found.append(f"the next commit: {who.lower()} is not the handle")
    return found


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent)
    p.add_argument("--terms", type=Path, default=TERMS)
    p.add_argument("--before-commit", action="store_true")
    p.add_argument("--accept", type=Path, help="full commit ids, one per line, whose private terms are known")
    args = p.parse_args(argv)

    found, gaps, terms = [], [], []
    try:
        terms = load_terms(args.terms, args.repo)
    except NotChecked as exc:
        gaps.append(str(exc))
    steps = [lambda: scan_files(args.repo, terms)]
    if args.before_commit:
        steps += [lambda: scan_staged(args.repo, terms), lambda: next_identity(args.repo)]
    else:
        steps.append(lambda: scan_history(args.repo, terms))
    for step in steps:
        try:
            found += step()
        except NotChecked as exc:
            gaps.append(str(exc))

    known = []
    if args.accept:
        accepted = re.findall(r"^[0-9a-f]{40}$", args.accept.read_text(encoding="utf-8"), re.MULTILINE)
        found, known = set_aside(found, accepted)

    for line in found:
        print(f"LEAK         {line}")
    for line in gaps:
        print(f"NOT CHECKED  {line}")
    if found:
        return 1
    if gaps:
        return 2
    if known:
        print(f"ACCEPTED     {len(known)} private terms in old commits. This history must never be public.")
        return 3
    print("clean: files and " + ("next identity" if args.before_commit else "full history"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
