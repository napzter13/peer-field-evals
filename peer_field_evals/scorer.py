"""The default scorer: agreement with the field, plus grounding in the post.

A scorer is any object with these two methods:

    score(answer, others, text) -> Score
        How good `answer` is, given what everybody else answered.
    similarity(a, b) -> float in 0..1
        How alike two answers are. The copy guard uses it.

This one is lexical, so it needs no model download. It is our own code, and its
numbers do not compare with those of the network in the case study.
"""

from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field
from itertools import combinations
from typing import Protocol, Sequence

Answer = Sequence[str]


@dataclass(frozen=True)
class Score:
    total: float
    parts: dict[str, float] = field(default_factory=dict)


class Scorer(Protocol):
    def score(self, answer: Answer, others: Sequence[Answer], text: str) -> Score: ...
    def similarity(self, a: Answer, b: Answer) -> float: ...


def tokens(text: str) -> frozenset[str]:
    """Lower-case words, with camelCase split and a plural s dropped."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
    words = re.findall(r"[a-z0-9]+", spaced.lower())
    return frozenset(
        w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
        for w in words
    )


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


class TagScorer:
    """Tags for a post. Missing tags cost score: every sum is divided by `expected`."""

    def __init__(self, expected: int = 3, match_at: float = 0.5, consensus_weight: float = 0.6):
        self.expected = expected
        self.match_at = match_at
        self.consensus_weight = consensus_weight

    def _tags(self, answer: Answer) -> list[frozenset[str]]:
        return [t for t in map(tokens, answer) if t][: self.expected]

    def _in(self, tag: frozenset[str], tags: Sequence[frozenset[str]]) -> bool:
        return any(jaccard(tag, other) >= self.match_at for other in tags)

    def score(self, answer: Answer, others: Sequence[Answer], text: str) -> Score:
        if not others:
            raise ValueError("consensus needs at least one other answer")
        mine = self._tags(answer)
        theirs = [self._tags(o) for o in others]
        words = tokens(text)
        consensus = sum(sum(self._in(t, o) for o in theirs) / len(theirs) for t in mine) / self.expected
        validity = sum(t <= words for t in mine) / self.expected
        pairs = list(combinations(mine, 2))
        diversity = 1 - sum(jaccard(a, b) for a, b in pairs) / len(pairs) if pairs else 1.0
        w = self.consensus_weight
        return Score(
            w * consensus + (1 - w) * validity * diversity,
            {"consensus": consensus, "validity": validity, "diversity": diversity},
        )

    def similarity(self, a: Answer, b: Answer) -> float:
        ta, tb = self._tags(a), self._tags(b)
        if not ta or not tb:
            return 0.0
        there = sum(self._in(t, tb) for t in ta) / len(ta)
        back = sum(self._in(t, ta) for t in tb) / len(tb)
        return (there + back) / 2


def load_scorer(spec: str | None) -> Scorer:
    """None gives the default. Otherwise "package.module:ClassName", built with no arguments."""
    if not spec:
        return TagScorer()
    module, _, name = spec.partition(":")
    if not name:
        raise ValueError(f"scorer must look like module:Class, got {spec!r}")
    scorer = getattr(importlib.import_module(module), name)()
    for method in ("score", "similarity"):
        if not callable(getattr(scorer, method, None)):
            raise ValueError(f"scorer {spec!r} has no {method}()")
    return scorer
