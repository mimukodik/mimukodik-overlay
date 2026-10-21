"""The stage-2 merge gate (BER-980, spec 6): one test per condition, pending, shadow mode, the one merge call."""

from __future__ import annotations

import ast
import asyncio
import dataclasses
import json
from pathlib import Path

import pytest
from _mi_issue_forge_fakes import make_cfg
from _mi_issue_forge_github_fakes import (
    FakeGitHub,
    FakeReview,
    GhStore,
    GhWireTransport,
    derive,
    parse_file_with_patch,
)

import mi_issue_forge.merge_gate as mg
from mi_issue_forge.github import Compare, CompareFile, GitHubClient, PrFile, parse_pull, parse_workflow_run
from mi_issue_forge.merge_gate import (
    CONDITION_NAMES,
    PENDING_CI,
    PENDING_MERGEABLE,
    forbidden_match,
    has_rollout_heading,
    merge_gate,
    path_matches,
)

PACKAGE_DIR = Path(mg.__file__).resolve().parent
REAL_CFG = make_cfg(auto_merge=True)  # AUTO_MERGE on: real mode
SHADOW_CFG = make_cfg()  # as shipped: AUTO_MERGE False, shadow True
# D-49: the Risk basis of the happy case quotes lines that are in the patches of the clean files fixture.
GOOD_BASIS = (
    "- `id: 0015-halloween-preview-campaign` (backend/services/commerce/src/main/resources/seed/"
    "0015-halloween-preview-campaign.yaml) — a seed entry, no behaviour",
    '- `"enabled": true,` (data/catalog/catalog.json) — catalogue data only',
)
HAPPY = {
    "pr": "s2_derived_pr_open_ready.json",
    "files": "s2_derived_files_clean.json",
    "runs": "s2_gh_runs_mibolt424.json",
}


def good_review(**kwargs):
    """A review whose Risk basis quotes lines that are really in the happy-case patches (D-49)."""
    return FakeReview(risk_basis=kwargs.pop("risk_basis", GOOD_BASIS), **kwargs)


def call(coro):
    return asyncio.run(coro)


def evaluate(
    pr="s2_derived_pr_open_ready.json",
    files="s2_derived_files_clean.json",
    runs="s2_gh_runs_mibolt424.json",
    *,
    repo="mi-bolt",
    review=None,
    review_head=None,
    rounds_used=0,
    sent_back=False,
    sent_back_reason=None,
    default_branch="main",
    waited=0.0,
    shadow=False,
    cfg=REAL_CFG,
    pr_patch=None,
    translation_claimed=False,
    vouch=None,
):
    """Run the gate on fixture names. The review head defaults to the PR head (the happy case)."""
    pr_obj = parse_pull(repo, derive(pr))
    if pr_patch:
        pr_obj = dataclasses.replace(pr_obj, **pr_patch)
    file_list = [parse_file_with_patch(f) for f in derive(files)] if isinstance(files, str) else files
    run_list = [parse_workflow_run(c) for c in derive(runs)["workflow_runs"]] if isinstance(runs, str) else runs
    return merge_gate(
        pr=pr_obj,
        files=file_list,
        runs=run_list,
        review=review or good_review(),
        review_head_sha=review_head or pr_obj.head_sha,
        rounds_used=rounds_used,
        sent_back=sent_back,
        repo_name=repo,
        waited_seconds=waited,
        cfg=cfg,
        shadow=shadow,
        default_branch=default_branch,
        sent_back_reason=sent_back_reason,
        translation_claimed=translation_claimed,
        vouch=vouch,
    )


def passed(result, name):
    return result.condition(name).passed


# --- shape ----------------------------------------------------------------------------------------


@pytest.mark.rule("E8", "E7")
def test_all_pass_would_merge() -> None:
    result = evaluate()
    assert [c.name for c in result.conditions] == list(CONDITION_NAMES)
    assert all(c.passed and c.evaluated for c in result.conditions)
    assert result.pending is None and result.would_merge is True and result.failed == ()


@pytest.mark.rule("MF-1", "MF-2", "MF-3", "MF-4", "MF-5", "MF-6", "D-25", "MF-7", "MF-8", "MF-9", "MF-10", "D-43", "MF-11", "D-81")
def test_the_eleven_conditions_in_the_fixed_order() -> None:
    assert CONDITION_NAMES == (
        "auto_merge",
        "human_only_repo",
        "rounds",
        "risk",
        "head_and_mergeable",
        "ci",
        "no_rollout",
        "no_forbidden_path",
        "size",
        "base",
        "needs_person",
    )


@pytest.mark.rule("E8", "E7")
def test_every_condition_is_reported_even_when_the_first_fails() -> None:
    result = evaluate(cfg=make_cfg(auto_merge=False), review=FakeReview(risk="HIGH"), sent_back=True)
    assert len(result.conditions) == 11
    assert [c.name for c in result.failed] == ["auto_merge", "rounds", "risk"]
    assert result.would_merge is False


@pytest.mark.no_rule("the merge gate is pure (no I/O)")
def test_the_gate_is_pure() -> None:
    tree = ast.parse((PACKAGE_DIR / "merge_gate.py").read_text(encoding="utf-8"))
    imported = {
        alias.name.split(".")[0] if isinstance(n, ast.Import) else n.module
        for n in ast.walk(tree)
        if isinstance(n, (ast.Import, ast.ImportFrom))
        for alias in getattr(n, "names", [])
    }
    assert not imported & {"os", "urllib", "socket", "asyncio", "time", "datetime", "mi_issue_forge.clients"}
    text = (PACKAGE_DIR / "merge_gate.py").read_text(encoding="utf-8")
    assert "merge_pull" not in text and "GitHubClient" not in text and "print(" not in text
    assert evaluate() == evaluate()  # same values, same answer


# --- 1 auto_merge ---------------------------------------------------------------------------------


@pytest.mark.rule("MF-1", "D-4")
def test_auto_merge_false_fails_in_real_mode() -> None:
    result = evaluate(cfg=make_cfg(auto_merge=False), shadow=False)
    c = result.condition("auto_merge")
    assert (c.passed, c.evaluated, c.reason) == (False, True, "AUTO_MERGE is False")
    assert result.would_merge is False
    assert evaluate(cfg=make_cfg(auto_merge=True)).condition("auto_merge").reason == "AUTO_MERGE is True"


@pytest.mark.rule("MF-1", "D-4")
def test_auto_merge_not_evaluated_in_shadow() -> None:
    result = evaluate(cfg=SHADOW_CFG, shadow=True)
    c = result.condition("auto_merge")
    assert (c.passed, c.evaluated, c.reason) == (True, False, "not evaluated (shadow mode)")
    assert result.would_merge is True and result.failed == ()
    # it does not hide a real failure
    assert evaluate(cfg=SHADOW_CFG, shadow=True, review=FakeReview(risk="HIGH")).would_merge is False


# --- 2 human_only_repo ----------------------------------------------------------------------------


@pytest.mark.rule("MF-2")
def test_human_only_repo() -> None:
    cfg = make_cfg(auto_merge=True, human_only_repos=frozenset({"mi-bolt"}))
    result = evaluate(cfg=cfg)
    assert (passed(result, "human_only_repo"), result.condition("human_only_repo").reason) == (
        False,
        "mi-bolt is in HUMAN_ONLY_REPOS",
    )
    assert result.would_merge is False
    ok = evaluate()
    assert ok.condition("human_only_repo").reason == "mi-bolt is not in HUMAN_ONLY_REPOS"
    assert passed(evaluate(repo="berek"), "human_only_repo")  # another repository is not affected
    assert passed(evaluate(cfg=cfg, repo="berek"), "human_only_repo")


# --- 3 rounds -------------------------------------------------------------------------------------


@pytest.mark.rule("MF-3", "D-13")
def test_rounds_pass_up_to_the_limit() -> None:
    for used in (0, 1, 3):
        assert passed(evaluate(rounds_used=used), "rounds"), used
    assert evaluate(rounds_used=1).condition("rounds").reason == "approved after 1 fix round (limit 3), not sent back"
    assert evaluate(rounds_used=3).condition("rounds").reason == "approved after 3 fix rounds (limit 3), not sent back"


@pytest.mark.rule("MF-3", "D-13")
def test_rounds_sent_back() -> None:
    result = evaluate(sent_back=True, rounds_used=0)
    assert not passed(result, "rounds") and result.condition("rounds").reason == "sent back once: no automatic merge"
    assert result.would_merge is False


@pytest.mark.rule("MF-3", "D-13")
def test_rounds_over_max() -> None:
    result = evaluate(rounds_used=4)
    assert not passed(result, "rounds")
    assert result.condition("rounds").reason == "4 fix rounds used (limit 3)"
    assert not passed(evaluate(rounds_used=3, cfg=make_cfg(auto_merge=True, max_rounds=2)), "rounds")  # the limit is the Config's


# --- 4 risk ---------------------------------------------------------------------------------------


@pytest.mark.rule("MF-4", "D-11")
def test_risk_low_with_quoted_lines_passes() -> None:
    result = evaluate()
    assert result.condition("risk").reason == "Risk: LOW, 2 quoted diff lines"
    one = FakeReview(risk_basis=('- `"enabled": true,` (data/catalog/catalog.json) — trivial',))
    assert evaluate(review=one).condition("risk").reason == "Risk: LOW, 1 quoted diff line"


@pytest.mark.rule("MF-4", "D-11")
def test_risk_high() -> None:
    result = evaluate(review=FakeReview(risk="HIGH"))
    assert (passed(result, "risk"), result.condition("risk").reason) == (False, "Risk: HIGH")


@pytest.mark.rule("MF-4", "D-11")
def test_risk_basis_without_quote() -> None:
    for basis in (
        (),
        ("- looks fine",),
        ("- `` (a.py) — empty quote",),
        ("- `x` — no file",),
        ("- `x` (a.py)",),
    ):
        result = evaluate(review=FakeReview(risk_basis=basis))
        assert not passed(result, "risk"), basis
        assert result.condition("risk").reason == "Risk: LOW, but no quoted diff line in Risk basis"


@pytest.mark.rule("MF-4", "D-11")
def test_risk_basis_one_quoted_line_is_enough_and_the_dash_is_optional() -> None:
    mixed = FakeReview(risk_basis=("- looks fine", '- `"enabled": true,` (data/catalog/catalog.json) — trivial'))
    assert passed(evaluate(review=mixed), "risk")
    bare = FakeReview(risk_basis=('`"enabled": true,` (data/catalog/catalog.json) — trivial',))  # a parser that drops the leading "- "
    assert passed(evaluate(review=bare), "risk")


# --- 5 head_and_mergeable -------------------------------------------------------------------------


@pytest.mark.rule("MF-5")
def test_head_changed() -> None:
    result = evaluate(pr="s2_derived_pr_head_moved.json", review_head="f364e445d9dfb182d993eb2e7d23f72dfefa8b6a")
    c = result.condition("head_and_mergeable")
    assert not c.passed and c.reason == "head 0123456 is not the reviewed f364e44"
    assert result.pending is None and result.would_merge is False


@pytest.mark.rule("MF-5")
def test_closed() -> None:
    result = evaluate(pr="s2_derived_pr_open_ready.json", pr_patch={"state": "closed"})
    assert result.condition("head_and_mergeable").reason == "the pull request is closed"
    merged = evaluate(pr="s2_derived_pr_open_ready.json", pr_patch={"state": "closed", "merged": True})
    assert merged.condition("head_and_mergeable").reason == "the pull request is already merged"
    real = evaluate(pr="s2_gh_pr_mibolt423_closed_unmerged.json", files=[], runs="s2_gh_runs_mibolt420.json")
    assert not passed(real, "head_and_mergeable")


@pytest.mark.rule("MF-5")
def test_draft() -> None:
    result = evaluate(pr="s2_gh_pr_mibolt424_open_draft.json")  # the real draft
    c = result.condition("head_and_mergeable")
    assert not c.passed and c.reason == "the pull request is a draft"
    assert result.would_merge is False


@pytest.mark.rule("MF-5")
def test_mergeable_false() -> None:
    result = evaluate(pr_patch={"mergeable": False, "mergeable_state": "dirty"})
    c = result.condition("head_and_mergeable")
    assert not c.passed and c.reason == "not mergeable (mergeable_state: dirty)"
    assert result.pending is None


@pytest.mark.rule("MF-5")
def test_head_problems_are_listed_together() -> None:
    result = evaluate(pr="s2_gh_pr_mibolt424_open_draft.json", review_head="a" * 40)
    assert result.condition("head_and_mergeable").reason == "head f364e44 is not the reviewed aaaaaaa; the pull request is a draft"


@pytest.mark.rule("MF-5", "E7_E8_WAIT")
def test_mergeable_null_pending_then_fails() -> None:
    kwargs = {"pr": "s2_derived_pr_mergeable_null.json"}
    result = evaluate(**kwargs, waited=0)
    assert result.pending == PENDING_MERGEABLE and result.would_merge is False
    assert result.condition("head_and_mergeable").reason == "mergeable is not computed yet (waited 0 of 60 min)"
    assert evaluate(**kwargs, waited=3599).pending == PENDING_MERGEABLE
    late = evaluate(**kwargs, waited=3600)
    assert late.pending is None and late.would_merge is False
    assert late.condition("head_and_mergeable").reason == "mergeable still unknown after 60 min"


