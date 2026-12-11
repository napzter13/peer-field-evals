# Runs

`2026-12-10-local`: Qwen3.6-35B-A3B on our own GPUs through a LiteLLM proxy. One request at a time,
reasoning off, 30 posts x 13 sources = 390 calls, 389 read and 1 timed out. Collected with
`scripts/collect_local.py`; the reports come from `python -m peer_field_evals ... --out`.

| Source | Prompt | Temperature |
|---|---|---|
| `candidate` | "3 topic tags" | 0 |
| `resample-1..4` | same | 0.9 |
| `copy-1..4` | same | 0.9 |
| `reworded-1..4` | "3 search keywords" | 0.9 |

A first collection the same day was thrown away: it used one seed per source for all posts, which gave each
copy a style of its own and made the posts no longer independent of each other.

Scoring the saved answers gives the same numbers every time (a test checks it). Collecting them again
gives similar ones: the temperature is not zero and the server is shared.
