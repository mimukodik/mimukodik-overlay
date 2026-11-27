"""Exercise the pre-push fill boundary with real fixture Git and PATH shims."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from test_pr_open import BRANCH, SCRIPT, change_verdict, delivery_args, machine_block


FILL_COMMANDS = {'pnpm': ['pnpm', 'ci:fill'], 'bun': ['bun', 'run', 'ci:fill']}


@pytest.fixture
def publication(tmp_path, request):
    repo = tmp_path / 'repo'
    repo.mkdir()
    env = dict(os.environ, GIT_AUTHOR_NAME='Fixture', GIT_AUTHOR_EMAIL='fixture@example.invalid',
               GIT_COMMITTER_NAME='Fixture', GIT_COMMITTER_EMAIL='fixture@example.invalid',
               KUBERNETES_SERVICE_HOST='10.0.0.1')
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX'):
        env.pop(key, None)

    def git(*args):
        return subprocess.run(['/usr/bin/git', *args], cwd=repo, env=env, check=True,
                              capture_output=True, text=True).stdout.strip()

    git('init', '-q', '--initial-branch=' + BRANCH)
    package = {'scripts': {'ci:fill': 'fixture-fill'}}
    manager = getattr(request, 'param', 'pnpm')
    if manager is not None:
        package['packageManager'] = f'{manager}@1.2.3'
    (repo / 'package.json').write_text(json.dumps(package))
    git('add', 'package.json')
    git('commit', '-q', '-m', 'fixture')
    sha = git('rev-parse', 'HEAD')
    git('remote', 'add', 'origin', 'git@github.com:mimukodik/mimukodik-overlay.git')
    args = delivery_args(tmp_path)
    change_verdict(args, accepted_commit=sha)
    log, body = tmp_path / 'calls.jsonl', tmp_path / 'body.md'
    body.write_text('Existing PR body\n')
    shims = tmp_path / 'bin'
    shims.mkdir()
    for command in ('git', 'gh', *FILL_COMMANDS):
        shim = shims / command
        shim.write_text(f'''#!{sys.executable}
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
if {command!r} == 'git' and args[0] != 'push':
    os.execv('/usr/bin/git', ['git', *args])
with open({str(log)!r}, 'a') as out:
    out.write(json.dumps([{command!r}, *args]) + '\\n')
if {command!r} in {FILL_COMMANDS!r}:
    assert [{command!r}, *args] == {FILL_COMMANDS!r}[{command!r}]
    assert Path.cwd() == Path({str(repo)!r})
    print('fill progress', flush=True)
    print('fixture stderr progress', file=sys.stderr, flush=True)
    print(os.environ['FIXTURE_FILL_OUTPUT'], flush=True)
    sys.exit(int(os.environ['FIXTURE_FILL_CODE']))
if args[:2] == ['api', 'user']:
    print('greg0x')
elif args[0] == 'api':
    print(json.dumps({{'commit': {{'sha': {sha!r}}}, 'head': {{
        'repo': {{'full_name': 'mimukodik/mimukodik-overlay'}},
        'ref': {BRANCH!r}, 'sha': {sha!r}}}, 'base': {{'ref': 'main'}}}}))
if args[:2] in (['pr', 'create'], ['pr', 'edit']):
    Path({str(body)!r}).write_text(Path(args[args.index('--body-file') + 1]).read_text())
''')
        shim.chmod(0o755)
    env.update(PATH=str(shims),
               FIXTURE_FILL_OUTPUT='Left to CI: lint, future-job, build', FIXTURE_FILL_CODE='0')
    nested = repo / 'nested'
    nested.mkdir()

    def run(*extra, output=None, code=0, sandbox=True):
        if not sandbox:
            env.pop('KUBERNETES_SERVICE_HOST', None)
        if output is not None:
            env['FIXTURE_FILL_OUTPUT'] = output
        env['FIXTURE_FILL_CODE'] = str(code)
        result = subprocess.run([sys.executable, str(SCRIPT), *args, *extra], cwd=nested,
                                env=env, capture_output=True, text=True)
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        return result, calls, body.read_text()

    return repo, args, run


def test_laptop_skips_fill_and_leaves_every_task_to_ci(publication):
    _, _, run = publication
    result, calls, body = run(sandbox=False)
    assert result.returncode == 0, result.stderr
    assert not any(c[0] in FILL_COMMANDS for c in calls)
    assert [c for c in calls if c[:2] == ['git', 'push']] == [
        ['git', 'push', '-u', 'origin', BRANCH]]
    assert result.stdout.splitlines().count(
        'Fill skipped: not in a sandbox; CI runs every task.') == 1
    entry = 'every Turbo task (filled only in a sandbox)'
    assert machine_block(body)['left_to_ci'] == [entry]
    assert f'**Left to CI:** {entry}' in body


@pytest.mark.parametrize('publication, manager', [
    (None, 'pnpm'), ('pnpm', 'pnpm'), ('bun', 'bun'),
], indirect=['publication'])
def test_sandbox_uses_package_manager(publication, manager):
    _, _, run = publication
    result, calls, _ = run()
    assert result.returncode == 0, result.stderr
    assert [c for c in calls if c[0] in FILL_COMMANDS] == [FILL_COMMANDS[manager]]
    assert 'Fill skipped:' not in result.stdout


@pytest.mark.parametrize('update', [False, True])
def test_fill_success_pushes_once_and_merges_jobs(publication, update):
    repo, args, run = publication
    Path(args[args.index('--left-to-ci-file') + 1]).write_text('future-job\nmanual check\nlint\n')
    result, calls, body = run(*(['--update', '134'] if update else []))
    assert result.returncode == 0, result.stderr
    assert [c for c in calls if c[0] == 'pnpm'] == [['pnpm', 'ci:fill']]
    pushes = [c for c in calls if c[:2] == ['git', 'push']]
    assert pushes == [['git', 'push', '-u', 'origin', BRANCH]]
    assert calls.index(['pnpm', 'ci:fill']) < calls.index(pushes[0])
    assert machine_block(body)['left_to_ci'] == ['future-job', 'manual check', 'lint', 'build']
    assert '**Left to CI:** future-job; manual check; lint; build' in body
    assert '**CI-ra marad:** future-job; manual check; lint; build' in body
    assert 'Fill failures' not in body
    assert 'fill progress' in result.stdout
    assert 'fixture stderr progress' in result.stdout + result.stderr


# Based on vercel/turborepo v2.6.1 turborepo-tests/integration/tests/run/continue.t.
# summary/execution.rs joins failed task ids with commas;
# visitor/mod.rs prefixes output with package:task, and visitor/exec.rs emits
# command finished with error (a warning under --continue).
TURBO_FAILURES = """• Packages in scope: @fixture/core, @fixture/ui, @fixture/ok
• Running test in 3 packages
@fixture/core:test: cache miss, executing 0123456789abcdef
@fixture/core:test: database connection refused
@fixture/ui:test: browser executable missing
@fixture/core:test:  ELIFECYCLE  Command failed with exit code 1.
@fixture/core:test: ERROR: command finished with error: command (/repo/core) pnpm run test exited (1)
@fixture/ui:test: command finished with error, but continuing...
@fixture/ok:test: harmless output after the failed tasks
 Tasks:    1 successful, 3 total