@pytest.mark.rule("MF-5", "E7_E8_WAIT")
def test_mergeable_null_wait_follows_the_config() -> None:
    cfg = make_cfg(auto_merge=True, ci_wait_max_seconds=120)
    assert evaluate("s2_derived_pr_mergeable_null.json", waited=119, cfg=cfg).pending == PENDING_MERGEABLE
    late = evaluate("s2_derived_pr_mergeable_null.json", waited=120, cfg=cfg)
    assert late.pending is None and late.condition("head_and_mergeable").reason == "mergeable still unknown after 2 min"


@pytest.mark.rule("E7_E8_WAIT")
def test_no_waiting_when_the_head_already_failed_for_good() -> None:
    # a moved head with mergeable null is a plain "no", not a reason to wait an hour
    result = evaluate(pr="s2_derived_pr_mergeable_null.json", review_head="a" * 40)
    assert result.pending is None and not passed(result, "head_and_mergeable")
    running = evaluate("s2_derived_pr_head_moved.json", runs="s2_derived_runs_in_progress.json", review_head="a" * 40)
    assert running.pending is None  # ... and a running workflow run does not hold it either
    assert not passed(running, "ci") and "still running" in running.condition("ci").reason


# --- 6 ci -----------------------------------------------------------------------------------------


@pytest.mark.rule("MF-6", "D-25", "D-11")
def test_zero_workflow_runs_berek235() -> None:
    # the real berek#235 had no workflow runs at all. BER-980 V13 (user 2026-10-20): a head commit with no GitHub
    # Actions run passes the ci condition (berek has 5 path-filtered workflows, so most of its pull requests
    # legitimately have none); the review prompt makes the reviewer run the repository's checks itself. It does not wait.
    pr = dataclasses.replace(
        parse_pull("berek", derive("s2_gh_pr_berek235_merged.json")), state="open", merged=False, mergeable=True
    )
    files = [parse_file_with_patch(f) for f in derive("s2_gh_files_berek235.json")]
    runs = [parse_workflow_run(c) for c in derive("s2_gh_runs_berek235.json")["workflow_runs"]]
    result = merge_gate(
        pr=pr, files=files, runs=runs,
        review=FakeReview(risk_basis=("- `enabled: true` (apps/berek/values.yaml) — a cache setting, no behaviour",)),
        review_head_sha=pr.head_sha, rounds_used=0,
        sent_back=False, repo_name="berek", waited_seconds=0, cfg=REAL_CFG, shadow=False, default_branch=pr.base_ref,
    )
    c = result.condition("ci")
    assert mg.CI_NONE_REASON == "no GitHub Actions runs for this change; checks run by the review"
    assert (c.passed, c.reason) == (True, mg.CI_NONE_REASON)
    assert result.pending is None and result.would_merge is False
    assert [x.name for x in result.failed] == ["no_rollout"]  # the real body also has a Rollout section: that alone says no


@pytest.mark.rule("MF-6", "D-25")
def test_overlay92_one_run_passes() -> None:
    pr = parse_pull("mimukodik-overlay", derive("s2_gh_pr_overlay92_merged.json"))
    runs = [parse_workflow_run(c) for c in derive("s2_gh_runs_overlay92.json")["workflow_runs"]]
    result = evaluate("s2_gh_pr_overlay92_merged.json", "s2_gh_files_overlay92.json", runs, repo="mimukodik-overlay", pr_patch={"mergeable": True, "state": "open", "merged": False})
    assert result.condition("ci").reason == f"1 GitHub Actions run on {pr.head_sha[:7]}, all success, neutral or skipped"
    assert passed(result, "ci")


@pytest.mark.rule("MF-6", "D-25")
@pytest.mark.parametrize(
    "runs, reason",
    [
        ("s2_gh_runs_mibolt424.json", "3 GitHub Actions runs on f364e44, all success, neutral or skipped"),
        # plan-preview deploy and teardown are two runs of ONE workflow (same workflow_id): the newer teardown counts
        (
            "s2_gh_runs_agentnative264.json",
            "5 GitHub Actions runs on f364e44, all success, neutral or skipped (1 older run of the same workflows not counted)",
        ),
        ("s2_gh_runs_porta206.json", "2 GitHub Actions runs on f364e44, all success, neutral or skipped"),
        ("s2_gh_runs_mibolt420.json", "4 GitHub Actions runs on f364e44, all success, neutral or skipped"),  # real skipped
    ],
)
def test_success_neutral_skipped_pass(runs, reason) -> None:
    result = evaluate(runs=runs)
    assert passed(result, "ci") and result.pending is None
    assert result.condition("ci").reason == reason


@pytest.mark.rule("MF-6", "D-25")
def test_neutral_is_a_pass() -> None:
    runs = [parse_workflow_run({"name": "n", "status": "completed", "conclusion": "neutral"})]
    assert passed(evaluate(runs=runs), "ci")


@pytest.mark.rule("MF-6", "D-25")
def test_failed_run() -> None:
    result = evaluate(runs="s2_derived_runs_failed.json")
    c = result.condition("ci")
    assert (c.passed, c.reason) == (False, "CI: failure") and result.pending is None
    for conclusion in ("cancelled", "timed_out", "action_required", "stale", "startup_failure"):
        runs = [parse_workflow_run({"name": "x", "status": "completed", "conclusion": conclusion})]
        assert not passed(evaluate(runs=runs), "ci"), conclusion
    assert not passed(evaluate(runs=[parse_workflow_run({"name": "x", "status": "completed"})]), "ci")


@pytest.mark.rule("MF-6", "D-25")
def test_many_failures_are_cut_in_the_reason() -> None:
    runs = [parse_workflow_run({"id": 100 + i, "name": f"job{i}", "status": "completed", "conclusion": "failure"}) for i in range(8)]
    assert evaluate(runs=runs).condition("ci").reason == "job0: failure, job1: failure, job2: failure, job3: failure, job4: failure (+3 more)"


@pytest.mark.rule("MF-6", "D-25", "E7_E8_WAIT")
def test_in_progress_pending_then_fails() -> None:
    runs = "s2_derived_runs_in_progress.json"
    first = evaluate(runs=runs, waited=0)
    assert first.pending == PENDING_CI and first.would_merge is False
    assert first.condition("ci").reason == "1 of 3 GitHub Actions runs on f364e44 still running: CI (waited 0 of 60 min)"
    assert evaluate(runs=runs, waited=1800).pending == PENDING_CI
    assert evaluate(runs=runs, waited=3599.9).pending == PENDING_CI
    late = evaluate(runs=runs, waited=3600)
    assert late.pending is None and late.would_merge is False
    assert late.condition("ci").reason == "still running after 60 min"  # the docs example: no names after the limit


@pytest.mark.rule("MF-6", "D-25", "E7_E8_WAIT")
def test_a_queued_run_counts_as_running() -> None:
    runs = [parse_workflow_run({"name": "q", "status": "queued"}), parse_workflow_run({"name": "ok", "status": "completed", "conclusion": "success"})]
    assert evaluate(runs=runs).pending == PENDING_CI


@pytest.mark.rule("MF-6", "D-25")
def test_a_failed_run_does_not_wait_for_the_running_one() -> None:
    runs = [
        parse_workflow_run({"name": "bad", "status": "completed", "conclusion": "failure"}),
        parse_workflow_run({"name": "slow", "status": "in_progress"}),
    ]
    result = evaluate(runs=runs, waited=0)
    assert result.pending is None and result.condition("ci").reason == "bad: failure"


def _run(name, run_id, *, workflow_id=None, path="", started_at="", run_number=0, status="completed", conclusion="success"):
    return parse_workflow_run(
        {
            "id": run_id, "workflow_id": workflow_id, "name": name, "path": path, "run_started_at": started_at,
            "run_number": run_number, "status": status, "conclusion": conclusion,
        }
    )


@pytest.mark.rule("MF-6", "D-25")
def test_a_newer_failure_is_not_hidden_by_an_older_success_mibolt355() -> None:
    # real mi-bolt#355 (5e74b7f): CI #207 cancelled and Candidate Build #38 failure came after the successes #176/#15
    result = evaluate(runs="s2_gh_runs_mibolt355.json")
    c = result.condition("ci")
    assert (c.passed, c.reason) == (False, "CI: cancelled, Candidate Build: failure")
    assert result.pending is None and result.would_merge is False


@pytest.mark.rule("MF-6", "D-25")
def test_an_older_failure_does_not_block_a_newer_success() -> None:
    result = evaluate(runs="s2_derived_runs_newer_success.json")
    assert passed(result, "ci")
    assert result.condition("ci").reason == (
        "3 GitHub Actions runs on f364e44, all success, neutral or skipped (2 older runs of the same workflows not counted)"
    )


@pytest.mark.rule("MF-6", "D-25")
def test_duplicate_runs_of_one_workflow_count_once_mibolt423() -> None:
    result = evaluate(runs="s2_gh_runs_mibolt423.json")
    assert result.condition("ci").reason == (
        "4 GitHub Actions runs on f364e44, all success, neutral or skipped (5 older runs of the same workflows not counted)"
    )
    kept, older = mg.newest_per_workflow([parse_workflow_run(r) for r in derive("s2_gh_runs_mibolt423.json")["workflow_runs"]])
    assert [r.run_id for r in kept] == [38721798403, 38721798409, 38720059263, 38720059243] and older == 5


@pytest.mark.rule("MF-6", "D-25")
def test_a_rerun_is_one_entry_porta206() -> None:
    # attempt 1 of CI failed; the list shows only the latest attempt, which succeeded
    runs = [parse_workflow_run(r) for r in derive("s2_gh_runs_porta206.json")["workflow_runs"]]
    assert len(runs) == 2 and [r.run_attempt for r in runs if r.name == "CI"] == [2]
    assert passed(evaluate(runs=runs), "ci")


@pytest.mark.rule("MF-6", "D-25", "E7_E8_WAIT")
def test_a_queued_newest_run_waits_after_older_successes() -> None:
    result = evaluate(runs="s2_derived_runs_queued_newest.json")
    assert result.pending == PENDING_CI
    assert result.condition("ci").reason == (
        "1 of 4 GitHub Actions runs on f364e44 still running: Preview Deployment (waited 0 of 60 min)"
    )


@pytest.mark.rule("MF-6", "D-25")
def test_newest_is_by_start_time_then_run_number_then_id() -> None:
    def ids(runs):
        kept, older = mg.newest_per_workflow(runs)
        assert older == len(runs) - len(kept)
        return [r.run_id for r in kept]

    # same workflow: the later start wins, even with the smaller run number (a re-run of an older run)
    assert ids([_run("W", 1, workflow_id=7, started_at="2026-10-19T09:00:00Z", run_number=5),
                _run("W", 2, workflow_id=7, started_at="2026-10-19T09:40:49Z", run_number=4)]) == [2]
    # equal start: the larger run number; equal both: the larger id
    assert ids([_run("W", 1, workflow_id=7, started_at="t", run_number=3), _run("W", 2, workflow_id=7, started_at="t", run_number=4)]) == [2]
    assert ids([_run("W", 9, workflow_id=7, started_at="t", run_number=3), _run("W", 2, workflow_id=7, started_at="t", run_number=3)]) == [9]
    # different workflow ids never collapse, even with one name; the kept runs keep the listed order
    assert ids([_run("W", 1, workflow_id=7), _run("W", 2, workflow_id=8), _run("W", 3, workflow_id=7, started_at="z")]) == [2, 3]
    # no workflow id: the path is the key, then the name
    assert ids([_run("A", 1, path="a.yml"), _run("B", 2, path="a.yml", started_at="z"), _run("A", 3, path="b.yml")]) == [2, 3]
    assert ids([_run("A", 1), _run("A", 2, started_at="z"), _run("B", 3)]) == [2, 3]


@pytest.mark.rule("E7_E8_WAIT")
def test_a_condition_that_failed_for_good_ends_the_wait() -> None:
    # Spec E8: no wait once the answer is decided. A running workflow run (or an unknown mergeable) does not
    # hold back a "no" that a size, rounds, risk, human-only or sent-back failure already decided.
    running = "s2_derived_runs_in_progress.json"
    cases = {
        "size": dict(pr_patch={"additions": 600}),
        "sent_back": dict(sent_back=True),
        "rounds": dict(rounds_used=9),
        "human_only": dict(repo="porta", cfg=dataclasses.replace(REAL_CFG, human_only_repos=("porta",))),
        "auto_merge": dict(shadow=False, cfg=dataclasses.replace(REAL_CFG, auto_merge=False)),
    }
    for name, kw in cases.items():
        result = evaluate(runs=running, waited=0, **kw)
        assert result.pending is None and result.would_merge is False, name
        assert "still running" in result.condition("ci").reason, name
    # the same facts with everything else fine do wait
    assert evaluate(runs=running, waited=0).pending == PENDING_CI
    # an unknown mergeable is not waited for either
    unknown = evaluate(runs=running, waited=0, pr_patch={"mergeable": None, "additions": 600})
    assert unknown.pending is None and not unknown.would_merge
    assert evaluate(runs=running, waited=0, pr_patch={"mergeable": None}).pending == PENDING_MERGEABLE


