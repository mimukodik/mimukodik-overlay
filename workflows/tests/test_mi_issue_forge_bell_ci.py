"""CI bell observations and re-run identities."""

from workflows.mi_issue_forge.ci import CiResult, evaluate_ci


def test_actions_attempt_identities_round_trip():
    result = evaluate_ci(
        [
            {
                "name": "test",
                "status": "completed",
                "conclusion": "failure",
                "app": "github-actions",
                "id": 10,
                "attempt": 2,
            },
            {
                "name": "other",
                "status": "completed",
                "conclusion": "success",
                "app": "other",
                "id": 11,
            },
        ],
        [],
    )
    assert result.runs == ("10/2",)
    assert CiResult.from_dict(result.to_dict()) == result


def test_green_first_observation_and_order():
    from _mi_issue_forge_fakes import FakeContext
    from test_mi_issue_forge_engine import happy_world, run

    world = happy_world()
    ctx = FakeContext(world)
    assert run(world, ctx=ctx)["status"] == "merged"
    names = ctx.step_names
    read = next(i for i, name in enumerate(names) if "ci.read.acme/api" in name)
    assert "github.pr.head.acme/api" in names[read - 1]
    subscribe = max(
        i for i, name in enumerate(names[:read]) if "bell.subscribe." in name
    )
    issue = next(i for i in range(subscribe + 1, read) if ":issue.read" in names[i])
    head = next(i for i in range(issue + 1, read) if ":github.pr.head." in names[i])
    assert subscribe < issue < head < read
    bell = next(value for key, value in world.bells.items() if key.endswith(":ci"))
    assert bell["topics"] == {
        (("issue_id", world.tracker.issue.id), ("kind", "linear_issue")),
        (("head_sha", "sha0001"), ("kind", "github_ci"), ("repository", "acme/api")),
    }
    assert ":comment" in names[read + 1]
    assert sum(":ci.read.acme/api" in name for name in names[: read + 2]) == 1
    assert not world.ci_waits
    assert not any(":ci." in name for name in world.sleeps)


def test_pending_ci_uses_bell_and_fallback():
    from _mi_issue_forge_fakes import FakeContext
    from test_mi_issue_forge_engine import happy_world, run

    world = happy_world()
    world.ci_events = False
    original = world.github.check_runs
    calls = 0

    def check_runs(repo, sha):
        nonlocal calls
        calls += 1
        if calls == 1:
            return [{"name": "test", "status": "queued"}]
        return original(repo, sha)

    world.github.check_runs = check_runs
    ctx = FakeContext(world)
    assert run(world, ctx=ctx)["status"] == "merged"
    assert any(
        "ci.wait.acme/api" in name and timeout == 3600
        for name, timeout in world.wait_timeouts
    )


def test_fake_rerun_uses_new_check_identity():
    from _mi_issue_forge_fakes import RED, FakeGitHub

    github = FakeGitHub()
    github.ci["head"] = [list(RED)]
    before = github.check_runs("acme/api", "head")
    github.rerun_failed_jobs("acme/api", "head")
    after = github.check_runs("acme/api", "head")
    assert before[0]["id"] == 1001
    assert after[0]["id"] == 2001


def test_pending_ring_and_empty_watch():
    from _mi_issue_forge_fakes import FakeContext
    from test_mi_issue_forge_engine import happy_world, run

    world = happy_world()
    original = world.github.check_runs
    calls = 0

    def checks(repo, sha):
        nonlocal calls
        calls += 1
        if calls == 1:
            return []
        if calls == 2:
            return [{"name": "test", "status": "queued"}]
        return original(repo, sha)

    world.github.check_runs = checks
    ctx = FakeContext(world)
    comment = world.tracker.comment
    result_steps = []

    def record_comment(issue, body):
        if "CI results" in body:
            result_steps.extend(ctx.step_names)
        return comment(issue, body)

    world.tracker.comment = record_comment
    assert run(world, ctx=ctx)["status"] == "merged"
    ci_timeouts = [
        timeout for name, timeout in world.wait_timeouts if ":ci.wait." in name
    ]
    assert ci_timeouts == [60, 3600]
    assert sum(":ci.read.acme/api" in name for name in result_steps) == 3
    assert ":ci.read.acme/api" in result_steps[-2]
    assert not world.sleeps or not any(":ci." in s for s in world.sleeps)


