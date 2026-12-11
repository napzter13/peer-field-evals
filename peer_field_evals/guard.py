"""When the numbers are not evidence, say so instead of printing a verdict.

The mistake this exists for: we compared our model with a "field" that was our model
again, got parity, and launched. Two checks, because either one alone can be fooled:

1. Declared: a member with the candidate's base model, or with no model declared, is a copy.
2. Behaved: labels can be wrong. Ask the candidate the same questions several times and see
   how much it agrees with itself. A member has to be SHOWN to agree with it less than that
   (95% bootstrap interval over the items); until then it is a copy, whatever its label says.
   This can refuse a real field that answers exactly like you, or one with too little data.
   We prefer those errors to the other one.

The second check is only as good as the resamples: the candidate's own prompt, at the
temperature the field runs at. Two ways of getting that wrong are refused as well.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import combinations
from statistics import fmean

from .answers import UNKNOWN, InputError, Run
from .compare import Comparison, bootstrap
from .scorer import Scorer


@dataclass(frozen=True)
class Limits:
    margin: float = 0.05            # parity = not worse than the field by more than this
    max_copy_share: float = 0.25    # of the field
    min_independent: int = 3        # members
    min_items: int = 20             # scored, and compared with the resamples
    max_unread_share: float = 0.10  # of the items; a member that leaves more open is silent
    max_silent_share: float = 0.25  # of the field
    max_self_agreement: float = 0.95  # above this the resamples are repeats, not samples
    copy_tolerance: float = 0.05    # agreement must be shown to be lower than self-agreement by this


@dataclass
class Guard:
    refusals: list[tuple[str, str]] = field(default_factory=list)
    copies: dict[str, str] = field(default_factory=dict)  # member -> why
    silent: list[str] = field(default_factory=list)       # members that hardly answered
    self_agreement: float | None = None
    member_agreement: dict[str, float] = field(default_factory=dict)


def same_model(a: str, b: str) -> bool:
    """Spelling only: case and punctuation. An alias is for the behaviour check to catch."""
    return re.sub(r"[^a-z0-9]", "", a.lower()) == re.sub(r"[^a-z0-9]", "", b.lower())


def agreement(run: Run, pairs: list[tuple[str, str]], scorer: Scorer) -> dict[str, float]:
    """Per item, the mean similarity of the pairs that both answered. Unread items are left out."""
    found = {}
    for item in run.posts:
        read = [(run.get(a, item), run.get(b, item)) for a, b in pairs]
        values = [scorer.similarity(x, y) for x, y in read if x is not None and y is not None]
        if values:
            found[item] = fmean(values)
    return found


def check(run: Run, candidate: str, members: list[str], resamples: list[str], result: Comparison,
          scorer: Scorer, limits: Limits = Limits()) -> Guard:
    if candidate in members or set(resamples) & set(members):
        raise InputError("the candidate and its resamples cannot also be field members")
    if any(not same_model(run.models[r], run.models[candidate]) for r in resamples):
        raise InputError("a resample must be the candidate's own model")

    guard = Guard()
    refuse = lambda code, why: guard.refusals.append((code, why))  # noqa: E731
    ours = run.models[candidate]

    if ours == UNKNOWN:
        refuse("CANDIDATE_UNDECLARED", "the candidate's model is not declared")
    for m in members:
        if run.models[m] == UNKNOWN:
            guard.copies[m] = "model not declared"
        elif same_model(run.models[m], ours):
            guard.copies[m] = "same model as the candidate"
    labelled = set(guard.copies)

    itself = agreement(run, list(combinations(resamples, 2)), scorer)
    if not itself:
        refuse("NO_SELF_BASELINE", "needs two resamples of the candidate, or copies cannot be recognised by behaviour")
    else:
        guard.self_agreement = fmean(itself.values())
        if guard.self_agreement >= limits.max_self_agreement:
            refuse("BASELINE_TOO_COLD", f"the resamples agree {guard.self_agreement:.2f} with each other: repeats, "
                                        "not samples at the temperature of the field")
        own = agreement(run, [(candidate, r) for r in resamples], scorer)
        own_gaps = [itself[i] - own[i] for i in itself if i in own]
        if not own_gaps or bootstrap(own_gaps)[0] > limits.copy_tolerance:
            refuse("BASELINE_MISMATCH", "the resamples do not answer like the candidate: another prompt?")

    enough = (1 - limits.max_unread_share) * len(run.posts)
    for m in members:
        usable = {i for i in run.posts if run.get(m, i)}
        if len(usable) < enough:
            guard.silent.append(m)
        member = agreement(run, [(m, r) for r in resamples], scorer)
        if member:
            guard.member_agreement[m] = fmean(member.values())
        # only posts it really answered: an empty answer is unlike everything, and proves nothing
        gaps = [itself[i] - member[i] for i in itself if i in member and i in usable]
        if itself and (len(gaps) < limits.min_items or bootstrap(gaps)[0] <= limits.copy_tolerance):
            guard.copies.setdefault(m, "not shown to differ from a copy of the candidate")

    heard = [m for m in members if m not in guard.silent]
    if len(guard.silent) > limits.max_silent_share * len(members):
        refuse("FIELD_IS_SILENT", f"{len(guard.silent)} of {len(members)} members hardly answered")
    copies = [m for m in heard if m in guard.copies]
    if len(copies) > limits.max_copy_share * len(heard):
        refuse("FIELD_IS_COPIES", f"{len(copies)} of {len(heard)} members are copies of the candidate "
                                  f"({sum(m in labelled for m in copies)} by label, "
                                  f"{sum(m not in labelled for m in copies)} by behaviour)")
    # members that answer word for word the same are one voice
    voices = {tuple(tuple(run.get(m, i) or ()) for i in run.posts) for m in heard if m not in guard.copies}
    if len(voices) < limits.min_independent:
        refuse("TOO_FEW_INDEPENDENT", f"{len(voices)} independent members, need {limits.min_independent}")
    if len(result.items) < limits.min_items:
        refuse("TOO_FEW_ITEMS", f"{len(result.items)} scored items, need {limits.min_items}")
    if len(result.unread) > limits.max_unread_share * len(run.posts):
        refuse("UNREAD", f"{len(result.unread)} of {len(run.posts)} items were never read")
    return guard


def verdict(result: Comparison, guard: Guard, limits: Limits = Limits()) -> str:
    if guard.refusals or result.low is None or result.high is None:
        return "REFUSED"
    if result.low >= -limits.margin:
        return "PARITY"
    if result.high < -limits.margin:
        return "BELOW"
    return "INCONCLUSIVE"
