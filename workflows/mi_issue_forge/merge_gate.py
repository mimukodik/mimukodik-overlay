"""The merge conditions of stage 2 (BER-980, spec 6): one pure function, and the texts of its result.

``merge_gate`` evaluates every condition from plain values and the ``Config``. It does no I/O, so shadow
mode (``AUTO_MERGE = False``, ``AUTO_MERGE_SHADOW = True``) and real mode run the very same code; the
only difference is that shadow mode does not evaluate the ``auto_merge`` condition. The result lists
one ``Condition`` per item in a fixed order, so the program can write every reason into its comment.

A condition that cannot be decided yet is *pending*, which is its own outcome and not a failure: a
GitHub Actions run of the head commit is still running, or GitHub has not computed ``mergeable``. While ``waited_seconds`` is
below ``cfg.ci_wait_max_seconds`` the caller writes nothing and asks again next round; after that the
same facts fail the condition ("still running after 60 min").

DECISION (BER-985 D-91, owner 2026-10-21 18:44 Budapest): the program's own merge queue updates a branch that is behind its
base before it merges. The review approved the commit it read, so the new head needs a witness: ``vouch_update`` decides,
from GitHub's own answers only, whether the new head adds nothing but what the base gained (see its docstring). A head
it cannot vouch for is treated like any moved head: a new review, never a merge.

This module does not import the review parser. ``review`` is any object with ``verdict``, ``risk``,
``risk_basis`` (the ``Risk basis`` lines), ``needs_person`` and ``needs_person_basis`` (the ``Needs a person`` line).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

from mi_issue_forge.config import Config
from mi_issue_forge.github import Compare, CompareFile, PrFile, PullRequest, WorkflowRun

RUN_PASSING = ("success", "neutral", "skipped")
CONDITION_NAMES = (
    "auto_merge",
    "human_only_repo",
    "rounds",
    "risk",
    "head_and_mergeable",
    "ci",
    "no_rollout",
    "no_forbidden_path",
    "size",
    # DECISION (BER-980 E19 redesign, user 2026-10-20) D-43: the pull request targets the repository's default
    # branch. Appended last (MF-10), so the position of MF-1..9 does not move.
    "base",
    # DECISION (BER-985, owner 2026-10-21 18:17 Budapest, D-81): the second classifier: a review whose Needs a person
    # subagent says yes never merges by itself. Appended last (MF-11), so MF-1..10 keep their places.
    "needs_person",
)
PENDING_MERGEABLE = "mergeable"
PENDING_CI = "ci"
# DECISION (BER-980 V13, user 2026-10-20; GitHub Actions runs instead of check runs: BER-980 option A, user
# 2026-10-20): a pull request whose head commit has no GitHub Actions run passes the ci condition with this
# reason (most berek pull requests legitimately have none: its 5 workflows are path-filtered). The review
# prompt then asks the reviewer to run the repository's checks itself.
CI_NONE_REASON = "no GitHub Actions runs for this change; checks run by the review"
# DECISION (BER-980 E19 redesign, user 2026-10-20) D-47: the ``rounds`` condition fails with the reason the caller
# gives in ``merge_gate(sent_back_reason=...)``: the pull request was sent back once, or it was sent back before the
# restart of the issue (the same pull request after a restart never merges by itself).
SENT_BACK_ONCE_REASON = "sent back once: no automatic merge"
SENT_BACK_BEFORE_RESTART_REASON = "this pull request was sent back before the restart"
# DECISION (BER-985, owner 2026-10-21, D-81): a review without a usable Needs a person value fails the condition (the
# gate fails safe). The reply parser makes a review without the line unreadable, so only a caller that is not the parser
# can get here.
NEEDS_PERSON_MISSING_REASON = "no Needs a person line in the review"

# A quoted diff line in the reviewer's "Risk basis": "- `<line>` (<file>) — <reason>" (spec 6.2).
_RISK_BASIS_LINE = re.compile(r"^- `[^`]+` \(.+\) — .+$")
# The same line with the quote and the file captured (BER-980 D-49). The file is the shortest text before ") — ".
_RISK_BASIS_PARTS = re.compile(r"^- `([^`]+)` \((.+?)\) — .+$")
# A Rollout heading of any level (berek-delivery SKILL.md: a PR with a Rollout section waits for a person).
_ROLLOUT_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+Rollout\b.*$", re.IGNORECASE)
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


class ReviewView(Protocol):
    """What the gate reads of the review reply; the real parser result of the prompts package fits."""

    @property
    def verdict(self) -> str: ...

    @property
    def risk(self) -> str: ...

    @property
    def risk_basis(self) -> Sequence[str]: ...

    @property
    def needs_person(self) -> str | None: ...

    @property
    def needs_person_basis(self) -> str | None: ...


@dataclass(frozen=True)
class Condition:
    name: str
    passed: bool
    reason: str
    evaluated: bool = True  # False only for ``auto_merge`` in shadow mode; it never counts


@dataclass(frozen=True)
class GateResult:
    conditions: tuple[Condition, ...]
    pending: str | None  # None, or PENDING_MERGEABLE / PENDING_CI: the first pending condition, in gate order
    would_merge: bool  # not pending and every evaluated condition passed
    # DECISION (BER-980 E19 redesign, user 2026-10-20) D-49: the quoted Risk basis lines that are not in the diff, as
    # "`<line>` (<file>)". The caller sends the review back on it (``auto_retry(..., "risk_quote")``) when this is the
    # only failed condition. A quote that cannot be checked (GitHub sent no patch for its file) is not listed: the
    # reviewer cannot fix that, so it only fails the ``risk`` condition.
    risk_quote_missing: tuple[str, ...] = ()
    # DECISION (BER-985, owner 2026-10-21, D-64, D-49): the failures Pixi can fix, in the order the caller sends them back:
    # ``risk_quote`` (the Risk basis quotes lines that are not in the diff), ``risk_quote_none`` (it quotes no diff line),
    # ``conflict`` (the pull request has a merge conflict and nothing else is wrong with its head) and ``ci_red`` (a
    # workflow run of the head ended without success). A draft, a moved head, a closed or merged pull request, a timeout
    # of CI and everything else are a person's. The names a condition may take back with it are in ``exec_logic``.
    pixi_fixable: tuple[str, ...] = ()
    # Conditions that failed only because nothing was waited for: a CI that still runs under a lone merge conflict (the
    # conflict is decided, so CI is not waited for, and a conflict fix must not wait for a CI that cannot settle).
    neutral: tuple[str, ...] = ()
    risk_quote_none: bool = False  # Risk: LOW with no quoted diff line at all (D-49)

    def condition(self, name: str) -> Condition:
        return next(c for c in self.conditions if c.name == name)

    @property
    def failed(self) -> tuple[Condition, ...]:
        return tuple(c for c in self.conditions if c.evaluated and not c.passed)


# --- path matching ----------------------------------------------------------------------------


@lru_cache(maxsize=256)
def _pattern_regex(pattern: str) -> re.Pattern[str]:
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")  # zero or more whole directories
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")  # at the end: everything below
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")  # stays within one path segment
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out))


def path_matches(pattern: str, path: str) -> bool:
    """Glob match of a repository path. ``**/`` is zero or more directories, a trailing ``**`` is
    everything below, ``*`` stays in one segment, and the match is case-sensitive. It does not use
    ``PurePath.full_match`` (Python 3.13), so the result does not depend on the Python version."""
    return _pattern_regex(pattern).fullmatch(path) is not None


def forbidden_match(paths: Sequence[str], patterns: Sequence[str]) -> list[tuple[str, str]]:
    """Every (path, pattern) pair that matches, the first pattern per path."""
    found = []
    for path in paths:
        pattern = next((p for p in patterns if path_matches(p, path)), None)
        if pattern is not None:
            found.append((path, pattern))
    return found


def has_rollout_heading(body: str) -> bool:
    """A ``Rollout`` heading outside code fences, at any level."""
    fence: str | None = None
    for line in body.splitlines():
        opened = _FENCE.match(line)
        if opened:
            marker = opened.group(1)
            if fence is None:
                fence = marker[0]
            elif marker[0] == fence and line.strip().strip(fence) == "":
                fence = None
            continue
        if fence is None and _ROLLOUT_HEADING.match(line):
            return True
    return False


# --- the gate ---------------------------------------------------------------------------------


def _short(sha: str) -> str:
    return sha[:7]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _minutes(seconds: float) -> int:
    return int(seconds // 60)


def _limit_minutes(cfg: Config) -> int:
    return int(cfg.ci_wait_max_seconds // 60)


def _risk_basis_lines(raw: Sequence[str]) -> list[str]:
    lines = []
    for line in raw:
        text = line.strip()
        lines.append(text if text.startswith("- ") else f"- {text}")
    return lines


def _auto_merge(cfg: Config, shadow: bool) -> Condition:
    if shadow:
        return Condition("auto_merge", True, "not evaluated (shadow mode)", evaluated=False)
    return Condition("auto_merge", cfg.auto_merge is True, f"AUTO_MERGE is {cfg.auto_merge is True}")


def _human_only(repo_name: str, cfg: Config) -> Condition:
    if repo_name in cfg.human_only_repos:
        return Condition("human_only_repo", False, f"{repo_name} is in HUMAN_ONLY_REPOS")
    return Condition("human_only_repo", True, f"{repo_name} is not in HUMAN_ONLY_REPOS")


def _rounds(rounds_used: int, sent_back: bool, sent_back_reason: str | None, cfg: Config) -> Condition:
    # D-47: the caller's reason (per pull request) wins; the bool alone keeps the older "sent back once" reason.
    if sent_back_reason is not None:
        return Condition("rounds", False, sent_back_reason)
    if sent_back:
        return Condition("rounds", False, SENT_BACK_ONCE_REASON)
    if rounds_used > cfg.max_rounds:
        return Condition("rounds", False, f"{_plural(rounds_used, 'fix round')} used (limit {cfg.max_rounds})")
    return Condition(
        "rounds", True, f"approved after {_plural(rounds_used, 'fix round')} (limit {cfg.max_rounds}), not sent back"
    )


def _squash(text: str) -> str:
    return " ".join(text.split())


def _diff_lines(patch: str) -> list[str]:
    """The lines of a file's patch, each with and without its +/-/space marker, whitespace squashed to one space."""
    found = []
    for line in patch.splitlines():
        if line.startswith(("@@", "\\")):  # a hunk header or "\ No newline at end of file" is no diff line
            continue
        found.append(_squash(line))
        found.append(_squash(line[1:]))
    return found


