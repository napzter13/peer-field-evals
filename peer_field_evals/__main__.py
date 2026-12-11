"""python -m peer_field_evals --posts ... --answers ... --candidate NAME --field 'PATTERN'"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from statistics import fmean

from .answers import InputError, load
from .compare import Comparison, compare
from .guard import Guard, Limits, check, verdict
from .scorer import load_scorer

EXIT = {"PARITY": 0, "BELOW": 10, "INCONCLUSIVE": 11, "REFUSED": 12}


def report(args, result: Comparison, guard: Guard, word: str, limits: Limits) -> dict:
    digits = lambda x: None if x is None else round(x, 4)  # noqa: E731
    rounded = lambda parts: {k: digits(v) for k, v in parts.items()}  # noqa: E731
    mean_of = lambda attr: digits(fmean(getattr(r, attr) for r in result.items)) if result.items else None  # noqa: E731
    return {
        "verdict": word,
        "refusals": [{"code": c, "why": w} for c, w in guard.refusals],
        "delta": {"mean": digits(result.mean), "low95": digits(result.low), "high95": digits(result.high)},
        "candidate_mean": mean_of("candidate"),
        "field_mean": mean_of("field"),
        "scored": len(result.items),
        "unread": result.unread,
        "copies": guard.copies,
        "silent": guard.silent,
        "self_agreement": digits(guard.self_agreement),
        "member_agreement": {m: digits(v) for m, v in guard.member_agreement.items()},
        "settings": {"candidate": args.candidate, "field": args.field, "resamples": args.resamples,
                     "scorer": args.scorer or "default", "seed": args.seed, **asdict(limits)},
        "items": [{"item": r.item, "candidate": digits(r.candidate), "field": digits(r.field),
                   "delta": digits(r.delta), "parts": rounded(r.parts), "field_parts": rounded(r.field_parts)}
                  for r in result.items],
    }


def show(data: dict) -> str:
    d = data["delta"]
    lines = [f"{'item':8} {'candidate':>9} {'field':>7} {'delta':>7}"]
    lines += [f"{r['item']:8} {r['candidate']:9.3f} {r['field']:7.3f} {r['delta']:+7.3f}" for r in data["items"]]
    lines += [f"{i:8} {'UNREAD':>9}" for i in data["unread"]]
    if d["mean"] is not None:
        lines += ["", f"candidate {data['candidate_mean']:.3f}, field {data['field_mean']:.3f}, "
                      f"delta {d['mean']:+.3f}, 95% interval {d['low95']:+.3f} to {d['high95']:+.3f}, "
                      f"{data['scored']} items"]
    if data["self_agreement"] is not None:
        lines.append(f"the candidate agrees with itself {data['self_agreement']:.2f}; members agree with it: "
                     + ", ".join(f"{m} {v:.2f}" for m, v in data["member_agreement"].items()))
    lines.append(f"VERDICT: {data['verdict']}")
    lines += [f"  {r['code']}: {r['why']}" for r in data["refusals"]]
    if data["refusals"]:
        lines.append("  The scores above are not evidence about any field but this one.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="peer_field_evals", description=__doc__)
    p.add_argument("--posts", type=Path, required=True)
    p.add_argument("--answers", type=Path, required=True)
    p.add_argument("--candidate", required=True, help="source name of the model under test")
    p.add_argument("--field", nargs="+", required=True, help="source names or patterns, e.g. 'gpt-*'")
    p.add_argument("--resamples", nargs="*", default=[], help="two or more extra sets of answers from the candidate: its own prompt, at the field's temperature")
    p.add_argument("--scorer", help="module:Class, default is the lexical tag scorer")
    p.add_argument("--margin", type=float, default=Limits.margin)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", type=Path, help="write the full report as JSON")
    args = p.parse_args(argv)

    limits = Limits(margin=args.margin)
    try:
        run = load(args.posts, args.answers)
        candidate, = run.sources(args.candidate)
        field = run.sources(*args.field)
        resamples = run.sources(*args.resamples)
        scorer = load_scorer(args.scorer)
        result = compare(run, candidate, field, scorer, seed=args.seed)
        guard = check(run, candidate, field, resamples, result, scorer, limits)
    except (InputError, ValueError, KeyError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    word = verdict(result, guard, limits)
    data = report(args, result, guard, word, limits)
    print(show(data))
    if args.out:
        args.out.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return EXIT[word]


if __name__ == "__main__":
    raise SystemExit(main())
