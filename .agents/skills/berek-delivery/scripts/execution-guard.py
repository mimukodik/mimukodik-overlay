#!/usr/bin/env python3
"""Catch known expensive shell mistakes, or check a unit's changed paths.

The hook checks literal shell commands, not arbitrary program behavior. It is
an operational guardrail, not a shell sandbox or a substitute for review.
"""

import argparse
import fnmatch
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys


def shell_tokens(command, depth=0):
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>")
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        return []
    # Inspect literal shell -c commands too; never execute or expand input.
    for i, token in enumerate(tokens[:-1]):
        if depth < 3 and token in ("-c", "-lc") and i and Path(tokens[i - 1]).name in ("sh", "bash", "zsh"):
            tokens.extend(shell_tokens(tokens[i + 1], depth + 1))
            break
    return tokens


def search_roots(tokens, command):
    args = []
    value_flags = {"-g", "--glob", "--iglob", "-e", "--regexp", "-f", "--file", "-t", "--type", "--type-not", "--exclude", "--exclude-dir", "-m", "--max-count", "-A", "-B", "-C"}
    explicit_pattern = False
    i = 0
    while i < len(tokens) and not re.fullmatch(r"[;&|()]+", tokens[i]):
        arg = tokens[i]
        if arg == "--files":
            explicit_pattern = True
        if command in ("find", "bfs") and arg.startswith("-") and arg not in ("-H", "-L", "-P"):
            break  # find paths precede its expression
        if arg in value_flags and command not in ("find", "bfs"):
            explicit_pattern |= arg in ("-e", "--regexp", "-f", "--file")
            i += 2
            continue
        if not arg.startswith("-"):
            args.append(arg)
        i += 1
    if command in ("rg", "grep", "ag", "ugrep", "fd") and not explicit_pattern:
        args = args[1:]  # first positional is the pattern
    return args or ["."]


def suite_targets(tokens):
    """Separate common option operands/redirections from test targets."""
    value_flags = {
        "-o", "--out", "-f", "--format", "-r", "--require", "--seed", "--order",
        "--timeout", "--preload", "--reporter", "--reporter-outfile", "--coverage-dir",
        "--coverage-reporter", "--exclude", "--require-pattern", "--default-path",
        "--pattern", "-P", "--tag", "-t", "--name", "-n", "--example", "-e",
    }
    targets = []
    i = 0
    while i < len(tokens):
        arg = tokens[i]
        if re.fullmatch(r"[;&|()<>]+", arg):
            break
        if arg in value_flags:
            i += 2
            continue
        if not arg.startswith("-") and not arg.isdigit():
            targets.append(arg)
        i += 1
    return targets


def refusal(command, cwd):
    tokens = shell_tokens(command)
    broad = {Path("/"), Path("/Users"), Path.home()}
    for i, token in enumerate(tokens):
        tool = Path(token).name
        if tool not in ("find", "bfs", "rg", "grep", "ag", "ugrep", "fd", "ls"):
            continue
        if tool == "ls" and not any("R" in t for t in tokens[i + 1:] if t.startswith("-")):
            continue
        if tool == "grep" and not any(t.startswith("-") and ("r" in t or "R" in t) for t in tokens[i + 1:]):
            continue
        for root in search_roots(tokens[i + 1:], tool):
            if root.startswith(("$HOME", "${HOME}")):
                root = str(Path.home()) + root[root.index("}") + 1:] if root.startswith("${HOME}") else str(Path.home()) + root[5:]
            path = Path(os.path.expanduser(root))
            path = (Path(cwd) / path).resolve() if not path.is_absolute() else path.resolve()
            if path in broad:
                return "Search inside the named checkout or installed dependency. Whole-disk/home searches are refused."
    if any(Path(t).name == "lockf" for t in tokens) and re.search(r"heavy-claude(?:-[a-z]+)?\.lock", command):
        return "Use the run's shared heavy.lock for Claude and Codex; per-lane heavy locks are retired."
    if any(t in ("for", "while", "until") for t in tokens):
        for i, token in enumerate(tokens):
            tool = Path(token).name
            rest = tokens[i + 1:]
            if tool in ("bun", "rails") and rest[:1] == ["test"]:
                rest = rest[1:]
            elif tool != "rspec":
                continue
            if not suite_targets(rest):
                return "Do not loop a whole suite. Reproduce in a focused file, then run the final suite once under heavy.lock."
    return None


def check_scope(worktree, allowed):
    root = Path(worktree).resolve()
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args])
    if Path(os.fsdecode(git("rev-parse", "--show-toplevel")).strip()).resolve() != root:
        raise ValueError("--worktree must name the repository root")
    if any(Path(p).is_absolute() or ".." in Path(p).parts for p in allowed):
        raise ValueError("--allow patterns must be relative to the worktree")
    # HEAD vs worktree alone hides staged changes canceled by unstaged edits.
    changed = git("diff", "--cached", "--no-renames", "--name-only", "-z", "HEAD", "--")
    changed += git("diff", "--no-renames", "--name-only", "-z", "--")
    changed += git("ls-files", "--others", "--exclude-standard", "-z")
    paths = {os.fsdecode(p) for p in changed.split(b"\0") if p}
    outside = sorted(p for p in paths if not any(fnmatch.fnmatchcase(p, a) for a in allowed))
    if outside:
        print("Outside this unit's owned paths:\n" + "\n".join(outside), file=sys.stderr)
        return 1
    print(f"scope clear: {len(paths)} changed paths")
    return 0


def main():
    if len(sys.argv) > 1:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--worktree", required=True)
        parser.add_argument("--allow", action="append", required=True)
        args = parser.parse_args()
        try:
            return check_scope(args.worktree, args.allow)
        except (ValueError, subprocess.CalledProcessError) as exc:
            print(f"scope check failed: {exc}", file=sys.stderr)
            return 1
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0
    if not isinstance(payload, dict) or payload.get("tool_name") != "Bash":
        return 0
    inp = payload.get("tool_input") or {}
    if not isinstance(inp, dict):
        return 0
    reason = refusal(str(inp.get("command", "")), payload.get("cwd") or str(Path.cwd()))
    if reason:
        print(f"execution-guard: {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