def _risk_quotes(review: ReviewView, files: Sequence[PrFile]) -> tuple[list[str], list[str]]:
    """BER-980 D-49: (quotes that are not in the diff, files whose patch GitHub did not send).

    A quote is in the diff when its text, whitespace squashed, is part of a line of the named file's patch, with or
    without the +/-/space marker. A line of the Risk basis that is not in the quote form is not checked here."""
    patches = {item.filename: item.patch for item in files}
    missing: list[str] = []
    unreadable: list[str] = []
    for line in _risk_basis_lines(review.risk_basis):
        parts = _RISK_BASIS_PARTS.match(line)
        if parts is None:
            continue
        quote, name = parts.group(1), parts.group(2)
        patch = patches.get(name)
        if name in patches and patch is None:
            if name not in unreadable:
                unreadable.append(name)
            continue
        needle = _squash(quote)
        if patch is None or not any(needle in text for text in _diff_lines(patch)):
            entry = f"`{quote}` ({name})"
            if entry not in missing:
                missing.append(entry)
    return missing, unreadable


def _risk(review: ReviewView, files: Sequence[PrFile]) -> tuple[Condition, tuple[str, ...], bool]:
    """The condition, the quotes that are not in the diff, and whether Risk is LOW with no quoted diff line at all."""
    if review.risk != "LOW":
        return Condition("risk", False, f"Risk: {review.risk}"), (), False
    quoted = sum(1 for line in _risk_basis_lines(review.risk_basis) if _RISK_BASIS_LINE.match(line))
    if quoted == 0:
        return Condition("risk", False, "Risk: LOW, but no quoted diff line in Risk basis"), (), True
    missing, unreadable = _risk_quotes(review, files)
    if missing or unreadable:
        problems = []
        if missing:
            problems.append(f"{_plural(len(missing), 'quoted line')} not in the diff: {', '.join(missing)}")
        problems.extend(f"cannot check the quote: GitHub sends no patch for {name}" for name in unreadable)
        return Condition("risk", False, "Risk: LOW, but " + "; ".join(problems)), tuple(missing), False
    return Condition("risk", True, f"Risk: LOW, {_plural(quoted, 'quoted diff line')}"), (), False


