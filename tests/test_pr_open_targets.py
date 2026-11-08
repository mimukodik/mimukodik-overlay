"""Publication-target identity with independent local, remote and PR state."""
import inspect
import json
import subprocess
import sys
from pathlib import Path

import pytest

from test_pr_open import BASE, BRANCH, HEAD, delivery_args, machine_block, portal_args, pr_open, change_verdict

TARGET = 'mimukodik/mimukodik-overlay'


class FakeClock:
    def __init__(self):
        self.now, self.sleeps = 0.0, []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(pr_open, 'time', fake, raising=False)
    return fake


class RemoteState:
    def __init__(self, monkeypatch, *, origin='git@github.com:mimukodik/mimukodik-overlay.git',
                 pr_repo=TARGET, pr_branch=BRANCH, branch_after=None, pr_after=None,
                 push_code=0, actor='greg0x', unreadable=None, pr_lag=0):
        self.origin = origin
        self.pr_repo, self.pr_branch = pr_repo, pr_branch
        self.branch_after, self.pr_after = branch_after, pr_after
        self.push_code, self.actor, self.unreadable = push_code, actor, unreadable
        self.pr_lag = pr_lag
        self.remote = {(TARGET, BRANCH): BASE, ('mimukodik/porta', BRANCH): BASE}
        self.pushed = False
        self.calls, self.effects, self.bodies = [], [], []
        monkeypatch.setattr(pr_open.subprocess, 'run', self.run)

    def run(self, cmd, **kwargs):
        self.calls.append(cmd)
        if cmd == ['git', 'rev-parse', '--show-toplevel']:
            value = str(Path(__file__).resolve().parents[1])
        elif cmd[:2] == ['git', 'rev-parse']:
            value = HEAD
        elif cmd[:3] == ['git', '--no-replace-objects', 'cat-file']:
            return subprocess.CompletedProcess(cmd, 0)
        elif cmd[:2] == ['git', 'fetch']:
            raise AssertionError('the base commit is already local; nothing to fetch')
        elif cmd[:3] == ['git', '--no-replace-objects', 'diff']:
            return subprocess.CompletedProcess(cmd, 0, stdout='README.md\0')
        elif cmd[:3] == ['git', 'remote', 'get-url']:
            assert cmd == ['git', 'remote', 'get-url', '--push', '--all', 'origin']
            value = self.origin
        elif cmd[:3] == ['gh', 'api', 'user']:
            value = self.actor
        elif cmd[:2] == ['git', 'push']:
            assert cmd == ['git', 'push', '-u', 'origin', BRANCH]
            self.effects.append(cmd)
            if not self.push_code:
                self.pushed = True
                origin_repo = 'mimukodik/porta' if '/porta' in self.origin or ':mimukodik/porta' in self.origin else TARGET
                self.remote[origin_repo, BRANCH] = self.branch_after or HEAD
            return subprocess.CompletedProcess(cmd, self.push_code)
        elif cmd[:2] == ['gh', 'api']:
            assert cmd[2:4] == ['--hostname', 'github.com']
            path = cmd[4]
            if self.unreadable and self.unreadable in path:
                return subprocess.CompletedProcess(cmd, 1, stdout='')
            if '/pulls/' in path:
                lagging = self.pushed and self.pr_lag > 0
                if lagging:
                    self.pr_lag -= 1
                value = json.dumps({'head': {'repo': {'full_name': self.pr_repo},
                    'ref': self.pr_branch, 'sha': (self.pr_after or self.remote[TARGET, BRANCH]) if self.pushed and not lagging else BASE},
                    'base': {'ref': 'main'}})
            elif path.endswith(('/branches/main', '/branches/deploy')):
                value = json.dumps({'commit': {'sha': BASE}})
            else:
                assert path == 'repos/' + TARGET + '/branches/greg%2Fber-1772-human-attention'
                value = json.dumps({'commit': {'sha': self.remote[TARGET, BRANCH]}})
        elif cmd[:2] == ['gh', 'pr']:
            self.effects.append(cmd)
            self.bodies.append(Path(cmd[cmd.index('--body-file') + 1]).read_text())
            return subprocess.CompletedProcess(cmd, 0)
        else:
            raise AssertionError(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=value + '\n')


def alias_args(tmp_path, repo):
    args = delivery_args(tmp_path)
    args[args.index('--repo') + 1] = repo
    return args + ['--why-file', args[args.index('--brief-file') + 1]]


