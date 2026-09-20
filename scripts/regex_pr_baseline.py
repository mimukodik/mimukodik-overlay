#!/usr/bin/env python3
"""The incumbent: agent-native's path rules, applied to the same pull requests.

`templates/factory/server/triage/pr-policy.ts` decides how much attention a
pull request needs from the paths it touches. These are the rules the typed
checks have to beat, so they are reproduced here rather than described.

Reproduced, not extracted: unlike the friction report's table, these are
TypeScript functions rather than a data table, and there is no honest way to
evaluate them from Python. The port is checked against the source's own
wording in `--self-test`.
"""

from __future__ import annotations

import json
import re
import sys

# Verbatim from isUltraScaryChange. A path segment naming one of these makes a
# change always-manual regardless of what it does.
ULTRA_SCARY = re.compile(
    r"(^|/)(auth|authentication|identity|credentials?|secrets?|sessions?|permissions?|tenant|tenants"
    r"|isolation|security|execution|sandbox|payments?|billing|deploy|deployment|netlify|publish"
    r"|release|migrations?)(/|[-_.]|$)"
)

DOCS_PREFIXES = ("docs/", "packages/docs/", "packages/core/docs/", ".agents/skills/")
DOCS_EXACT = ("agents.md", "claude.md")


def normalize(path: str) -> str:
    # Only a leading "./", not any leading dot: lstrip takes a character set,
    # so lstrip("./") turns ".github/workflows" into "github/workflows" and
    # every workflow change stops being always-manual.
    cleaned = path.strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lower()


def is_ultra_scary(files: list[str]) -> bool:
    return any(
        normalize(f).startswith(".github/workflows/") or ULTRA_SCARY.search(normalize(f))
        for f in files
    )


def is_docs_only(files: list[str]) -> bool:
    if not files:
        return False
    for raw in files:
        f = normalize(raw)
        if f.startswith(DOCS_PREFIXES) or f in DOCS_EXACT:
            continue
        if f.endswith(("/agents.md", "/claude.md")):
            continue
        if f.startswith(".changeset/") and f.endswith(".md"):
            continue
        if f.endswith(".mdx") and (f.startswith(("docs/", ".agents/skills/")) or "/docs/" in f):
            continue
        return False
    return True


SELF_TEST = [
    (is_ultra_scary, [".github/workflows/ci.yml"], True),
    (is_ultra_scary, ["packages/core/src/auth/session.ts"], True),
    (is_ultra_scary, ["packages/core/src/db/migrations/0001.sql"], True),
    (is_ultra_scary, ["packages/core/src/blocks/render.ts"], False),
    (is_docs_only, ["docs/a.md", ".agents/skills/x/SKILL.md"], True),
    (is_docs_only, ["docs/a.md", "src/index.ts"], False),
    (is_docs_only, [], False),
]


def self_test() -> int:
    failures = [(fn.__name__, files, want) for fn, files, want in SELF_TEST if fn(files) != want]
    if failures:
        print("port self-test failed:", failures)
        return 1
    print(f"port self-test passed ({len(SELF_TEST)} cases).")
    return 0


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    if self_test():
        return 1

    prs = json.load(open("/tmp/ber543_prs.json", encoding="utf-8"))
    files_by_pr: dict[tuple[str, int], set[str]] = {}
    with open("/tmp/ber543-hunks.jsonl", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            files_by_pr.setdefault((row["repo"], row["pr"]), set()).add(row["file"])

    out = []
    for pr in prs:
        key = (pr["repo"], pr["number"])
        files = sorted(files_by_pr.get(key, ()))
        if not files:
            continue
        out.append(
            {
                "repo": pr["repo"],
                "pr": pr["number"],
                "files": len(files),
                "ultra_scary": is_ultra_scary(files),
                "docs_only": is_docs_only(files),
            }
        )
    with open("/tmp/ber543-baseline.jsonl", "w", encoding="utf-8") as handle:
        for row in out:
            handle.write(json.dumps(row) + "\n")

    scary = sum(1 for r in out if r["ultra_scary"])
    docs = sum(1 for r in out if r["docs_only"])
    print(f"{len(out)} pull requests with hunks")
    print(f"  ultra scary (always manual) {scary:>4}  {100 * scary / len(out):>5.1f}%")
    print(f"  docs only                   {docs:>4}  {100 * docs / len(out):>5.1f}%")
    print(f"  neither                     {len(out) - scary - docs:>4}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