def _base(pr: PullRequest, default_branch: str | None) -> Condition:
    """D-43: the pull request's base is the repository's default branch; unknown default branch fails."""
    if default_branch is None:
        return Condition("base", False, "the repository's default branch could not be read")
    if pr.base_ref != default_branch:
        return Condition("base", False, f"base {pr.base_ref} is not the default branch {default_branch}")
    return Condition("base", True, f"base {pr.base_ref} is the default branch")


def _needs_person(review: ReviewView) -> Condition:
    """D-81 (MF-11): the second classifier. ``no`` passes, ``yes`` fails, and so does anything else (fail safe). The quote
    is shown as the reviewer wrote it; it is not checked against the diff: the condition can only escalate."""
    value = getattr(review, "needs_person", None)
    basis = getattr(review, "needs_person_basis", None) or ""
    if value == "no":
        return Condition("needs_person", True, f"Needs a person: no — {basis}")
    if value == "yes":
        return Condition("needs_person", False, f"Needs a person: yes — {basis}")
    return Condition("needs_person", False, NEEDS_PERSON_MISSING_REASON)


# --- the update check (BER-985 D-91) ----------------------------------------------------------

# why ``vouch_update`` could not vouch; the texts (``VOUCH_WHY``) are in en and hu below
VOUCH_OK = "ok"
VOUCH_NOT_A_MERGE = "not_a_merge"
VOUCH_BASE_PARENT_NOT_ON_BASE = "base_parent_not_on_base"
VOUCH_REVIEWED_NOT_IN_HEAD = "reviewed_not_in_head"
VOUCH_LIST_CUT = "list_cut"
VOUCH_OVERLAP = "overlap"
VOUCH_EXTRA_CHANGE = "extra_change"


@dataclass(frozen=True)
class Vouch:
    """The answer of ``vouch_update``. ``ok`` is True only when the new head ``head`` adds nothing over the reviewed
    commit ``reviewed`` but what the base gained; ``why`` is ``ok`` or the first reason it failed, ``file`` the first path
    that shows it (overlap, extra_change), ``base_parent`` the second parent (the base commit that was merged in)."""

    reviewed: str
    head: str
    base_parent: str | None
    ok: bool
    why: str
    file: str | None = None


def _names(f: CompareFile) -> tuple[str, ...]:
    return (f.filename,) if f.previous_filename is None else (f.filename, f.previous_filename)


def _key(f: CompareFile) -> tuple[str, str | None, str, str | None]:
    """What a comparison says of one file: the path, the old path of a rename, the status and the blob sha (GitHub computes
    it from the bytes). A removed file has no bytes, so its sha is not compared."""
    return (f.filename, f.previous_filename, f.status, None if f.status == "removed" else f.sha)


def _incomplete(compare: Compare) -> bool:
    """A list that is cut short, or an entry that has bytes but no blob sha: nothing can be shown from it."""
    return compare.truncated or any(f.status != "removed" and not f.sha for f in compare.files)


def reviewed_in_head(added: Compare | None, reviewed: str) -> bool:
    """``added`` is ``compare reviewed...head``: the reviewed commit is in the history of the head when it is the merge base
    and the head is not behind it. The caller reads the next comparisons only when this holds."""
    return added is not None and added.merge_base == reviewed and added.behind_by == 0