Cached:    0 cached, 3 total
  Time:    1.23s
Failed:    @fixture/core#test, @fixture/ui#test
 ERROR  run failed: command exited (1)"""


@pytest.mark.parametrize('update', [False, True])
@pytest.mark.parametrize('left', ['', '\nLeft to CI: lint, future-job'])
def test_fill_failure_publishes_tasks_and_errors(publication, update, left):
    _, args, run = publication
    Path(args[args.index('--left-to-ci-file') + 1]).write_text('lint\nmanual check\n')
    result, calls, body = run(*(['--update', '134'] if update else []),
                              output=TURBO_FAILURES + left, code=1)
    assert result.returncode == 0, result.stderr
    assert [c for c in calls if c[0] == 'pnpm'] == [['pnpm', 'ci:fill']]
    pushes = [c for c in calls if c[:2] == ['git', 'push']]
    assert pushes == [['git', 'push', '-u', 'origin', BRANCH]]
    publication_call = next(c for c in calls if c[:2] == ['gh', 'pr'])
    assert publication_call[2] == ('edit' if update else 'create')
    assert calls.index(['pnpm', 'ci:fill']) < calls.index(pushes[0]) < calls.index(publication_call)
    assert 'Existing PR body' not in body
    verification = body.split('## Verification\n', 1)[1]
    assert '**Fill failures:**' in verification
    assert '- `@fixture/core#test`:  ELIFECYCLE  Command failed with exit code 1.' in verification
    assert '- `@fixture/ui#test`: browser executable missing' in verification
    assert '`@fixture/ok#test`' not in verification
    assert 'ERROR: command finished with error' not in verification
    assert 'command finished with error, but continuing' not in verification
    jobs = ['lint', 'manual check', 'future-job' if left else 'every Turbo task (fill failed)']
    assert machine_block(body)['left_to_ci'] == jobs
    assert TURBO_FAILURES in result.stdout
    assert TURBO_FAILURES in result.stderr


@pytest.mark.parametrize('update', [False, True])
def test_fill_two_groups_publish_all_failures(publication, update):
    _, _, run = publication
    second = """@fixture/web:build: first diagnostic