@pytest.mark.parametrize('repo', ['github.com/mimukodik/mimukodik-overlay', 'Mimukodik/MIMUKODIK-OVERLAY'])
@pytest.mark.parametrize('verdict', ['missing', 'REJECT'])
def test_repo_alias_cannot_bypass_verdict(tmp_path, monkeypatch, capsys, repo, verdict):
    args = alias_args(tmp_path, repo)
    if verdict == 'missing':
        Path(args[args.index('--verdict-file') + 1]).unlink()
    else:
        change_verdict(args, verdict=verdict)
    state = RemoteState(monkeypatch)
    assert pr_open.main(args) == 2
    assert state.effects == []
    assert 'NoAcceptingVerdict' in capsys.readouterr().err


@pytest.mark.parametrize('repo', ['github.com/mimukodik/mimukodik-overlay', 'Mimukodik/MIMUKODIK-OVERLAY'])
def test_repo_alias_accepting_control_uses_canonical_target(tmp_path, monkeypatch, repo):
    state = RemoteState(monkeypatch)
    assert pr_open.main(alias_args(tmp_path, repo)) == 0
    assert state.effects[0] == ['git', 'push', '-u', 'origin', BRANCH]
    create = state.effects[1]
    assert create[create.index('--repo') + 1] == 'github.com/' + TARGET
    assert machine_block(state.bodies[0])['accepted_commit'] == state.remote[TARGET, BRANCH] == HEAD


@pytest.mark.parametrize('repo', ['github.com/mimukodik/mimukodik-overlay', 'Mimukodik/MIMUKODIK-OVERLAY'])
def test_repo_alias_requires_actor(tmp_path, monkeypatch, repo):
    args = alias_args(tmp_path, repo)
    index = args.index('--expected-actor')
    del args[index:index + 2]
    state = RemoteState(monkeypatch)
    assert pr_open.main(args) == 2
    assert state.effects == []


@pytest.mark.parametrize('repo', ['github.com/Dhammaorg/Portal-V2', 'Dhammaorg/portal-v2'])
def test_portal_alias_keeps_stage_target_guard(tmp_path, monkeypatch, repo):
    args = portal_args(tmp_path)
    args[args.index('--repo') + 1] = repo
    args[args.index('--base') + 1] = 'main'
    state = RemoteState(monkeypatch, actor='briantreat')
    assert pr_open.main(args) == 2
    assert state.effects == []


@pytest.mark.parametrize('origin', ['https://github.com/mimukodik/porta.git',
                                    'git@github.com:mimukodik/porta.git',
                                    'ssh://git@github.com/mimukodik/porta.git'])
def test_origin_mismatch_refuses_before_push(tmp_path, monkeypatch, capsys, origin):
    state = RemoteState(monkeypatch, origin=origin)
    assert pr_open.main(delivery_args(tmp_path)) == 2
    assert state.effects == []
    assert state.remote[TARGET, BRANCH] == BASE
    assert 'forks are not supported' in capsys.readouterr().err


@pytest.mark.parametrize('origin', ['https://github.com/Mimukodik/Mimukodik-Overlay.git',
                                    'git@github.com:mimukodik/mimukodik-overlay.git',
                                    'ssh://git@github.com:22/mimukodik/mimukodik-overlay.git'])
def test_matching_push_destination_control(tmp_path, monkeypatch, origin):
    state = RemoteState(monkeypatch, origin=origin)
    assert pr_open.main(delivery_args(tmp_path)) == 0
    assert state.remote[TARGET, BRANCH] == machine_block(state.bodies[0])['accepted_commit'] == HEAD
    assert len(state.effects) == 2
    actor = next(i for i, c in enumerate(state.calls) if c[:3] == ['gh', 'api', 'user'])
    assert actor < state.calls.index(state.effects[0])


@pytest.mark.parametrize('update', [False, True])
def test_successful_push_with_different_published_branch_refuses(tmp_path, monkeypatch, capsys, update):
    state = RemoteState(monkeypatch, branch_after=BASE)
    args = delivery_args(tmp_path) + (['--update', '134'] if update else [])
    assert pr_open.main(args) == 2
    assert state.effects == [['git', 'push', '-u', 'origin', BRANCH]]
    assert state.remote[TARGET, BRANCH] == BASE
    assert state.bodies == []
    assert 'AcceptedCommitNotHead' in capsys.readouterr().err