# --- 7 no_rollout ---------------------------------------------------------------------------------


@pytest.mark.rule("MF-7")
def test_rollout_heading_real_berek235_and_mibolt420() -> None:
    for name in ("s2_gh_pr_berek235_merged.json", "s2_gh_pr_mibolt420_merged.json", "s2_derived_pr_open_rollout.json"):
        assert has_rollout_heading(derive(name)["body"]), name
    result = evaluate("s2_derived_pr_open_rollout.json")
    assert not passed(result, "no_rollout") and result.condition("no_rollout").reason == "the description has a Rollout section"
    for name in ("s2_gh_pr_mibolt424_open_draft.json", "s2_gh_pr_overlay92_merged.json", "s2_gh_pr_porta206_merged.json"):
        assert not has_rollout_heading(derive(name)["body"]), name
    assert passed(evaluate(), "no_rollout")


@pytest.mark.rule("MF-7")
def test_rollout_in_fence_ignored() -> None:
    assert not has_rollout_heading("## Why\n\n```\n## Rollout\n```\n\n## Verification\n")
    assert not has_rollout_heading("~~~md\n# Rollout\n~~~\n")
    assert has_rollout_heading("```\ncode\n```\n## Rollout\n")  # after the fence closed
    assert not has_rollout_heading("```\n## Rollout\n")  # an unclosed fence hides the rest


@pytest.mark.rule("MF-7")
def test_rollout_level3_counts() -> None:
    for level in range(1, 7):
        assert has_rollout_heading("#" * level + " Rollout"), level
    assert has_rollout_heading("### Rollout   \n") and has_rollout_heading("### rollout\n")
    assert has_rollout_heading("text\r\n\r\n## Rollout\r\nmore")  # CRLF


@pytest.mark.rule("MF-7")
def test_rollout_is_a_heading_not_a_word() -> None:
    assert not has_rollout_heading("The rollout is manual.\n")
    assert not has_rollout_heading("## Why\nRollout is not needed.\n")
    assert not has_rollout_heading("#Rollout\n")  # not a heading without the space
    assert not has_rollout_heading("## Rollouts planned\n")  # another word
    assert has_rollout_heading("## Rollout plan\n")  # kept strict: a person merges a PR that plans a rollout
    assert not has_rollout_heading("")


# --- 8 no_forbidden_path --------------------------------------------------------------------------

# pattern -> (a path it matches, a near miss it must not match)
PATTERN_CASES = {
    ".github/**": (".github/workflows/ci.yml", "sub/.github/workflows/ci.yml"),
    "**/Dockerfile*": ("services/x/Dockerfile.prod", "services/x/Dockerfiles/readme"),
    "**/package.json": ("frontend/package.json", "frontend/package.json.bak"),
    "**/package-lock.json": ("web/package-lock.json", "web/my-package-lock.json"),
    "**/pnpm-lock.yaml": ("pnpm-lock.yaml", "pnpm-lock.yml"),
    "**/yarn.lock": ("web/yarn.lock", "web/yarn.lock.md"),
    "**/pyproject.toml": ("svc/pyproject.toml", "svc/pyproject.tomlx"),
    "**/uv.lock": ("services/x/uv.lock", "services/x/uv.locks"),
    "**/requirements*.txt": ("requirements-dev.txt", "docs/requirements.md"),
    "**/Cargo.toml": ("crates/a/Cargo.toml", "crates/a/cargo.toml"),
    "**/Cargo.lock": ("Cargo.lock", "Cargo.locked"),
    "**/go.mod": ("svc/go.mod", "svc/go.modx"),
    "**/go.sum": ("go.sum", "go.sums"),
    "**/pom.xml": ("backend/pom.xml", "backend/pom.xml.orig"),
    "**/build.gradle*": ("app/build.gradle.kts", "app/build.gradl"),
}


@pytest.mark.rule("MF-8")
def test_the_cases_cover_exactly_the_15_shipped_patterns() -> None:
    assert list(PATTERN_CASES) == list(SHADOW_CFG.forbidden_paths) and len(PATTERN_CASES) == 15


@pytest.mark.rule("MF-8")
@pytest.mark.parametrize("pattern", list(PATTERN_CASES))
def test_forbidden_paths(pattern) -> None:
    match, near = PATTERN_CASES[pattern]
    assert path_matches(pattern, match), (pattern, match)
    assert not path_matches(pattern, near), (pattern, near)
    # through the gate, with the real config list
    files = [PrFile("src/ok.py", None, 1, 1), PrFile(match, None, 1, 1)]
    pr = {"changed_files": 2}
    hit = evaluate(files=files, pr_patch=pr)
    assert not passed(hit, "no_forbidden_path") and hit.condition("no_forbidden_path").reason.startswith(match)
    miss = evaluate(files=[PrFile("src/ok.py", None, 1, 1), PrFile(near, None, 1, 1)], pr_patch=pr)
    other = forbidden_match([near], SHADOW_CFG.forbidden_paths)
    assert passed(miss, "no_forbidden_path") == (not other)  # a near miss of one pattern may be a hit of another


@pytest.mark.rule("MF-8")
def test_root_dockerfile() -> None:
    for path in ("Dockerfile", "Dockerfile.dev", "docker/Dockerfile", "a/b/c/Dockerfile.prod"):
        assert path_matches("**/Dockerfile*", path), path
    assert not path_matches("**/Dockerfile*", "dockerfile")  # case-sensitive
    assert path_matches("**/package.json", "package.json")


@pytest.mark.rule("MF-8")
def test_dot_github_matches_only_at_the_root() -> None:
    assert path_matches(".github/**", ".github/workflows/a.yml") and not path_matches(".github/**", "x/.github/a.yml")
    assert not path_matches(".github/**", ".github")  # the directory name alone is not a file below it


@pytest.mark.rule("MF-8")
def test_star_stays_within_one_segment() -> None:
    assert path_matches("**/requirements*.txt", "a/requirements-dev.txt")
    assert not path_matches("a/*.txt", "a/b/c.txt") and path_matches("a/*.txt", "a/c.txt")
    assert path_matches("a/?.txt", "a/c.txt") and not path_matches("a/?.txt", "a/cc.txt")
    assert path_matches("a.b", "a.b") and not path_matches("a.b", "aXb")  # a dot is a dot


@pytest.mark.rule("MF-8")
def test_real_mibolt424_db_changelog_is_not_a_tool_name() -> None:
    # #109: "db" or "migrations" is a guessed name, not one a tool fixes, so these real paths no longer fail the check
    result = evaluate(files="s2_gh_files_mibolt424.json")  # real paths under db/changelog
    c = result.condition("no_forbidden_path")
    assert (c.passed, c.reason) == (True, "none of 4 files matches")


@pytest.mark.rule("MF-8")
def test_real_mibolt420_github_dir_only() -> None:
    # the .agents, SKILL.md and deploy paths of the pull request are not restricted; only the .github ones are
    pr = {"state": "open", "merged": False, "mergeable": True}
    result = evaluate("s2_gh_pr_mibolt420_merged.json", "s2_gh_files_mibolt420.json", "s2_gh_runs_mibolt420.json", pr_patch=pr)
    paths = [f["filename"] for f in derive("s2_gh_files_mibolt420.json")]
    assert path_matches(".github/**", ".github/workflows/candidate.yml")
    assert not passed(result, "no_forbidden_path")
    assert result.condition("no_forbidden_path").reason == ".github/workflows/candidate.yml matches .github/** (+2 more)"
    assert [path for path, _pattern in forbidden_match(paths, SHADOW_CFG.forbidden_paths)] == [
        ".github/workflows/candidate.yml", ".github/workflows/preview-deployment.yml", ".github/workflows/preview-label.yml",
    ]


@pytest.mark.rule("MF-8")
def test_real_overlay92_prompt_and_test_files_are_not_restricted() -> None:
    # prompt and instruction files (and a workflows folder) are not restricted: no tool fixes those names
    result = evaluate("s2_gh_pr_overlay92_merged.json", "s2_gh_files_overlay92.json", "s2_gh_runs_overlay92.json", repo="mimukodik-overlay")
    c = result.condition("no_forbidden_path")
    assert (c.passed, c.reason) == (True, "none of 14 files matches")
    assert forbidden_match(["AGENTS.md", "docs/CLAUDE.md", ".agents/skills/x/SKILL.md", ".claude/settings.json"], SHADOW_CFG.forbidden_paths) == []


@pytest.mark.rule("MF-8")
def test_real_clean_files_pass() -> None:
    """Real PRs whose paths no pattern lists: agent-native#264, berek#235 (apps/berek/values.yaml), porta#206."""
    cases = {
        "s2_gh_files_agentnative264.json": "s2_gh_pr_agentnative264_merged.json",
        "s2_gh_files_berek235.json": "s2_gh_pr_berek235_merged.json",
        "s2_gh_files_porta206.json": "s2_gh_pr_porta206_merged.json",
    }
    for files, pr_fixture in cases.items():
        file_list = [parse_file_with_patch(f) for f in derive(files)]
        assert forbidden_match([f.filename for f in file_list], SHADOW_CFG.forbidden_paths) == [], files
        assert len(file_list) == parse_pull("x", derive(pr_fixture)).changed_files, files


@pytest.mark.rule("MF-8")
def test_previous_filename_counts() -> None:
    files = [PrFile("docs/notes.md", ".github/old-notes.md", 1, 1)]
    result = evaluate(files=files, pr_patch={"changed_files": 1})
    assert not passed(result, "no_forbidden_path")
    assert result.condition("no_forbidden_path").reason == ".github/old-notes.md matches .github/**"


@pytest.mark.rule("MF-8")
def test_forbidden_derived_file() -> None:
    result = evaluate(files="s2_derived_files_forbidden.json")
    assert result.condition("no_forbidden_path").reason == ".github/workflows/ci.yml matches .github/**"
    assert passed(evaluate(files="s2_derived_files_clean.json"), "no_forbidden_path")
    assert evaluate().condition("no_forbidden_path").reason == "none of 4 files matches"


@pytest.mark.rule("MF-8")
def test_an_incomplete_file_list_fails_the_path_check() -> None:
    result = evaluate(files=[PrFile("src/a.py", None, 1, 1)])  # the PR says 4 files
    assert not passed(result, "no_forbidden_path")
    assert result.condition("no_forbidden_path").reason == "file list incomplete: 1 of 4"


@pytest.mark.rule("MF-8")
def test_forbidden_paths_come_from_the_config() -> None:
    cfg = make_cfg(auto_merge=True, forbidden_paths=("src/**",))
    result = evaluate(files=[PrFile("src/a.py", None, 1, 1)] * 4, cfg=cfg)
    assert not passed(result, "no_forbidden_path")
    assert passed(evaluate(cfg=make_cfg(auto_merge=True, forbidden_paths=())), "no_forbidden_path")


# --- 9 size ---------------------------------------------------------------------------------------


@pytest.mark.rule("MF-9", "D-75")
def test_size_lines_real_mibolt420_612() -> None:
    # 612 lines in the pull request; with the test files not counted (D-75) the product part is under the limit
    pr = {"state": "open", "merged": False, "mergeable": True}
    old_reading = make_cfg(auto_merge=True, test_paths=())
    result = evaluate(
        "s2_gh_pr_mibolt420_merged.json", "s2_gh_files_mibolt420.json", "s2_gh_runs_mibolt420.json", pr_patch=pr, cfg=old_reading
    )
    c = result.condition("size")
    assert (c.passed, c.reason) == (False, "612 lines (limit 400)")
    now = evaluate("s2_gh_pr_mibolt420_merged.json", "s2_gh_files_mibolt420.json", "s2_gh_runs_mibolt420.json", pr_patch=pr)
    assert now.condition("size").passed and "test lines not counted" in now.condition("size").reason


@pytest.mark.rule("MF-9")
def test_size_files_derived_21() -> None:
    result = evaluate("s2_derived_pr_open_too_many_files.json", "s2_gh_files_overlay92.json", "s2_gh_runs_overlay92.json", repo="mimukodik-overlay")
    c = result.condition("size")
    # 14 + 14 = 28 lines are fine; the list holds 14 of the 21 files, so the lines cannot be counted exactly (D-75)
    assert (c.passed, c.reason) == (False, "21 files (limit 20); cannot count lines: file list incomplete: 14 of 21")


@pytest.mark.rule("MF-9")
def test_size_limits_are_inclusive_and_from_the_config() -> None:
    plain = [PrFile(f"src/f{i}.py", None, 1, 0) for i in range(4)]  # four product files (no test path)
    assert passed(evaluate(files=plain, pr_patch={"additions": 400, "deletions": 0, "changed_files": 4}), "size")
    assert not passed(evaluate(files=plain, pr_patch={"additions": 300, "deletions": 101, "changed_files": 4}), "size")
    assert passed(evaluate(files=[PrFile("a.py", None, 1, 1)] * 20, pr_patch={"changed_files": 20}), "size")
    both = evaluate(files=[PrFile("a.py", None, 1, 1)] * 30, pr_patch={"additions": 500, "deletions": 5, "changed_files": 30})
    assert both.condition("size").reason == "505 lines (limit 400); 30 files (limit 20)"
    cfg = make_cfg(auto_merge=True, auto_merge_max_lines=50, auto_merge_max_files=3)
    assert evaluate(cfg=cfg).condition("size").reason == "92 lines (limit 50); 4 files (limit 3)"
    assert evaluate().condition("size").reason == "92 lines (limit 400), 4 files (limit 20)"


