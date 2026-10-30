"""Implementation resumes using the saved sandbox decision."""

import pytest
from _mi_issue_forge_fakes import (
    DEFAULTS,
    FakePull,
    change_answer,
    repo_entry,
    resolve_human,
    scope_of,
)
from test_mi_issue_forge_engine import BRANCH, bodies, happy_world
from test_mi_issue_forge_interrupt import cancel, interrupted
from test_mi_issue_forge_resume import (
    KEY,
    NEW_BRANCH,
    ResumeContext,
    Stopped,
    resume,
    stopped_run,
)

from workflows.mi_issue_forge import labels


def stopped_implementation(push=True):
    world = happy_world()
    world.github.branches[("acme/api", "main")] = "base"

    def stop(w, text, kwargs):
        if push:
            w.github.push("acme/api", BRANCH)
        w.tracker.human_add(labels.STOP)
        return interrupted(w, text, kwargs)

    world.responses["implement"] = [stop, DEFAULTS["implement"]]
    world.humans["stop"] = [cancel]
    stopped_run(world)
    saved = world.kv[KEY]["stopped_turn"]
    world.tracker.human_remove(labels.STOP)
    return world, saved


def no_push(w, text, kwargs):
    return change_answer([repo_entry(r, b, "") for r, b in scope_of(text)])


@pytest.mark.parametrize("exists", [True, False])
def test_saved_sandbox_decides_branch_and_thread(exists):
    world, saved = stopped_implementation()
    world.github.pulls[("acme/api", 1)] = FakePull("acme/api", 1, BRANCH, "main")
    seen = []

    def implement(w, text, kwargs):
        seen.append((list(w.github.deleted), list(w.github.closed)))
        return DEFAULTS["implement"](w, text, kwargs)

    world.responses["implement"] = [implement]
    ctx = ResumeContext(world)
    ctx.thread_status_script = [exists]
    assert resume(world, ctx=ctx)["status"] == "merged"
    assert ctx.thread_status_calls == [saved["thread"]]
    call = world.calls("implement")[-1]
    assert (call["kwargs"]["thread_key"] == saved["thread"]) == exists
    assert call["text"].startswith("A person stopped") == exists
    assert (("acme/api", BRANCH) in seen[0][0]) != exists
    assert (("acme/api", 1) in seen[0][1]) != exists
    assert any(
        p.branch == (BRANCH if exists else NEW_BRANCH)
        for p in world.github.pulls.values()
    )
    notice = "The sandbox is gone, so the implementation starts again in a new sandbox on a new branch."
    assert bodies(world).count(notice) == (0 if exists else 1)


def test_saved_commit_is_result_even_without_another_push():
    world, saved = stopped_implementation()
    head = world.github.branch_head("acme/api", BRANCH)
    world.responses["implement"] = [no_push]
    ctx = ResumeContext(world)
    assert resume(world, ctx=ctx)["status"] == "merged"
    assert ctx.thread_status_calls == [saved["thread"]]
    assert any(
        p.branch == BRANCH and world.github.branch_head(p.repo, p.branch) == head
        for p in world.github.pulls.values()
    )
    assert "Implementation found nothing to change" not in bodies(world)


def test_unchanged_kept_branch_asks_for_help():
    world, _ = stopped_implementation(push=False)
    world.github.branches[("acme/api", BRANCH)] = "base"
    world.responses["implement"] = [no_push]
    world.humans["human"] = [cancel]
    with pytest.raises(Stopped):
        resume(world)
    assert not world.github.pulls
    assert "Implementation found nothing to change" in bodies(world)


def test_unchanged_kept_branch_behind_advanced_base_asks_for_help():
    world, saved = stopped_implementation(push=False)
    world.github.branches[("acme/api", BRANCH)] = "base"
    world.github.branches[("acme/api", "main")] = "advanced"
    compare = world.github.compare
    comparisons = []

    def compare_behind(repo, base, head):
        comparisons.append((repo, base, head))
        if (repo, base, head) == ("acme/api", "advanced", "base"):
            return []
        return compare(repo, base, head)

    world.github.compare = compare_behind
    world.responses["implement"] = [no_push]
    world.humans["human"] = [cancel]
    ctx = ResumeContext(world)
    with pytest.raises(Stopped):
        resume(world, ctx=ctx)
    assert ctx.thread_status_calls == [saved["thread"]]
    assert comparisons.count(("acme/api", "advanced", "base")) == 1
    assert not world.github.pulls
    assert "Implementation found nothing to change" in bodies(world)


@pytest.mark.parametrize("exists", [True, False])
def test_failed_existence_read_asks_help_and_retries(exists):
    world, saved = stopped_implementation()
    world.humans["human"] = [resolve_human()]
    ctx = ResumeContext(world)
    ctx.thread_status_script = [RuntimeError("unavailable")] * 3 + [exists]
    assert resume(world, ctx=ctx)["status"] == "merged"
    assert ctx.thread_status_calls == [saved["thread"]] * 4
    assert bodies(world).count("Technical failure in step “thread.status”") == 1
    assert (
        world.calls("implement")[-1]["kwargs"]["thread_key"] == saved["thread"]
    ) == exists


def test_resume_replay_reuses_status_step():
    world, _ = stopped_implementation()
    ctx = ResumeContext(world)
    result = resume(world, ctx=ctx)
    replay = ResumeContext(world, memo=dict(ctx.memo))
    assert resume(world, ctx=replay) == result
    assert replay.thread_status_calls == []


def test_waits_for_slot_before_reading_sandbox():
    from test_mi_issue_forge_concurrency import register_holders
    from test_mi_issue_forge_resume import _slot_holder

    world, saved = stopped_implementation()
    world.kv["slots:linear"] = {
        "holders": {
            "a": _slot_holder("a"),
            "b": _slot_holder("b"),
            "c": _slot_holder("c", "extra"),
        },
        "queue": [],
    }
    register_holders(world, "a", "b", "c")

    def free(w, name):
        if "slot.wait." in name:
            del w.kv["slots:linear"]["holders"]["a"]
            w.on_sleep = None

    world.on_sleep = free
    ctx = ResumeContext(world)
    assert resume(world, ctx=ctx)["status"] == "merged"
    assert ctx.thread_status_calls == [saved["thread"]]
    status = next(
        i for i, name in enumerate(ctx.step_names) if name.startswith("thread.status.")
    )
    wait = next(i for i, name in enumerate(ctx.step_names) if "slot.wait." in name)
    assert any(
        name.startswith("slot.take.") for name in ctx.step_names[wait + 1 : status]
    )
