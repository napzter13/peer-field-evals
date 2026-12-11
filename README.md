# peer-field-evals

**A local 35B model passed our pre-launch test and then earned exactly zero in production.**
The test compared it with copies of itself. This repo is the write-up, and a small eval harness that
refuses to make that mistake again.

## The finding

On some tasks your score depends on what everybody else answers. We ran a local model on one: a
decentralised inference network that scores miners by consensus with the field. Agreement with the other
miners is 60 percent of the score.

Before launch we had no answers from the real field, so we built one from our own model. It said we were
level. Live, the miner gave 1,175 timely answers in 85 hours and got weight 0 from every validator.

**The same answers, scored against two fields:**

| Field | Candidate | Field | Difference (95% interval) | Naive reading | This harness |
|---|---|---|---|---|---|
| 4 copies of the model, same prompt | 0.468 | 0.424 | +0.044 (+0.004 to +0.079) | "parity, ship it" | **REFUSED** |
| the same model, prompted differently | 0.166 | 0.712 | **-0.546** (-0.644 to -0.449) | "far below" | **REFUSED** |

*New run, 2026-12-10: 30 posts, Qwen3.6-35B-A3B on our own GPUs, no paid API.* Not one candidate answer
changes between the rows. Only the field does. So a score against a field you made up says little about
the field you will meet, and the harness will not turn either row into a verdict.

The second row shows how far the field can move a score. It is **not** a measurement of the gap we met
in production. We never saw the real field's answers. The full story, with what we know and what we only
infer, is in [docs/case-study.md](docs/case-study.md).

*Details that would identify the network or our miner are withheld on purpose.*

## Run it

Python 3.10 or newer, no dependencies.

```
python -m peer_field_evals --posts data/posts.jsonl \
    --answers runs/2026-12-10-local/answers.jsonl \
    --candidate candidate --field 'copy-*' --resamples 'resample-*'
```

It prints every item, the mean difference with a bootstrap interval, and one verdict:

| Verdict | Exit | When |
|---|---|---|
| `PARITY` | 0 | the whole interval is above -0.05 (`--margin`) |
| `BELOW` | 10 | the whole interval is under it |
| `INCONCLUSIVE` | 11 | the interval crosses it |
| `REFUSED` | 12 | the field is copies or silent, or there is too little to go on |

Use your own data in the same two JSONL files, and your own metric with `--scorer module:Class`
([two methods](peer_field_evals/scorer.py)). `python -m pytest` runs the tests;
`python scripts/mutants.py` breaks the guards one at a time and checks that a test notices.

## How it decides that a field is copies

Either check alone can be fooled, so there are two:

1. **By label.** Every answer names its base model. A member with the candidate's model, or none, is a copy.
2. **By behaviour.** Ask the candidate the same questions several times to see how often it agrees with
   itself. A member must be *shown* to agree with it less than that, or it counts as a copy.

With false labels put on our four real copies, the second check finds all four. It is only as good as the
`--resamples` you give it: the candidate's own prompt, at the temperature the field runs at.

## What we would do differently

- **Get the field's answers first, even 30 of them.** We wrote down that our field was our own model,
  estimated that a real one would cost under 1 EUR to imitate, and launched anyway. The caveat was in
  the report; nothing made it block the launch. Here it is an exit code.
- **Test the test.** Picking words from the input with no model at all scored 0.560 against the model's
  0.539. An eval that cannot tell a 35B model from a word picker was not ready to approve a launch.
- **Check the result that pays, on day one.** We went by task counts and latency. The weight was there to
  read all along, and we looked at it after 85 hours.

## Limits

- No independent model was run here, so this harness has not yet given a real `PARITY` or `BELOW`.
- The demo is a stand-in task (three tags for a short post) with our own lexical scorer. Its numbers do
  not compare with the network's, and none of the network's code is used.
- The 30 posts are synthetic. The interval covers the choice of posts, not the choice of field.
- The behaviour check cannot recognise the candidate's own model under a different prompt *and* a false
  label. "Independent" means "not the candidate": it does not mean that the field is any good.
- The limits (0.05 margin, a quarter copies, 20 items) are choices, not findings.

A side project, built with AI coding agents under the author's direction. MIT licence.