def size_of(files, *, additions=None, claimed=False, runs=(), cfg=REAL_CFG, **pr_patch):
    """The ``size`` condition for a file list: the pull request's totals are the sum of the list unless given."""
    pr = parse_pull("repo", derive("s2_derived_pr_open_ready.json"))
    total = sum(f.additions + f.deletions for f in files)
    pr = dataclasses.replace(
        pr, additions=total if additions is None else additions, deletions=0, changed_files=len(files), **pr_patch
    )
    return mg._size(pr, files, cfg, claimed, runs)


@pytest.mark.rule("MF-9", "D-75")
def test_size_real_agentnative265_counts_52_lines_24_files() -> None:
    # the owner's own example: 543 lines in 24 files, 491 of them in test files: 52 lines pass, 24 files fail
    pr = {"state": "open", "merged": False, "mergeable": True}
    result = evaluate(
        "s2_gh_pr_agentnative265_merged.json", "s2_gh_files_agentnative265.json", "s2_gh_runs_agentnative264.json",
        repo="agent-native", pr_patch=pr,
    )
    c = result.condition("size")
    assert (c.passed, c.reason) == (False, "24 files (limit 20); 491 test lines not counted")
    wide = evaluate(
        "s2_gh_pr_agentnative265_merged.json", "s2_gh_files_agentnative265.json", "s2_gh_runs_agentnative264.json",
        repo="agent-native", pr_patch=pr, cfg=make_cfg(auto_merge=True, auto_merge_max_files=30),
    )
    assert wide.condition("size").reason == "52 lines (limit 400; 491 test lines not counted), 24 files (limit 30)"


@pytest.mark.rule("MF-9", "D-75")
def test_size_rename_into_tests_still_counts() -> None:
    moved = PrFile("tests/app.py", "src/app.py", 30, 30)  # product code moved into tests/: both paths must be tests
    test_only = PrFile("tests/b.py", "tests/a.py", 10, 10)
    c = size_of([moved, test_only])
    assert c.reason == "60 lines (limit 400; 20 test lines not counted), 2 files (limit 20)"
    assert size_of([moved]).reason == "60 lines (limit 400), 1 files (limit 20)"


@pytest.mark.rule("MF-9", "D-75")
def test_size_snap_file_lines_count_unless_a_test_path_covers_them() -> None:
    # #108: the program knows no generated file, so a .snap file counts like any other file; only the test-tool folder
    # "__snapshots__" (a TEST_PATHS convention) keeps its lines out
    files = [
        PrFile("web/__snapshots__/view.snap", None, 300, 0),
        PrFile("web/view.snap", None, 100, 0),
        PrFile("web/view.ts", None, 10, 0),
    ]
    c = size_of(files)
    assert (c.passed, c.reason) == (True, "110 lines (limit 400; 300 test lines not counted), 3 files (limit 20)")
    assert not size_of([PrFile("web/view.snap", None, 450, 0)]).passed


@pytest.mark.rule("MF-9", "D-75")
def test_size_generated_named_file_counts_toward_the_limit() -> None:
    # #108: the program knows no generated file, and the agent picks the file name, so a large foo.generated.ts counts
    c = size_of([PrFile("api/foo.generated.ts", None, 500, 0), PrFile("web/view.ts", None, 10, 0)])
    assert (c.passed, c.reason) == (False, "510 lines (limit 400)")
    small = size_of([PrFile("api/foo.generated.ts", None, 30, 0)])
    assert (small.passed, small.reason) == (True, "30 lines (limit 400), 1 files (limit 20)")


@pytest.mark.rule("MF-9", "D-75")
def test_size_browser_ts_counts_as_product_code() -> None:
    # no project-specific pattern lives in the program: a name that only one project uses is product code
    assert size_of([PrFile("pkg/widget.browser.ts", None, 300, 0)]).reason == "300 lines (limit 400), 1 files (limit 20)"
    assert size_of([PrFile("pkg/widget.spec.ts", None, 300, 0)]).reason.startswith("0 lines (limit 400; 300 test")


@pytest.mark.rule("MF-9")
def test_size_incomplete_file_list_fails() -> None:
    pr = parse_pull("repo", derive("s2_derived_pr_open_ready.json"))
    c = mg._size(dataclasses.replace(pr, changed_files=5), [PrFile("a.py", None, 1, 1)], REAL_CFG)
    assert (c.passed, c.reason) == (False, "cannot count lines: file list incomplete: 1 of 5")


@pytest.mark.rule("MF-9")
def test_size_reason_unchanged_when_nothing_is_excluded() -> None:
    plain = [PrFile(f"src/f{i}.py", None, 23, 0) for i in range(4)]
    assert size_of(plain).reason == "92 lines (limit 400), 4 files (limit 20)"
    assert size_of(plain, additions=505).reason == "505 lines (limit 400)"
    assert "not counted" not in size_of(plain, additions=505).reason


@pytest.mark.rule("MF-9", "D-76")
def test_translation_limits_need_the_claim_and_a_green_ci() -> None:
    files = [PrFile(f"i18n/f{i}.json", None, 30, 0) for i in range(30)]  # 900 lines in 30 files: over 400/20, under 1000/40
    green = [parse_workflow_run(c) for c in derive("s2_gh_runs_mibolt424.json")["workflow_runs"]]
    red = [parse_workflow_run(c) for c in derive("s2_derived_runs_failed.json")["workflow_runs"]]
    ok = size_of(files, claimed=True, runs=green)
    assert (ok.passed, ok.reason) == (
        True,
        "900 lines (limit 1000, translation-only: Pixi said yes, the review confirmed, CI green), 30 files (limit 40)",
    )
    assert not size_of(files).passed  # no claim
    refused = size_of(files, claimed=True, runs=red)
    assert not refused.passed and "translation-only not applied: CI is not green on" in refused.reason
    assert not size_of(files, claimed=True, runs=()).passed  # no run at all is not green (D-76)
    over = files + [PrFile("x.json", None, 200, 0)]  # 1100 lines
    assert not size_of(over, claimed=True, runs=green).passed


@pytest.mark.rule("MF-9", "D-76")
def test_translation_limits_apply_only_when_the_ordinary_limits_would_be_exceeded() -> None:
    # a small pull request with a claim and a green CI keeps its ordinary reason (no translation text, no new limits)
    green = [parse_workflow_run(c) for c in derive("s2_gh_runs_mibolt424.json")["workflow_runs"]]
    small = [PrFile(f"i18n/f{i}.json", None, 5, 0) for i in range(4)]
    c = size_of(small, claimed=True, runs=green)
    assert (c.passed, c.reason) == (True, "20 lines (limit 400), 4 files (limit 20)")
    assert "translation" not in c.reason
    over = size_of(small, additions=505, claimed=True, runs=green)  # over 400, under 1000: the limits apply and are named
    assert over.passed and "translation-only" in over.reason
    nothing = size_of(small, additions=1100, claimed=True, runs=green)  # over both: the failure shows the translation limit
    assert not nothing.passed and "limit 1000" in nothing.reason


@pytest.mark.rule("E7_E8_WAIT", "D-76")
def test_a_running_ci_makes_the_translation_size_wait_not_fail() -> None:
    # 900 lines in 30 files: fits 1000/40, not 400/20; two files carry the lines the review quotes (D-49)
    seed = "backend/services/commerce/src/main/resources/seed/0015-halloween-preview-campaign.yaml"
    files = [
        PrFile(seed, None, 30, 0, "@@ -0,0 +1 @@\n+id: 0015-halloween-preview-campaign"),
        PrFile("data/catalog/catalog.json", None, 30, 0, '@@ -0,0 +1 @@\n+"enabled": true,'),
        *[PrFile(f"i18n/f{i}.json", None, 30, 0) for i in range(28)],
    ]
    patch = {"additions": 900, "deletions": 0, "changed_files": 30}
    running = "s2_derived_runs_in_progress.json"
    waiting = evaluate(files=files, runs=running, pr_patch=patch, translation_claimed=True)
    assert waiting.pending == PENDING_CI and waiting.would_merge is False  # the gate waits, E8 is not reached
    assert not passed(waiting, "size")
    # without the claim the size is decided at once: nothing to wait for
    plain = evaluate(files=files, runs=running, pr_patch=patch)
    assert plain.pending is None and not passed(plain, "size")
    # over the translation limits too: decided, no wait
    over = evaluate(files=files, runs=running, pr_patch={**patch, "additions": 1100}, translation_claimed=True)
    assert over.pending is None and not passed(over, "size")
    # the wait ends with the CI wait limit
    late = evaluate(files=files, runs=running, pr_patch=patch, translation_claimed=True, waited=3600)
    assert late.pending is None and not passed(late, "size") and not passed(late, "ci")
    # the CI turned green: the translation limits apply and the gate passes
    green = evaluate(files=files, pr_patch=patch, translation_claimed=True)
    assert green.pending is None and passed(green, "size") and green.would_merge is True


# --- pending, as its own outcome --------------------------------------------------------------------


@pytest.mark.rule("E7_E8_WAIT")
def test_pending_is_not_a_failure_and_not_a_pass() -> None:
    result = evaluate(runs="s2_derived_runs_in_progress.json")
    assert result.pending == PENDING_CI and result.would_merge is False
    assert [c.name for c in result.failed] == ["ci"]  # the condition itself shows as "not yet"
    assert "waited" in result.condition("ci").reason


@pytest.mark.rule("E7_E8_WAIT")
def test_pending_is_reported_with_mergeable_first() -> None:
    both = evaluate("s2_derived_pr_mergeable_null.json", runs="s2_derived_runs_in_progress.json")
    assert both.pending == PENDING_MERGEABLE  # gate order
    assert not passed(both, "head_and_mergeable") and not passed(both, "ci")


@pytest.mark.rule("E7_E8_WAIT")
def test_a_pending_gate_never_reaches_would_merge_even_if_the_rest_passes() -> None:
    for kwargs in ({"pr": "s2_derived_pr_mergeable_null.json"}, {"runs": "s2_derived_runs_in_progress.json"}):
        result = evaluate(**kwargs)
        assert result.pending and result.would_merge is False
        assert all(passed(result, n) for n in CONDITION_NAMES if n not in ("head_and_mergeable", "ci"))


# --- shadow mode: texts, log, and never a PUT -------------------------------------------------------

# DOC_EXAMPLE is the English example of case 20 in docs/02-allapotgep.md of the spec repo; the single source of this
# comment is merge_gate.shadow_comment. It equals the spec example only after the spec repo is updated to the same ci
# line (BER-980 option A, GitHub Actions runs) and to the "What you can do" block at the end (D-37, D-45: the comment
# that puts pixi-awaiting-merge on tells how to send the pull request back).
DOC_EXAMPLE = """mi-issue-forge: would have merged: yes
Not a real merge: shadow mode, AUTO_MERGE is off.
Pull request: https://github.com/mimukodik/mi-bolt/pull/431, commit 3f9c2a7, method: merge
Behind main: 0 commits (measured only; it does not change the verdict)
Conditions:
- auto_merge: not evaluated (shadow mode)
- human_only_repo: pass — mi-bolt is not in HUMAN_ONLY_REPOS
- rounds: pass — approved after 0 fix rounds (limit 3), not sent back
- risk: pass — Risk: LOW, 2 quoted diff lines
- head_and_mergeable: pass — head 3f9c2a7 is the reviewed commit; open, not draft, mergeable
- ci: pass — 3 GitHub Actions runs on 3f9c2a7, all success, neutral or skipped
- no_rollout: pass — no Rollout section in the description
- no_forbidden_path: pass — none of 4 files matches
- size: pass — 92 lines (limit 400), 4 files (limit 20)
- base: pass — base main is the default branch
- needs_person: pass — Needs a person: no — `"enabled": true,` (data/catalog/catalog.json) — catalogue data only
Non-blocking findings:
- None

What you can do:
- merge the pull request yourself: next round I take pixi-awaiting-merge and pixi-execute off;
- or send it back (once per issue), saying what you want: write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-awaiting-merge last; I act 5 minutes after your last change;
- or remove pixi-execute to stop execution."""