@pytest.mark.parametrize('case', ['branch', 'fork'])
def test_update_target_mismatch_refuses_before_push(tmp_path, monkeypatch, capsys, case):
    state = RemoteState(monkeypatch, pr_branch='greg/other-branch' if case == 'branch' else BRANCH,
                        pr_repo='someone/mimukodik-overlay' if case == 'fork' else TARGET)
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134']) == 2
    assert state.effects == []
    assert 'forks are not supported' in capsys.readouterr().err


def test_update_checks_pr_sha_after_push(tmp_path, monkeypatch, capsys, clock):
    state = RemoteState(monkeypatch, pr_after=BASE)
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134']) == 2
    assert state.remote[TARGET, BRANCH] == HEAD
    assert state.effects == [['git', 'push', '-u', 'origin', BRANCH]]
    assert 'PR head is not the accepted full commit' in capsys.readouterr().err
    assert sum(clock.sleeps) >= pr_open.PR_HEAD_WAIT_SECONDS
    assert state.bodies == []


def test_update_waits_for_a_lagging_pr_head_then_edits(tmp_path, monkeypatch, clock):
    state = RemoteState(monkeypatch, pr_lag=2)
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134']) == 0
    assert clock.sleeps == [pr_open.PR_HEAD_POLL_SECONDS] * 2
    assert len(state.bodies) == 1


def test_update_refuses_a_foreign_pr_head_without_waiting(tmp_path, monkeypatch, capsys, clock):
    state = RemoteState(monkeypatch, pr_after='c' * 40)
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134']) == 2
    assert clock.sleeps == []
    assert state.bodies == []
    assert 'PR head is not the accepted full commit' in capsys.readouterr().err


@pytest.mark.parametrize('push_code', [0, 1])
def test_matching_update_and_failed_push_control(tmp_path, monkeypatch, push_code):
    state = RemoteState(monkeypatch, push_code=push_code)
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134']) == push_code
    assert len(state.effects) == (1 if push_code else 2)
    reads = [c for c in state.calls if c[:2] == ['gh', 'api'] and '/pulls/' in c[-1]]
    assert len(reads) == (2 if push_code else 3)
    if not push_code:
        assert state.effects[1][:4] == ['gh', 'pr', 'edit', '134']
        assert machine_block(state.bodies[0])['head'] == state.remote[TARGET, BRANCH] == HEAD


@pytest.mark.parametrize('path,update', [('pulls/', True), ('branches/', False)])
def test_unverifiable_remote_target_refuses(tmp_path, monkeypatch, path, update):
    state = RemoteState(monkeypatch, unreadable=path)
    args = delivery_args(tmp_path) + (['--update', '134'] if update else [])
    assert pr_open.main(args) == 2
    assert len(state.effects) == (0 if update else 1)
    assert state.bodies == []


@pytest.mark.parametrize('accepted', [HEAD.upper(), ' \n' + HEAD + '\t'])
def test_equivalent_full_sha_spelling_is_accepted_and_stored_canonically(tmp_path, monkeypatch, accepted):
    args = delivery_args(tmp_path)
    change_verdict(args, accepted_commit=accepted)
    state = RemoteState(monkeypatch)
    assert pr_open.main(args) == 0
    assert machine_block(state.bodies[0])['accepted_commit'] == HEAD


@pytest.mark.parametrize('accepted', [HEAD[:12], BASE, 123, None])
def test_non_equivalent_sha_stays_refused(tmp_path, monkeypatch, accepted):
    args = delivery_args(tmp_path)
    change_verdict(args, accepted_commit=accepted)
    state = RemoteState(monkeypatch)
    assert pr_open.main(args) == 2
    assert state.effects == []


def test_multiple_push_destinations_refuse_before_push(tmp_path, monkeypatch):
    state = RemoteState(monkeypatch, origin='git@github.com:mimukodik/mimukodik-overlay.git\nhttps://github.com/mimukodik/porta.git')
    assert pr_open.main(delivery_args(tmp_path)) == 2
    assert state.effects == []


@pytest.mark.parametrize('update', [False, True])
def test_gh_host_cannot_redirect_checked_publication(tmp_path, monkeypatch, update):
    monkeypatch.setenv('GH_HOST', 'github.enterprise.example')
    state = RemoteState(monkeypatch)
    args = alias_args(tmp_path, 'github.com/mimukodik/mimukodik-overlay')
    args += ['--update', '134'] if update else []
    assert pr_open.main(args) == 0
    checked_hosts = {c[c.index('--hostname') + 1] for c in state.calls if c[:2] == ['gh', 'api']}
    publication = next(c for c in state.effects if c[:2] == ['gh', 'pr'])
    target = publication[publication.index('--repo') + 1]
    assert checked_hosts == {'github.com'}
    assert target == 'github.com/mimukodik/mimukodik-overlay', 'checked host is dropped from publication command'