def test_head_change_after_fallback_is_adopted():
    import dataclasses

    from _mi_issue_forge_fakes import GREEN, RED, FakeContext, resolve_human
    from test_mi_issue_forge_engine import CFG, happy_world, run

    world = happy_world()
    world.ci_events = False
    old_checks = world.github.check_runs
    heads = []

    def checks(repo, sha):
        heads.append(sha)
        if sha == "sha0001":
            return [{"name": "test", "status": "queued"}]
        return old_checks(repo, sha)

    def push(w, name):
        if ":ci.wait." in name:
            pull = w.github.pulls[("acme/api", 1)]
            w.github.push("acme/api", pull.branch)
            w.github.ci["sha0002"] = [list(RED)]

    world.github.check_runs = checks
    world.on_sleep = push
    world.humans["human"] = [
        resolve_human(lambda w: w.github.ci.__setitem__("sha0002", [list(GREEN)]))
    ]
    ctx = FakeContext(world)
    assert (
        run(world, dataclasses.replace(CFG, ci_fix_max_attempts=1), ctx=ctx)["status"]
        == "merged"
    )
    assert heads[:2] == ["sha0001", "sha0002"]
    assert world.roles().count("ci_fix") == 1
    assert not any("CI is still red after" in body for body in world.tracker.bodies())
    assert any(
        (("head_sha", "sha0002"), ("kind", "github_ci"), ("repository", "acme/api"))
        in b["topics"]
        for b in world.bells.values()
    )


def test_fallback_override_and_fake_fired_wait():
    import asyncio
    import dataclasses

    from _mi_issue_forge_fakes import FakeContext
    from test_mi_issue_forge_engine import CFG, happy_world, run

    from workflows.mi_issue_forge.events import BELL_EVENT_TYPE, issue_topic

    world = happy_world()
    original = world.github.check_runs
    reads = []

    def checks(repo, sha):
        reads.append(sha)
        return (
            [{"name": "test", "status": "queued"}]
            if len(reads) == 1
            else original(repo, sha)
        )

    world.github.check_runs = checks
    world.ci_events = False
    assert (
        run(world, dataclasses.replace(CFG, ci_fallback_poll_seconds=120))["status"]
        == "merged"
    )
    assert world.ci_waits[0][1] == 120

    async def fired():
        ctx = FakeContext(world)
        topic = issue_topic(world.tracker.issue.id)
        await ctx.subscribe_bell(BELL_EVENT_TYPE, "fresh:ci", [topic])
        world.ring(topic)
        before = world.now
        await ctx.wait_for_event("ci-fired", BELL_EVENT_TYPE, "fresh:ci", timeout=120)
        assert world.now == before

    asyncio.run(fired())


def test_rerun_subscribes_before_dispatch_and_old_attempt_waits():
    import asyncio

    from _mi_issue_forge_fakes import (
        DIAGNOSIS,
        RED,
        FakeContext,
        change_answer,
        repo_entry,
        scope_of,
    )
    from test_mi_issue_forge_engine import happy_world, make_engine

    world = happy_world()
    world.self_rings = True
    world.github.ci_by_repo = {"acme/api": [RED]}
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
    old_check = world.github.check_runs
    old_rerun = world.github.rerun_failed_jobs
    early = [False]

    def rerun(repo, sha):
        names = old_rerun(repo, sha)
        early[0] = True
        return names

    def check(repo, sha):
        if early[0]:
            early[0] = False
            return [{**RED[0], "app": "github-actions", "id": 1001}]
        return old_check(repo, sha)

    world.github.rerun_failed_jobs = rerun
    world.github.check_runs = check
    rerun_ids = []
    world.before_wait = lambda w, name, correlation: (
        rerun_ids.append(correlation) if ":ci.rerun" in name else None
    )
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    assert asyncio.run(engine.run())["status"] == "merged"
    assert engine.prs[0]["reran_runs"] == ["1001/0"]
    assert world.roles().count("ci_fix") == 1
    dispatch = next(
        i for i, name in enumerate(ctx.step_names) if "github.runs.rerun." in name
    )
    assert "bell.subscribe." in ctx.step_names[dispatch - 1]
    assert world.bells[rerun_ids[0]]["topics"] == {
        (("issue_id", world.tracker.issue.id), ("kind", "linear_issue")),
        (("head_sha", "sha0001"), ("kind", "github_ci"), ("repository", "acme/api")),
    }
    assert any(
        ":ci.rerun" in name and timeout == 3600 for name, timeout in world.wait_timeouts
    )
    assert any(
        ":ci.wait." in name and timeout == 3600 for name, timeout in world.wait_timeouts
    )
    assert not any(":ci.rerun" in name for name in world.sleeps)