@fixture/web:build: compiler unavailable
@fixture/web:build: ERROR: command finished with error: command (/repo/web) pnpm run build exited (1)
 Tasks:    0 successful, 1 total
Failed:    @fixture/web#build
 ERROR  run failed: command exited (1)
Left to CI: none"""
    # ANSI styling must not leak into the body, but remains in streamed output.
    output = (TURBO_FAILURES + '\n' + '\n'.join(f'group progress {i}' for i in range(50))
              + '\n' + second.replace('Failed:', '\x1b[1mFailed:\x1b[0m'))
    result, calls, body = run(*(['--update', '134'] if update else []), output=output, code=1)
    assert result.returncode == 0, result.stderr
    assert len([c for c in calls if c[:2] == ['git', 'push']]) == 1
    assert '- `@fixture/core#test`:  ELIFECYCLE  Command failed with exit code 1.' in body
    assert '- `@fixture/ui#test`: browser executable missing' in body
    assert '- `@fixture/web#build`: compiler unavailable' in body
    assert machine_block(body)['left_to_ci'] == []
    assert 'Existing PR body' not in body
    assert '\x1b' not in body
    assert output in result.stdout


@pytest.mark.parametrize('error', [
    'MissingRemoteCacheEnvironment: TURBO_API, TURBO_TEAM, TURBO_TOKEN',
    'an arbitrary future Turbo error without a known prefix'])
@pytest.mark.parametrize('publication, manager', [('pnpm', 'pnpm'), ('bun', 'bun')],
                         indirect=['publication'])
@pytest.mark.parametrize('update', [False, True])
def test_fill_failure_before_turbo_publishes_last_line(publication, manager, update, error):
    _, _, run = publication
    result, calls, body = run(*(['--update', '134'] if update else []),
                              output='wrapper setup\n' + error, code=1)
    assert result.returncode == 0, result.stderr
    assert [c for c in calls if c[0] in FILL_COMMANDS] == [FILL_COMMANDS[manager]]
    assert [c for c in calls if c[:2] == ['git', 'push']] == [
        ['git', 'push', '-u', 'origin', BRANCH]]
    assert next(c for c in calls if c[:2] == ['gh', 'pr'])[2] == ('edit' if update else 'create')
    assert f'- `ci:fill`: {error}' in body.split('## Verification\n', 1)[1]
    assert 'Existing PR body' not in body
    assert machine_block(body)['left_to_ci'] == ['every Turbo task (fill failed)']
    assert error in result.stderr


@pytest.mark.parametrize('package', [None, {'scripts': {'test': 'fixture'}}, {'scripts': {}}])
@pytest.mark.parametrize('sandbox', [False, True])
def test_repository_without_fill_keeps_body_and_never_calls_a_package_manager(publication, package, sandbox):
    repo, args, run = publication
    if package is None:
        (repo / 'package.json').unlink()
    else:
        (repo / 'package.json').write_text(json.dumps(package))
    result, calls, body = run(sandbox=sandbox)
    assert result.returncode == 0, result.stderr
    assert not any(c[0] in FILL_COMMANDS for c in calls)
    assert machine_block(body)['left_to_ci'] == []
    assert any(c[:2] == ['git', 'push'] for c in calls)
    assert '**Left to CI:**' not in body
    assert 'Fill skipped:' not in result.stdout


def test_fill_none_means_no_jobs(publication):
    _, _, run = publication
    result, calls, body = run(output='Left to CI: none')
    assert result.returncode == 0, result.stderr
    assert ['pnpm', 'ci:fill'] in calls
    assert machine_block(body)['left_to_ci'] == []


def test_dry_run_does_not_fill(publication):
    _, _, run = publication
    result, calls, body = run('--dry-run', code=1)
    assert result.returncode == 0, result.stderr
    assert not any(c[0] in FILL_COMMANDS or c[:2] == ['git', 'push'] for c in calls)
    assert body == 'Existing PR body\n'


def test_success_without_left_to_ci_line_publishes_unverified_fill(publication):
    _, _, run = publication
    result, calls, body = run(output='fill finished without its summary')
    assert result.returncode == 0, result.stderr
    assert '- `ci:fill`: FillOutputInvalid:' in body
    assert machine_block(body)['left_to_ci'] == ['every Turbo task (fill failed)']
    assert any(c[:2] == ['git', 'push'] for c in calls)
    assert 'Existing PR body' not in body


def test_selected_branch_must_be_the_checkout_being_filled(publication):
    repo, args, run = publication
    # Keep the selected, reviewed branch fixed while the checkout moves.
    subprocess.run(['/usr/bin/git', 'checkout', '-q', '--detach'], cwd=repo, check=True)
    tree = subprocess.run(['/usr/bin/git', 'rev-parse', 'HEAD^{tree}'], cwd=repo,
                          check=True, capture_output=True, text=True).stdout.strip()
    env = dict(os.environ, GIT_AUTHOR_NAME='Fixture', GIT_AUTHOR_EMAIL='fixture@example.invalid',
               GIT_COMMITTER_NAME='Fixture', GIT_COMMITTER_EMAIL='fixture@example.invalid')
    other = subprocess.run(['/usr/bin/git', 'commit-tree', tree, '-m', 'other checkout'],
                           cwd=repo, env=env, check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run(['/usr/bin/git', 'checkout', '-q', '--detach', other], cwd=repo, check=True)
    result, calls, body = run()
    assert result.returncode != 0
    assert 'ci:fill must run on the selected head' in result.stderr
    assert not any(c[0] in FILL_COMMANDS or c[:2] in (['git', 'push'], ['gh', 'pr']) for c in calls)
    assert body == 'Existing PR body\n'


def test_failure_shows_last_forty_lines_unchanged(publication):
    _, _, run = publication
    lines = [f'output line {number}' for number in range(50)] + ['Failed: @fixture/core#test']
    result, calls, body = run(output='\n'.join(lines), code=1)
    assert result.returncode == 0, result.stderr
    assert result.stderr == '\n'.join(lines[-40:]) + '\n'
    assert 'output line 0\n' in result.stdout  # Live output is streamed, too.
    assert len([c for c in calls if c[:2] == ['git', 'push']]) == 1
    assert 'Fill failures' in body


@pytest.mark.parametrize('publication, missing_runner, expected', [
    ('pnpm', 'pnpm', "'pnpm'"),
    ('bun', 'bun', "'bun'"),
    ('npm', None, "unsupported package manager for ci:fill: 'npm'"),
    ('pnpm', None, None),
], indirect=['publication'])
def test_fill_precondition_refuses(publication, missing_runner, expected):
    repo, _, run = publication
    if missing_runner:
        (repo.parent / 'bin' / missing_runner).unlink()
    elif expected is None:
        (repo / 'package.json').write_text('{unreadable json')
    result, calls, body = run()
    assert result.returncode != 0
    assert 'FillSetupFailed' in result.stderr
    if expected is not None:
        assert expected in result.stderr
    assert not any(c[0] in FILL_COMMANDS or c[:2] in (['git', 'push'], ['gh', 'pr']) for c in calls)
    assert body == 'Existing PR body\n'