@pytest.mark.parametrize('origin,accepted', [
    ('ssh://git@ssh.github.com:443/mimukodik/mimukodik-overlay.git', True),
    ('ssh://git@ssh.github.com:443/mimukodik/porta.git', False),
    ('ssh://git@ssh.github.com:8443/mimukodik/mimukodik-overlay.git', False),
    ('ssh://git@ssh.github.com:22/mimukodik/mimukodik-overlay.git', False),
    ('https://ssh.github.com:443/mimukodik/mimukodik-overlay.git', False),
    ('ssh://git@github.com:8443/mimukodik/mimukodik-overlay.git', False),
    ('https://github.com:8443/mimukodik/mimukodik-overlay.git', False),
])
def test_only_documented_ssh_transport_maps_to_github(tmp_path, monkeypatch, origin, accepted):
    state = RemoteState(monkeypatch, origin=origin)
    assert pr_open.main(delivery_args(tmp_path)) == (0 if accepted else 2)
    if accepted:
        assert state.remote[TARGET, BRANCH] == machine_block(state.bodies[0])['accepted_commit'] == HEAD
        publication = state.effects[-1]
        assert publication[publication.index('--repo') + 1] == 'github.com/' + TARGET
    else:
        assert state.effects == []


@pytest.mark.parametrize('states, pushed', [((True, False, False), False), ((True, True, False), True)])
def test_pending_update_refuses_once_github_reports_the_pr_ready(tmp_path, monkeypatch, capsys, states, pushed):
    args = delivery_args(tmp_path)
    Path(args[args.index('--verdict-file') + 1]).unlink()
    state = RemoteState(monkeypatch)
    delegated = pr_open.subprocess.run
    snapshots = iter(states)

    def run(cmd, **kwargs):
        result = delegated(cmd, **kwargs)
        if cmd[:2] == ['gh', 'api'] and '/pulls/' in cmd[-1]:
            data = json.loads(result.stdout)
            data['draft'] = next(snapshots)
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(data))
        return result

    monkeypatch.setattr(pr_open.subprocess, 'run', run)
    assert pr_open.main(args + ['--update', '134']) == 2
    assert not [c for c in state.effects if c[:3] == ['gh', 'pr', 'edit']]
    assert (state.effects == [['git', 'push', '-u', 'origin', BRANCH]]) is pushed
    err = capsys.readouterr().err
    assert 'NoAcceptingVerdict: the PR is no longer a draft on GitHub' in err
    assert ('the branch was pushed, but no body edited' if pushed else 'nothing published') in err


def test_pending_update_of_a_draft_that_stays_a_draft_publishes(tmp_path, monkeypatch):
    args = delivery_args(tmp_path)
    Path(args[args.index('--verdict-file') + 1]).unlink()
    state = RemoteState(monkeypatch)
    delegated = pr_open.subprocess.run

    def run(cmd, **kwargs):
        result = delegated(cmd, **kwargs)
        if cmd[:2] == ['gh', 'api'] and '/pulls/' in cmd[-1]:
            data = json.loads(result.stdout)
            data['draft'] = True
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(data))
        return result

    monkeypatch.setattr(pr_open.subprocess, 'run', run)
    assert pr_open.main(args + ['--update', '134']) == 0
    assert machine_block(state.bodies[0])['verdict'] == 'PENDING'


def watch_pr_reads(monkeypatch, clock, durations=(), drafts=None, raise_timeout=False):
    delegated = pr_open.subprocess.run
    durations, drafts = list(durations), (iter(drafts) if drafts else None)
    reads = []

    def run(cmd, **kwargs):
        if cmd[:2] == ['gh', 'api'] and '/pulls/' in cmd[-1]:
            reads.append((clock.now, kwargs.get('timeout')))
            if raise_timeout and kwargs.get('timeout') is not None:
                raise subprocess.TimeoutExpired(cmd, kwargs['timeout'])
            result = delegated(cmd, **kwargs)
            if kwargs.get('timeout') is not None and durations:
                clock.now += durations.pop(0)
            if drafts is not None:
                data = json.loads(result.stdout)
                data['draft'] = next(drafts)
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(data))
            return result
        return delegated(cmd, **kwargs)

    monkeypatch.setattr(pr_open.subprocess, 'run', run)
    return reads


