#!/usr/bin/env python3
"""Compare the typed tags with the friction report's regex labels.

The regexes are the incumbent, not the truth, so this separates three things
that are easy to blur: where the two agree, where they disagree, and which of
them a person judged right. Only the third is evidence about accuracy.
"""

from __future__ import annotations

import argparse
import collections
import json
import random
import re

# The harness framing that introduces one session's message to another. A
# relay is not something a person typed, so neither labeller should call it a
# correction; both being wrong and both being right are worth telling apart.
RELAY = re.compile(r"^Another Claude session sent a message:")


def load(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--joined", default="/tmp/ber544-decisions-joined.jsonl")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--sample", type=int, default=12)
    parser.add_argument("--seed", type=int, default=544)
    args = parser.parse_args()

    rows = load(args.joined)
    relay = [r for r in rows if RELAY.match(r["text"])]
    typed = [r for r in rows if not RELAY.match(r["text"])]
    print(f"population {len(rows)}: {len(typed)} typed by a person, {len(relay)} agent relays\n")

    # 1. The relays. A labeller that calls these corrections is counting agent
    #    chatter as evidence that a human repeated themselves.
    rx_relay = sum(1 for r in relay if r["regex_keys"])
    md_relay = sum(1 for r in relay if r["pattern"] != "none")
    corr_relay = sum(1 for r in relay if r["is_correction"] >= args.threshold)
    print("AGENT RELAYS (neither labeller should fire)")
    print(f"  regex labelled a pattern     {rx_relay:>5} / {len(relay)}  {100 * rx_relay / max(len(relay), 1):>5.1f}%")
    print(f"  model  labelled a pattern    {md_relay:>5} / {len(relay)}  {100 * md_relay / max(len(relay), 1):>5.1f}%")
    print(f"  model  called it a correction{corr_relay:>5} / {len(relay)}  {100 * corr_relay / max(len(relay), 1):>5.1f}%\n")

    # 2. The messages a person actually typed.
    rx = {r["id"] for r in typed if r["regex_keys"]}
    md = {r["id"] for r in typed if r["pattern"] != "none"}
    both, only_rx, only_md = rx & md, rx - md, md - rx
    print(f"MESSAGES A PERSON TYPED ({len(typed)})")
    print(f"  regex fired                  {len(rx):>5}")
    print(f"  model fired                  {len(md):>5}")
    print(f"  both                         {len(both):>5}")
    print(f"  regex only                   {len(only_rx):>5}")
    print(f"  model only                   {len(only_md):>5}\n")

    agreed = sum(1 for r in typed if r["id"] in both and r["pattern"] in r["regex_keys"])
    if both:
        print(f"  where both fired, same key   {agreed:>5} / {len(both)}  {100 * agreed / len(both):>5.1f}%\n")

    # 3. Confidence is the second axis: a label the model is unsure of should
    #    not be read the same way as one it is certain of.
    print("MODEL CONFIDENCE ON ITS OWN LABELS (messages a person typed)")
    buckets = collections.Counter()
    for r in typed:
        if r["pattern"] == "none":
            continue
        c = r["pattern_confidence"]
        buckets["≥0.9" if c >= 0.9 else "0.7–0.9" if c >= 0.7 else "0.5–0.7" if c >= 0.5 else "<0.5"] += 1
    for band in ("≥0.9", "0.7–0.9", "0.5–0.7", "<0.5"):
        print(f"  {band:8} {buckets[band]:>5}")
    print()

    print("PATTERN KEYS, regex vs model (messages a person typed)")
    rk = collections.Counter(k for r in typed for k in r["regex_keys"])
    mk = collections.Counter(r["pattern"] for r in typed if r["pattern"] != "none")
    print(f"  {'key':30} {'regex':>6} {'model':>6}")
    for key in sorted(set(rk) | set(mk), key=lambda k: -(rk[k] + mk[k])):
        print(f"  {key:30} {rk[key]:>6} {mk[key]:>6}")

    random.seed(args.seed)
    for title, ids in (("REGEX ONLY", only_rx), ("MODEL ONLY", only_md)):
        picked = random.sample(sorted(ids), min(args.sample, len(ids)))
        print(f"\n{title} — {len(ids)} cases, {len(picked)} for judgement")
        for rid in picked:
            r = next(x for x in typed if x["id"] == rid)
            print(f"  [{','.join(r['regex_keys']) or '-'} | {r['pattern']} {r['pattern_confidence']:.2f} "
                  f"corr={r['is_correction']:.2f}] {r['text'][:150]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