DOC_EXAMPLE_HU = """mi-issue-forge: would have merged: yes
Nem valódi merge: merge-jelzés (próbaidő), az AUTO_MERGE ki van kapcsolva.
Pull request: https://github.com/mimukodik/mi-bolt/pull/431, commit 3f9c2a7, mód: merge
Lemaradás a(z) main ághoz képest: 0 commit (csak mérés, az ítéletet nem változtatja)
Feltételek:
- auto_merge: nincs kiértékelve (merge-jelzés)
- human_only_repo: teljesül — mi-bolt is not in HUMAN_ONLY_REPOS
- rounds: teljesül — approved after 0 fix rounds (limit 3), not sent back
- risk: teljesül — Risk: LOW, 2 quoted diff lines
- head_and_mergeable: teljesül — head 3f9c2a7 is the reviewed commit; open, not draft, mergeable
- ci: teljesül — 3 GitHub Actions runs on 3f9c2a7, all success, neutral or skipped
- no_rollout: teljesül — no Rollout section in the description
- no_forbidden_path: teljesül — none of 4 files matches
- size: teljesül — 92 lines (limit 400), 4 files (limit 20)
- base: teljesül — base main is the default branch
- needs_person: teljesül — Needs a person: no — `"enabled": true,` (data/catalog/catalog.json) — catalogue data only
Nem blokkoló hibák:
- Nincs

Mit tehetsz:
- merge-eld magad a pull requestet: a következő körben leveszem a pixi-awaiting-merge és a pixi-execute címkét;
- vagy küldd vissza (issue-nként egyszer), írd meg, mit kérsz: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-awaiting-merge címkét; 5 perccel az utolsó változtatásod után lépek;
- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."""


def doc_pr(number: int = 431):
    pr = parse_pull("mi-bolt", derive("s2_derived_pr_open_ready.json"))
    return dataclasses.replace(
        pr, number=number, head_sha="3f9c2a7" + "0" * 33, html_url=f"https://github.com/mimukodik/mi-bolt/pull/{number}"
    )


def shadow_for(pr, **kwargs):
    return merge_gate(
        pr=pr,
        files=[parse_file_with_patch(f) for f in derive("s2_derived_files_clean.json")],
        runs=[parse_workflow_run(c) for c in derive("s2_gh_runs_mibolt424.json")["workflow_runs"]],
        review=kwargs.pop("review", good_review()),
        review_head_sha=pr.head_sha,
        rounds_used=kwargs.pop("rounds_used", 0),
        sent_back=kwargs.pop("sent_back", False),
        repo_name="mi-bolt",
        waited_seconds=0,
        cfg=SHADOW_CFG,
        shadow=True,
        default_branch="main",
    )


@pytest.mark.rule("E8", "D-4")
def test_shadow_comment_exact_bytes() -> None:
    pr = doc_pr()
    result = shadow_for(pr)
    assert mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[], behind_by=0) == DOC_EXAMPLE
    assert mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[], lang="hu", behind_by=0) == DOC_EXAMPLE_HU


@pytest.mark.rule("D-37", "D-39", "D-45", "E8")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_shadow_comment_tells_how_to_send_the_pull_request_back(lang: str) -> None:
    """The shadow comment puts pixi-awaiting-merge on, so it carries the shared "What you can do" block of plan chapter 5
    (a new top-level comment first, the label removal last, 5 minutes), like E8_NOT_MERGED. Shadow mode is today's setting
    (AUTO_MERGE off), so this is the most common awaiting-merge comment: without the block a person who wants to send the
    pull request back is told nothing until the program puts the label back."""
    pr = doc_pr()
    text = mg.shadow_comment(shadow_for(pr), pr=pr, method="merge", non_blocking=[], lang=lang)
    first = {"en": "- or send it back", "hu": "- vagy küldd vissza"}[lang]
    line = next(x for x in text.split("\n") if x.startswith(first))
    markers = {
        "en": ("new comment on this issue", "not a reply in Pixi's thread", "remove pixi-awaiting-merge last", "5 minutes"),
        "hu": ("új kommentet az issue-ra", "ne Pixi szálába válaszolj", "a végén vedd le a pixi-awaiting-merge címkét", "5 perccel"),
    }[lang]
    assert all(m in line for m in markers) and line.index(markers[0]) < line.index(markers[2])
    # the same sentence as the one of E8_NOT_MERGED, in the same language
    from mi_issue_forge.exec_prompts import EXEC_TEXTS
    assert line in EXEC_TEXTS[lang]["E8_NOT_MERGED"].split("\n")


@pytest.mark.rule("E8", "D-4")
def test_shadow_comment_shows_the_no_ci_reason_in_both_languages() -> None:
    """BER-980 K6b / V13: the shadow comment keeps its form; only the ci reason is new."""
    pr = doc_pr()
    result = merge_gate(
        pr=pr, files=[parse_file_with_patch(f) for f in derive("s2_derived_files_clean.json")], runs=[], review=good_review(),
        review_head_sha=pr.head_sha, rounds_used=0, sent_back=False, repo_name="mi-bolt", waited_seconds=0,
        cfg=SHADOW_CFG, shadow=True, default_branch="main",
    )
    assert result.would_merge is True and result.pending is None
    en = mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[], behind_by=0)
    hu = mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[], lang="hu", behind_by=0)
    assert "- ci: pass — no GitHub Actions runs for this change; checks run by the review" in en.split("\n")
    assert "- ci: teljesül — no GitHub Actions runs for this change; checks run by the review" in hu.split("\n")
    assert en.replace("- ci: pass — no GitHub Actions runs for this change; checks run by the review", "- ci: pass — 3 GitHub Actions runs on 3f9c2a7, all success, neutral or skipped") == DOC_EXAMPLE


@pytest.mark.rule("E8", "D-4")
def test_shadow_comment_no_and_non_blocking_findings() -> None:
    pr = doc_pr()
    result = shadow_for(pr, review=FakeReview(risk="HIGH"), rounds_used=4)
    finding = "- F3 [non-blocking] src/a.ts:12 — a name could be clearer — Evidence: line 12"
    lines = mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[finding]).split("\n")
    assert lines[0] == "mi-issue-forge: would have merged: no"
    assert "- rounds: fail — 4 fix rounds used (limit 3)" in lines
    assert "- risk: fail — Risk: HIGH" in lines
    assert "- auto_merge: not evaluated (shadow mode)" in lines
    assert lines[lines.index("Non-blocking findings:") + 1] == finding
    assert mg.failed_summary(result) == "rounds: 4 fix rounds used (limit 3); risk: Risk: HIGH"


@pytest.mark.rule("E8", "D-4")
def test_shadow_comment_refuses_a_pending_gate() -> None:
    pr = doc_pr()
    result = evaluate(runs="s2_derived_runs_in_progress.json", shadow=True, cfg=SHADOW_CFG)
    with pytest.raises(ValueError):
        mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[])


@pytest.mark.rule("E8", "D-4")
def test_shadow_comment_first_line_is_english_in_every_language() -> None:
    pr = doc_pr()
    result = shadow_for(pr)
    for lang in ("en", "hu", "xx"):
        assert mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[], lang=lang).startswith(
            "mi-issue-forge: would have merged: yes\n"
        )


@pytest.mark.rule("E8", "D-4")
def test_shadow_log_line_fields() -> None:
    pr = doc_pr()
    yes = mg.would_merge_log_fields(shadow_for(pr), issue="BER-990", pr=pr, method="merge")
    assert yes == {
        "issue": "BER-990", "repo": "mi-bolt", "pr": 431, "head_sha": "3f9c2a7" + "0" * 33,
        "would": True, "failed": [], "method": "merge", "behind_by": None, "would_update": None,
    }
    no = mg.would_merge_log_fields(shadow_for(pr, review=FakeReview(risk="HIGH"), sent_back=True), issue="BER-990", pr=pr, method="merge")
    assert no["would"] is False and no["failed"] == ["rounds", "risk"]


@pytest.mark.rule("E8", "D-4")
def test_shadow_never_calls_merge_pull() -> None:
    """The fake raises on a merge; the whole read-and-decide chain runs without touching it."""
    store = GhStore.real().happy("mi-bolt", 431)
    gh = FakeGitHub(store)

    async def chain():
        pr = await gh.pull("mi-bolt", 431)
        files = await gh.pull_files("mi-bolt", 431)
        runs = await gh.workflow_runs("mi-bolt", pr.head_sha)
        result = merge_gate(
            pr=pr, files=files, runs=runs, review=good_review(), review_head_sha=pr.head_sha, rounds_used=0,
            sent_back=False, repo_name="mi-bolt", waited_seconds=0, cfg=SHADOW_CFG, shadow=True,
            default_branch="main",
        )
        return pr, result, mg.shadow_comment(result, pr=pr, method=SHADOW_CFG.merge_method, non_blocking=[])

    pr, result, comment = call(chain())
    assert result.would_merge is True and comment.startswith("mi-issue-forge: would have merged: yes")
    assert [c[0] for c in gh.calls] == ["pull", "pull_files", "workflow_runs"]
    assert store.merge_calls == []
    with pytest.raises(AssertionError, match="merge in a test that forbids it"):
        call(gh.merge_pull("mi-bolt", 431, pr.head_sha, "merge"))  # and the fake would have said so


@pytest.mark.rule("E8", "D-4")
def test_shadow_wire_has_no_put() -> None:
    """The real client over a wire fake: every request of a shadow evaluation is a GET."""
    store = GhStore.real().happy("mi-bolt", 431)
    wire = GhWireTransport(store)
    client = GitHubClient(wire, SHADOW_CFG)

    async def chain():
        pr = await client.pull("mi-bolt", 431)
        files = await client.pull_files("mi-bolt", 431)
        runs = await client.workflow_runs("mi-bolt", pr.head_sha)
        await client.repo("mi-bolt")
        return merge_gate(
            pr=pr, files=files, runs=runs, review=good_review(), review_head_sha=pr.head_sha, rounds_used=0,
            sent_back=False, repo_name="mi-bolt", waited_seconds=0, cfg=SHADOW_CFG, shadow=True,
            default_branch="main",
        )

    result = call(chain())
    assert result.would_merge is True
    assert wire.methods == ["GET"] * 4 and store.merge_calls == []


@pytest.mark.rule("E7", "D-3", "D-4")
def test_real_mode_wire_writes_only_the_merge() -> None:
    store = GhStore.real().happy("mi-bolt", 431)
    store.allow()
    wire = GhWireTransport(store)
    client = GitHubClient(wire, REAL_CFG)

    async def chain():
        pr = await client.pull("mi-bolt", 431)
        files = await client.pull_files("mi-bolt", 431)
        runs = await client.workflow_runs("mi-bolt", pr.head_sha)
        result = merge_gate(
            pr=pr, files=files, runs=runs, review=good_review(), review_head_sha=pr.head_sha, rounds_used=0,
            sent_back=False, repo_name="mi-bolt", waited_seconds=0, cfg=REAL_CFG, shadow=False,
            default_branch="main",
        )
        assert result.would_merge
        return await client.merge_pull("mi-bolt", 431, pr.head_sha, REAL_CFG.merge_method)

    merged = call(chain())
    assert merged.merged is True and merged.sha == "6dcb09b5b57875f334f61aebed695e2e4193db5e"
    assert wire.methods == ["GET", "GET", "GET", "PUT"]
    assert wire.requests[-1]["json"] == {"merge_method": "merge", "sha": "f364e445d9dfb182d993eb2e7d23f72dfefa8b6a"}
    assert store.merge_calls == [("mi-bolt", 431, "f364e445d9dfb182d993eb2e7d23f72dfefa8b6a", "merge")]


# --- the one merge call -----------------------------------------------------------------------------