def test_mode_resume_keeps_rerun_markers_and_waits_for_new_attempt():
    from _mi_issue_forge_fakes import (
        DIAGNOSIS,
        GREEN,
        RED,
        change_answer,
        repo_entry,
        scope_of,
    )
    from test_mi_issue_forge_engine import happy_world
    from test_mi_issue_forge_resume import KEY, Stopped, resume, stopped_run

    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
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
    dispatches = []
    dispatch = world.github.rerun_failed_jobs

    def rerun(repo, sha):
        dispatches.append(sha)
        return dispatch(repo, sha)

    world.github.rerun_failed_jobs = rerun

    def cancel(w, name, correlation):
        if ":ci.rerun" in name:
            raise Stopped()

    world.before_wait = cancel
    stopped_run(world)
    saved = world.kv[KEY]["prs"][0]
    assert (saved["reran_sha"], saved["reran"], saved["reran_runs"]) == (
        "sha0001",
        ["test"],
        ["1001/0"],
    )
    world.before_wait = None
    world.github.ci["sha0001"] = [[{**RED[0], "id": 1001}]]
    world.on_ci_wait = lambda w, correlation: w.github.ci.__setitem__(
        "sha0001", [list(GREEN)]
    )
    assert resume(world)["status"] == "merged"
    assert dispatches == ["sha0001"]
    assert world.roles().count("ci_fix") == 1
    assert any(":ci.wait." in name for name, _ in world.wait_timeouts)


def test_stop_issue_ring_wakes_pending_ci():
    from test_mi_issue_forge_engine import happy_world, run

    from workflows.mi_issue_forge import labels
    from workflows.mi_issue_forge.events import issue_topic

    world = happy_world()
    world.ci_events = False
    original = world.github.check_runs
    checks = [0]

    def read(repo, sha):
        checks[0] += 1
        if checks[0] == 1:
            return [{"name": "test", "status": "queued"}]
        return original(repo, sha)

    def before_wait(w, name, correlation):
        if ":ci.wait." in name and labels.STOP not in w.tracker.label_names:
            w.tracker.human_add(labels.STOP)
            w.ring(issue_topic(w.tracker.issue.id))

    def resume(w):
        w.tracker.human_remove(labels.STOP)

    world.github.check_runs = read
    world.before_wait = before_wait
    world.humans["stop"] = [resume]
    assert run(world)["status"] == "merged"
    assert "stop-1" in world.waits
    assert not any(":ci.wait." in name for name in world.sleeps)


def test_result_identities_ignore_other_apps_and_skipped_checks():
    rows = [
        {
            "id": 1,
            "app": "github-actions",
            "name": "lint",
            "status": "completed",
            "conclusion": "success",
        },
        {
            "id": 2,
            "app": "github-actions",
            "name": "test",
            "status": "completed",
            "conclusion": "failure",
        },
        {
            "id": 3,
            "app": "other",
            "name": "other",
            "status": "completed",
            "conclusion": "failure",
        },
        {
            "id": 4,
            "app": "github-actions",
            "name": "centaur-skip",
            "status": "completed",
            "conclusion": "success",
        },
        {"id": 0, "app": "github-actions", "name": "unnumbered", "status": "queued"},
    ]
    result = evaluate_ci(rows, [{"context": "status", "state": "success"}])
    assert result.state == "pending"
    assert result.runs == ("1/0", "2/0")


