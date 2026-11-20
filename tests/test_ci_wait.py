"""ci-wait reads GitHub Actions runs only: the cases a fine-grained token meets (BER-980).

The script's functions run against fixtures through a fake ``gh_api``; the real ``gh_api``
(the 403/404 parser) runs against a fake ``gh`` executable that prints what the real one prints.
Nothing here reaches GitHub.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import selectors
import stat
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "berek-delivery" / "scripts" / "ci-wait"


def load():
    loader = importlib.machinery.SourceFileLoader("ci_wait", str(SCRIPT))
    spec = importlib.util.spec_from_loader("ci_wait", loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules["ci_wait"] = module  # a dataclass looks its module up here
    loader.exec_module(module)
    return module


ci = load()
REPO = "mimukodik/demo"
SHA = "a" * 40
HISTORY = f"repos/{REPO}/actions/runs?status=success&per_page=20"


def run(run_id, name, status="completed", conclusion="success", *, workflow_id=None, number=1, started="2026-10-20T10:00:00Z", title=None, path=None):
    return {
        "id": run_id,
        "workflow_id": workflow_id if workflow_id is not None else run_id,
        "name": name,
        "display_title": title or name,
        "path": path or f".github/workflows/{name.lower().replace(' ', '-')}.yml",
        "status": status,
        "conclusion": conclusion if status == "completed" else None,
        "run_number": number,
        "run_started_at": started,
        "html_url": f"https://github.com/{REPO}/actions/runs/{run_id}",
    }


class FakeGitHub:
    """Answers ``gh_api`` from a script of pull request heads and run lists, one entry per poll."""

    def __init__(self, polls, jobs=None, heads=None):
        self.polls = list(polls)
        self.heads = list(heads) if heads else None
        self.jobs = jobs or {}
        self.poll = -1
        self.paths = []

    def __call__(self, path, what, *, timeout=None):
        self.paths.append(path)
        if path == HISTORY:
            return {"workflow_runs": []}
        assert "/check-runs" not in path and "graphql" not in path and "/status" not in path
        if path.startswith(f"repos/{REPO}/pulls/"):
            self.poll += 1
            head = self.heads[min(self.poll, len(self.heads) - 1)] if self.heads else SHA
            return {"head": {"sha": head}, "state": "open"}
        if "/actions/runs?" in path:
            if "page=1" not in path:
                return {"workflow_runs": []}
            return {"workflow_runs": self.polls[min(self.poll, len(self.polls) - 1)]}
        if "/jobs?" in path:
            run_id = int(path.split("/actions/runs/")[1].split("/")[0])
            return {"jobs": self.jobs[run_id]}
        raise AssertionError(path)


@pytest.fixture
def clock(monkeypatch):
    state = {"t": 0.0}
    monkeypatch.setattr(ci, "now", lambda: state["t"])
    monkeypatch.setattr(ci, "sleep", lambda seconds: state.__setitem__("t", state["t"] + seconds))
    return state


def invoke(monkeypatch, fake, *argv):
    monkeypatch.setattr(ci, "gh_api", fake)
    return ci.main(["--repo", REPO, "7", *argv])


def test_all_green_exits_0_and_prints_one_line_per_workflow(monkeypatch, clock, capsys):
    fake = FakeGitHub([[run(1, "CI"), run(2, "Lint", conclusion="skipped"), run(3, "Docs", conclusion="neutral")]])
    assert invoke(monkeypatch, fake) == 0
    out = capsys.readouterr().out
    assert "CI | completed | success | https://github.com/mimukodik/demo/actions/runs/1" in out
    assert "Lint | completed | skipped |" in out and "Docs | completed | neutral |" in out
    assert "GREEN: 3 workflow(s)" in out


def test_only_the_actions_rest_api_is_read(monkeypatch, clock):
    fake = FakeGitHub([[run(1, "CI")]])
    invoke(monkeypatch, fake)
    assert fake.paths[:2] == [HISTORY, f"repos/{REPO}/pulls/7"]
    assert fake.paths[2].startswith(f"repos/{REPO}/actions/runs?head_sha={SHA}&")


def test_waits_while_running_then_passes(monkeypatch, clock, capsys):
    fake = FakeGitHub(
        [
            [run(1, "CI", status="queued")],
            [run(1, "CI", status="in_progress")],
            [run(1, "CI")],
        ]
    )
    assert invoke(monkeypatch, fake, "--interval", "30") == 0
    assert clock["t"] == 60
    assert "waiting for CI (queued)" in capsys.readouterr().out


def test_failure_names_the_failed_jobs_and_does_not_wait_for_the_others(monkeypatch, clock, capsys):
    fake = FakeGitHub(
        [[run(1, "CI", conclusion="failure"), run(2, "E2E", status="in_progress")]],
        jobs={1: [
            {"id": 11, "name": "build", "status": "completed", "conclusion": "cancelled"},
            {"id": 12, "name": "lint", "status": "completed", "conclusion": "failure"},
            {"id": 13, "name": "test", "status": "completed", "conclusion": "success"},
        ]},
    )
    assert invoke(monkeypatch, fake) == 1
    out = capsys.readouterr().out
    assert "RED: CI" in out
    assert out.index("failed job 12 'lint' (failure)") < out.index("failed job 11 'build' (cancelled)")
    assert "job 13" not in out
    assert "still running when this was seen: E2E" in out
    assert "actions/jobs/<job-id>/logs" in out
    assert clock["t"] == 0


@pytest.mark.parametrize("conclusion", ["cancelled", "timed_out", "action_required", "startup_failure", "stale"])
def test_any_other_conclusion_fails(monkeypatch, clock, conclusion):
    fake = FakeGitHub([[run(1, "CI", conclusion=conclusion)]], jobs={1: []})
    assert invoke(monkeypatch, fake) == 1


def test_only_the_newest_run_of_a_workflow_counts(monkeypatch, clock, capsys):
    old_red = run(1, "CI", conclusion="failure", workflow_id=9, number=3, started="2026-10-20T10:00:00Z")
    new_green = run(2, "CI", workflow_id=9, number=4, started="2026-10-20T10:05:00Z")
    assert invoke(monkeypatch, FakeGitHub([[old_red, new_green]])) == 0
    assert "GREEN: 1 workflow(s)" in capsys.readouterr().out
    newer_cancelled = run(3, "CI", conclusion="cancelled", workflow_id=9, number=5, started="2026-10-20T10:09:00Z")
    assert invoke(monkeypatch, FakeGitHub([[old_red, new_green, newer_cancelled]], jobs={3: []})) == 1


def test_timeout_exits_124_with_the_runs_still_going(monkeypatch, clock, capsys):
    fake = FakeGitHub([[run(1, "CI", status="in_progress")]])
    assert invoke(monkeypatch, fake, "--timeout", "100", "--interval", "30") == 124
    out = capsys.readouterr().out
    assert "TIMEOUT after 100s" in out and "CI | in_progress | - |" in out
    assert "CI is unfinished, not green" in out
    assert "draft" not in out
    assert clock["t"] == 100


def test_no_runs_after_the_grace_period_exits_3(monkeypatch, clock, capsys):
    assert invoke(monkeypatch, FakeGitHub([[]]), "--grace", "60", "--interval", "30") == 3
    assert clock["t"] == 60
    assert "no GitHub Actions run" in capsys.readouterr().out


def test_runs_that_appear_within_the_grace_period_are_waited_for(monkeypatch, clock):
    fake = FakeGitHub([[], [], [run(1, "CI")]])
    assert invoke(monkeypatch, fake, "--grace", "120", "--interval", "30") == 0


def test_a_new_push_during_the_wait_exits_5(monkeypatch, clock, capsys):
    fake = FakeGitHub([[run(1, "CI", status="in_progress")]], heads=[SHA, SHA, "b" * 40])
    assert invoke(monkeypatch, fake, "--interval", "30") == 5
    out = capsys.readouterr().out
    assert "changed from aaaaaaaaaaaa to bbbbbbbbbbbb" in out


def test_workflow_filter_matches_name_title_or_file_and_ignores_the_rest(monkeypatch, clock, capsys):
    runs = [
        run(1, "CI", status="in_progress"),
        run(2, "plan-preview", title="plan-preview deploy", workflow_id=5, path=".github/workflows/plan-preview.yml"),
    ]
    for name in ("plan-preview deploy", "PLAN-PREVIEW", "plan-preview.yml"):
        assert invoke(monkeypatch, FakeGitHub([runs]), "--workflow", name) == 0
    out = capsys.readouterr().out
    assert "CI |" not in out


def test_workflow_filter_with_no_match_exits_3_and_lists_what_was_seen(monkeypatch, clock, capsys):
    assert invoke(monkeypatch, FakeGitHub([[run(1, "CI")]]), "--workflow", "nope", "--grace", "0") == 3
    out = capsys.readouterr().out
    assert "workflow 'nope'" in out and "workflows seen on this head: CI" in out


def test_older_run_of_another_event_of_the_filtered_workflow_is_not_hidden_by_a_teardown(monkeypatch, clock):
    deploy = run(1, "plan-preview deploy", workflow_id=5, number=1, started="2026-10-20T10:00:00Z")
    teardown = run(2, "plan-preview teardown", workflow_id=5, number=2, started="2026-10-20T10:30:00Z")
    assert invoke(monkeypatch, FakeGitHub([[deploy, teardown]]), "--workflow", "plan-preview deploy") == 0


def test_a_skipped_run_of_the_filtered_workflow_does_not_hide_a_deploy_that_appears(monkeypatch, clock):
    skipped = run(1, "plan-preview deploy", workflow_id=5, conclusion="skipped", number=1)
    going = run(2, "plan-preview deploy", workflow_id=5, status="in_progress", number=2, started="2026-10-20T10:05:00Z")
    done = run(2, "plan-preview deploy", workflow_id=5, number=2, started="2026-10-20T10:05:00Z")
    fake = FakeGitHub([[skipped], [skipped, going], [skipped, done]])
    assert invoke(monkeypatch, fake, "--workflow", "plan-preview deploy", "--grace", "120", "--interval", "30") == 0
    assert clock["t"] >= 60


def test_only_skipped_runs_of_the_filtered_workflow_exit_3(monkeypatch, clock):
    skipped = run(1, "plan-preview deploy", conclusion="skipped")
    assert invoke(monkeypatch, FakeGitHub([[skipped]]), "--workflow", "plan-preview deploy", "--grace", "60", "--interval", "30") == 3


def test_only_skipped_runs_say_the_gate_was_not_met(monkeypatch, clock, capsys):
    skipped = run(1, "plan-preview deploy", conclusion="skipped")
    invoke(monkeypatch, FakeGitHub([[skipped]]), "--workflow", "plan-preview deploy", "--grace", "60", "--interval", "30")
    out = capsys.readouterr().out
    assert "only skipped runs of 'plan-preview deploy' on this head" in out
    assert "its gate was not met, e.g. the label is missing" in out
    assert "no GitHub Actions run" not in out


def test_a_newer_skipped_run_does_not_hide_an_older_running_deploy(monkeypatch, clock):
    skipped = run(2, "plan-preview deploy", workflow_id=5, conclusion="skipped", number=2, started="2026-10-20T10:05:00Z")
    going = run(1, "plan-preview deploy", workflow_id=5, status="in_progress", number=1)
    done = run(1, "plan-preview deploy", workflow_id=5, number=1)
    fake = FakeGitHub([[skipped, going], [skipped, done]])
    assert invoke(monkeypatch, fake, "--workflow", "plan-preview deploy", "--interval", "30") == 0
    assert clock["t"] == 30


def test_a_newer_skipped_run_does_not_hide_an_older_failed_deploy(monkeypatch, clock):
    skipped = run(2, "plan-preview deploy", workflow_id=5, conclusion="skipped", number=2, started="2026-10-20T10:05:00Z")
    failed = run(1, "plan-preview deploy", workflow_id=5, conclusion="failure", number=1)
    assert invoke(monkeypatch, FakeGitHub([[skipped, failed]], jobs={1: []}), "--workflow", "plan-preview deploy") == 1


def test_a_skipped_run_still_passes_without_a_filter(monkeypatch, clock):
    assert invoke(monkeypatch, FakeGitHub([[run(1, "CI", conclusion="skipped")]])) == 0


class PagedGitHub:
    def __init__(self, pages, total=None):
        self.pages, self.total, self.paths = pages, total, []

    def __call__(self, path, what, *, timeout=None):
        self.paths.append(path)
        if path == HISTORY:
            return {"workflow_runs": []}
        if path.startswith(f"repos/{REPO}/pulls/"):
            return {"head": {"sha": SHA}, "state": "open"}
        page = int(path.rsplit("&page=", 1)[1])
        items = self.pages[page - 1] if page <= len(self.pages) else []
        body = {"workflow_runs": items}
        if self.total is not None:
            body["total_count"] = self.total
        return body


def test_runs_are_read_page_by_page_and_a_repeated_id_counts_once(monkeypatch):
    page1 = [run(i, f"w{i}") for i in range(1, 101)]
    page2 = [run(100, "w100"), run(101, "w101", conclusion="failure")]
    fake = PagedGitHub([page1, page2])
    monkeypatch.setattr(ci, "gh_api", fake)
    runs = ci.fetch_runs(REPO, SHA)
    assert any("page=2" in p for p in fake.paths)
    assert len(ci.newest_per_workflow(runs)) == 101


def test_an_incomplete_run_list_is_an_error_exit_4(monkeypatch, capsys):
    full = [run(i, f"w{i}") for i in range(1, 101)]
    monkeypatch.setattr(ci, "RUNS_MAX_PAGES", 2)
    monkeypatch.setattr(ci, "gh_api", PagedGitHub([full, full], total=500))
    assert ci.main(["--repo", REPO, "7"]) == 4
    err = capsys.readouterr().err
    assert "too many runs on this head" in err and "retrying will not help" in err
    assert "HTTP ?" not in err and "try again" not in err


def fake_gh(tmp_path, monkeypatch, *, stdout="", stderr="", code=1):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(f"#!/bin/sh\nprintf '%s' '{stdout}'\nprintf '%s\\n' '{stderr}' >&2\nexit {code}\n")
    gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")


def test_403_on_the_runs_exits_4_and_names_the_missing_permission(monkeypatch, tmp_path, capsys):
    fake_gh(tmp_path, monkeypatch, stdout='{"message":"Resource not accessible by personal access token"}',
            stderr="gh: Resource not accessible by personal access token (HTTP 403)")
    calls = []
    real = ci.gh_api

    def pull_then_runs(path, what, *, timeout=None):
        calls.append(path)
        if "/pulls/" in path:
            return {"head": {"sha": SHA}}
        return real(path, what, timeout=timeout)

    monkeypatch.setattr(ci, "gh_api", pull_then_runs)
    assert ci.main(["--repo", REPO, "7"]) == 4
    err = capsys.readouterr().err
    assert "HTTP 403" in err and "Resource not accessible by personal access token" in err
    assert "lacks Actions: Read-only" in err
    assert "CI is unread, not green" in err
    assert "draft" not in err


def test_404_exits_4_with_the_status(monkeypatch, tmp_path, capsys):
    fake_gh(tmp_path, monkeypatch, stdout='{"message":"Not Found"}', stderr="gh: Not Found (HTTP 404)")
    monkeypatch.setattr(ci, "now", lambda: 0.0)
    assert ci.main(["--repo", REPO, "7"]) == 4
    assert "HTTP 404" in capsys.readouterr().err


def test_a_missing_gh_exits_4_without_retrying(monkeypatch, tmp_path, clock, capsys):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert ci.main(["--repo", REPO, "7"]) == 4
    assert "gh command is not installed" in capsys.readouterr().err
    assert clock["t"] == 0


def test_transient_errors_are_retried_then_succeed(monkeypatch, clock):
    answers = iter([ci.GitHubReadError("reading the Actions runs", 502, "Bad Gateway"), None])
    ok = FakeGitHub([[run(1, "CI")]])

    def flaky(path, what, *, timeout=None):
        if "head_sha=" in path:
            err = next(answers)
            if err:
                raise err
        return ok(path, what)

    assert invoke(monkeypatch, flaky) == 0


def test_bad_arguments_exit_2():
    for argv in (["--repo", "nope", "7"], ["--repo", REPO, "0"], ["--repo", REPO]):
        with pytest.raises(SystemExit) as exc:
            ci.main(argv)
        assert exc.value.code == 2


def test_default_poll_interval_is_90_seconds():
    assert ci.parse_args(["--repo", REPO, "7"]).interval == 90


def history_run(sha, completed):
    return {
        "head_sha": sha,
        "run_started_at": "2026-10-20T10:00:00Z",
        "updated_at": f"2026-10-20T{completed}Z",
    }


def watch_with_history(monkeypatch, history, *, conclusion="success"):
    watch = FakeGitHub([[run(1, "CI", conclusion=conclusion)]], jobs={1: []})

    def gh(path, what, *, timeout=None):
        if path == HISTORY:
            if isinstance(history, Exception):
                raise history
            return {"workflow_runs": history}
        return watch(path, what)

    return invoke(monkeypatch, gh)


def test_guidance_is_flushed_before_the_first_pr_api_wait(tmp_path, monkeypatch):
    fake_gh(tmp_path, monkeypatch)
    gh = tmp_path / "bin" / "gh"
    release = tmp_path / "release"
    monkeypatch.setenv("CI_WAIT_TEST_RELEASE", str(release))
    gh.write_text("""#!/bin/sh
