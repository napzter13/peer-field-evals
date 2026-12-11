#!/usr/bin/env python3
"""Collect one run of answers from a local model behind a LiteLLM proxy.

    LITELLM_BASE_URL=... LITELLM_API_KEY=... python scripts/collect_local.py \
        --alias ALIAS --model "Qwen3.6-35B-A3B" --out runs/NAME/answers.jsonl

One request at a time, with a pause in between: the GPU queue is shared. Stopping and
starting again carries on where it left off. It stops at once if the proxy says that a
fallback model answered or that the call cost money: this run is local and free, or nothing.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

PLAIN = ("Give exactly 3 topic tags for the post below. "
         "Reply with a JSON array of 3 strings and nothing else.\n\nPost:\n{post}")
KEYWORDS = ("You index posts for a search engine. Choose the 3 search keywords a reader would type to find "
            "this exact post again. Reply with a JSON array of 3 strings and nothing else.\n\nPost:\n{post}")

# source, prompt, temperature
PLAN = (
    [("candidate", PLAIN, 0.0)]
    + [(f"resample-{i}", PLAIN, 0.9) for i in (1, 2, 3, 4)]
    + [(f"copy-{i}", PLAIN, 0.9) for i in (1, 2, 3, 4)]
    + [(f"reworded-{i}", KEYWORDS, 0.9) for i in (1, 2, 3, 4)]
)
MAX_FAILS_IN_A_ROW = 5


class NotLocal(RuntimeError):
    pass


def seed_for(item: str, source: str) -> int:
    """One seed per answer. A seed shared by all posts gives a source a style of its own."""
    return zlib.crc32(f"{item}/{source}".encode()) & 0x7FFFFFFF


def check_local(headers) -> None:
    """A missing header is as bad as a wrong one: it means we do not know who answered."""
    fallbacks = headers.get("x-litellm-attempted-fallbacks")
    cost = headers.get("x-litellm-response-cost-original")
    if fallbacks != "0":
        raise NotLocal(f"attempted fallbacks: {fallbacks}")
    if cost is None or float(cost) != 0:
        raise NotLocal(f"response cost: {cost}")


def parse_tags(content: str | None) -> list[str]:
    """The JSON array in the reply, or [] when there is no usable one."""
    text = content or ""
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end < start:
        return []
    try:
        tags = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return []
    if not all(isinstance(t, str) for t in tags):
        return []
    return [t.strip() for t in tags if t.strip()]


def ask(base: str, key: str, alias: str, prompt: str, temperature: float, seed: int) -> str | None:
    body = {"model": alias, "messages": [{"role": "user", "content": prompt}], "max_tokens": 64,
            "temperature": temperature, "seed": seed, "chat_template_kwargs": {"enable_thinking": False}}
    request = urllib.request.Request(base.rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as reply:
        check_local(reply.headers)
        return json.load(reply)["choices"][0]["message"]["content"]


def row_for(call) -> dict:
    """status and answer. A reply we could not read is `unread`, never a zero."""
    started = time.monotonic()
    try:
        content = call()
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        # the class name only: a message can carry a hostname
        return {"status": "unread", "answer": [], "error": type(exc).__name__}
    tags = parse_tags(content)
    row = {"status": "ok" if tags else "empty", "answer": tags, "seconds": round(time.monotonic() - started, 2)}
    return row if tags else {**row, "raw": content}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--alias", required=True, help="the model name the proxy knows")
    p.add_argument("--model", required=True, help="the base model, as it should appear in the results")
    p.add_argument("--posts", type=Path, default=Path("data/posts.jsonl"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--pause", type=float, default=0.3)
    args = p.parse_args()
    base, key = os.environ["LITELLM_BASE_URL"], os.environ["LITELLM_API_KEY"]

    posts = [json.loads(line) for line in args.posts.read_text(encoding="utf-8").splitlines()]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    kept = []
    if args.out.exists():
        kept = [json.loads(line) for line in args.out.read_text(encoding="utf-8").splitlines()]
        kept = [r for r in kept if r["status"] != "unread"]  # ask those again
    done = {(r["item"], r["source"]) for r in kept}
    fails = 0
    with args.out.open("w", encoding="utf-8") as out:
        for r in kept:
            out.write(json.dumps(r) + "\n")
        for post in posts:
            for source, prompt, temperature in PLAN:
                if (post["id"], source) in done:
                    continue
                seed = seed_for(post["id"], source)
                row = row_for(lambda: ask(base, key, args.alias, prompt.format(post=post["text"]), temperature, seed))
                out.write(json.dumps({"item": post["id"], "source": source, "model": args.model,
                                      "temperature": temperature, **row}) + "\n")
                out.flush()
                fails = fails + 1 if row["status"] == "unread" else 0
                if fails >= MAX_FAILS_IN_A_ROW:
                    print(f"stopped: {fails} unread replies in a row", file=sys.stderr)
                    return 1
                time.sleep(args.pause)
            print(post["id"], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