def vouch_update(
    *,
    reviewed: str,
    head: str,
    parents: Sequence[str],
    base_parent_on_base: bool | None,
    added: Compare | None,
    gained: Compare | None,
    own: Compare | None,
) -> Vouch:
    """Can the program vouch for ``head``, the pull request's head after GitHub's ``update-branch``, as the reviewed commit
    ``reviewed`` with the base merged in? Pure: the caller reads the answers, this decides. ``None`` is a read that was not
    made because an earlier check had failed.

    The pull request's own token can push any commit with any parents, author, date or signature, so none of those is
    proof. What it cannot change is what GitHub computes from the content: a blob sha is the hash of the file's bytes,
    and a comparison is computed from the trees. ``ok`` needs all of these:

    - ``parents``: two, and the second (``B``) is in the history of the pull request's own base branch
      (``base_parent_on_base``, read by ``compare B...base``);
    - ``added`` (``compare reviewed...head``): the reviewed commit is in the history of ``head`` (its merge base is the
      reviewed commit, and ``head`` is not behind it);
    - no list is cut short, and every entry that has bytes has a blob sha;
    - ``gained`` (``compare reviewed...B``, three dots: from the merge base ``M`` of the two to ``B``) is what the base
      gained, and ``own`` (``compare B...reviewed``: ``M`` to the reviewed commit) is what the pull request changed. No path
      of ``gained`` (or the old path of a rename) is in ``own``: a file both sides touched is never vouched for, even if git
      merged it cleanly;
    - ``added`` and ``gained`` hold exactly the same entries (path, old path, status, blob sha): every byte ``head``
      differs from the reviewed commit in is already in ``B`` at the same path, and nothing else differs.

    So an evil merge with the right parents fails: an extra edit (another blob or another file), a part of the base left out,
    a reviewed change reverted, or the base's version written over the pull request's file. When nothing can be shown the
    answer is not ``ok``; the caller then reviews again. Residual: a file mode change is not in a blob sha; and a push to the
    base branch itself goes around every gate (the token's rights stop that, BER-986)."""

    def no(why: str, file: str | None = None, base: str | None = None) -> Vouch:
        return Vouch(reviewed, head, base, False, why, file)

    if len(parents) != 2:
        return no(VOUCH_NOT_A_MERGE)
    base_parent = parents[1]
    if base_parent_on_base is not True:
        return no(VOUCH_BASE_PARENT_NOT_ON_BASE, base=base_parent)
    if added is None or not reviewed_in_head(added, reviewed):
        return no(VOUCH_REVIEWED_NOT_IN_HEAD, base=base_parent)
    if gained is None or own is None:
        raise ValueError("the update check needs the base's gain and the pull request's own change")
    if _incomplete(added) or _incomplete(gained) or _incomplete(own):
        return no(VOUCH_LIST_CUT, base=base_parent)
    mine = {name for f in own.files for name in _names(f)}
    for f in gained.files:
        clash = next((name for name in _names(f) if name in mine), None)
        if clash is not None:
            return no(VOUCH_OVERLAP, clash, base_parent)
    extra = [f for f in added.files if _key(f) not in {_key(g) for g in gained.files}]
    left_out = [g for g in gained.files if _key(g) not in {_key(f) for f in added.files}]
    if extra or left_out:
        return no(VOUCH_EXTRA_CHANGE, (extra or left_out)[0].filename, base_parent)
    return Vouch(reviewed, head, base_parent, True, VOUCH_OK)


def _vouched(pr: PullRequest, review_head_sha: str, vouch: Vouch | None) -> bool:
    """BER-985 D-91: ``vouch`` says the pull request's head now is the reviewed commit with the base merged in."""
    return (
        vouch is not None
        and vouch.ok
        and vouch.reviewed == review_head_sha
        and vouch.head == pr.head_sha
        and pr.head_sha != review_head_sha
    )


def _head_and_mergeable(
    pr: PullRequest, review_head_sha: str, vouch: Vouch | None = None
) -> tuple[Condition, bool, bool, bool]:
    """The condition, whether it is pending (``mergeable`` unknown), whether it failed for good, and whether the only
    problem is a merge conflict (a draft, a moved head, a closed or merged pull request are never that: D-64).
    BER-985 D-91: a head the program vouches for (``vouch``, ``vouch_update``) counts as the reviewed one."""
    vouched = _vouched(pr, review_head_sha, vouch)
    problems = []
    if pr.head_sha != review_head_sha and not vouched:
        problems.append(f"head {_short(pr.head_sha)} is not the reviewed {_short(review_head_sha)}")
    if pr.merged:
        problems.append("the pull request is already merged")
    elif pr.state != "open":
        problems.append(f"the pull request is {pr.state}")
    if pr.draft:
        problems.append("the pull request is a draft")
    if problems:
        return Condition("head_and_mergeable", False, "; ".join(problems)), False, True, False
    if pr.mergeable is True:
        if vouched:
            assert vouch is not None and vouch.base_parent is not None
            reason = (
                f"head {_short(pr.head_sha)} is the reviewed {_short(review_head_sha)} with {pr.base_ref} merged in at "
                f"{_short(vouch.base_parent)} (update-branch; it adds only what {pr.base_ref} gained)"
            )
        else:
            reason = f"head {_short(pr.head_sha)} is the reviewed commit; open, not draft, mergeable"
        return Condition("head_and_mergeable", True, reason), False, False, False
    if pr.mergeable is False:
        state = f" (mergeable_state: {pr.mergeable_state})" if pr.mergeable_state else ""
        return Condition("head_and_mergeable", False, f"not mergeable{state}"), False, True, True
    return Condition("head_and_mergeable", False, "mergeable is not computed yet"), True, False, False