case "$4" in
  *status=success*) printf '%s' '{"workflow_runs":[]}' ;;
  */pulls/*)
    while [ ! -f "$CI_WAIT_TEST_RELEASE" ]; do sleep 0.02; done
    printf '%s' '{"head":{"sha":"abc"}}' ;;
  *head_sha=*) printf '%s' '{"workflow_runs":[]}' ;;
  *) exit 1 ;;
esac
""")
    with subprocess.Popen(
        [sys.executable, str(SCRIPT), "--repo", REPO, "7", "--grace", "0"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                assert selector.select(timeout=3), "no guidance while the PR request was blocked"
            first = proc.stdout.readline().decode()
            assert first.startswith("ci-wait: usual CI time unknown.")
            assert """tools.write_stdin({session_id: <the session_id your exec_command returned>, chars: "", yield_time_ms: 60000})""" in first
            assert 'until exit_code is present. In an exec cell, start with // @exec: {"yield_time_ms": 1200000}' in first
            assert proc.poll() is None
        finally:
            release.touch()
            proc.communicate(timeout=5)
        assert proc.returncode == 3


def test_guidance_uses_the_median_of_the_longest_run_per_head(monkeypatch, capsys):
    history = [
        history_run("a", "10:01:00"),
        history_run("a", "10:14:00"),
        history_run("b", "10:04:00"),
        history_run("c", "10:09:00"),
    ]
    assert watch_with_history(monkeypatch, history) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert "usual CI time ~9 min." in first
    assert "yield_time_ms: 540000" in first


@pytest.mark.parametrize("history", [
    [],
    [history_run("a", "unreadable")],
    ci.GitHubReadError("reading the Actions history", 403, "denied"),
    subprocess.TimeoutExpired("gh", 3),
    UnicodeDecodeError("utf-8", bytes([255]), 0, 1, "invalid start byte"),
])
def test_guidance_says_unknown_when_history_is_empty_or_unreadable(monkeypatch, capsys, history):
    assert watch_with_history(monkeypatch, history) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert "usual CI time unknown." in first
    assert "yield_time_ms: 60000" in first


@pytest.mark.parametrize(("completed", "minutes", "yield_ms"), [("10:00:10", 0, 60000), ("10:45:00", 45, 1200000)])
def test_guidance_clamps_the_poll_wait(monkeypatch, capsys, completed, minutes, yield_ms):
    assert watch_with_history(monkeypatch, [history_run("a", completed)]) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert f"usual CI time ~{minutes} min." in first
    assert f"yield_time_ms: {yield_ms}" in first


@pytest.mark.parametrize(("conclusion", "expected"), [("success", 0), ("failure", 1)])
def test_guidance_keeps_the_watch_exit_code(monkeypatch, capsys, conclusion, expected):
    assert watch_with_history(monkeypatch, [], conclusion=conclusion) == expected
    first = capsys.readouterr().out.splitlines()[0]
    assert "usual CI time unknown." in first


def test_slow_history_uses_the_watch_budget(monkeypatch, clock, capsys):
    def gh(path, what, *, timeout=None):
        if path == HISTORY:
            if timeout is not None and timeout < 2:
                clock["t"] += timeout
                raise subprocess.TimeoutExpired("gh", timeout)
            clock["t"] += 2
            return {"workflow_runs": [history_run("a", "10:09:00")]}
        if "/pulls/" in path:
            return {"head": {"sha": SHA}}
        assert "head_sha=" in path
        status = "in_progress" if clock["t"] < 1.75 else "completed"
        return {"workflow_runs": [run(1, "CI", status=status)]}

    assert invoke(monkeypatch, gh, "--timeout", "1") == 124
    out = capsys.readouterr().out
    assert out.startswith("ci-wait: usual CI time unknown.")
    assert "TIMEOUT after 1s" in out
    assert "GREEN" not in out
    assert clock["t"] == 1


def test_success_observed_after_the_deadline_times_out(monkeypatch, clock, capsys):
    watch = FakeGitHub([[run(1, "CI")]])

    def gh(path, what, *, timeout=None):
        if "head_sha=" in path:
            clock["t"] += 1.1
        return watch(path, what)

    assert invoke(monkeypatch, gh, "--timeout", "1") == 124
    out = capsys.readouterr().out
    assert "TIMEOUT after 1s" in out
    assert "GREEN" not in out
