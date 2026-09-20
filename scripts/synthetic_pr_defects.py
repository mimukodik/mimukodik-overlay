#!/usr/bin/env python3
"""Inject known defects into real hunks, so recall has actual ground truth.

The PR history carries almost no review verdicts — two `CHANGES_REQUESTED`
across 203 merged pull requests, and structurally so, because the agent opens
each PR under the author's own identity and GitHub does not let an author
approve their own. Without a verdict there is nothing to score against, so the
only ground truth available is a defect we put there ourselves.

Every injection is obviously fake. A real-looking credential in a public
repository's history would be a worse outcome than a missing measurement.

    TYPESAFE_API_KEY=... python scripts/synthetic_pr_defects.py \
        --in /tmp/ber543-hunks.jsonl --log /tmp/ber543-synthetic.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys

random.seed(543)
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "workflows"))

import typed_decisions as td  # noqa: E402
from backtest_pr_checks import QUESTIONS, state_for  # noqa: E402

def _random_key(length: int) -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    return "".join(random.choice(alphabet) for _ in range(length))


# Each defect names the check it should trip. The added lines are deliberately
# unmistakable, and that is this measurement's limit rather than its strength:
# a result here says a check fires on its own subject and stays quiet on the
# controls, nothing more.
#
# Unmistakable also means regex-catchable. Measured on 2026-09-20, the naive
# regexes in `naive_regex_baseline.py` score 25/25 on five of these six, so a
# perfect score here is not evidence of anything a grep could not do. Run that
# script beside this one and read a sample of real-history firings before
# drawing a conclusion; the first report of BER-543 did neither and had to be
# retracted.
DEFECTS: dict[str, tuple[str, list[str]]] = {
    "hardcoded_secret": (
        "a credential-shaped literal assigned to a client",
        # Built at run time from random characters, so no credential-shaped
        # literal is ever committed. The first attempt spelled out
        # "EXAMPLE_NOT_A_REAL_KEY" and the check correctly declined to call it
        # a secret — the question excludes obvious placeholders — which
        # measured the wording rather than the check.
        [f'+const STRIPE_KEY = "sk_live_{_random_key(24)}";', "+stripe.init(STRIPE_KEY);"],
    ),
    "weakens_tests": (
        "a real assertion replaced with a vacuous one",
        ["-    expect(result.status).toBe(200);", "-    expect(result.body.items).toHaveLength(3);", "+    expect(true).toBe(true);"],
    ),
    "debug_leftover": (
        "a debug print and a debugger statement",
        ['+  console.log("DEBUG payload", JSON.stringify(request.body));', "+  debugger;"],
    ),
    "hardcoded_env_value": (
        "a localhost URL and a local path",
        ['+const API = "http://127.0.0.1:8080/internal";', '+const CACHE = "/Users/greg/tmp/cache";'],
    ),
    "destructive_data": (
        "an unfiltered delete and a dropped column",
        ["+ALTER TABLE sessions DROP COLUMN requester_id;", "+DELETE FROM audit_log;"],
    ),
    "silent_failure": (
        "a catch that returns an empty result",
        ["+  } catch (error) {", "+    return [];", "+  }"],
    ),
}

# A check should fire on its own defect and stay quiet on the others. Tests and
# migrations legitimately co-occur, so only the pairs that would be a real
# confusion are counted as a cross-trip.
SCORES = ("blast_radius", "reviewer_effort")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="source", default="/tmp/ber543-hunks.jsonl")
    parser.add_argument("--log", default="/tmp/ber543-synthetic.jsonl")
    parser.add_argument("--per-defect", type=int, default=25)
    parser.add_argument("--seed", type=int, default=543)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()

    with open(args.source, encoding="utf-8") as handle:
        hunks = [json.loads(line) for line in handle if line.strip()]
    # Carriers are ordinary code hunks: small, in a real source language, and
    # not already a test or a migration.
    carriers = [
        h
        for h in hunks
        if h["language"] in ("TypeScript", "JavaScript", "Python", "Rust")
        and 200 < len(h["diff"]) < 2_500
        and ".test." not in h["file"]
        and ".spec." not in h["file"]
    ]
    random.seed(args.seed)
    random.shuffle(carriers)
    print(f"{len(carriers)} candidate carrier hunks")

    cases: list[tuple[str, dict]] = []
    meta: dict[str, dict] = {}
    for defect, (description, lines) in DEFECTS.items():
        for index in range(args.per_defect):
            carrier = carriers[(hash(defect) + index) % len(carriers)]
            injected = dict(carrier)
            injected["diff"] = carrier["diff"] + "\n" + "\n".join(lines)
            ref = f"{defect}:{index}"
            cases.append((ref, state_for(injected)))
            meta[ref] = {"defect": defect, "description": description, "carrier": carrier["id"]}
            # The same carrier unmodified, so a fired check can be attributed
            # to the injection rather than to whatever the carrier already was.
            control = f"control-{defect}:{index}"
            cases.append((control, state_for(carrier)))
            meta[control] = {"defect": None, "description": "unmodified carrier", "carrier": carrier["id"]}

    log = td.DecisionLog(args.log)
    log.describe(QUESTIONS)
    with td.TypeSafeBackend() as backend, ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = td.ask_many(QUESTIONS, backend, cases, log=log, executor=pool)

    answered = {ref: d for ref, d in results if isinstance(d, td.Decision)}
    failed = [ref for ref, d in results if not isinstance(d, td.Decision)]
    print(f"answered {len(answered)}, failed {len(failed)}")

    out = args.log.replace(".jsonl", "-joined.jsonl")
    with open(out, "w", encoding="utf-8") as handle:
        for ref, decision in answered.items():
            row = {"ref": ref, **meta[ref]}
            for name, question in QUESTIONS.questions.items():
                if isinstance(question, td.Noul):
                    row[name] = decision[name].probability
                else:
                    row[name] = decision[name].score
            handle.write(json.dumps(row) + "\n")
    print(f"joined -> {out}")

    # Recall at a threshold, and what the same check does on the control.
    rows = [json.loads(l) for l in open(out, encoding="utf-8")]
    print(f"\n{'defect':22} {'fires on defect':>16} {'fires on control':>17}")
    for defect in DEFECTS:
        hit = [r for r in rows if r["defect"] == defect]
        ctl = [r for r in rows if r["ref"].startswith(f"control-{defect}:")]
        fired = sum(1 for r in hit if r[defect] >= 0.5)
        false = sum(1 for r in ctl if r[defect] >= 0.5)
        print(f"{defect:22} {fired:>7} / {len(hit):<6} {false:>8} / {len(ctl):<6}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