def newest_per_workflow(runs: Sequence[WorkflowRun]) -> tuple[list[WorkflowRun], int]:
    """The newest run of each workflow, in the order GitHub listed them, and how many older runs were dropped.

    One workflow can have several runs on one commit (another event, a label that re-triggers it). Only
    the newest counts, so an older failure never blocks a newer success and a failure of the newest run
    is never hidden; this is what the check-runs endpoint's default ``filter=latest`` did per check name.
    A re-run attempt is one list entry already (the latest attempt), so it needs no handling here.
    The key is the workflow (its id, else its path, else its name), not the event. "Newest" is the latest
    ``started_at`` (``run_started_at``, moved to the start of the latest re-run attempt), then ``run_number``,
    then the run id. A run id seen twice (a run added between two page fetches shifts the pages) counts once.
    Accepted: a newer run of the same workflow (skipped, or another event running other jobs, e.g. agent-native's
    plan-preview deploy / teardown, one workflow file) hides an older failure of that workflow.
    """
    seen: set[int] = set()
    unique: list[WorkflowRun] = []
    for run in runs:
        if run.run_id > 0 and run.run_id in seen:  # id 0 = the answer carried no id: nothing to match on
            continue
        seen.add(run.run_id)
        unique.append(run)
    runs = unique

    def key(run: WorkflowRun) -> tuple[str, int | str]:
        if run.workflow_id is not None:
            return ("id", run.workflow_id)
        if run.path:
            return ("path", run.path)
        return ("name", run.name)

    def rank(run: WorkflowRun) -> tuple[str, int, int]:
        return (run.started_at, run.run_number, run.run_id)

    best: dict[tuple[str, int | str], WorkflowRun] = {}
    for run in runs:
        current = best.get(key(run))
        if current is None or rank(run) > rank(current):
            best[key(run)] = run
    kept = [run for run in runs if best[key(run)] is run]
    return kept, len(runs) - len(kept)


def _ci(
    runs: Sequence[WorkflowRun], head_sha: str, waited: float, cfg: Config, settled: bool
) -> tuple[Condition, bool, bool]:
    """The condition, whether it is pending, and whether it is red (a run ended without success: D-64). ``settled`` is
    False when the head condition already failed for good: waiting for CI would not change the answer, so a running
    run then simply is not success."""
    sha = _short(head_sha)
    runs, older = newest_per_workflow(runs)
    if not runs:
        return Condition("ci", True, CI_NONE_REASON), False, False
    noun = "GitHub Actions run"
    running = [c for c in runs if c.status != "completed"]
    bad = [c for c in runs if c.status == "completed" and c.conclusion not in RUN_PASSING]
    if bad:
        shown = ", ".join(f"{c.name}: {c.conclusion}" for c in bad[:5])
        more = f" (+{len(bad) - 5} more)" if len(bad) > 5 else ""
        return Condition("ci", False, shown + more), False, True
    if running:
        names = ", ".join(c.name for c in running[:5]) + (f" (+{len(running) - 5} more)" if len(running) > 5 else "")
        if not settled:
            return Condition("ci", False, f"{len(running)} of {_plural(len(runs), noun)} still running: {names}"), False, False
        if waited < cfg.ci_wait_max_seconds:
            reason = (
                f"{len(running)} of {_plural(len(runs), noun)} on {sha} still running: {names} "
                f"(waited {_minutes(waited)} of {_limit_minutes(cfg)} min)"
            )
            return Condition("ci", False, reason), True, False
        return Condition("ci", False, f"still running after {_limit_minutes(cfg)} min"), False, False
    suffix = f" ({_plural(older, 'older run')} of the same workflows not counted)" if older else ""
    return Condition("ci", True, f"{_plural(len(runs), noun)} on {sha}, all success, neutral or skipped{suffix}"), False, False


def _no_rollout(pr: PullRequest) -> Condition:
    if has_rollout_heading(pr.body):
        return Condition("no_rollout", False, "the description has a Rollout section")
    return Condition("no_rollout", True, "no Rollout section in the description")


def _no_forbidden(pr: PullRequest, files: Sequence[PrFile], cfg: Config) -> Condition:
    if len(files) != pr.changed_files:
        # GitHub lists at most 3000 files, and a push between the two reads changes the count; a gate must
        # not decide on a partial list.
        return Condition("no_forbidden_path", False, f"file list incomplete: {len(files)} of {pr.changed_files}")
    paths = []
    for item in files:
        paths.append(item.filename)
        if item.previous_filename:
            paths.append(item.previous_filename)
    hits = forbidden_match(paths, cfg.forbidden_paths)
    if hits:
        path, pattern = hits[0]
        more = f" (+{len(hits) - 1} more)" if len(hits) > 1 else ""
        return Condition("no_forbidden_path", False, f"{path} matches {pattern}{more}")
    return Condition("no_forbidden_path", True, f"none of {_plural(len(files), 'file')} matches")


def ci_state(runs: Sequence[WorkflowRun]) -> str:
    """The GitHub Actions runs of a head commit, as the gate reads them: ``none`` (no run), ``red`` (the newest run of a
    workflow ended without success), ``running`` (the rest are not all done), or ``green``."""
    kept, _ = newest_per_workflow(runs)
    if not kept:
        return "none"
    if any(r.status == "completed" and r.conclusion not in RUN_PASSING for r in kept):
        return "red"
    if any(r.status != "completed" for r in kept):
        return "running"
    return "green"


def _matches_any(path: str, patterns: Sequence[str]) -> bool:
    return any(path_matches(pattern, path) for pattern in patterns)


def _not_counted(filename: str, previous: str | None, patterns: Sequence[str]) -> bool:
    """A test file: its path matches, and, for a rename, so does the old path (a product file moved into a
    test folder still counts)."""
    return _matches_any(filename, patterns) and (previous is None or _matches_any(previous, patterns))


TRANSLATION_NOTE = "translation-only: Pixi said yes, the review confirmed, CI green"


