"""Merge refusals are routed from a fresh pull request read."""

import dataclasses

import httpx
import pytest
from _mi_issue_forge_fakes import GREEN, RED, approve_review, resolve_human
from test_mi_issue_forge_engine import BRANCH, CFG, bodies, happy_world, run

from workflows.mi_issue_forge.github import GitHubClient


def refused_world(after_refusal):
    world = happy_world()
    original = world.github.merge_pull
    calls = []

    def merge(repo, number, **kwargs):
        calls.append((repo, number))
        if len(calls) == 1:
            after_refusal(world)
            return {"merged": False, "status": 405, "message": "exact refusal"}
        return original(repo, number, **kwargs)

    world.github.merge_pull = merge
    return world, calls


def test_unknown_first_read_calls_merge_without_waiting():
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["unknown"]
    assert run(world)["status"] == "merged"
    assert not any(
        "merge.retry" in step or "merge.wait" in step for step in world.sleeps
    )


@pytest.mark.parametrize("state", ["blocked", "draft", "false", "clean"])
def test_refusal_asks_with_answer_and_state_before_another_call(state):
    def obstacle(w):
        w.github.mergeable_states["acme/api"] = [state]
        if state in ("false", "draft"):
            original = w.github.pull

            def pull(repo, number):
                info = original(repo, number)
                if w.github.mergeable_states.get(repo):
                    if state == "false":
                        info["mergeable"] = False
                    else:
                        info["draft"] = True
                        info["mergeable_state"] = "clean"
                return info

            w.github.pull = pull

    world, calls = refused_world(obstacle)
    at_help = []

    def clear(w):
        at_help.append(len(calls))
        w.github.mergeable_states.clear()

    world.humans["human"] = [resolve_human(clear)]
    assert run(world)["status"] == "merged"
    assert at_help == [1] and len(calls) == 2
    assert "exact refusal" in bodies(world)
    value = "false" if state == "false" else "true"
    assert (
        f"GitHub reports mergeable: {value}, mergeable_state: {'clean' if state == 'draft' else state}"
        in bodies(world)
    )


def test_refusal_then_behind_updates_branch():
    world, calls = refused_world(
        lambda w: w.github.mergeable_states.__setitem__("acme/api", ["behind"])
    )
    original = world.github.update_branch

    def update(repo, number, sha):
        world.github.mergeable_states.clear()
        return original(repo, number, sha)

    world.github.update_branch = update
    world.humans["review"].append(approve_review)
    assert run(world)["status"] == "merged"
    assert world.github.updated == [("acme/api", 1)] and len(calls) == 2


def test_refusal_then_dirty_runs_conflict_fixer():
    world, calls = refused_world(
        lambda w: w.github.mergeable_states.__setitem__("acme/api", ["dirty"])
    )
    world.humans["review"].append(approve_review)

    def conflict(w, text, kwargs):
        w.github.mergeable_states.clear()
        from _mi_issue_forge_fakes import change_answer, push_all

        return change_answer(
            push_all(
                w,
                text,
                resolutions=[{"file": "src/button.ts", "rationale": "kept both"}],
            )
        )

    world.responses["conflict"] = [conflict]
    assert run(world)["status"] == "merged"
    assert world.roles().count("conflict") == 1 and len(calls) == 2


def test_refusal_then_moved_head_restarts_review():
    world, calls = refused_world(lambda w: w.github.push("acme/api", BRANCH))
    world.humans["review"].append(approve_review)
    assert run(world)["status"] == "merged"
    assert len(calls) == 2 and world.roles().count("risk") == 2


def test_refusal_then_red_ci_fixed_without_push_calls_merge():
    world, calls = refused_world(
        lambda w: w.github.ci.__setitem__("sha0001", [list(RED)])
    )
    world.humans["human"] = [
        resolve_human(lambda w: w.github.ci.__setitem__("sha0001", [list(GREEN)]))
    ]
    assert (
        run(world, dataclasses.replace(CFG, ci_fix_max_attempts=0))["status"]
        == "merged"
    )
    assert len(calls) == 2 and "exact refusal" not in bodies(world)


def test_refusal_then_unknown_retries_after_sleep():
    times = []

    def refuse(w):
        times.append(w.now)
        w.github.mergeable_states["acme/api"] = ["unknown"]

    world, calls = refused_world(refuse)
    world.on_sleep = lambda w, name: (
        times.append(w.now) if ":merge.retry." in name else None
    )
    assert run(world)["status"] == "merged"
    assert len(calls) == 2
    assert len([s for s in world.sleeps if ":merge.retry." in s]) == 1
    assert times[1] - times[0] == CFG.mergeable_poll_seconds


def test_unknown_retries_stop_then_help_resets_refusal():
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["unknown"]
    world.github.merge_results = [
        {"merged": False, "status": 405, "message": f"answer {i}"} for i in range(3)
    ]
    original = world.github.merge_pull
    calls = []
    at_help = []

    def merge(repo, number, **kwargs):
        calls.append((repo, number))
        return original(repo, number, **kwargs)

    world.github.merge_pull = merge
    world.humans["human"] = [resolve_human(lambda w: at_help.append(len(calls)))]
    assert (
        run(world, dataclasses.replace(CFG, mergeable_max_polls=2))["status"]
        == "merged"
    )
    assert at_help == [3] and len(calls) == 4
    assert len([s for s in world.sleeps if ":merge.retry." in s]) == 2
    assert "answer 2" in bodies(world) and "mergeable: null" in bodies(world)