def _calls_named(name: str):
    """Every call of a function or method called ``name`` in the package: (file, node, enclosing If tests)."""
    found = []
    for path in sorted(PACKAGE_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            callee = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None
            if callee == name:
                tests, cursor = [], node
                while cursor in parents:
                    cursor = parents[cursor]
                    if isinstance(cursor, ast.If):
                        tests.append(ast.unparse(cursor.test))
                found.append((path.name, node, tests))
    return found


@pytest.mark.rule("E7", "D-4")
def test_merge_pull_has_one_call_site() -> None:
    sites = _calls_named("merge_pull")
    assert len(sites) <= 1, [(name, node.lineno) for name, node, _ in sites]
    for name, _, tests in sites:  # once the pass exists: only in execute.py, under an AUTO_MERGE test
        assert name == "execute.py" and any("auto_merge" in t for t in tests), (name, tests)


@pytest.mark.rule("E7", "D-91")
def test_update_branch_has_one_call_site_behind_auto_merge() -> None:
    """BER-985 D-91: the second write has one call site too, in ``execute.py``, under an AUTO_MERGE test; no other module
    of the package calls it, and the decision code (``exec_logic.py``) only hands a request over."""
    sites = _calls_named("update_branch")
    assert len(sites) <= 1, [(name, node.lineno) for name, node, _ in sites]
    for name, _, tests in sites:
        assert name == "execute.py" and any("auto_merge" in t for t in tests), (name, tests)


@pytest.mark.rule("E7", "D-4")
def test_only_merge_pull_writes_to_github() -> None:
    tree = ast.parse((PACKAGE_DIR / "github.py").read_text(encoding="utf-8"))
    sent = []  # (enclosing function, HTTP method) of every transport.request(...) call
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "request":
                first = node.args[0]
                assert isinstance(first, ast.Constant), "the HTTP method is always a literal"
                sent.append((fn.name, first.value))
    assert sorted(sent) == [("_get", "GET"), ("merge_pull", "PUT"), ("update_branch", "PUT")]  # BER-985 D-91: two writes
    # no other module of the package names a GitHub write path
    for path in PACKAGE_DIR.glob("*.py"):
        if path.name not in ("github.py", "workflow.py", "config.py", "execute.py"):
            assert "/merge" not in path.read_text(encoding="utf-8"), path.name
            if path.name != "exec_prompts.py":  # the E25 text names the endpoint it asked: a text, not a call
                assert "/update-branch" not in path.read_text(encoding="utf-8"), path.name


@pytest.mark.rule("E7", "D-4")
def test_merge_pull_is_a_method_of_the_client_alone() -> None:
    defs = []
    for path in PACKAGE_DIR.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        defs += [(path.name, n.name) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and "merge" in n.name and "gate" not in n.name and n.name.startswith("merge")]
    assert defs == [("github.py", "merge_pull")], defs


@pytest.mark.rule("MF-6", "D-25")
def test_a_run_id_listed_on_two_pages_counts_once() -> None:
    # a run added between two page fetches shifts the pages, so one run can come back twice
    a, b = _run("W", 1, workflow_id=7, started_at="a"), _run("V", 2, workflow_id=8)
    kept, older = mg.newest_per_workflow([a, b, _run("W", 1, workflow_id=7, started_at="a")])
    assert [r.run_id for r in kept] == [1, 2] and older == 0
    result = evaluate(runs=[a, b, _run("W", 1, workflow_id=7, started_at="a")])
    assert "2 GitHub Actions runs" in result.condition("ci").reason and "older" not in result.condition("ci").reason


# --- E19 redesign (BER-980): D-43 base, D-47 sent-back reason, D-49 Risk basis quotes ---------------------------


@pytest.mark.rule("D-43", "MF-10")
def test_gate_base_must_be_the_default_branch() -> None:
    """BER-989 (mi-bolt#512): a pull request that targets another branch than the repository's default one never merges."""
    result = evaluate(pr_patch={"base_ref": "release/2026-10"}, default_branch="main")
    c = result.condition("base")
    assert (c.passed, c.reason) == (False, "base release/2026-10 is not the default branch main")
    assert result.would_merge is False and [x.name for x in result.failed] == ["base"]
    ok = evaluate(default_branch="main").condition("base")
    assert (ok.passed, ok.reason) == (True, "base main is the default branch")
    assert evaluate(pr_patch={"base_ref": "develop"}, default_branch="develop").condition("base").passed


@pytest.mark.rule("D-43", "MF-10")
def test_gate_base_unknown_default_branch_fails() -> None:
    result = evaluate(default_branch=None)
    c = result.condition("base")
    assert (c.passed, c.reason) == (False, "the repository's default branch could not be read")
    assert result.would_merge is False


@pytest.mark.rule("D-43", "MF-10")
def test_gate_base_is_decided_so_ci_is_not_waited_for() -> None:
    result = evaluate(
        runs="s2_derived_runs_in_progress.json", pr_patch={"base_ref": "release/2026-10"}, default_branch="main"
    )
    assert result.pending is None and result.would_merge is False
    assert "still running" in result.condition("ci").reason  # not waited for: the base already said no


@pytest.mark.rule("D-43", "MF-10")
def test_base_is_the_tenth_condition_and_the_others_keep_their_place() -> None:
    assert CONDITION_NAMES[9] == "base" and CONDITION_NAMES.index("size") == 8
    assert [c.name for c in evaluate().conditions] == list(CONDITION_NAMES)


@pytest.mark.rule("D-43", "MF-10")
def test_shadow_comment_names_the_base_reason() -> None:
    pr = dataclasses.replace(doc_pr(), base_ref="release/2026-10")
    result = shadow_for(pr)
    for lang, word in (("en", "fail"), ("hu", "nem teljesül")):
        lines = mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[], lang=lang).split("\n")
        assert f"- base: {word} — base release/2026-10 is not the default branch main" in lines
    assert mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[]).startswith("mi-issue-forge: would have merged: no")


@pytest.mark.rule("MF-3", "D-47")
def test_gate_rounds_fails_for_a_pr_sent_back_before_the_restart() -> None:
    """BER-985 (mi-bolt#516): the same pull request after a restart never merges by itself."""
    result = evaluate(sent_back_reason=mg.SENT_BACK_BEFORE_RESTART_REASON)
    c = result.condition("rounds")
    assert (c.passed, c.reason) == (False, "this pull request was sent back before the restart")
    assert result.would_merge is False
    assert evaluate(sent_back_reason=mg.SENT_BACK_ONCE_REASON).condition("rounds").reason == "sent back once: no automatic merge"


@pytest.mark.rule("MF-3", "D-47")
def test_the_sent_back_reason_wins_over_the_bool_and_none_leaves_the_old_behaviour() -> None:
    both = evaluate(sent_back=True, sent_back_reason=mg.SENT_BACK_BEFORE_RESTART_REASON)
    assert both.condition("rounds").reason == mg.SENT_BACK_BEFORE_RESTART_REASON
    assert evaluate(sent_back=True, sent_back_reason=None).condition("rounds").reason == mg.SENT_BACK_ONCE_REASON
    assert evaluate(sent_back_reason=None).condition("rounds").passed


@pytest.mark.rule("MF-3", "D-47")
def test_a_new_pr_after_the_restart_may_merge() -> None:
    """The gate only reads the reason it is given: a new pull request has none, so the rounds condition passes."""
    result = evaluate(sent_back_reason=None, rounds_used=1)
    assert result.condition("rounds").passed and result.would_merge is True


@pytest.mark.rule("MF-4", "D-49")
def test_gate_risk_quote_not_in_the_diff_fails() -> None:
    """BER-1012 (mi-bolt#521): the reviewer quoted a line of cart.ts that the pull request does not have."""
    files = [PrFile("src/cart.ts", None, 1, 0, "@@ -1,2 +1,3 @@\n const a = 1;\n+const b = 2;\n const c = 3;\n")]
    review = FakeReview(risk_basis=("- `const total = items.length;` (src/cart.ts) — a rename, no behaviour",))
    result = evaluate(files=files, review=review, pr_patch={"changed_files": 1})
    c = result.condition("risk")
    assert c.passed is False
    assert c.reason == "Risk: LOW, but 1 quoted line not in the diff: `const total = items.length;` (src/cart.ts)"
    assert result.risk_quote_missing == ("`const total = items.length;` (src/cart.ts)",)
    assert result.would_merge is False


@pytest.mark.rule("MF-4", "D-49")
def test_gate_risk_quote_in_the_diff_passes_with_or_without_the_marker_and_spacing() -> None:
    files = [PrFile("src/cart.ts", None, 1, 1, "@@ -1,2 +1,2 @@\n-const a  =  1;\n+const b =   2;\n const c = 3;\n")]
    for quote in ("const b = 2;", "+const b = 2;", "const a = 1;", "const c = 3;"):
        review = FakeReview(risk_basis=(f"- `{quote}` (src/cart.ts) — trivial",))
        result = evaluate(files=files, review=review, pr_patch={"changed_files": 1})
        assert passed(result, "risk"), quote
        assert result.risk_quote_missing == ()


@pytest.mark.rule("MF-4", "D-49")
def test_gate_risk_quote_of_another_file_or_a_hunk_header_fails() -> None:
    files = [PrFile("src/a.ts", None, 1, 0, "@@ -1,1 +1,2 @@\n+const x = 1;\n"), PrFile("src/b.ts", None, 1, 0, "@@ -1 +1,2 @@\n+const y = 2;\n")]
    wrong_file = FakeReview(risk_basis=("- `const x = 1;` (src/b.ts) — trivial",))
    header = FakeReview(risk_basis=("- `@@ -1,1 +1,2 @@` (src/a.ts) — trivial",))
    for review in (wrong_file, header):
        result = evaluate(files=files, review=review, pr_patch={"changed_files": 2})
        assert not passed(result, "risk") and len(result.risk_quote_missing) == 1


@pytest.mark.rule("MF-4", "D-49")
def test_gate_risk_quote_lists_every_missing_line_once() -> None:
    files = [PrFile("src/a.ts", None, 1, 0, "@@ -1 +1,2 @@\n+const x = 1;\n")]
    review = FakeReview(
        risk_basis=(
            "- `const x = 1;` (src/a.ts) — present",
            "- `gone();` (src/a.ts) — absent",
            "- `gone();` (src/a.ts) — absent again",
            "- `other();` (src/zz.ts) — a file the pull request does not change",
        )
    )
    result = evaluate(files=files, review=review, pr_patch={"changed_files": 1})
    assert result.risk_quote_missing == ("`gone();` (src/a.ts)", "`other();` (src/zz.ts)")
    assert "2 quoted lines not in the diff" in result.condition("risk").reason


@pytest.mark.rule("MF-4", "D-49")
def test_gate_risk_quote_without_patch_fails() -> None:
    """A large or binary file has no patch from GitHub: the quote cannot be checked, so the gate says no."""
    files = [PrFile("assets/big.json", None, 900, 0, None)]
    review = FakeReview(risk_basis=('- `"a": 1` (assets/big.json) — data only',))
    result = evaluate(files=files, review=review, pr_patch={"changed_files": 1})
    assert not passed(result, "risk")
    assert result.condition("risk").reason == "Risk: LOW, but cannot check the quote: GitHub sends no patch for assets/big.json"
    assert result.risk_quote_missing == ()  # the reviewer cannot fix that: the caller must not send the review back
    assert result.would_merge is False


@pytest.mark.rule("MF-4", "D-49")
def test_gate_risk_not_low_or_without_quotes_has_nothing_missing() -> None:
    assert evaluate(review=FakeReview(risk="HIGH")).risk_quote_missing == ()
    assert evaluate(review=FakeReview(risk_basis=())).risk_quote_missing == ()
    assert evaluate().risk_quote_missing == ()


@pytest.mark.rule("MF-4", "D-49")
def test_gate_risk_quote_is_the_only_failed_condition_for_a_retry() -> None:
    """What ``_decide_approve`` (S5a) needs for ``auto_retry(..., "risk_quote")``: risk the only failure, quotes listed."""
    review = FakeReview(risk_basis=("- `not in the diff` (data/catalog/catalog.json) — hmm",))
    result = evaluate(review=review)
    assert [c.name for c in result.failed] == ["risk"] and result.risk_quote_missing
    other = evaluate(review=review, rounds_used=9)
    assert [c.name for c in other.failed] == ["rounds", "risk"]


@pytest.mark.rule("MF-4", "D-49")
def test_real_mode_risk_quote_reruns_the_review() -> None:
    """In real mode (AUTO_MERGE on) the missing quotes are in the result, so the caller can rerun the review."""
    review = FakeReview(risk_basis=("- `not in the diff` (data/catalog/catalog.json) — hmm",))
    result = evaluate(review=review, cfg=REAL_CFG, shadow=False)
    assert result.risk_quote_missing == ("`not in the diff` (data/catalog/catalog.json)",)
    assert [c.name for c in result.failed] == ["risk"]
    assert mg.failed_summary(result).startswith("risk: Risk: LOW, but 1 quoted line not in the diff")


@pytest.mark.rule("MF-4", "D-49")
def test_shadow_comment_names_the_risk_quote_reason() -> None:
    pr = doc_pr()
    result = shadow_for(pr, review=FakeReview(risk_basis=("- `nope` (data/catalog/catalog.json) — hmm",)))
    en = mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[]).split("\n")
    assert "- risk: fail — Risk: LOW, but 1 quoted line not in the diff: `nope` (data/catalog/catalog.json)" in en


# --- BER-985 (D-64, D-49): what Pixi can fix --------------------------------------------------------------------

CONFLICT = {"mergeable": False, "mergeable_state": "dirty"}


@pytest.mark.rule("MF-5", "D-64")
def test_conflict_is_pixi_fixable() -> None:
    result = evaluate(pr_patch=CONFLICT)
    assert [c.name for c in result.failed] == ["head_and_mergeable"]
    assert result.pixi_fixable == ("conflict",) and result.neutral == () and result.pending is None


@pytest.mark.rule("MF-5", "D-64")
def test_draft_moved_head_closed_are_not_pixi_fixable() -> None:
    assert evaluate(pr_patch={"draft": True}).pixi_fixable == ()  # a person's choice
    assert evaluate(review_head="0" * 40).pixi_fixable == ()  # the head moved after the review
    assert evaluate(pr_patch={"state": "closed"}).pixi_fixable == ()
    assert evaluate(pr_patch={"merged": True, "state": "closed"}).pixi_fixable == ()
    # a draft that also has a conflict is still a person's: the draft is the problem the program must not touch
    assert evaluate(pr_patch={**CONFLICT, "draft": True}).pixi_fixable == ()


@pytest.mark.rule("MF-6", "D-64")
def test_red_ci_is_pixi_fixable_running_is_pending() -> None:
    red = evaluate(runs="s2_derived_runs_failed.json")
    assert [c.name for c in red.failed] == ["ci"] and red.pixi_fixable == ("ci_red",)
    running = evaluate(runs="s2_derived_runs_in_progress.json")
    assert running.pending == PENDING_CI and running.pixi_fixable == ()


