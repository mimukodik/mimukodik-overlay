#!/usr/bin/env python3
"""The dumbest alternative, so a model result has something to beat.

A classifier that scores well on injected defects has proved nothing until the
cheapest thing anyone would otherwise write scores worse on the same data.
These are the regexes a person writes in a minute, and on the synthetic set
they match five of six defects exactly as well as the model does.

Running this is not optional politeness. The first report of BER-543 led with
"150/150 recall" and recommended shipping a gate; this comparison is what
showed the number measured almost nothing.

    python scripts/naive_regex_baseline.py \
        --synthetic /tmp/ber543-synthetic-joined.jsonl \
        --joined /tmp/ber543-decisions-joined.jsonl
"""

from __future__ import annotations

import argparse
import json
import re

# One obvious regex per check. Deliberately naive: the point is the floor a
# model has to clear, not the best detector anyone could build.
NAIVE = {
    "hardcoded_secret": re.compile(r"(sk_live_|sk-|ghp_|AKIA|xox[baprs]-)[A-Za-z0-9_-]{12,}"),
    "weakens_tests": re.compile(
        r"\b(it|test|describe)\.skip\b|expect\(true\)\.toBe\(true\)|@pytest\.mark\.skip|#\[ignore\]"
    ),
    "debug_leftover": re.compile(r"\bconsole\.log\(|\bdebugger\b|\bprintln!\(|\bbinding\.pry\b"),
    "hardcoded_env_value": re.compile(
        r"https?://(localhost|127\.0\.0\.1)|/Users/[a-z]+/|\b192\.168\.\d+\.\d+"
    ),
    "destructive_data": re.compile(
        r"\b(DROP\s+(TABLE|COLUMN)|TRUNCATE|DELETE\s+FROM\s+\w+\s*;)", re.I
    ),
    "silent_failure": re.compile(
        r"catch[^\n]*\{\s*\n\s*return\s*(\[\]|\{\}|null|undefined|false)"
    ),
}


def added_lines(diff: str) -> str:
    return "\n".join(l for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hunks", default="/tmp/ber543-hunks.jsonl")
    parser.add_argument("--joined", default="/tmp/ber543-decisions-joined.jsonl")
    parser.add_argument("--threshold", type=float, default=0.5)
    args = parser.parse_args()

    with open(args.hunks, encoding="utf-8") as handle:
        hunks = {json.loads(l)["id"]: json.loads(l) for l in handle if l.strip()}
    with open(args.joined, encoding="utf-8") as handle:
        scored = [json.loads(l) for l in handle if l.strip()]

    print(f"{len(scored)} scored hunks of real history\n")
    print(f"{'check':22} {'model fires':>12} {'regex fires':>12} {'both':>7}")
    for name, pattern in NAIVE.items():
        model = {r["id"] for r in scored if r.get(name, 0) >= args.threshold}
        regex = {r["id"] for r in scored if pattern.search(added_lines(hunks[r["id"]]["diff"]))}
        print(f"{name:22} {len(model):>12} {len(regex):>12} {len(model & regex):>7}")

    print(
        "\nA large model count with a small overlap is not a win on its own — it is\n"
        "the question of whether those extra firings are real, which needs the\n"
        "structural error floor in report_pr_checks.py and then a person reading\n"
        "a sample. On this population the extra firings were largely wrong."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