def _size(
    pr: PullRequest,
    files: Sequence[PrFile],
    cfg: Config,
    translation_claimed: bool = False,
    runs: Sequence[WorkflowRun] = (),
) -> Condition:
    """The ``size`` condition alone; ``_size_wait`` also says whether it waits for CI."""
    return _size_wait(pr, files, cfg, translation_claimed, runs)[0]


def _size_wait(
    pr: PullRequest,
    files: Sequence[PrFile],
    cfg: Config,
    translation_claimed: bool = False,
    runs: Sequence[WorkflowRun] = (),
) -> tuple[Condition, bool]:
    """D-75 (MF-9): the lines of the product files and the number of all files against the limits.

    Test files (``cfg.test_paths``) do not count as lines; every file counts as a file. The lines not to count are read
    from the file list, so a list that is not complete cannot be counted. D-76: a pull request that Pixi and the review
    both called translation-only, with a green CI on the head, gets the translation limits. They are named in the reason
    (and applied) only when the normal limits would not hold, so the reason of an ordinary pull request never changes.

    The second value is True when only a CI that is still running keeps the translation limits from applying: the pull
    request would fit them, so ``size`` is pending like CI (the gate waits) and not decided."""
    if len(files) != pr.changed_files:
        # the number of files is the pull request's own, so it is still checked; the lines cannot be counted without the list
        too_many = [f"{pr.changed_files} files (limit {cfg.auto_merge_max_files})"] if pr.changed_files > cfg.auto_merge_max_files else []
        incomplete = f"cannot count lines: file list incomplete: {len(files)} of {pr.changed_files}"
        return Condition("size", False, "; ".join([*too_many, incomplete])), False
    patterns = cfg.test_paths
    skipped = sum(
        item.additions + item.deletions for item in files if _not_counted(item.filename, item.previous_filename, patterns)
    )
    lines = max(0, pr.additions + pr.deletions - skipped)  # the pull request's own total, less what does not count
    count = pr.changed_files
    max_lines, max_files = cfg.auto_merge_max_lines, cfg.auto_merge_max_files
    applied = False
    waits = False
    refused = ""
    if translation_claimed and (lines > max_lines or count > max_files):
        state = ci_state(runs)
        if state == "green":
            max_lines, max_files = cfg.auto_merge_translation_max_lines, cfg.auto_merge_translation_max_files
            applied = True
        else:
            refused = f"translation-only not applied: CI is not green on {_short(pr.head_sha)}"
            # a running CI may still turn green: wait for it when the translation limits would hold
            waits = (
                state == "running"
                and lines <= cfg.auto_merge_translation_max_lines
                and count <= cfg.auto_merge_translation_max_files
            )
    inside = "".join(
        (f"; {skipped} test lines not counted" if skipped else "", f", {TRANSLATION_NOTE}" if applied else "")
    )
    over = []
    if lines > max_lines:
        over.append(f"{lines} lines (limit {max_lines}{inside})")
    if count > max_files:
        over.append(f"{count} files (limit {max_files})")
    if over:
        extra = []
        if lines <= max_lines and skipped:  # the count of skipped lines is shown once, with the lines when they are over
            extra.append(f"{skipped} test lines not counted")
        if refused:
            extra.append(refused)
        return Condition("size", False, "; ".join([*over, *extra])), waits
    return Condition("size", True, f"{lines} lines (limit {max_lines}{inside}), {count} files (limit {max_files})"), False


def merge_gate(
    *,
    pr: PullRequest,
    files: Sequence[PrFile],
    runs: Sequence[WorkflowRun],
    review: ReviewView,
    review_head_sha: str,
    rounds_used: int,
    sent_back: bool,
    repo_name: str,
    waited_seconds: float,
    cfg: Config,
    shadow: bool,
    default_branch: str | None = None,
    sent_back_reason: str | None = None,
    translation_claimed: bool = False,
    vouch: Vouch | None = None,
) -> GateResult:
    """Every merge condition, in the fixed order of ``CONDITION_NAMES``.

    ``waited_seconds`` is the time since the end of the review session. ``shadow`` skips the
    ``auto_merge`` condition and nothing else.

    BER-980 E19 redesign: ``default_branch`` (D-43) is the repository's default branch, None when it could not be
    read (the ``base`` condition then fails). ``sent_back_reason`` (D-47) is why this pull request may not merge
    automatically; when it is given the ``rounds`` condition fails with it, whatever ``sent_back`` says. The
    ``risk`` condition also compares the Risk basis quotes with the patches in ``files`` (D-49). BER-985 D-75, D-76:
    ``translation_claimed`` is True when Pixi said ``Translation-only: yes`` and the review confirmed it; the ``size``
    condition then uses the translation limits where CI on the head is green. The caller decides what a claim is; this
    function only applies it. BER-985 D-91: ``vouch`` is the answer of ``vouch_update`` for a head the program's own branch
    update made; an ``ok`` one for this head and this reviewed commit lets the head condition pass. It adds no condition.
    """
    head, mergeable_pending, head_failed, conflict_only = _head_and_mergeable(pr, review_head_sha, vouch)
    risk, risk_quote_missing, risk_quote_none = _risk(review, files)
    # The answer is decided as soon as one condition has failed for good (spec E8: no wait once it is
    # decided): then neither CI nor ``mergeable`` is waited for. Only the conditions that need no clock count.
    size, size_waits = _size_wait(pr, files, cfg, translation_claimed, runs)
    others = (
        _auto_merge(cfg, shadow),
        _human_only(repo_name, cfg),
        _rounds(rounds_used, sent_back, sent_back_reason, cfg),
        risk,
        _no_rollout(pr),
        _no_forbidden(pr, files, cfg),
        size,
        _base(pr, default_branch),
        _needs_person(review),
    )
    # a size that only waits for a running CI (translation limits) is not decided yet: it is pending like CI
    others_failed = any(c.evaluated and not c.passed and not (c is size and size_waits) for c in others)
    decided = head_failed or others_failed
    if decided:
        mergeable_pending = False
    if mergeable_pending and waited_seconds >= cfg.ci_wait_max_seconds:
        head = Condition("head_and_mergeable", False, f"mergeable still unknown after {_limit_minutes(cfg)} min")
        mergeable_pending = False
    elif mergeable_pending:  # (never when decided)
        head = Condition(
            "head_and_mergeable",
            False,
            f"mergeable is not computed yet (waited {_minutes(waited_seconds)} of {_limit_minutes(cfg)} min)",
        )
    ci, ci_pending, ci_red = _ci(runs, pr.head_sha, waited_seconds, cfg, settled=not decided)
    auto_merge, human_only, rounds, risk, no_rollout, no_forbidden, size, base, needs_person = others
    conditions = (auto_merge, human_only, rounds, risk, head, ci, no_rollout, no_forbidden, size, base, needs_person)
    pending = PENDING_MERGEABLE if mergeable_pending else PENDING_CI if ci_pending else None
    would_merge = pending is None and all(c.passed for c in conditions if c.evaluated)
    # D-64: under a lone merge conflict a CI that still runs is neutral (it was not waited for, so it must not hold back the
    # send-back of the conflict); a red CI is not.
    neutral = ("ci",) if conflict_only and not others_failed and not ci_red and not ci.passed else ()
    fixable = {
        "risk_quote": bool(risk_quote_missing),
        "risk_quote_none": risk_quote_none,
        "conflict": conflict_only,
        "ci_red": ci_red,
    }
    return GateResult(
        conditions=conditions,
        pending=pending,
        would_merge=would_merge,
        risk_quote_missing=risk_quote_missing,
        pixi_fixable=tuple(name for name, on in fixable.items() if on),
        neutral=neutral,
        risk_quote_none=risk_quote_none,
    )