@pytest.mark.rule("MF-6", "D-64")
def test_running_ci_is_neutral_only_under_a_lone_conflict() -> None:
    running = "s2_derived_runs_in_progress.json"
    lone = evaluate(pr_patch=CONFLICT, runs=running)
    assert lone.pending is None and not passed(lone, "ci")  # CI is not waited for
    assert lone.pixi_fixable == ("conflict",) and lone.neutral == ("ci",)
    # a size failure besides the conflict: nothing is neutral, and the caller sees a second failed condition
    size = evaluate(pr_patch={**CONFLICT, "additions": 900}, runs=running)
    assert size.neutral == () and "size" in {c.name for c in size.failed}
    # a red CI under the conflict is not neutral
    both = evaluate(pr_patch=CONFLICT, runs="s2_derived_runs_failed.json")
    assert both.neutral == () and both.pixi_fixable == ("conflict", "ci_red")
    # a draft is not a lone conflict
    assert evaluate(pr_patch={**CONFLICT, "draft": True}, runs=running).neutral == ()


@pytest.mark.rule("MF-6", "D-64")
def test_ci_timeout_is_not_fixable() -> None:
    result = evaluate(runs="s2_derived_runs_in_progress.json", waited=3600.0)
    assert result.condition("ci").reason == "still running after 60 min"
    assert result.pixi_fixable == () and result.neutral == ()


@pytest.mark.rule("MF-4", "D-49")
def test_zero_quote_sets_risk_quote_none() -> None:
    result = evaluate(review=FakeReview(risk_basis=()))
    assert result.risk_quote_none is True and result.pixi_fixable == ("risk_quote_none",)
    assert result.condition("risk").reason == "Risk: LOW, but no quoted diff line in Risk basis"
    other = evaluate(review=FakeReview(risk="HIGH", risk_basis=()))
    assert other.risk_quote_none is False and other.pixi_fixable == ()
    missing = evaluate(review=FakeReview(risk_basis=("- `nope` (data/catalog/catalog.json) — hmm",)))
    assert missing.risk_quote_none is False and missing.pixi_fixable == ("risk_quote",)


@pytest.mark.rule("MF-4", "MF-5", "MF-6", "D-64", "D-49")
def test_fixable_codes_keep_the_order_risk_conflict_ci() -> None:
    result = evaluate(
        pr_patch=CONFLICT, runs="s2_derived_runs_failed.json", review=FakeReview(risk_basis=())
    )
    assert result.pixi_fixable == ("risk_quote_none", "conflict", "ci_red")


# --- 11 needs_person (BER-985 D-81, MF-11): the second classifier ------------------------------------------------------

YES_BASIS = '`- "maxSeats": 5,` (config/plans.json) — changes what every customer may buy'


def yes_review(**kwargs):
    return good_review(needs_person="yes", needs_person_basis=YES_BASIS, **kwargs)


@pytest.mark.rule("MF-11", "D-81")
def test_needs_person_is_last_and_the_others_keep_their_place() -> None:
    assert CONDITION_NAMES[-1] == "needs_person" and len(CONDITION_NAMES) == 11
    assert CONDITION_NAMES.index("base") == 9 and CONDITION_NAMES.index("size") == 8
    assert [c.name for c in evaluate().conditions][:10] == list(CONDITION_NAMES[:10])


@pytest.mark.rule("MF-11", "D-81")
def test_needs_person_no_passes_with_its_quote() -> None:
    c = evaluate().condition("needs_person")
    assert (c.passed, c.evaluated) == (True, True)
    assert c.reason == 'Needs a person: no — `"enabled": true,` (data/catalog/catalog.json) — catalogue data only'


@pytest.mark.rule("MF-11", "D-81")
def test_needs_person_yes_fails_even_with_risk_low() -> None:
    """Escalation only: Risk is LOW and everything else passes, and the change still waits for a person."""
    result = evaluate(review=yes_review())
    assert result.condition("risk").passed
    assert [c.name for c in result.failed] == ["needs_person"]
    assert result.condition("needs_person").reason == f"Needs a person: yes — {YES_BASIS}"
    assert result.would_merge is False and result.pending is None
    assert result.pixi_fixable == ()  # a person's: it is never sent back to Pixi


@pytest.mark.rule("MF-11", "D-81")
def test_needs_person_without_a_value_fails_safe() -> None:
    for value in (None, "", "maybe", "YES"):
        result = evaluate(review=good_review(needs_person=value))
        c = result.condition("needs_person")
        assert (c.passed, c.reason) == (False, mg.NEEDS_PERSON_MISSING_REASON), value
        assert result.would_merge is False
    assert mg.NEEDS_PERSON_MISSING_REASON == "no Needs a person line in the review"
    # a review object that has no such field at all (a caller that is not the parser) fails safe too

    class Old:
        verdict = "Approve"
        risk = "LOW"
        risk_basis = GOOD_BASIS

    assert not evaluate(review=Old()).condition("needs_person").passed


@pytest.mark.rule("MF-11", "D-81")
def test_needs_person_never_loosens_the_gate() -> None:
    """A "no" adds nothing: every other failure still fails."""
    assert evaluate(review=good_review(risk="HIGH")).would_merge is False
    assert evaluate(sent_back=True).would_merge is False
    assert evaluate().would_merge is True


@pytest.mark.rule("MF-11", "D-81", "E7_E8_WAIT")
def test_needs_person_yes_is_decided_so_ci_is_not_waited_for() -> None:
    result = evaluate(review=yes_review(), runs="s2_derived_runs_in_progress.json")
    assert result.pending is None and result.would_merge is False
    assert "still running" in result.condition("ci").reason  # not waited for: the second classifier already said so
    # with a "no" the same facts do wait
    assert evaluate(runs="s2_derived_runs_in_progress.json").pending == PENDING_CI


@pytest.mark.rule("MF-11", "D-81", "E8")
def test_shadow_comment_names_the_needs_person_reason() -> None:
    pr = doc_pr()
    result = shadow_for(pr, review=yes_review())
    for lang, word in (("en", "fail"), ("hu", "nem teljesül")):
        lines = mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[], lang=lang).split("\n")
        assert lines[0] == "mi-issue-forge: would have merged: no"
        assert f"- needs_person: {word} — Needs a person: yes — {YES_BASIS}" in lines
    log = mg.would_merge_log_fields(result, issue="BER-1", pr=pr, method="merge")
    assert log["would"] is False and log["failed"] == ["needs_person"]


@pytest.mark.rule("MF-11", "D-81", "E8")
def test_failed_summary_names_needs_person() -> None:
    result = evaluate(review=yes_review())
    assert mg.failed_summary(result) == f"needs_person: Needs a person: yes — {YES_BASIS}"


# --- BER-985 D-84: the behind-base measure in the shadow verdict -------------------------------------------------------------------


@pytest.mark.rule("D-84", "E8")
@pytest.mark.parametrize(
    ("behind_by", "en", "hu"),
    [
        (0, "Behind main: 0 commits (measured only; it does not change the verdict)",
         "Lemaradás a(z) main ághoz képest: 0 commit (csak mérés, az ítéletet nem változtatja)"),
        # BER-985 D-91: on a yes verdict a branch that is behind says what real mode would do first
        (1, "Would update the branch first: behind main by 1 commit; then merge after CI passes on the updated head (shadow mode: no update is made).",
         "Előbb frissíteném az ágat: 1 commit a lemaradás a(z) main ághoz képest; utána a frissített headen zöld CI után merge-elnék (merge-jelzés: frissítés nem történik)."),
        (5, "Would update the branch first: behind main by 5 commits; then merge after CI passes on the updated head (shadow mode: no update is made).",
         "Előbb frissíteném az ágat: 5 commit a lemaradás a(z) main ághoz képest; utána a frissített headen zöld CI után merge-elnék (merge-jelzés: frissítés nem történik)."),
        (None, "Behind main: unknown (the comparison could not be read; it does not change the verdict)",
         "Lemaradás a(z) main ághoz képest: ismeretlen (az összehasonlítás nem olvasható; az ítéletet nem változtatja)"),
    ],
)
def test_shadow_comment_behind_line(behind_by, en: str, hu: str) -> None:
    pr = doc_pr()
    result = shadow_for(pr)
    for lang, line in (("en", en), ("hu", hu)):
        lines = mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[], lang=lang, behind_by=behind_by).split("\n")
        assert line in lines
        at = lines.index(line)
        assert lines[at - 1].startswith(("Pull request:")) and lines[at + 1] == {"en": "Conditions:", "hu": "Feltételek:"}[lang]
    # it is no condition: the verdict and the conditions are the same whatever it says
    assert result.would_merge is True and [c.name for c in result.conditions] == list(CONDITION_NAMES)
    assert mg.shadow_comment(result, pr=pr, method="merge", non_blocking=[], behind_by=99).startswith(
        "mi-issue-forge: would have merged: yes\n"
    )


@pytest.mark.rule("D-84", "E8")
def test_shadow_comment_behind_line_names_the_base_of_the_pull_request() -> None:
    pr = dataclasses.replace(doc_pr(), base_ref="release/2026-10")
    text = mg.shadow_comment(shadow_for(pr), pr=pr, method="merge", non_blocking=[], behind_by=3)
    assert "Behind release/2026-10: 3 commits (measured only; it does not change the verdict)" in text.split("\n")
    assert text.startswith("mi-issue-forge: would have merged: no\n")  # the base is not the default branch: a no verdict
    # BER-985 D-91: on a yes verdict the update line names the base too
    yes_result = evaluate(shadow=True, cfg=SHADOW_CFG, default_branch="release/2026-10", pr_patch={"base_ref": "release/2026-10"})
    assert yes_result.would_merge is True
    yes = mg.shadow_comment(yes_result, pr=pr, method="merge", non_blocking=[], behind_by=3)
    assert "Would update the branch first: behind release/2026-10 by 3 commits; then merge after CI passes on the updated head (shadow mode: no update is made)." in yes.split("\n")


@pytest.mark.rule("D-84", "E8")
def test_would_merge_log_fields_carry_behind_by() -> None:
    pr = doc_pr()
    result = shadow_for(pr)
    plain = mg.would_merge_log_fields(result, issue="BER-990", pr=pr, method="merge")
    with_three = mg.would_merge_log_fields(result, issue="BER-990", pr=pr, method="merge", behind_by=3)
    assert plain["behind_by"] is None and with_three["behind_by"] == 3
    assert {k: v for k, v in with_three.items() if k not in ("behind_by", "would_update")} == {
        k: v for k, v in plain.items() if k not in ("behind_by", "would_update")
    }
    assert set(plain) == {"issue", "repo", "pr", "head_sha", "would", "failed", "method", "behind_by", "would_update"}
    assert json.dumps(plain)  # a number or null: JSON-compatible


# --- BER-985 D-91: the update check (vouch_update) and the head it lets pass -----------------------------------------------------

R = "1" * 40  # the reviewed head
N = "2" * 40  # the head after GitHub's update-branch
B = "3" * 40  # the base commit it merged in (the second parent)
M = "4" * 40  # where the reviewed head and the base diverged


def cf(name: str, status: str = "modified", tag: str = "", previous: str | None = None, sha: str | None = "") -> CompareFile:
    blob = f"blob-{name}-{tag}" if sha == "" else sha
    return CompareFile(name, previous, status, blob)


def cmp_(*files: CompareFile, merge_base: str | None = None, behind: int | None = 0, truncated: bool = False) -> Compare:
    return Compare("ahead", tuple(files), truncated, merge_base, 1, behind)


def vouch_for(
    *,
    parents=(R, B),
    on_base=True,
    added=None,
    gained=None,
    own=None,
    default=True,
):
    """A clean update unless a keyword changes one answer: the base gained two files, the pull request changed one other."""
    base_gain = (cf("docs/base.md"), cf("src/base.py"))
    return mg.vouch_update(
        reviewed=R, head=N, parents=parents, base_parent_on_base=on_base,
        added=added if added is not None else cmp_(*base_gain, merge_base=R, behind=0),
        gained=gained if gained is not None else cmp_(*base_gain, merge_base=M, behind=1),
        own=own if own is not None else cmp_(cf("src/pr.py"), merge_base=M, behind=2),
    )


@pytest.mark.rule("D-91")
def test_vouch_accepts_a_clean_update() -> None:
    v = vouch_for()
    assert v == mg.Vouch(R, N, B, True, "ok", None)
    # the first parent need not be the reviewed commit (the 2nd and 3rd update): the reviewed one is in the history
    assert vouch_for(parents=("5" * 40, B)).ok is True


@pytest.mark.rule("D-91")
def test_vouch_refuses_an_extra_file() -> None:
    base_gain = (cf("docs/base.md"), cf("src/base.py"))
    v = vouch_for(added=cmp_(*base_gain, cf("src/evil.py"), merge_base=R))
    assert (v.ok, v.why, v.file, v.base_parent) == (False, "extra_change", "src/evil.py", B)


@pytest.mark.rule("D-91")
def test_vouch_refuses_the_same_file_with_other_bytes() -> None:
    v = vouch_for(added=cmp_(cf("docs/base.md", tag="evil"), cf("src/base.py"), merge_base=R))
    assert (v.ok, v.why, v.file) == (False, "extra_change", "docs/base.md")


@pytest.mark.rule("D-91")
def test_vouch_refuses_a_left_out_base_change() -> None:
    v = vouch_for(added=cmp_(cf("docs/base.md"), merge_base=R))
    assert (v.ok, v.why, v.file) == (False, "extra_change", "src/base.py")