def test_unmerged_answer_reports_message():
    world = happy_world()
    world.github.merge_results = [
        {"merged": False, "message": "Base branch was modified"}
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "Base branch was modified" in bodies(world)


def github(handler):
    return GitHubClient(
        token="t",
        http_client=httpx.Client(
            base_url="https://api.github.com", transport=httpx.MockTransport(handler)
        ),
    )


def test_merge_pull_preserves_message_only_for_unmerged_response():
    for merged in (False, True):
        client = github(
            lambda request, merged=merged: httpx.Response(
                200,
                json={
                    "merged": merged,
                    "message": "Base branch was modified",
                    "sha": "abc",
                },
            )
        )
        result = client.merge_pull(
            "acme/api", 1, sha="abc", method="merge", title="t", message="m"
        )
        expected = {"merged": merged, "sha": "abc"}
        if not merged:
            expected["message"] = "Base branch was modified"
        assert result == expected


def test_draft_flag_asks_before_first_merge():
    world = happy_world()
    original = world.github.pull
    draft = [True]
    calls = []

    def pull(repo, number):
        info = original(repo, number)
        info["draft"] = draft[0]
        return info

    world.github.pull = pull
    world.humans["human"] = [
        resolve_human(
            lambda w: (calls.append(len(w.github.merges)), draft.__setitem__(0, False))
        )
    ]
    assert run(world)["status"] == "merged"
    assert calls == [0]


def test_refusal_then_red_ci_runs_fixer():
    world, calls = refused_world(
        lambda w: w.github.ci.__setitem__("sha0001", [list(RED)])
    )
    world.humans["review"].append(approve_review)
    assert run(world)["status"] == "merged"
    assert world.roles().count("ci_fix") == 1
    assert len(calls) == 2 and world.github.merges[0]["sha"] == "sha0002"


def test_head_moves_during_retry_sleep_restarts_review():
    world, calls = refused_world(
        lambda w: w.github.mergeable_states.__setitem__("acme/api", ["unknown"])
    )
    world.humans["review"].append(approve_review)

    def move(w, name):
        if ":merge.retry." in name:
            w.github.push("acme/api", BRANCH)
            w.github.mergeable_states.clear()

    world.on_sleep = move
    assert run(world)["status"] == "merged"
    assert len(calls) == 2 and world.roles().count("risk") == 2


def test_unmerged_retry_reports_latest_state():
    world = happy_world()
    world.github.mergeable_states["acme/api"] = ["unknown"]
    world.github.merge_results = [
        {"merged": False, "status": 405, "message": "pending"},
        {"merged": False, "message": "still refused"},
    ]
    world.humans["human"] = [resolve_human()]
    assert run(world)["status"] == "merged"
    assert "still refused" in bodies(world)
    assert "mergeable: null, mergeable_state: unknown" in bodies(world)


def test_refusal_message_survives_new_head_and_later_help():
    world, calls = refused_world(lambda w: w.github.push("acme/api", BRANCH))

    def approve_then_block(w):
        approve_review(w)
        w.github.mergeable_states["acme/api"] = ["blocked"]

    world.humans["review"].append(approve_then_block)
    world.humans["human"] = [resolve_human(lambda w: w.github.mergeable_states.clear())]
    assert run(world)["status"] == "merged"
    assert len(calls) == 2 and "exact refusal" in bodies(world)


def test_refusal_then_flaky_fixer_recovers_same_head():
    from _mi_issue_forge_fakes import DIAGNOSIS, change_answer, repo_entry, scope_of

    world, calls = refused_world(
        lambda w: w.github.ci.__setitem__("sha0001", [list(RED)])
    )
    world.responses["ci_fix"] = [
        lambda w, t, k: change_answer(
            [
                repo_entry(
                    r, b, "", diagnosis={**DIAGNOSIS, "failure_type": "flaky_or_infra"}
                )
                for r, b in scope_of(t)
            ]
        )
    ]
    assert run(world)["status"] == "merged"
    assert world.roles().count("ci_fix") == 1
    assert len(calls) == 2 and world.github.merges[0]["sha"] == "sha0001"
    assert "exact refusal" not in bodies(world)


@pytest.mark.parametrize("state", ["blocked", "clean"])
def test_state_change_during_retry_sleep_asks_before_merge(state):
    world, calls = refused_world(
        lambda w: w.github.mergeable_states.__setitem__("acme/api", ["unknown"])
    )
    at_help = []

    def change(w, name):
        if ":merge.retry." in name:
            w.github.mergeable_states["acme/api"] = [state]

    world.on_sleep = change
    world.humans["human"] = [
        resolve_human(
            lambda w: (at_help.append(len(calls)), w.github.mergeable_states.clear())
        )
    ]
    assert run(world)["status"] == "merged"
    assert at_help == [1]
    assert "exact refusal" in bodies(world)
    assert f"mergeable_state: {state}" in bodies(world)


def test_ci_turns_red_during_retry_sleep_runs_fixer_before_merge():
    world, calls = refused_world(
        lambda w: w.github.mergeable_states.__setitem__("acme/api", ["unknown"])
    )
    world.humans["review"].append(approve_review)

    def change(w, name):
        if ":merge.retry." in name:
            w.github.ci["sha0001"] = [list(RED)]
            w.github.mergeable_states.clear()

    world.on_sleep = change
    assert run(world)["status"] == "merged"
    assert world.roles().count("ci_fix") == 1
    assert len(calls) == 2 and world.github.merges[0]["sha"] == "sha0002"