def test_rerun_with_no_jobs_does_not_wait_for_new_identity():
    import asyncio

    from _mi_issue_forge_fakes import (
        DIAGNOSIS,
        GREEN,
        RED,
        FakeContext,
        change_answer,
        repo_entry,
        resolve_human,
        scope_of,
    )
    from test_mi_issue_forge_engine import happy_world, make_engine

    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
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
    world.github.rerun_failed_jobs = lambda repo, sha: []
    world.humans["human"] = [
        resolve_human(lambda w: w.github.ci.__setitem__("sha0001", [list(GREEN)]))
    ]
    ctx = FakeContext(world)
    engine = make_engine(world, ctx=ctx)
    assert asyncio.run(engine.run())["status"] == "merged"
    assert engine.prs[0]["reran_runs"] == []
    assert world.roles().count("ci_fix") == 2
    assert not any(":ci.wait." in name for name, _ in world.wait_timeouts)
    assert any("stuck in step “cifix”" in body for body in world.tracker.bodies())


def test_new_actions_identity_settles_with_unchanged_checks():
    from workflows.mi_issue_forge.ci import evaluate_ci

    before = [
        {
            "name": "lint",
            "status": "completed",
            "conclusion": "success",
            "app": "github-actions",
            "id": 1,
        },
        {
            "name": "test",
            "status": "completed",
            "conclusion": "failure",
            "app": "github-actions",
            "id": 2,
        },
        {
            "name": "external",
            "status": "completed",
            "conclusion": "failure",
            "app": "other",
            "id": 3,
        },
    ]
    old = evaluate_ci(before, [])
    after = [before[0], {**before[1], "id": 4, "conclusion": "success"}, before[2]]
    result = evaluate_ci(after, [])
    assert old.runs == ("1/0", "2/0")
    assert result.runs == ("1/0", "4/0")
    assert not all(run in old.runs for run in result.runs)
    assert result.state == "failure" and result.failing == ("external",)


def test_issue_changes_interrupt_the_rerun_wait():
    import asyncio

    from _mi_issue_forge_fakes import (
        DIAGNOSIS,
        RED,
        FakeContext,
        change_answer,
        repo_entry,
        scope_of,
    )
    from test_mi_issue_forge_engine import happy_world, make_engine

    from workflows.mi_issue_forge import labels
    from workflows.mi_issue_forge.events import issue_topic

    for cancel in (False, True):
        world = happy_world()
        world.ci_events = False
        world.github.ci_by_repo = {"acme/api": [RED]}
        world.responses["ci_fix"] = [
            lambda w, t, k: change_answer(
                [
                    repo_entry(
                        r,
                        b,
                        "",
                        diagnosis={**DIAGNOSIS, "failure_type": "flaky_or_infra"},
                    )
                    for r, b in scope_of(t)
                ]
            )
        ]
        changed = []

        def before_wait(w, name, correlation, cancel=cancel, changed=changed):
            if ":ci.rerun" in name:
                if cancel:
                    w.tracker.human_status("Canceled")
                else:
                    w.tracker.human_add(labels.STOP)
                changed.append(w.now)
                w.ring(issue_topic(w.tracker.issue.id))

        world.before_wait = before_wait
        world.humans["stop"] = [lambda w: w.tracker.human_remove(labels.STOP)]
        ctx = FakeContext(world)
        engine = make_engine(world, ctx=ctx)
        result = asyncio.run(engine.run())
        assert changed
        assert not any(":ci.rerun" in name for name in world.sleeps)
        if cancel:
            assert result["status"] == "stopped"
        else:
            assert result["status"] == "merged"
            assert "stop-1" in world.waits


def test_fallback_configuration_default_and_override():
    from _mi_issue_forge_fakes import STATUS_ENV

    from workflows.mi_issue_forge.config import load_config

    assert load_config(STATUS_ENV).ci_fallback_poll_seconds == 3600
    assert (
        load_config(
            {**STATUS_ENV, "MI_ISSUE_FORGE_CI_FALLBACK_POLL_SECONDS": "120"}
        ).ci_fallback_poll_seconds
        == 120
    )