@pytest.mark.rule("D-91")
def test_vouch_refuses_a_reverted_reviewed_change() -> None:
    """The merge undoes the review's own change: the pull request's file shows in what the head adds, and the base did
    not gain it."""
    v = vouch_for(added=cmp_(cf("docs/base.md"), cf("src/base.py"), cf("src/pr.py"), merge_base=R))
    assert (v.ok, v.why, v.file) == (False, "extra_change", "src/pr.py")


@pytest.mark.rule("D-91")
def test_vouch_refuses_a_file_both_sides_changed_even_with_the_base_bytes() -> None:
    """The head carries the base's bytes for a file the pull request changed too: what it adds equals what the base
    gained, and it is still refused (git merged it cleanly, but the reviewer never saw that content)."""
    shared = cf("src/shared.py")
    v = vouch_for(
        added=cmp_(cf("docs/base.md"), shared, merge_base=R),
        gained=cmp_(cf("docs/base.md"), shared, merge_base=M, behind=1),
        own=cmp_(cf("src/shared.py", tag="mine"), merge_base=M, behind=2),
    )
    assert (v.ok, v.why, v.file) == (False, "overlap", "src/shared.py")


@pytest.mark.rule("D-91")
def test_vouch_overlap_sees_the_old_name_of_a_rename_in_the_pull_requests_own_change() -> None:
    """The pull request renamed a -> b; the base gained an edit of a. The base edit is on a path the pull request moved, so
    it is a file both sides touched, even though its filename is not in the pull request's list of new names."""
    gained_edit = cf("src/old_name.py")
    v = vouch_for(
        added=cmp_(gained_edit, merge_base=R),
        gained=cmp_(gained_edit, merge_base=M, behind=1),
        own=cmp_(cf("src/new_name.py", "renamed", previous="src/old_name.py"), merge_base=M, behind=2),
    )
    assert (v.ok, v.why, v.file) == (False, "overlap", "src/old_name.py")


@pytest.mark.rule("D-91")
def test_vouch_overlap_sees_the_old_name_of_a_rename() -> None:
    renamed = cf("src/new_name.py", "renamed", previous="src/old_name.py")
    v = vouch_for(
        added=cmp_(renamed, merge_base=R),
        gained=cmp_(renamed, merge_base=M, behind=1),
        own=cmp_(cf("src/old_name.py"), merge_base=M, behind=2),
    )
    assert (v.ok, v.why, v.file) == (False, "overlap", "src/old_name.py")
    # the same rename on both lists, no clash: fine
    assert vouch_for(added=cmp_(renamed, merge_base=R), gained=cmp_(renamed, merge_base=M, behind=1)).ok is True
    # a rename that differs in its old path is an extra change
    other = cf("src/new_name.py", "renamed", previous="src/elsewhere.py", sha=renamed.sha)
    assert vouch_for(added=cmp_(other, merge_base=R), gained=cmp_(renamed, merge_base=M, behind=1)).why == "extra_change"


@pytest.mark.rule("D-91")
@pytest.mark.parametrize("parents", [(), (R,), (R, B, "5" * 40)])
def test_vouch_refuses_one_or_three_parents(parents) -> None:
    v = vouch_for(parents=parents)
    assert (v.ok, v.why, v.base_parent) == (False, "not_a_merge", None)


@pytest.mark.rule("D-91")
@pytest.mark.parametrize("on_base", [False, None])
def test_vouch_refuses_a_second_parent_off_the_base(on_base) -> None:
    v = vouch_for(on_base=on_base)
    assert (v.ok, v.why, v.base_parent) == (False, "base_parent_not_on_base", B)


@pytest.mark.rule("D-91")
@pytest.mark.parametrize(
    "added",
    [
        cmp_(cf("docs/base.md"), cf("src/base.py"), merge_base=M),  # the reviewed commit is not the merge base
        cmp_(cf("docs/base.md"), cf("src/base.py"), merge_base=R, behind=1),  # the head is behind the reviewed commit
        cmp_(cf("docs/base.md"), cf("src/base.py"), merge_base=None),
        cmp_(cf("docs/base.md"), cf("src/base.py"), merge_base=R, behind=None),
    ],
)
def test_vouch_refuses_a_head_without_the_reviewed_commit(added) -> None:
    v = vouch_for(added=added)
    assert (v.ok, v.why) == (False, "reviewed_not_in_head")
    assert mg.vouch_update(
        reviewed=R, head=N, parents=(R, B), base_parent_on_base=True, added=None, gained=None, own=None
    ).why == "reviewed_not_in_head"


@pytest.mark.rule("D-91")
def test_vouch_refuses_a_cut_list_or_an_entry_without_a_blob_sha() -> None:
    base_gain = (cf("docs/base.md"), cf("src/base.py"))
    for which in ("added", "gained", "own"):
        cut = {
            "added": cmp_(*base_gain, merge_base=R, truncated=True),
            "gained": cmp_(*base_gain, merge_base=M, behind=1, truncated=True),
            "own": cmp_(cf("src/pr.py"), merge_base=M, behind=2, truncated=True),
        }
        assert vouch_for(**{which: cut[which]}).why == "list_cut", which
    nosha = cmp_(cf("docs/base.md", sha=None), cf("src/base.py"), merge_base=R)
    assert vouch_for(added=nosha).why == "list_cut"
    assert vouch_for(own=cmp_(cf("src/pr.py", sha=None), merge_base=M, behind=2)).why == "list_cut"


@pytest.mark.rule("D-91")
def test_vouch_compares_a_removed_file_by_status_not_by_sha() -> None:
    gone_a = CompareFile("docs/gone.md", None, "removed", "x" * 40)
    gone_b = CompareFile("docs/gone.md", None, "removed", None)
    v = vouch_for(
        added=cmp_(gone_a, cf("src/base.py"), merge_base=R),
        gained=cmp_(gone_b, cf("src/base.py"), merge_base=M, behind=1),
    )
    assert v.ok is True
    # the same name as a modification is not a removal
    v = vouch_for(added=cmp_(cf("docs/gone.md"), cf("src/base.py"), merge_base=R), gained=cmp_(gone_b, cf("src/base.py"), merge_base=M, behind=1))
    assert (v.ok, v.why) == (False, "extra_change")


@pytest.mark.rule("D-91")
def test_vouch_with_nothing_gained_and_nothing_added_is_ok() -> None:
    assert vouch_for(added=cmp_(merge_base=R), gained=cmp_(merge_base=M, behind=1)).ok is True


@pytest.mark.rule("D-91")
def test_vouch_needs_the_other_two_reads_once_the_first_checks_pass() -> None:
    with pytest.raises(ValueError):
        mg.vouch_update(
            reviewed=R, head=N, parents=(R, B), base_parent_on_base=True, added=cmp_(merge_base=R), gained=None, own=None
        )


@pytest.mark.rule("D-91")
def test_vouch_why_texts_say_the_same_in_both_languages() -> None:
    assert set(mg.VOUCH_WHY["en"]) == set(mg.VOUCH_WHY["hu"]) == {
        "not_a_merge", "base_parent_not_on_base", "reviewed_not_in_head", "list_cut", "overlap", "extra_change",
    }
    for lang in ("en", "hu"):
        for why in mg.VOUCH_WHY[lang]:
            assert {n for n in ("{base}", "{file}") if n in mg.VOUCH_WHY[lang][why]} == {
                n for n in ("{base}", "{file}") if n in mg.VOUCH_WHY["en"][why]
            }
    v = mg.Vouch(R, N, B, False, "overlap", "src/shared.py")
    assert mg.vouch_why_text(v, "main", "en") == "the base and the pull request changed the same file: `src/shared.py`"
    assert mg.vouch_why_text(v, "main", "hu") == "az alapág és a pull request ugyanazt a fájlt módosította: `src/shared.py`"
    v = mg.Vouch(R, N, B, False, "extra_change", "src/evil.py")
    assert mg.vouch_why_text(v, "main", "en") == "it changes `src/evil.py` differently from what main gained"
    assert mg.vouch_why_text(v, "main", "hu") == "a(z) `src/evil.py` fájlt másként módosítja, mint ahogy a(z) main ágon változott"
    v = mg.Vouch(R, N, B, False, "base_parent_not_on_base")
    assert mg.vouch_why_text(v, "release", "en") == "its second parent is not a commit of release"
    assert mg.vouch_why_text(mg.Vouch(R, N, None, False, "not_a_merge"), "main", "hu") == "az új head nem kétszülős merge-commit"


def vouched_pr(**patch):
    return {"head_sha": N, **patch}


@pytest.mark.rule("D-91", "E7", "MF-5")
def test_head_passes_on_a_vouched_head() -> None:
    v = mg.Vouch(R, N, B, True, "ok")
    result = evaluate(pr_patch=vouched_pr(), review_head=R, vouch=v)
    head = result.condition("head_and_mergeable")
    assert head.passed is True
    assert head.reason == f"head {N[:7]} is the reviewed {R[:7]} with main merged in at {B[:7]} (update-branch; it adds only what main gained)"
    assert result.would_merge is True and [c.name for c in result.conditions] == list(CONDITION_NAMES)
    # the pull request's own base branch is named, not a literal
    other = evaluate(pr_patch=vouched_pr(base_ref="release/2026-10"), review_head=R, vouch=v, default_branch="release/2026-10")
    assert "with release/2026-10 merged in" in other.condition("head_and_mergeable").reason
    # the rest of the head condition is checked as before: a draft, a conflict, a pending mergeable
    assert evaluate(pr_patch=vouched_pr(draft=True), review_head=R, vouch=v).condition("head_and_mergeable").passed is False
    conflict = evaluate(pr_patch=vouched_pr(mergeable=False, mergeable_state="dirty"), review_head=R, vouch=v)
    assert conflict.pixi_fixable == ("conflict",)
    assert evaluate(pr_patch=vouched_pr(mergeable=None), review_head=R, vouch=v).pending == PENDING_MERGEABLE


@pytest.mark.rule("D-91", "E7", "MF-5")
def test_head_ignores_a_vouch_that_is_not_ok_or_for_another_head() -> None:
    not_moved = f"head {N[:7]} is not the reviewed {R[:7]}"
    for v in (
        mg.Vouch(R, N, B, False, "extra_change", "x"),  # not ok
        mg.Vouch(R, "9" * 40, B, True, "ok"),  # another head
        mg.Vouch("9" * 40, N, B, True, "ok"),  # another reviewed commit
        None,
    ):
        result = evaluate(pr_patch=vouched_pr(), review_head=R, vouch=v)
        assert result.condition("head_and_mergeable").reason == not_moved, v
        assert result.would_merge is False
    # a head that did not move keeps today's text, with or without a vouch
    same = evaluate(vouch=mg.Vouch(R, R, B, True, "ok"), review_head=None)
    assert same.condition("head_and_mergeable").reason.endswith("is the reviewed commit; open, not draft, mergeable")


@pytest.mark.rule("D-91", "E8")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_shadow_comment_would_update_line_only_on_a_yes_verdict_that_is_behind(lang) -> None:
    pr = doc_pr()
    yes = shadow_for(pr)
    no = shadow_for(pr, review=FakeReview(risk="HIGH"))
    update = {
        "en": "Would update the branch first: behind main by {n}; then merge after CI passes on the updated head (shadow mode: no update is made).",
        "hu": "Előbb frissíteném az ágat: {n} a lemaradás a(z) main ághoz képest; utána a frissített headen zöld CI után merge-elnék (merge-jelzés: frissítés nem történik).",
    }[lang]
    old = {
        "en": "Behind main: {n} (measured only; it does not change the verdict)",
        "hu": "Lemaradás a(z) main ághoz képest: {n} (csak mérés, az ítéletet nem változtatja)",
    }[lang]
    count = {"en": "3 commits", "hu": "3 commit"}[lang]
    lines = mg.shadow_comment(yes, pr=pr, method="merge", non_blocking=[], lang=lang, behind_by=3).split("\n")
    assert update.format(n=count) in lines and old.format(n=count) not in lines
    # a yes verdict that is not behind, or unknown, and every no verdict keep the D-84 lines
    assert old.format(n={"en": "0 commits", "hu": "0 commit"}[lang]) in mg.shadow_comment(yes, pr=pr, method="merge", non_blocking=[], lang=lang, behind_by=0).split("\n")
    assert "Would update" not in mg.shadow_comment(yes, pr=pr, method="merge", non_blocking=[], lang=lang, behind_by=None)
    lines = mg.shadow_comment(no, pr=pr, method="merge", non_blocking=[], lang=lang, behind_by=3).split("\n")
    assert old.format(n=count) in lines and update.format(n=count) not in lines
    assert mg.shadow_comment(yes, pr=pr, method="merge", non_blocking=[], lang="en", behind_by=1).count(
        "behind main by 1 commit;"
    ) == 1


@pytest.mark.rule("D-91", "E8")
def test_would_merge_log_fields_carry_would_update() -> None:
    pr = doc_pr()
    yes, no = shadow_for(pr), shadow_for(pr, review=FakeReview(risk="HIGH"))
    field = lambda result, behind: mg.would_merge_log_fields(result, issue="BER-1", pr=pr, method="merge", behind_by=behind)["would_update"]  # noqa: E731
    assert (field(yes, 3), field(yes, 0), field(yes, None), field(no, 3), field(no, 0)) == (True, False, None, False, False)
