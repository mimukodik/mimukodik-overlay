#!/usr/bin/env python3
"""Split merged pull requests into hunks for the PR-check backtest.

One JSONL row per hunk, carrying enough of its pull request to judge it: the
file, the language, the added and removed lines, and the PR's own title, body
and outcome. A hunk is the unit the checks run on, because that is the unit a
pre-push gate would see.

    python scripts/harvest_pr_hunks.py --out /tmp/ber543-hunks.jsonl

Reads GitHub through `gh` and writes nothing back.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

REPOS = (
    "mimukodik/agent-native",
    "mimukodik/porta",
    "mimukodik/mimukodik-overlay",
)

# Our own repositories only. Another organisation's code is not ours to send,
# and the population is large enough without it.
FIELDS = "number,title,body,mergedAt,author,reviews,changedFiles,additions,deletions"

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", re.M)
FILE = re.compile(r"^diff --git a/(.+?) b/(.+)$", re.M)

# A diff should never carry a live credential, but "should never" is not a
# check. Anything matching is redacted before it is written, and counted.
REDACTIONS = (
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "<private-key>"),
    (re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{12,}|xox[baprs]-[A-Za-z0-9-]{10,})\b"), "<credential>"),
    (re.compile(r"op://[^\s`'\")\]]*"), "<secret-ref>"),
)

LANGUAGES = {
    ".ts": "TypeScript", ".tsx": "TypeScript", ".mts": "TypeScript",
    ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".py": "Python", ".rs": "Rust", ".rb": "Ruby", ".go": "Go",
    ".sql": "SQL", ".sh": "Shell", ".bash": "Shell",
    ".yaml": "YAML", ".yml": "YAML", ".json": "JSON", ".toml": "TOML",
    ".md": "Markdown", ".mdx": "MDX", ".css": "CSS", ".html": "HTML",
}


def gh(args: list[str]) -> str:
    done = subprocess.run(["gh", *args], capture_output=True, text=True)
    if done.returncode != 0:
        # A failed fetch is not an empty pull request.
        raise RuntimeError(f"gh {' '.join(args)}: {done.stderr.strip()[:200]}")
    return done.stdout


def redact(text: str) -> tuple[str, bool]:
    out = text
    for pattern, replacement in REDACTIONS:
        out = pattern.sub(replacement, out)
    return out, out != text


def split_hunks(diff: str) -> list[dict]:
    """Every hunk in a unified diff, tagged with the file it belongs to."""
    hunks: list[dict] = []
    current_file: str | None = None
    buffer: list[str] = []
    start_line = 0

    def flush() -> None:
        if current_file is None or not buffer:
            return
        body = "\n".join(buffer)
        added = [l[1:] for l in buffer if l.startswith("+") and not l.startswith("+++")]
        removed = [l[1:] for l in buffer if l.startswith("-") and not l.startswith("---")]
        if not added and not removed:
            return
        hunks.append(
            {
                "file": current_file,
                "language": LANGUAGES.get(os.path.splitext(current_file)[1], "other"),
                "start_line": start_line,
                "added": len(added),
                "removed": len(removed),
                "diff": body,
            }
        )

    for line in diff.splitlines():
        file_match = FILE.match(line)
        if file_match:
            flush()
            buffer = []
            current_file = file_match.group(2)
            continue
        hunk_match = HUNK.match(line)
        if hunk_match:
            flush()
            buffer = [line]
            start_line = int(hunk_match.group(1))
            continue
        if buffer:
            buffer.append(line)
    flush()
    return hunks


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="/tmp/ber543-hunks.jsonl")
    parser.add_argument("--max-hunk-chars", type=int, default=12_000)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    prs: list[dict] = []
    for repo in REPOS:
        found = json.loads(gh(["pr", "list", "--repo", repo, "--state", "merged", "--limit", "400", "--json", FIELDS]))
        for pr in found:
            pr["repo"] = repo
        prs += found
        print(f"{repo}: {len(found)} merged PRs", file=sys.stderr)

    def fetch(pr: dict) -> tuple[dict, str | None]:
        try:
            # Some diffs carry terminal escape sequences from fixtures and
            # recorded output; gh refuses them unless asked. They are data here,
            # not something being printed to a terminal.
            return pr, gh(
                [
                    "pr",
                    "diff",
                    str(pr["number"]),
                    "--repo",
                    pr["repo"],
                    "--allow-escape-sequences",
                ]
            )
        except RuntimeError as error:
            print(f"[harvest] {pr['repo']}#{pr['number']}: {error}", file=sys.stderr)
            return pr, None

    rows: list[dict] = []
    redacted = 0
    oversized = 0
    unfetched: list[str] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for pr, diff in pool.map(fetch, prs):
            if diff is None:
                unfetched.append(f"{pr['repo']}#{pr['number']}")
                continue
            states = {r.get("state") for r in (pr.get("reviews") or [])}
            for index, hunk in enumerate(split_hunks(diff)):
                # A hunk past the cap is a generated file or a vendored blob.
                # Truncating one would ask the model about a fragment while
                # recording the answer against the whole.
                if len(hunk["diff"]) > args.max_hunk_chars:
                    oversized += 1
                    continue
                safe, changed = redact(hunk["diff"])
                redacted += changed
                rows.append(
                    {
                        "id": f"{pr['repo'].split('/')[-1]}#{pr['number']}:{index}",
                        "repo": pr["repo"],
                        "pr": pr["number"],
                        "pr_title": pr["title"],
                        "pr_body": (pr.get("body") or "")[:4000],
                        "pr_files": pr.get("changedFiles"),
                        "pr_additions": pr.get("additions"),
                        "pr_review_states": sorted(s for s in states if s),
                        "merged_at": pr.get("mergedAt"),
                        **hunk,
                        "diff": safe,
                        "redacted": changed,
                    }
                )

    with open(args.out, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")

    langs = collections.Counter(r["language"] for r in rows)
    print(
        f"[harvest] {len(prs)} PRs, {len(rows)} hunks -> {args.out}\n"
        f"[harvest] {oversized} hunks skipped as larger than {args.max_hunk_chars} characters\n"
        f"[harvest] {redacted} hunks redacted (credential shape or vault path)\n"
        f"[harvest] {len(unfetched)} PRs could not be fetched: {', '.join(unfetched) or 'none'}\n"
        f"[harvest] languages: {dict(langs.most_common(8))}",
        file=sys.stderr,
    )
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