# --- texts ------------------------------------------------------------------------------------
# The first line of the shadow comment is fixed English (spec 2.4); the rest follows ``LANGUAGE``.
# The condition reasons stay English in both languages: they carry names, numbers and paths.

SHADOW_FIRST_LINE = "mi-issue-forge: would have merged: {verdict}"
_TEXT: Mapping[str, Mapping[str, str]] = {
    "en": {
        "not_real": "Not a real merge: shadow mode, AUTO_MERGE is off.",
        "pull_request": "Pull request: {url}, commit {sha}, method: {method}",
        "conditions": "Conditions:",
        "behind": "Behind {base}: {count} (measured only; it does not change the verdict)",
        "behind_unknown": "Behind {base}: unknown (the comparison could not be read; it does not change the verdict)",
        "would_update": (
            "Would update the branch first: behind {base} by {count}; then merge after CI passes on the updated head "
            "(shadow mode: no update is made)."
        ),
        "pass": "pass",
        "fail": "fail",
        "not_evaluated": "not evaluated (shadow mode)",
        "non_blocking": "Non-blocking findings:",
        "none": "- None",
        "you_can": "What you can do:",
        "merge_yourself": "- merge the pull request yourself: next round I take pixi-awaiting-merge and pixi-execute off;",
        "send_back": (
            "- or send it back (once per issue), saying what you want: write a new comment on this issue "
            "(not a reply in Pixi's thread), then remove pixi-awaiting-merge last; "
            "I act 5 minutes after your last change;"
        ),
        "stop": "- or remove pixi-execute to stop execution.",
    },
    "hu": {
        "not_real": "Nem valódi merge: merge-jelzés (próbaidő), az AUTO_MERGE ki van kapcsolva.",
        "pull_request": "Pull request: {url}, commit {sha}, mód: {method}",
        "conditions": "Feltételek:",
        "behind": "Lemaradás a(z) {base} ághoz képest: {count} (csak mérés, az ítéletet nem változtatja)",
        "behind_unknown": (
            "Lemaradás a(z) {base} ághoz képest: ismeretlen (az összehasonlítás nem olvasható; az ítéletet nem változtatja)"
        ),
        "would_update": (
            "Előbb frissíteném az ágat: {count} a lemaradás a(z) {base} ághoz képest; utána a frissített headen zöld CI után "
            "merge-elnék (merge-jelzés: frissítés nem történik)."
        ),
        "pass": "teljesül",
        "fail": "nem teljesül",
        "not_evaluated": "nincs kiértékelve (merge-jelzés)",
        "non_blocking": "Nem blokkoló hibák:",
        "none": "- Nincs",
        "you_can": "Mit tehetsz:",
        "merge_yourself": (
            "- merge-eld magad a pull requestet: a következő körben leveszem a pixi-awaiting-merge és a pixi-execute címkét;"
        ),
        "send_back": (
            "- vagy küldd vissza (issue-nként egyszer), írd meg, mit kérsz: írj egy új kommentet az issue-ra "
            "(ne Pixi szálába válaszolj), és a végén vedd le a pixi-awaiting-merge címkét; "
            "5 perccel az utolsó változtatásod után lépek;"
        ),
        "stop": "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll.",
    },
}


def _texts(lang: str) -> Mapping[str, str]:
    return _TEXT.get(lang, _TEXT["en"])


