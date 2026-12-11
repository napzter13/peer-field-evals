"""Candidate minus field, per item, with a bootstrap interval on the mean."""

from __future__ import annotations

import random
from dataclasses import dataclass
from statistics import fmean

from .answers import Run
from .scorer import Scorer


@dataclass(frozen=True)
class ItemResult:
    item: str
    candidate: float
    field: float
    parts: dict[str, float]         # the candidate's
    field_parts: dict[str, float]   # the members' mean

    @property
    def delta(self) -> float:
        return self.candidate - self.field


@dataclass(frozen=True)
class Comparison:
    items: list[ItemResult]
    unread: list[str]
    mean: float | None
    low: float | None
    high: float | None


def _mean_parts(parts: list[dict[str, float]]) -> dict[str, float]:
    return {k: fmean(p[k] for p in parts) for k in parts[0]}


def compare_item(run: Run, item: str, candidate: str, field: list[str], scorer: Scorer) -> ItemResult | None:
    """None when the item is unread: no candidate answer, or fewer than two field answers.

    Each member is taken out of the field in turn. The member and the candidate are then
    scored against the SAME remaining answers, so neither of them gets to agree with itself.
    """
    mine = run.get(candidate, item)
    answers = {m: run.get(m, item) for m in field}
    read = {m: a for m, a in answers.items() if a is not None}
    if mine is None or len(read) < 2:
        return None
    ours, theirs = [], []
    for member, answer in read.items():
        rest = [a for m, a in read.items() if m != member]
        ours.append(scorer.score(mine, rest, run.posts[item]))
        theirs.append(scorer.score(answer, rest, run.posts[item]))
    return ItemResult(
        item,
        fmean(s.total for s in ours),
        fmean(s.total for s in theirs),
        _mean_parts([s.parts for s in ours]),
        _mean_parts([s.parts for s in theirs]),
    )


def bootstrap(values: list[float], draws: int = 10_000, seed: int = 1, level: float = 0.95) -> tuple[float, float]:
    """Percentile interval for the mean, resampling items."""
    rng = random.Random(seed)
    n = len(values)
    means = sorted(fmean(rng.choices(values, k=n)) for _ in range(draws))
    tail = (1 - level) / 2
    return means[int(tail * draws)], means[min(draws - 1, int((1 - tail) * draws))]


def compare(run: Run, candidate: str, field: list[str], scorer: Scorer, seed: int = 1) -> Comparison:
    items, unread = [], []
    for item in run.posts:
        result = compare_item(run, item, candidate, field, scorer)
        if result is None:
            unread.append(item)
        else:
            items.append(result)
    if not items:
        return Comparison([], unread, None, None, None)
    deltas = [r.delta for r in items]
    low, high = bootstrap(deltas, seed=seed)
    return Comparison(items, unread, fmean(deltas), low, high)
