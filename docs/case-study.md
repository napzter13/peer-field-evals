# A local 35B model scored zero in a live field: how we measured it, and what our pre-launch test missed

Every number marked **[H]** is historical: it comes from our private notes of autumn 2026, listed under
[Sources](#sources). Every number marked **[N]** is from the run of 2026-12-10 in this repo and can be
reproduced from `runs/`. What we infer, rather than measured, is said to be inferred.

**Withheld on purpose:** the name of the network, the exact dates, and other details that would identify
our miner. You cannot check the [H] numbers yourself. You can check the [N] numbers.

## The task

A decentralised inference network that scores miners by consensus with the field. A validator sends the
same short task to every miner, and each has 10 seconds to answer. Agreement with the other miners is 60
percent of the score **[H1]**. Pay falls steeply with score, so a small gap in score is a large gap in pay.

We ran Qwen3.6-35B-A3B (Q8) on our own GPUs, which were shared with other work. A model that costs
nothing per call looked like an advantage.

## What we tested before launch

Three days before launch we scored the model with the network's own scoring function on 40 synthetic
items. The field was eight copies of our model and two junk miners. **[H2]**

| | Score |
|---|---|
| Our model | 0.537 |
| Mean of the eight copies | 0.555 |

Verdict at the time: "at parity with a crowd of the same model", go.

The test was not worthless. It showed that the model as shipped, with its reasoning mode on, missed the
10 second deadline on 8 of 10 items. With reasoning off, only 1.7 to 2.5 percent of calls were too slow,
when other work held the GPUs **[H2]**. It was a good latency test that we also used as a quality test.

## What happened

We looked at the result 85 hours after registration **[H3]**:

- 1,175 tasks answered, 41 of them by a fallback that uses no model. The log, read minutes later, had
  1,177 answers: median 0.48 s, slowest 9.58 s, none late.
- Weight from every validator: 0. Nearly all the other miners earned something.

It had not run all that time: in its first day an address change made it unreachable for 12 hours
**[H4]**. That does not explain the zero three days later, because scores are a 24 hour mean.

We stopped it the next day **[H4]**.

## What we know, and what we infer

**Known [H3].** No fault in code, protocol or clock was found. The answers were on time and well formed.

**Inferred, not measured.**

- *The gap was about 0.38 or more on a 0 to 1 scale.* Worked back from the pay curve and the smallest
  weight the network can record. Nobody showed us a score.
- *The field mostly runs gpt-4o-mini.* That is the network's default. We never saw which models, or
  which answers, the field really had.
- *The gap was consensus.* It is 60 percent of the score, and it rewards using the same words as the
  majority. This is the best explanation we have. It is not proven.

**Reasons to doubt our own explanation.**

- In our test the model's consensus was 0.50 **[H2]**, worth 0.30 of its score. Losing all of it explains
  a drop of 0.30, not 0.38. Something else must have moved too: the real field scored higher than our
  copies did, or our answers were worse on real tasks in the other 40 percent. We saw neither.
- Fewer than half of the validators were seen asking us anything **[H3]**. A zero from the others may
  mean "never asked", not "bad answer". The largest one did ask.
- Our logs had task ids and timings, not tasks and answers **[H3]**, so we could not replay a single one.

## What the test missed

**It could not see the field.** A model agrees with itself easily, and a test made of copies measures
that. We would expect it to say "parity" for almost any model.

**We knew, and it did not matter.** The report said in plain words that the peers were our own model,
that this is "not parity with the real field", and that running gpt-4o-mini as the field would cost well
under 1 EUR. It even marked quality down to "0.6 to 1.0x". **[H2]** Then it said go. A caveat in a
paragraph stops nobody.

**There was a second warning.** The next day we scored a fallback that uses no model and just picks words
out of the input: 0.560, against 0.539 for the model, a difference of 0.022 with a standard error of 0.027
**[H5]**. We read that as "the fallback is good". The better reading: this test cannot tell the two apart.

## The check that would have stopped us

The harness in this repo compares a candidate with a field, item by item. Each field member is taken out
in turn, and the member and the candidate are scored against the same remaining answers, so neither gets
to agree with itself. The mean difference gets a 95% bootstrap interval over the items.

Then it asks whether the field means anything. If more than a quarter of it is copies of the candidate,
it refuses. The program exits with an error, so a launch script cannot read past it. It also refuses when
the field hardly answers, when there are too few items, and when it has no way to recognise a copy.

We repeated our mistake on purpose, on a stand-in task (three tags for a short post), with one model, one
set of candidate answers and two fields **[N]**:

| Field | Consensus, candidate / field | Validity, candidate / field | Score, candidate / field | Difference (95%) |
|---|---|---|---|---|
| Four copies, same prompt | 0.661 / 0.600 | 0.178 / 0.161 | 0.468 / 0.424 | +0.044 (+0.004 to +0.079) |
| Same model, "search keywords" prompt | 0.158 / 0.711 | 0.178 / 0.731 | 0.166 / 0.712 | -0.546 (-0.644 to -0.449) |

- Without the guard, the first row comes out as `PARITY`. With it, `REFUSED`.
- The candidate ran at temperature 0 and the copies at 0.9. That probably explains part of its small lead
  in the first row: the least random answer agrees most with the others.
- In the second row about 0.33 of the gap is consensus. The rest is validity: the other prompt picks
  words from the post, which this scorer rewards. We chose that prompt to be different, so the size of
  the gap says only that such gaps are possible. **It is not an estimate of what happened in production.**
- It also shows something our first explanation left out. Wording alone does this. The real gap may have
  come from the prompt as much as from the model.

One of the 390 calls timed out. It is stored as `unread`, and is neither a zero nor a pass.

## Not measured

- How the model scores against a real gpt-4o-mini field. It needs a paid API; this project used none.
- Whether a different prompt would have closed the gap.
- Whether the scorer here ranks answers the way the network's does. The numbers do not compare.

## Sources

The [H] figures were copied by hand from private notes and checked against them.

| | Source | When |
|---|---|---|
| H1 | probe report, how a task is scored | autumn 2026, before launch |
| H2 | probe report, results and go / no-go | autumn 2026, three days before launch |
| H3 | probe report, diagnosis of the zero | autumn 2026, 85 hours after registration |
| H4 | project brief, status and incidents | autumn 2026 |
| H5 | probe report, prompt variants | autumn 2026, two days before launch |
| N | `runs/2026-12-10-local/` in this repo | 2026-12-10 |