def test_rerun_new_job_settles_despite_unchanged_rows():
    import asyncio

    from _mi_issue_forge_fakes import (
        DIAGNOSIS,
        GREEN,
        FakeContext,
        change_answer,
        repo_entry,
        resolve_human,
        scope_of,
    )
    from test_mi_issue_forge_engine import happy_world, make_engine

    for external_failure in (False, True):
        world = happy_world()
        lint = {
            "name": "lint",
            "status": "completed",
            "conclusion": "success",
            "id": 10,
        }
        test = {
            "name": "test",
            "status": "completed",
            "conclusion": "failure",
            "id": 11,
        }
        other = {
            "name": "external",
            "status": "completed",
            "conclusion": "failure",
            "id": 12,
            "app": "other",
        }
        world.github.ci_by_repo = {
            "acme/api": [[lint, test] + ([other] if external_failure else [])]
        }
        world.responses["ci_fix"] = [
            lambda w, t, k: change_answer(
                [
                    repo_entry(
                        r,
                        b,
                        "",
                        diagnosis={**DIAGNOSIS, "failure_type": "flaky_or_infra"},
                    )
                    for r, b in scope_of(t)
                ]
            )
        ]
        original = world.github.rerun_failed_jobs

        def rerun(
            repo,
            sha,
            original=original,
            world=world,
            lint=lint,
            test=test,
            other=other,
            external_failure=external_failure,
        ):
            names = original(repo, sha)
            world.github.ci[sha] = [
                [lint, {**test, "id": 21, "conclusion": "success"}]
                + ([other] if external_failure else [])
            ]
            return names

        world.github.rerun_failed_jobs = rerun
        world.humans["human"] = [
            resolve_human(lambda w: w.github.ci.__setitem__("sha0001", [list(GREEN)]))
        ]
        ctx = FakeContext(world)
        engine = make_engine(world, ctx=ctx)
        assert asyncio.run(engine.run())["status"] == "merged"
        assert engine.prs[0]["reran_runs"] == ["10/0", "11/0"]
        assert not any(":ci.wait." in name for name, _ in world.wait_timeouts)
        assert world.roles().count("ci_fix") == (2 if external_failure else 1)


def test_stalled_fix_names_checks_between_questions_and_diagnoses():
    from _mi_issue_forge_fakes import (
        DIAGNOSIS,
        GREEN,
        RED,
        change_answer,
        repo_entry,
        resolve_human,
        scope_of,
    )
    from test_mi_issue_forge_engine import happy_world, run

    world = happy_world()
    world.github.ci_by_repo = {"acme/api": [RED]}
    world.responses["ci_fix"] = [
        lambda w, t, k: {
            **change_answer(
                [
                    repo_entry(r, b, "", diagnosis=dict(DIAGNOSIS))
                    for r, b in scope_of(t)
                ]
            ),
            "status": "blocked",
            "questions": ["needs a migration"],
        }
    ]
    world.humans["human"] = [
        resolve_human(lambda w: w.github.ci.__setitem__("sha0001", [list(GREEN)]))
    ]
    run(world)
    body = next(b for b in world.tracker.bodies() if "stuck in step “cifix”" in b)
    assert (
        body.index("needs a migration")
        < body.index("acme/api#1: test")
        < body.index("the handler ignored touch events")
    )


def test_removed_ci_settle_configuration_and_event_api():
    from _mi_issue_forge_fakes import STATUS_ENV

    from workflows.mi_issue_forge import events
    from workflows.mi_issue_forge.config import load_config

    assert not hasattr(load_config(STATUS_ENV), "ci_settle_seconds")
    assert not hasattr(events, "CI_EVENT_TYPE")
    assert not hasattr(events, "ci_correlation_id")


def test_empty_watch_repeats_until_grace_expires():
    import dataclasses

    from _mi_issue_forge_fakes import FakeContext
    from test_mi_issue_forge_engine import CFG, happy_world, run

    world = happy_world()
    world.github.ci_default = []
    world.ci_events = False
    ctx = FakeContext(world)
    read_times = []
    original = world.github.check_runs

    def checks(repo, sha):
        read_times.append(world.now)
        return original(repo, sha)

    decision_times = []
    comment = world.tracker.comment

    def record_comment(issue, body):
        if "CI results" in body:
            decision_times.append(world.now)
        return comment(issue, body)

    world.github.check_runs = checks
    world.tracker.comment = record_comment
    assert (
        run(world, dataclasses.replace(CFG, no_ci_grace_seconds=120), ctx=ctx)["status"]
        == "merged"
    )
    waits = [timeout for name, timeout in world.wait_timeouts if ":ci.wait." in name]
    assert waits == [60, 60]
    assert decision_times == [read_times[0] + 120]
    assert "this repo has no CI." in "\n".join(world.tracker.bodies())