def test_pending_refuses_when_ready_is_observed_during_lag(tmp_path, monkeypatch, capsys, clock):
    args = delivery_args(tmp_path)
    Path(args[args.index('--verdict-file') + 1]).unlink()
    state = RemoteState(monkeypatch, pr_lag=1)
    watch_pr_reads(monkeypatch, clock, drafts=[True, True, False, True])
    assert pr_open.main(args + ['--update', '134']) == 2
    assert state.pushed
    assert clock.sleeps == []
    assert state.bodies == []
    assert 'no longer a draft on GitHub, so a pending review can\'t update it; the branch was pushed' in capsys.readouterr().err


def test_wait_never_reads_after_the_deadline(tmp_path, monkeypatch, capsys, clock):
    state = RemoteState(monkeypatch, pr_after=BASE)
    reads = watch_pr_reads(monkeypatch, clock, durations=[29.5])
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134']) == 2
    post_push = [start for start, timeout in reads if timeout is not None]
    assert post_push == [0.0]
    assert clock.sleeps == [0.5]
    assert clock.now <= pr_open.PR_HEAD_WAIT_SECONDS
    assert state.bodies == []
    assert 'PR head is not the accepted full commit' in capsys.readouterr().err


def test_each_read_after_the_push_is_bounded_by_the_time_left(tmp_path, monkeypatch, clock):
    state = RemoteState(monkeypatch, pr_lag=2)
    reads = watch_pr_reads(monkeypatch, clock)
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134']) == 0
    assert [timeout for _, timeout in reads if timeout is not None] == [30, 28, 26]
    assert len(state.bodies) == 1


@pytest.mark.parametrize('pr_after', [BASE, HEAD])
def test_wait_refuses_expiry_between_iterations(tmp_path, monkeypatch, capsys, clock, pr_after):
    state = RemoteState(monkeypatch, pr_lag=1, pr_after=pr_after)
    reads = watch_pr_reads(monkeypatch, clock)
    source, first_line = inspect.getsourcelines(pr_open.check_pr_target)
    loop_line = first_line + next(i for i, line in enumerate(source) if line.strip() == 'while True:')

    def advance_between_iterations(frame, event, arg):
        if (frame.f_code is pr_open.check_pr_target.__code__ and event == 'line'
                and frame.f_lineno == loop_line and clock.sleeps):
            # Model a scheduling delay after the old post-sleep check,
            # before the next iteration calculates its read timeout.
            clock.now = pr_open.PR_HEAD_WAIT_SECONDS + 1
        return advance_between_iterations

    previous_trace = sys.gettrace()
    sys.settrace(advance_between_iterations)
    try:
        result = pr_open.main(delivery_args(tmp_path) + ['--update', '134'])
    finally:
        sys.settrace(previous_trace)
    assert [(start, timeout) for start, timeout in reads if timeout is not None] == [(0.0, 30.0)]
    assert result == 2
    assert state.bodies == []
    err = capsys.readouterr().err
    assert 'AcceptedCommitNotHead' in err
    assert 'budget ran out before GitHub showed the pushed commit; no body edited' in err


def test_read_timeout_equals_a_remaining_budget_below_one_millisecond(tmp_path, monkeypatch, clock):
    state = RemoteState(monkeypatch, pr_lag=1)
    reads = watch_pr_reads(monkeypatch, clock, durations=[29.9995])
    sleep = clock.sleep
    monkeypatch.setattr(clock, 'sleep', lambda seconds: sleep(seconds / 2))
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134']) == 0
    post_push = [(start, timeout) for start, timeout in reads if timeout is not None]
    assert post_push[0] == (0.0, 30.0)
    assert len(post_push) == 2
    start, timeout = post_push[1]
    assert 0 < timeout < 0.001
    assert timeout == pr_open.PR_HEAD_WAIT_SECONDS - start
    assert len(state.bodies) == 1


def test_a_pr_read_that_times_out_refuses(tmp_path, monkeypatch, capsys, clock):
    state = RemoteState(monkeypatch)
    watch_pr_reads(monkeypatch, clock, raise_timeout=True)
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134']) == 2
    assert state.bodies == []
    assert 'did not answer in time' in capsys.readouterr().err
