"""Posts and answers on disk, one JSON object per line.

post:   {"id": "p01", "text": "..."}
answer: {"item": "p01", "source": "copy-1", "model": "base model name",
         "status": "ok" | "empty" | "unread", "answer": ["tag", ...]}

`empty` means the model replied with nothing usable: that is a zero.
`unread` means we never got its reply (timeout, 5xx, a page instead of JSON): that is
not a zero and not a pass, it is an item we know nothing about.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

STATUSES = ("ok", "empty", "unread")
UNKNOWN = ""


class InputError(ValueError):
    pass


@dataclass
class Run:
    posts: dict[str, str]
    models: dict[str, str]                      # source -> base model, "" when not declared
    answers: dict[str, dict[str, list[str] | None]]  # source -> item -> answer, None = unread

    def get(self, source: str, item: str) -> list[str] | None:
        """The answer, or None when it is unread or was never collected."""
        return self.answers[source].get(item)

    def sources(self, *patterns: str) -> list[str]:
        found: list[str] = []
        for pattern in patterns:
            hits = sorted(s for s in self.answers if fnmatchcase(s, pattern))
            if not hits:
                raise InputError(f"no source matches {pattern!r}")
            found += [h for h in hits if h not in found]
        return found


def _rows(path: Path):
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                yield n, json.loads(line)
            except json.JSONDecodeError as exc:
                raise InputError(f"{path.name}:{n}: not JSON ({exc.msg})") from None


def load(posts_path: Path, answers_path: Path) -> Run:
    posts: dict[str, str] = {}
    for n, row in _rows(posts_path):
        if row["id"] in posts:
            raise InputError(f"{posts_path.name}:{n}: post {row['id']} twice")
        posts[row["id"]] = row["text"]

    run = Run(posts, {}, {})
    for n, row in _rows(answers_path):
        where = f"{answers_path.name}:{n}"
        item, source, status = row["item"], row["source"], row.get("status")
        if item not in posts:
            raise InputError(f"{where}: unknown post {item}")
        if status not in STATUSES:
            raise InputError(f"{where}: status {status!r} is not one of {STATUSES}")
        tags = row.get("answer") or []
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise InputError(f"{where}: answer must be a list of strings")
        if (status == "ok") != bool(tags):
            raise InputError(f"{where}: status {status!r} does not fit an answer of {len(tags)} tags")
        model = (row.get("model") or UNKNOWN).strip()
        if run.models.setdefault(source, model) != model:
            raise InputError(f"{where}: source {source} has two models")
        mine = run.answers.setdefault(source, {})
        if item in mine:
            raise InputError(f"{where}: {source} answered {item} twice")
        mine[item] = None if status == "unread" else tags
    return run
