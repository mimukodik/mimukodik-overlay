#!/usr/bin/env python3
"""Compare the typed checks with agent-native's path rules on the same PRs.

The incumbent decides from paths alone, so it cannot tell two changes in the
same directory apart. The question is whether the checks separate what it
lumps together, not whether they agree with it.
"""

from __future__ import annotations

import argparse
import collections
import json
import statistics

NOULS = (
    "hardcoded_secret", "weakens_tests", "adds_tests", "touches_auth",
    "changes_api_shape", "data_migration", "destructive_data",
    "debug_leftover", "hardcoded_env_value", "silent_failure",
)


def load(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--joined", default="/tmp/ber543-decisions-joined.jsonl")
    parser.add_argument("--baseline", default="/tmp/ber543-baseline.jsonl")
    parser.add_argument("--threshold", type=float, default=0.5)
    args = parser.parse_args()

    hunks = load(args.joined)
    baseline = {(r["repo"], r["pr"]): r for r in load(args.baseline)}
    by_pr: dict[tuple[str, int], list[dict]] = collections.defaultdict(list)
    for h in hunks:
        by_pr[(h["repo"], h["pr"])].append(h)
    print(f"{len(hunks)} hunks across {len(by_pr)} pull requests\n")

    # A pull request is as risky as its riskiest hunk.
    prs = {}
    for key, rows in by_pr.items():
        prs[key] = {
            "hunks": len(rows),
            "blast": max(r["blast_radius"] for r in rows),
            "effort": max(r["reviewer_effort"] for r in rows),
            **{n: max(r[n] for r in rows) for n in NOULS},
        }

    print("HOW OFTEN EACH CHECK FIRES, per hunk and per pull request")
    print(f"  {'check':22} {'hunks':>12} {'PRs':>12}")
    for name in NOULS:
        h = sum(1 for r in hunks if r[name] >= args.threshold)
        p = sum(1 for r in prs.values() if r[name] >= args.threshold)
        print(f"  {name:22} {h:>5} {100*h/len(hunks):>5.1f}% {p:>5} {100*p/len(prs):>5.1f}%")

    print("\nBASELINE (paths alone) vs the checks")
    scary = {k for k, v in baseline.items() if v["ultra_scary"]}
    docs = {k for k, v in baseline.items() if v["docs_only"]}
    known = set(prs) & set(baseline)
    print(f"  path rule calls {len(scary & known)} of {len(known)} always-manual ({100*len(scary & known)/len(known):.1f}%)")

    # The interesting question: inside the bucket the paths cannot split, do
    # the checks still separate anything?
    inside = [prs[k] for k in known & scary]
    outside = [prs[k] for k in known - scary]
    for label, group in (("inside always-manual", inside), ("outside it", outside)):
        if not group:
            continue
        blast = sorted(g["blast"] for g in group)
        sec = sum(1 for g in group if g["hardcoded_secret"] >= args.threshold)
        weak = sum(1 for g in group if g["weakens_tests"] >= args.threshold)
        dest = sum(1 for g in group if g["destructive_data"] >= args.threshold)
        print(f"  {label:22} n={len(group):>4}  median blast {blast[len(blast)//2]:.2f}  "
              f"p90 {blast[int(len(blast)*.9)]:.2f}  secret {sec}  weakened tests {weak}  destructive {dest}")

    print("\n  Within the always-manual bucket, blast_radius spread:")
    if inside:
        b = sorted(g["blast"] for g in inside)
        for q, label in ((0.1, "p10"), (0.5, "median"), (0.9, "p90"), (1.0, "max")):
            print(f"    {label:7} {b[min(len(b)-1, int(len(b)*q))]:.2f}")

    print("\nDOCS-ONLY, where both can decide")
    d_known = known & docs
    if d_known:
        agree = sum(1 for k in d_known if prs[k]["blast"] < 0.5)
        print(f"  path rule says docs-only: {len(d_known)}")
        print(f"  of those, checks put blast_radius below 0.5: {agree} ({100*agree/len(d_known):.0f}%)")
        loud = [(k, prs[k]["blast"]) for k in d_known if prs[k]["blast"] >= 1.0]
        for k, b in sorted(loud, key=lambda x: -x[1])[:5]:
            print(f"    disagreement: {k[0].split('/')[-1]}#{k[1]} blast {b:.2f}")

    print("\nSCORE DISTRIBUTIONS (per hunk)")
    for name in ("blast_radius", "reviewer_effort"):
        vals = sorted(r[name] for r in hunks)
        conf = [r[f"{name}_confidence"] for r in hunks]
        print(f"  {name:16} median {vals[len(vals)//2]:.2f}  p90 {vals[int(len(vals)*.9)]:.2f}  "
              f"max {vals[-1]:.2f}  mean confidence {statistics.mean(conf):.2f}")

    # The cheapest honest measure of whether a check means anything: how often
    # it fires on a file that cannot contain the thing it is checking for. No
    # judgement, no sampling, and nothing to argue about.
    print("\nSTRUCTURAL ERROR FLOOR (hits on files that cannot contain the subject)")

    def is_test(path: str) -> bool:
        return any(m in path for m in (".test.", ".spec.", "/tests/", "_test."))

    def is_prose(path: str) -> bool:
        return path.endswith((".md", ".mdx", ".txt", ".json", ".yaml", ".yml", ".toml", ".lock"))

    for name, impossible, label in (
        ("weakens_tests", lambda r: not is_test(r["file"]), "not a test file"),
        ("adds_tests", lambda r: not is_test(r["file"]), "not a test file"),
        ("hardcoded_secret", lambda r: is_prose(r["file"]), "prose or config"),
        ("data_migration", lambda r: is_prose(r["file"]), "prose or config"),
    ):
        fired = [r for r in hunks if r[name] >= 0.7]
        wrong = [r for r in fired if impossible(r)]
        if not fired:
            continue
        share = 100 * len(wrong) / len(fired)
        print(f"  {name:22} {len(fired):>5} fired   {len(wrong):>5} {label:16} {share:>5.1f}%")
    print(
        "  A check above roughly a fifth here is matching vocabulary near the diff\n"
        "  rather than reading it, and no threshold rescues that."
    )

    print("\nLANGUAGE SANITY (blast_radius median by language, n>=20)")
    by_lang = collections.defaultdict(list)
    for r in hunks:
        by_lang[r["language"]].append(r["blast_radius"])
    for lang, vals in sorted(by_lang.items(), key=lambda x: -len(x[1])):
        if len(vals) < 20:
            continue
        print(f"  {lang:12} n={len(vals):>5}  median {statistics.median(vals):.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