# BER-985 D-91: why the program could not vouch for a head its own branch update made, for the comment that says the review
# runs again. ``{file}`` is the first path that shows it (as GitHub wrote it); ``{base}`` the pull request's base branch.
VOUCH_WHY: Mapping[str, Mapping[str, str]] = {
    "en": {
        VOUCH_NOT_A_MERGE: "the new head is not a merge commit with two parents",
        VOUCH_BASE_PARENT_NOT_ON_BASE: "its second parent is not a commit of {base}",
        VOUCH_REVIEWED_NOT_IN_HEAD: "the reviewed commit is not in its history",
        VOUCH_LIST_CUT: "GitHub listed too many files to compare (over 300)",
        VOUCH_OVERLAP: "the base and the pull request changed the same file: {file}",
        VOUCH_EXTRA_CHANGE: "it changes {file} differently from what {base} gained",
    },
    "hu": {
        VOUCH_NOT_A_MERGE: "az új head nem kétszülős merge-commit",
        VOUCH_BASE_PARENT_NOT_ON_BASE: "a második szülője nem a(z) {base} ág commitja",
        VOUCH_REVIEWED_NOT_IN_HEAD: "a review-zott commit nincs a történetében",
        VOUCH_LIST_CUT: "a GitHub túl sok fájlt listázott az összevetéshez (300 fölött)",
        VOUCH_OVERLAP: "az alapág és a pull request ugyanazt a fájlt módosította: {file}",
        VOUCH_EXTRA_CHANGE: "a(z) {file} fájlt másként módosítja, mint ahogy a(z) {base} ágon változott",
    },
}


def vouch_why_text(vouch: Vouch, base: str, lang: str = "en") -> str:
    """The reason a head could not be vouched for, in ``lang``; the path is shown in backticks."""
    table = VOUCH_WHY.get(lang, VOUCH_WHY["en"])
    file = f"`{vouch.file}`" if vouch.file else "?"
    return table[vouch.why].format(base=base, file=file)


def condition_line(c: Condition, lang: str = "en") -> str:
    """``- name: pass — reason``, ``- name: fail — reason``, or ``- name: not evaluated (shadow mode)``."""
    text = _texts(lang)
    if not c.evaluated:
        return f"- {c.name}: {text['not_evaluated']}"
    return f"- {c.name}: {text['pass'] if c.passed else text['fail']} — {c.reason}"


def condition_lines(result: GateResult, lang: str = "en") -> list[str]:
    return [condition_line(c, lang) for c in result.conditions]


def failed_summary(result: GateResult) -> str:
    """``name: reason`` of every failed condition, joined by ``; `` (the E8 comment of a real merge)."""
    return "; ".join(f"{c.name}: {c.reason}" for c in result.failed)


def shadow_comment(
    result: GateResult,
    *,
    pr: PullRequest,
    method: str,
    non_blocking: Sequence[str],
    lang: str = "en",
    behind_by: int | None = None,
) -> str:
    """The comment of a shadow evaluation, no trailing newline. ``non_blocking`` holds the finding lines. BER-985 D-84:
    ``behind_by`` is how many commits the pull request lacks from its base branch (None: unknown); it is a line of the
    comment and nothing else, it is no condition.

    DECISION (BER-980 E19 redesign, user 2026-10-20): a comment that puts pixi-awaiting-merge on carries the shared
    "What you can do" block like E8_NOT_MERGED: merge it, or send it back with a new comment first and the label
    removal last (the program acts 5 minutes after the last change), or stop (D-37, D-39, D-45)."""
    if result.pending is not None:
        raise ValueError("a pending gate has no verdict yet")
    text = _texts(lang)
    lines = [
        SHADOW_FIRST_LINE.format(verdict="yes" if result.would_merge else "no"),
        text["not_real"],
        text["pull_request"].format(url=pr.html_url, sha=_short(pr.head_sha), method=method),
        _behind_line(text, lang, pr.base_ref, behind_by, result.would_merge),
        text["conditions"],
        *condition_lines(result, lang),
        text["non_blocking"],
        *(list(non_blocking) or [text["none"]]),
        "",
        text["you_can"],
        text["merge_yourself"],
        text["send_back"],
        text["stop"],
    ]
    return "\n".join(lines)


def _behind_line(
    text: Mapping[str, str], lang: str, base: str, behind_by: int | None, would_merge: bool = False
) -> str:
    """D-84: "Behind main: 3 commits (...)", or "unknown" when the comparison could not be read. BER-985 D-91: on a yes
    verdict with a branch that is behind, the line says what real mode would do first (update the branch); nothing is
    done in shadow mode."""
    if behind_by is None:
        return text["behind_unknown"].format(base=base)
    count = f"{behind_by} commit" if lang == "hu" else _plural(behind_by, "commit")
    if would_merge and behind_by > 0:
        return text["would_update"].format(base=base, count=count)
    return text["behind"].format(base=base, count=count)


def would_merge_log_fields(
    result: GateResult, *, issue: str, pr: PullRequest, method: str, behind_by: int | None = None
) -> dict[str, Any]:
    """Fields of the ``mi_issue_forge_would_merge`` line (spec 2.4): no text, no body, only identifiers. BER-985 D-84:
    ``behind_by`` (commits behind the base branch, None when unknown) is a number, not text. BER-985 D-91:
    ``would_update`` is whether real mode would update the branch first (None when ``behind_by`` is unknown)."""
    return {
        "issue": issue,
        "repo": pr.repo,
        "pr": pr.number,
        "head_sha": pr.head_sha,
        "would": result.would_merge,
        "failed": [c.name for c in result.failed],
        "method": method,
        "behind_by": behind_by,
        "would_update": (result.would_merge and behind_by > 0) if behind_by is not None else None,
    }
