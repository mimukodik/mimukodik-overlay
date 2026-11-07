from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "berek-delivery" / "scripts" / "pr-open"


def load():
    loader = importlib.machinery.SourceFileLoader("pr_open", str(SCRIPT))
    spec = importlib.util.spec_from_loader("pr_open", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


pr_open = load()


def test_body_starts_with_part_of_and_ends_with_requester():
    body = pr_open.compose_body(
        issue="PX-653", why="Because.", verification="pnpm typecheck\n  ok", requester="Greg, delegating PX-653 from Linear", fixes=False
    )
    lines = body.splitlines()
    assert lines[0] == "Part of PX-653"
    assert "## Why" in lines and "## Verification" in lines
    assert lines[-1] == "Prompted by: Greg, delegating PX-653 from Linear"


def test_fixes_replaces_part_of_and_requester_is_optional():
    body = pr_open.compose_body(issue="PX-1", why="w", verification="", requester=None, fixes=True)
    assert body.startswith("Fixes PX-1\n")
    assert "Prompted by" not in body
    assert "No checks were run." in body


def test_branch_must_carry_the_identifier():
    assert pr_open.branch_carries_issue("pixi/px-653-practices-1788000000", "PX-653")
    assert pr_open.branch_carries_issue("greg/px-653-overlay", "PX-653")
    assert not pr_open.branch_carries_issue("pixi/document-surfaces-1788000000", "PX-653")


def test_ber_identifier_is_supported_in_validation_and_branches():
    assert pr_open.ISSUE_RE.fullmatch("BER-142")
    assert pr_open.branch_carries_issue("greg/ber-142-safeguards", "BER-142")


@pytest.mark.parametrize("issue", ["MIM-409", "BOLT-3", "PORTAL-96", "PX-1"])
def test_any_linear_team_key_is_accepted(issue):
    assert pr_open.ISSUE_RE.fullmatch(issue)


@pytest.mark.parametrize("issue", ["mim-409", "MIM409", "MIM-", "-409", "M-1x", "https://linear.app/x/MIM-409"])
def test_malformed_identifiers_are_refused(issue):
    assert not pr_open.ISSUE_RE.fullmatch(issue)


def test_default_base_is_deploy_for_porta_only():
    assert pr_open.default_base("mimukodik/porta") == "deploy"
    assert pr_open.default_base("mimukodik/muhely") == "main"


def test_visual_body_preserves_order_and_markdown():
    preview = "[HU](https://preview.example/) · [EN](https://preview.example/en/)"
    visual = "![Desktop](https://preview.example/story.png)\n\n[Mobile](https://preview.example/mobile.png)"
    body = pr_open.compose_body(
        issue="PX-807", why="Explain the workflow.", verification="Browser checks passed.",
        requester="Greg", fixes=False, preview=preview, visual_recap=visual,
    )
    assert body == (
        f"Part of PX-807\n\n{preview}\n\n## Why\nExplain the workflow.\n\n"
        f"### Visual recap\n\n{visual}\n\n## Verification\nBrowser checks passed.\n\n"
        "Prompted by: Greg\n"
    )


def test_blank_visual_inputs_keep_nonvisual_body_unchanged():
    args = dict(issue="PX-807", why="Fix delivery.", verification="Checks passed.", requester=None, fixes=False)
    assert pr_open.compose_body(**args, preview=" \n", visual_recap="\n") == pr_open.compose_body(**args)


def portal_args(tmp_path):
    why = tmp_path / 'portal-why.md'
    why.write_text('Expose the agreed mobile contract.\n')
    return [
        '--repo', 'dhammaorg/portal-v2', '--issue', 'PORTAL-95',
        '--title', 'feat: expose home centre', '--head', 'pixi/portal-95-home-centre',
        '--why-file', str(why), '--stage', 'exploratory', '--base', 'vis',
        '--github-issue', 'https://github.com/dhammaorg/portal-v2-issues/issues/145',
        '--requester', 'Brian, delegating PORTAL-95 from Linear',
        '--expected-actor', 'briantreat', '--agent', 'Pixi',
    ]


def test_portal_dry_run_preserves_stage_requester_and_nonclosing_links(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), *portal_args(tmp_path), '--dry-run'], capture_output=True, text=True)
    assert result.returncode == 0
    assert '--base vis' in result.stdout
    assert 'Part of PORTAL-95' in result.stdout
    assert 'Related GitHub outcome: https://github.com/dhammaorg/portal-v2-issues/issues/145' in result.stdout
    assert 'Execution stage: exploratory' in result.stdout
    assert 'Prompted by: Brian, delegating PORTAL-95 from Linear' in result.stdout


@pytest.mark.parametrize('flag', ['--stage', '--base', '--github-issue', '--requester'])
def test_portal_refuses_incomplete_execution_contract(tmp_path, flag):
    args = portal_args(tmp_path)
    at = args.index(flag)
    del args[at:at + 2]
    result = subprocess.run([sys.executable, str(SCRIPT), *args, '--dry-run'], capture_output=True, text=True)
    assert result.returncode == 2
    assert 'Dhamma PRs require' in result.stderr


@pytest.mark.parametrize('extra', [
    ['--fixes'], ['--base', 'main'], ['--stage', 'upstreaming'],
    ['--title', 'Fixes PORTAL-95'],
])
def test_portal_refuses_early_closure_or_wrong_stage_target(tmp_path, extra):
    result = subprocess.run([sys.executable, str(SCRIPT), *portal_args(tmp_path), *extra, '--dry-run'], capture_output=True, text=True)
    assert result.returncode == 2
    assert not result.stdout


def test_exploratory_closing_ref_in_input_body_is_rejected(tmp_path):
    args = portal_args(tmp_path)
    Path(args[args.index('--why-file') + 1]).write_text('Closes dhammaorg/portal-v2-issues#145')
    assert pr_open.main([*args, '--dry-run']) == 2


def test_upstream_stack_base_is_explicitly_allowed(tmp_path, capsys):
    assert pr_open.main([*portal_args(tmp_path), '--stage', 'upstreaming', '--base', 'pixi/account-foundation', '--dry-run']) == 0
    assert '--base pixi/account-foundation' in capsys.readouterr().out


@pytest.mark.parametrize('login,expected', [('greg0x', 2), ('pixi-mimukodik', 2), ('briantreat', 0)])
def test_actor_gate_prevents_wrong_delegator_or_silent_bot_fallback(tmp_path, monkeypatch, login, expected):
    calls = []
    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[:3] == ['gh', 'api', 'user']:
            return subprocess.CompletedProcess(cmd, 0, stdout=login + '\n')
        return subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(pr_open.subprocess, 'run', fake_run)
    assert pr_open.main(portal_args(tmp_path)) == expected
    creates = [c for c in calls if c[:3] == ['gh', 'pr', 'create']]
    assert len(creates) == (1 if expected == 0 else 0)


def test_issue_identifier_does_not_match_numeric_prefix():
    assert not pr_open.branch_carries_issue('pixi/portal-950-home', 'PORTAL-95')


@pytest.mark.parametrize("login", ["briantreat", "greg0x"])
def test_each_delegator_can_publish_with_agent_credit_and_no_auto_review(tmp_path, monkeypatch, login):
    calls = []
    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=login + "\n")
    monkeypatch.setattr(pr_open.subprocess, "run", fake_run)
    assert pr_open.main([*portal_args(tmp_path), "--expected-actor", login, "--requester", login]) == 0
    create = next(c for c in calls if c[:3] == ["gh", "pr", "create"])
    assert "--reviewer" not in create
    body = Path(create[create.index("--body-file") + 1]).read_text()
    assert "Execution agent: Pixi" in body
    assert body.rstrip().endswith("Prompted by: " + login)


def test_pixi_fallback_is_explicit_and_visible(tmp_path, monkeypatch):
    calls = []
    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="pixi-mimukodik\n")
    monkeypatch.setattr(pr_open.subprocess, "run", fake_run)
    args = [*portal_args(tmp_path), "--expected-actor", "pixi-mimukodik"]
    assert pr_open.main(args) == 2
    assert not calls
    assert pr_open.main([*args, "--fallback-reason", "Delegator has no authorized GitHub connection"]) == 0
    create = next(c for c in calls if c[:3] == ["gh", "pr", "create"])
    assert "--reviewer" not in create
    body = Path(create[create.index("--body-file") + 1]).read_text()
    assert "PR actor fallback: Delegator has no authorized GitHub connection" in body
    assert "Prompted by: Brian" in body


def test_fallback_does_not_accept_another_humans_credential(tmp_path, monkeypatch):
    calls = []
    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="greg0x\n")
    monkeypatch.setattr(pr_open.subprocess, "run", fake_run)
    assert pr_open.main([*portal_args(tmp_path), "--expected-actor", "pixi-mimukodik", "--fallback-reason", "Unknown GitHub identity"]) == 2
    assert not any(c[:3] == ["gh", "pr", "create"] for c in calls)


def test_expected_identity_is_required_for_delegated_creation(tmp_path):
    args = portal_args(tmp_path)
    at = args.index("--expected-actor")
    del args[at:at+2]
    assert pr_open.main([*args, "--dry-run"]) == 2


HEAD = 'a' * 40
BASE = 'b' * 40
BRANCH = 'greg/ber-1772-human-attention'
EVIDENCE = '''## Done when 1

Claim: accepts a reviewed change.
Command: python -m pytest
Without: the constructed control fails.
With: passes.
Where: local fixture, mocked publication.
Limits: no hosted CI.
'''


def delivery_args(tmp_path):
    import json
    content = {
        'brief': 'The body gives readers a short explanation.\n\n**Proof:** the constructed inputs pass.',
        'hungarian': 'A leírás rövid magyarázatot ad az olvasónak.\n\n**Bizonyíték:** a tesztadatokkal sikeres.',
        'evidence': EVIDENCE,
        'verdict': json.dumps(dict(reviewer='Reviewer pane', model='Sol', effort='high',
            accepted_commit=HEAD, verdict='ACCEPT', scope='whole diff', findings=[])),
        'left-to-ci': '',
    }
    args = ['--repo', 'mimukodik/mimukodik-overlay', '--issue', 'BER-1772',
            '--title', 'prepare readable PRs', '--head', BRANCH,
            '--requester', 'Greg', '--expected-actor', 'greg0x']
    for key, value in content.items():
        file = tmp_path / key
        file.write_text(value)
        args += [f'--{key}-file', str(file)]
    return args


def write_arg(args, flag, value):
    Path(args[args.index(flag) + 1]).write_text(value)


def change_verdict(args, **changes):
    import json
    path = Path(args[args.index('--verdict-file') + 1])
    verdict = json.loads(path.read_text())
    verdict.update(changes)
    path.write_text(json.dumps(verdict))


def mock_publication(monkeypatch, *, push_code=0, actor='greg0x', heads=None, changed=('README.md',), review_code=0, label_code=0,
                     fetch_code=0, pr_base='main', base_sha=BASE, have_base=True, pr_draft=False):
    calls = []
    revisions = iter(heads or [HEAD, HEAD])
    fetched = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[:2] == ['git', 'fetch']:
            fetched.append(fetch_code == 0)
            return subprocess.CompletedProcess(cmd, fetch_code, stdout='', stderr='')
        if cmd[:3] == ['git', '--no-replace-objects', 'cat-file']:
            return subprocess.CompletedProcess(cmd, 0 if have_base or any(fetched) else 1)
        if cmd[:3] == ['git', '--no-replace-objects', 'diff']:
            if changed is None:
                return subprocess.CompletedProcess(cmd, 128, stdout='', stderr='fatal: bad revision')
            return subprocess.CompletedProcess(cmd, 0, stdout=''.join(path + '\0' for path in changed))
        if cmd[:2] == ['git', 'rev-parse']:
            return subprocess.CompletedProcess(cmd, 0, stdout=next(revisions))
        if cmd[:3] == ['gh', 'api', 'user']:
            return subprocess.CompletedProcess(cmd, 0, stdout=actor + '\n')
        if cmd[:3] == ['git', 'remote', 'get-url']:
            return subprocess.CompletedProcess(cmd, 0, stdout='git@github.com:mimukodik/mimukodik-overlay.git\n')
        if cmd[:2] == ['gh', 'api'] and cmd[-1].endswith(('/branches/main', '/branches/deploy', '/branches/release')):
            import json
            if base_sha is None:
                return subprocess.CompletedProcess(cmd, 1, stdout='', stderr='HTTP 404')
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({'commit': {'sha': base_sha}}))
        if cmd[:2] == ['gh', 'api']:
            import json
            data = ({'head': {'repo': {'full_name': 'mimukodik/mimukodik-overlay'},
                              'ref': BRANCH, 'sha': HEAD}, 'base': {'ref': pr_base} if pr_base else None,
                     'draft': pr_draft}
                    if '/pulls/' in cmd[-1] else {'commit': {'sha': HEAD}})
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(data))
        if cmd[:2] == ['git', 'push']:
            return subprocess.CompletedProcess(cmd, push_code)
        if cmd[:3] == ['gh', 'pr', 'edit'] and '--add-reviewer' in cmd:
            return subprocess.CompletedProcess(cmd, review_code)
        if cmd[:3] == ['gh', 'pr', 'edit'] and '--add-label' in cmd:
            return subprocess.CompletedProcess(cmd, label_code)
        assert cmd[:3] in (['gh', 'pr', 'create'], ['gh', 'pr', 'edit']), cmd
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(pr_open.subprocess, 'run', fake_run)
    return calls


def writes(calls):
    return [c for c in calls if c[:2] == ['git', 'push'] or c[:2] == ['gh', 'pr']]


def published_body(calls):
    command = next(c for c in calls if c[:2] == ['gh', 'pr'])
    return Path(command[command.index('--body-file') + 1]).read_text()


def machine_block(body):
    import json
    return json.loads(body.split('```json\n', 1)[1].split('\n```', 1)[0])


@pytest.mark.parametrize('case', ['stale', 'missing', 'reject'])
def test_unverifiable_review_refuses_before_any_publication(tmp_path, monkeypatch, capsys, case):
    args = delivery_args(tmp_path)
    if case == 'stale':
        change_verdict(args, accepted_commit=BASE)
    elif case == 'missing':
        Path(args[args.index('--verdict-file') + 1]).unlink()
    else:
        change_verdict(args, verdict='REJECT')
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 2
    assert writes(calls) == []
    assert ('AcceptedCommitNotHead' if case == 'stale' else 'NoAcceptingVerdict') in capsys.readouterr().err


@pytest.mark.parametrize('gap', ['hungarian', 'proof', 'evidence', 'branch'])
def test_formal_gap_opens_with_bilingual_missing_and_json(tmp_path, monkeypatch, capsys, gap):
    args = delivery_args(tmp_path)
    if gap == 'hungarian':
        args[args.index('--hungarian-file') + 1] = str(tmp_path / 'absent-hu')
    elif gap == 'proof':
        write_arg(args, '--brief-file', 'The new body keeps proof folded.')
    elif gap == 'evidence':
        write_arg(args, '--evidence-file', '')
    else:
        args[args.index('--head') + 1] = 'greg/no-identifier'
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 0
    body = published_body(calls)
    en, hu = pr_open.GAPS[gap]
    assert f'**Missing:** {en}' in body
    assert f'**Hiányzik:** {hu}' in body
    assert machine_block(body)['missing'] == [gap]
    assert 'warning: Missing' in capsys.readouterr().err
    assert body.startswith('Part of [BER-1772](https://linear.app/3px/issue/BER-1772)')
    assert writes(calls)[0][:4] == ['git', 'push', '-u', 'origin']
    assert writes(calls)[1][:3] == ['gh', 'pr', 'create']


@pytest.mark.parametrize('full', [False, True])
def test_composition_minimal_and_full(tmp_path, monkeypatch, full):
    args = delivery_args(tmp_path)
    if full:
        write_arg(args, '--left-to-ci-file', 'Toolkit stories (R2 read keys)\nPostgreSQL service smokes\n')
        for key, value in [('context', 'Principle and complete technical context.'),
                           ('preview', '[Preview](https://preview.example/)'),
                           ('visual-recap', '![After](https://github.com/user-attachments/assets/123)')]:
            file = tmp_path / key
            file.write_text(value)
            args += [f'--{key}-file', str(file)]
        write_arg(args, '--evidence-file', media_evidence())
        args += ['--agent', 'guidance lane', '--draft']
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 0
    body = published_body(calls)
    metadata = machine_block(body)
    assert set(metadata) == {'issue', 'head', 'base', 'reviewer', 'model', 'effort',
        'accepted_commit', 'verdict', 'scope', 'findings', 'done_when', 'left_to_ci', 'missing',
        'ci_gate_files', 'execution_path'}
    assert metadata['head'] == metadata['accepted_commit'] == HEAD
    assert metadata['base'] == 'main'
    assert metadata['done_when'] == [{'item': 1, 'anchor': '#done-when-1'}]
    assert metadata['missing'] == []
    assert body.index('🇭🇺 Magyarul') < body.index('A leírás') < body.index('The body') < body.index('Evidence and context for agents')
    assert body.index('```json') < body.index('## Done when 1')
    assert body.count('<details>') == body.count('</details>') == 2
    assert ('**Left to CI:**' in body) == full
    assert ('**CI-ra marad:**' in body) == full
    assert '**Missing:**' not in body and '**Hiányzik:**' not in body
    assert ('--draft' in writes(calls)[1]) == full
    if full:
        assert metadata['left_to_ci'] == ['Toolkit stories (R2 read keys)', 'PostgreSQL service smokes']
        assert body.index(EVIDENCE.strip()) < body.index('Principle and complete')
        assert '[Preview]' in body and '![After]' in body
    else:
        assert metadata['left_to_ci'] == []
    assert body.rstrip().endswith('Prompted by: Greg · Execution: ' + ('guidance lane' if full else 'Pixi'))


@pytest.mark.parametrize('matching', [False, True])
def test_update_checks_accepted_head_then_pushes_and_updates(tmp_path, monkeypatch, matching):
    args = delivery_args(tmp_path) + ['--update', '134']
    if not matching:
        change_verdict(args, accepted_commit=BASE)
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == (0 if matching else 2)
    if matching:
        assert writes(calls) == [
            ['git', 'push', '-u', 'origin', BRANCH],
            next(c for c in calls if c[:3] == ['gh', 'pr', 'edit']),
        ]
        assert writes(calls)[1][3:6] == ['134', '--repo', 'github.com/mimukodik/mimukodik-overlay']
        assert '**CI:**' not in published_body(calls)
    else:
        assert writes(calls) == []


def test_head_movement_during_actor_lookup_refuses_before_push(tmp_path, monkeypatch, capsys):
    calls = mock_publication(monkeypatch, heads=[HEAD, BASE])
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134']) == 2
    assert writes(calls) == []
    assert 'AcceptedCommitNotHead' in capsys.readouterr().err


def test_failed_push_never_creates_or_edits(tmp_path, monkeypatch, capsys):
    calls = mock_publication(monkeypatch, push_code=1)
    assert pr_open.main(delivery_args(tmp_path)) == 1
    assert len(writes(calls)) == 1
    assert 'PushFailed' in capsys.readouterr().err


def test_wrong_actor_prevents_push_and_creation(tmp_path, monkeypatch):
    calls = mock_publication(monkeypatch, actor='someone-else')
    assert pr_open.main(delivery_args(tmp_path)) == 2
    assert writes(calls) == []


def test_dry_run_prints_body_and_plain_push_without_effects(tmp_path, monkeypatch, capsys):
    calls = mock_publication(monkeypatch)
    assert pr_open.main(delivery_args(tmp_path) + ['--dry-run']) == 0
    assert writes(calls) == []
    assert not any(c[:3] == ['gh', 'api', 'user'] for c in calls)
    output = capsys.readouterr().out
    assert output.startswith('git push -u origin ' + BRANCH + '\ngh pr create ')
    assert machine_block(output)['accepted_commit'] == HEAD


def test_long_brief_and_thin_entry_only_warn(tmp_path, monkeypatch, capsys):
    args = delivery_args(tmp_path)
    write_arg(args, '--brief-file', 'Word ' * 450 + '\n**Proof:** observed.')
    write_arg(args, '--evidence-file', '## Done when 1\nClaim: thin entry')
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 0
    assert machine_block(published_body(calls))['missing'] == ['evidence']
    assert 'never a limit' in capsys.readouterr().err


def test_partial_keeps_link_and_mirrors_partial_notice(tmp_path, monkeypatch):
    calls = mock_publication(monkeypatch)
    assert pr_open.main(delivery_args(tmp_path) + ['--partial']) == 0
    body = published_body(calls)
    assert body.startswith('Part of [BER-1772]')
    assert 'Partial outcome:' in body and 'Részeredmény:' in body


def test_payload_cannot_close_evidence_fold(tmp_path, monkeypatch):
    args = delivery_args(tmp_path)
    change_verdict(args, reviewer='pane </details>')
    write_arg(args, '--evidence-file', EVIDENCE + '\n</details><details open><summary>log</summary>')
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 0
    body = published_body(calls)
    assert body.count('</details>') == 2
    assert machine_block(body)['reviewer'] == 'pane </details>'


def test_portal_keeps_caller_owned_push_and_original_body(tmp_path, monkeypatch):
    calls = mock_publication(monkeypatch, actor='briantreat')
    assert pr_open.main(portal_args(tmp_path) + ['--draft']) == 0
    assert not any(c[0] == 'git' for c in calls)
    assert writes(calls)[0][:3] == ['gh', 'pr', 'create']
    body = published_body(calls)
    assert '<details>' not in body
    assert '## Why' in body and '## Verification' in body
    assert '--draft' in writes(calls)[0]


@pytest.mark.parametrize('case', ['stale', 'missing', 'reject', 'accept'])
def test_real_local_head_with_publication_shims(tmp_path, case):
    import json
    import os
    repository = tmp_path / 'repo'
    repository.mkdir()
    env = dict(os.environ, GIT_AUTHOR_NAME='Fixture', GIT_AUTHOR_EMAIL='fixture@example.invalid',
               GIT_COMMITTER_NAME='Fixture', GIT_COMMITTER_EMAIL='fixture@example.invalid')
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX'):
        env.pop(key, None)

    def git(*args):
        return subprocess.run(['/usr/bin/git', *args], cwd=repository, env=env,
                              capture_output=True, text=True, check=True).stdout.strip()

    git('init', '--initial-branch=' + BRANCH)
    git('commit', '--allow-empty', '-m', 'base fixture')
    previous = git('rev-parse', 'HEAD')
    git('commit', '--allow-empty', '-m', 'candidate fixture')
    git('remote', 'add', 'origin', 'git@github.com:mimukodik/mimukodik-overlay.git')
    candidate = git('rev-parse', 'HEAD')
    args = delivery_args(tmp_path)
    change_verdict(args, accepted_commit=previous if case == 'stale' else candidate,
                   verdict='REJECT' if case == 'reject' else 'ACCEPT')
    if case == 'missing':
        Path(args[args.index('--verdict-file') + 1]).unlink()
    shims = tmp_path / 'bin'
    shims.mkdir()
    log = tmp_path / 'effects.jsonl'
    for command in ['git', 'gh']:
        shim = shims / command
        shim.write_text(f'''#!{sys.executable}
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
if {command!r} == 'git' and args[0] != 'push':
    os.execv('/usr/bin/git', ['git', *args])
with open({str(log)!r}, 'a') as out:
    out.write(json.dumps([{command!r}, *args]) + '\\n')
if args[:2] == ['api', 'user']:
    print('greg0x')
elif args[0] == 'api':
    print(json.dumps({{'commit': {{'sha': {candidate!r}}}}}))
if args[:2] == ['pr', 'create']:
    Path({str(tmp_path / 'opened-body')!r}).write_text(Path(args[args.index('--body-file') + 1]).read_text())
''')
        shim.chmod(0o755)
    env['PATH'] = str(shims) + os.pathsep + env['PATH']
    env['TMPDIR'] = str(tmp_path)
    result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=repository, env=env,
                            capture_output=True, text=True)
    assert result.returncode == (0 if case == 'accept' else 2), result.stderr
    effects = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    if case == 'accept':
        assert writes(effects) == [['git', 'push', '-u', 'origin', BRANCH],
                                  next(c for c in effects if c[:3] == ['gh', 'pr', 'create'])]
        assert machine_block((tmp_path / 'opened-body').read_text())['head'] == candidate
    else:
        assert effects == []
        assert ('AcceptedCommitNotHead' if case == 'stale' else 'NoAcceptingVerdict') in result.stderr


@pytest.mark.parametrize('proof', ['**Proof:**', 'Proof:\n', '**Proof:** \n'])
def test_empty_proof_warns_without_blocking(tmp_path, monkeypatch, proof):
    args = delivery_args(tmp_path)
    write_arg(args, '--brief-file', 'Short explanation.\n\n' + proof)
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 0
    assert machine_block(published_body(calls))['missing'] == ['proof']


def test_missing_review_metadata_warns_without_blocking(tmp_path, monkeypatch):
    args = delivery_args(tmp_path)
    change_verdict(args, reviewer='', model='', effort='', scope='', findings=None)
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 0
    body = published_body(calls)
    assert machine_block(body)['missing'] == ['review_metadata']
    assert '**Missing:**' in body and '**Hiányzik:**' in body


GATE_EN = 'It can change its own checks; review those files first.'
GATE_HU = 'Megváltoztathatja a saját ellenőrzéseit; először ezeket a fájlokat nézd át.'
COMMON_GATE = ['.github/workflows/ci.yml', '.github/workflows/deploy.yml', '.github/actions/setup/action.yml']
REPO_GATE = {
    'mimukodik/agent-native': ['scripts/ci-plan.ts', 'scripts/ci-test-inputs.ts', 'scripts/ci-fingerprint.ts',
                               'scripts/ci-fingerprint-tasks.ts', 'scripts/turbo-run.ts', 'turbo.json',
                               'scripts/guard-i18n-catalogs.ts', 'scripts/guard-raw-colors.mjs',
                               'scripts/guard-unscoped-queries.json', '.oxlintrc.json',
                               'packages/core/.oxlintrc.json', 'scripts/guards.oxlintrc.json',
                               'scripts/lint-workflows.sh', '.github/actionlint.yaml', '.github/zizmor.yml'],
    'mimukodik/berek': ['scripts/onepassword-guard/check.py', 'scripts/onepassword-guard/requirements.txt'],
    'mimukodik/porta': ['.github/scripts/check-migration-order.sh', '.github/actionlint.yaml', 'tools/ruff.toml',
                        'centaur_sdk/ruff.toml', 'clippy.toml', 'services/api-rs/.rustfmt.toml',
                        'scripts/validate_cli_packaging.py', 'scripts/validate_agent_plugin.py',
                        'scripts/test_validate_agent_plugin.py', 'services/console/.rubocop.yml',
                        'services/console/app/.rubocop_todo.yml', 'services/console/bin/rubocop',
                        'services/console/bin/brakeman', 'services/console/bin/bundler-audit',
                        'services/console/bin/importmap', 'services/console/config/brakeman.ignore',
                        'services/console/config/bundler-audit.yml'],
    'mimukodik/mimukodik-overlay': ['.agents/skills/berek-delivery/scripts/pr-open',
                                    '.agents/skills/berek-delivery/scripts/ci-wait',
                                    '.agents/skills/berek-delivery/scripts/run-guard'],
}
NEAR_MISSES = ['README.md', 'scripts/ci-plan.test.ts', 'scripts/turbo-run.test.ts', 'docs/.github/workflows/ci.yml',
               '.github/CODEOWNERS', 'scripts/ci-plan.tsx', 'scripts/ci-fingerprint/tasks.ts', 'xscripts/ci-plan.ts',
               'packages/turbo.json', 'scripts/sub/guard-x.ts', 'scripts/guards/readme.md', '.oxlintrc.json.bak',
               'scripts/lint-workflows.sh.orig', '.github/dependabot.yml', 'ruff.toml.md',
               '.agents/skills/berek-delivery/scripts/pr-open.md', 'scripts/ci-plan.ts\n', 'turbo.json\n',
               'services/console/app/models/user.rb', 'services/console/bin/rails', 'scripts/release.py',
               'services/console/.rubocop.yml.bak', 'scripts/validate_unrelated_application.py',
               'services/console/config/importmap.rb']


def dry_run_body(tmp_path, monkeypatch, capsys, repo, changed):
    args = delivery_args(tmp_path)
    args[args.index('--repo') + 1] = repo
    mock_publication(monkeypatch, changed=changed)
    assert pr_open.main(args + ['--dry-run']) == 0
    return capsys.readouterr().out.split('---\n', 1)[1]


@pytest.mark.parametrize('repo, path', [('mimukodik/sites', p) for p in COMMON_GATE]
                         + [(repo, p) for repo, paths in REPO_GATE.items() for p in COMMON_GATE + paths])
def test_ci_gate_change_gets_the_line_in_both_languages(tmp_path, monkeypatch, capsys, repo, path):
    body = dry_run_body(tmp_path, monkeypatch, capsys, repo, ['README.md', path])
    english = ('**Your call:** This PR changes CI workflows or gate scripts: '
               f'`{path}`. {GATE_EN}')
    hungarian = ('**A te döntésed:** Ez a PR CI-munkafolyamatokat vagy kapuszkripteket módosít: '
                 f'`{path}`. {GATE_HU}')
    assert body.index(english) < body.index('<details>')
    mirror = body.split('<summary>🇭🇺 Magyarul</summary>\n\n', 1)[1]
    assert mirror.startswith(hungarian)
    assert machine_block(body)['ci_gate_files'] == [path]
    assert machine_block(body)['missing'] == []


@pytest.mark.parametrize('repo, paths', [('mimukodik/agent-native', [])]
                         + [(repo, NEAR_MISSES) for repo in REPO_GATE]
                         + [(repo, [p for other, paths in REPO_GATE.items() if other != repo for p in paths
                                    if p not in REPO_GATE[repo]])
                            for repo in REPO_GATE]
                         + [('mimukodik/sites', [p for paths in REPO_GATE.values() for p in paths])])
def test_diff_without_ci_gate_files_gets_no_line(tmp_path, monkeypatch, capsys, repo, paths):
    body = dry_run_body(tmp_path, monkeypatch, capsys, repo, paths)
    assert 'CI workflows or gate scripts' not in body
    assert 'kapuszkripteket' not in body
    assert machine_block(body)['ci_gate_files'] == []


REPO = ['--repo', 'github.com/mimukodik/mimukodik-overlay']
LABEL = REPO + ['--add-label', 'post-merge-review']
REQUEST = REPO + ['--add-reviewer', 'pixi-mimukodik']


@pytest.mark.parametrize('update', [None, '134'])
def test_ci_gate_change_is_labelled_and_review_requested_after_publication(tmp_path, monkeypatch, update):
    args = delivery_args(tmp_path) + (['--update', update] if update else [])
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'])
    assert pr_open.main(args) == 0
    effects = writes(calls)
    assert [c[:3] for c in effects[:2]] == [['git', 'push', '-u'], ['gh', 'pr', 'edit' if update else 'create']]
    assert effects[2:] == [['gh', 'pr', 'edit', update or BRANCH, *LABEL], ['gh', 'pr', 'edit', update or BRANCH, *REQUEST]]
    assert not any('--add-assignee' in c or c[:3] == ['gh', 'pr', 'comment'] for c in calls)


def test_no_ci_gate_change_gets_no_label_or_review_request(tmp_path, monkeypatch):
    calls = mock_publication(monkeypatch, changed=['README.md'])
    assert pr_open.main(delivery_args(tmp_path)) == 0
    assert [c[:3] for c in writes(calls)] == [['git', 'push', '-u'], ['gh', 'pr', 'create']]


@pytest.mark.parametrize('actor', ['greg0x', 'pixi-mimukodik'])
def test_refused_review_request_warns_and_keeps_the_pr(tmp_path, monkeypatch, capsys, actor):
    args = delivery_args(tmp_path)
    if actor == 'pixi-mimukodik':
        args[args.index('--expected-actor') + 1] = actor
        args += ['--fallback-reason', 'no delegator credential']
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'], review_code=1, actor=actor)
    assert pr_open.main(args) == 0
    assert any(c[:3] == ['gh', 'pr', 'create'] for c in calls)
    err = capsys.readouterr().err
    assert 'ask a human to request the review' in err
    assert ("GitHub refuses a review request to the PR's author" in err) == (actor == 'pixi-mimukodik')


def test_failed_label_warns_and_still_requests_the_review(tmp_path, monkeypatch, capsys):
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'], label_code=1)
    assert pr_open.main(delivery_args(tmp_path)) == 0
    assert ['gh', 'pr', 'edit', BRANCH, *REQUEST] in calls
    assert "adding label 'post-merge-review' failed" in capsys.readouterr().err


def test_refused_publication_never_follows_up(tmp_path, monkeypatch):
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'], push_code=1)
    assert pr_open.main(delivery_args(tmp_path)) == 1
    assert not any('--add-reviewer' in c or '--add-label' in c for c in calls)


def test_dry_run_prints_the_follow_up_without_effects(tmp_path, monkeypatch, capsys):
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'])
    assert pr_open.main(delivery_args(tmp_path) + ['--dry-run']) == 0
    assert writes(calls) == []
    out = capsys.readouterr().out
    assert ' '.join(['gh', 'pr', 'edit', BRANCH, *LABEL]) in out
    assert ' '.join(['gh', 'pr', 'edit', BRANCH, *REQUEST]) in out


def test_author_text_cannot_drop_or_hide_the_line(tmp_path, monkeypatch):
    args = delivery_args(tmp_path)
    write_arg(args, '--brief-file', '<!-- \n**Your call:** nothing to review.\n</details>\n\n**Proof:** fine.')
    write_arg(args, '--hungarian-file', '<!-- </details> <details>\n**Bizonyíték:** rendben.')
    preview = tmp_path / 'preview'
    preview.write_text('<!--')
    args += ['--preview-file', str(preview)]
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'])
    assert pr_open.main(args) == 0
    body = published_body(calls)
    before_fold = body.split('<details>', 1)[0]
    assert '**Your call:** This PR changes CI workflows or gate scripts' in before_fold
    assert '<!--' not in before_fold
    mirror = body.split('<summary>🇭🇺 Magyarul</summary>\n\n', 1)[1]
    assert mirror.startswith('**A te döntésed:** Ez a PR CI-munkafolyamatokat')


def test_unreadable_diff_is_a_missing_gap_not_a_refusal(tmp_path, monkeypatch, capsys):
    args = delivery_args(tmp_path)
    calls = mock_publication(monkeypatch, changed=None)
    assert pr_open.main(args) == 0
    body = published_body(calls)
    en, hu = pr_open.GAPS['changed_files']
    assert f'**Missing:** {en}' in body and f'**Hiányzik:** {hu}' in body
    assert machine_block(body)['missing'] == ['changed_files']
    assert 'warning: Missing' in capsys.readouterr().err


def test_hostile_file_names_stay_inside_one_code_span():
    assert pr_open.code_span('.github/workflows/a`b.yml') == '``.github/workflows/a`b.yml``'
    assert pr_open.code_span('.github/workflows/x`') == '`` .github/workflows/x` ``'
    assert '\n' not in pr_open.code_span('.github/workflows/a\n\n<!--.yml')


def test_guard_script_only_diff_gets_the_line_label_and_request(tmp_path, monkeypatch):
    args = delivery_args(tmp_path)
    calls = mock_publication(monkeypatch, changed=['scripts/guard-i18n-catalogs.ts'])
    args[args.index('--repo') + 1] = 'mimukodik/agent-native'
    monkeypatch.setattr(pr_open, 'check_push_target', lambda repo: None)
    monkeypatch.setattr(pr_open, 'check_published_target', lambda *a: None)
    assert pr_open.main(args) == 0
    body = published_body(calls)
    assert '**Your call:** This PR changes CI workflows or gate scripts: `scripts/guard-i18n-catalogs.ts`.' in body
    edits = [c for c in calls if c[:3] == ['gh', 'pr', 'edit']]
    assert [c[6:] for c in edits] == [['--add-label', 'post-merge-review'], ['--add-reviewer', 'pixi-mimukodik']]
    assert all(c[4:6] == ['--repo', 'github.com/mimukodik/agent-native'] for c in edits)


def real_git(tmp_path, monkeypatch):
    import os
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX', 'GIT_CONFIG_GLOBAL', 'GIT_CONFIG_SYSTEM'):
        monkeypatch.delenv(key, raising=False)
    for key, value in (('GIT_AUTHOR_NAME', 'Fixture'), ('GIT_AUTHOR_EMAIL', 'fixture@example.invalid'),
                       ('GIT_COMMITTER_NAME', 'Fixture'), ('GIT_COMMITTER_EMAIL', 'fixture@example.invalid'),
                       ('GIT_CONFIG_GLOBAL', os.devnull), ('GIT_CONFIG_NOSYSTEM', '1')):
        monkeypatch.setenv(key, value)
    real_run = subprocess.run

    def git(cwd, *args):
        return real_run(['/usr/bin/git', *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()

    remote, local = tmp_path / 'remote.git', tmp_path / 'local'
    git(tmp_path, 'init', '-q', '--bare', '--initial-branch=main', str(remote))
    git(tmp_path, 'clone', '-q', str(remote), str(local))
    return git, remote, local, real_run


def run_real_dry_run(tmp_path, monkeypatch, capsys, local, real_run, base_sha, extra=()):
    import json
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[:2] == ['gh', 'api'] and '/branches/' in cmd[-1]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({'commit': {'sha': base_sha}}))
        assert cmd[0] == 'git', cmd
        return real_run(cmd, **kwargs)

    monkeypatch.chdir(local)
    monkeypatch.setattr(pr_open.subprocess, 'run', fake_run)
    head = real_run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    args = delivery_args(tmp_path)
    change_verdict(args, accepted_commit=head)
    assert pr_open.main(args + list(extra) + ['--dry-run']) == 0
    return machine_block(capsys.readouterr().out.split('---\n', 1)[1]), calls


def workflow_history(git, local):
    workflow = local / '.github' / 'workflows' / 'ci.yml'
    workflow.parent.mkdir(parents=True)
    workflow.write_text('version: 1\n')
    git(local, 'add', '.')
    git(local, 'commit', '-q', '-m', 'A')
    git(local, 'push', '-q', 'origin', 'HEAD:main')
    return workflow, git(local, 'rev-parse', 'HEAD')


def test_diff_uses_the_api_base_and_skips_the_fetch_when_present(tmp_path, monkeypatch, capsys):
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'])
    assert pr_open.main(delivery_args(tmp_path) + ['--dry-run']) == 0
    api = [c for c in calls if c[:2] == ['gh', 'api']]
    assert api == [['gh', 'api', '--hostname', 'github.com', 'repos/mimukodik/mimukodik-overlay/branches/main']]
    assert not any(c[:2] == ['git', 'fetch'] for c in calls)
    assert next(c for c in calls if c[:3] == ['git', '--no-replace-objects', 'diff'])[-2] == f'{BASE}...{HEAD}'


def test_missing_base_commit_is_fetched_by_sha_without_writing_refs(tmp_path, monkeypatch):
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'], have_base=False)
    assert pr_open.main(delivery_args(tmp_path) + ['--dry-run']) == 0
    fetch = next(c for c in calls if c[:2] == ['git', 'fetch'])
    assert fetch[-3:] == ['--refmap=', 'origin', BASE]
    assert '--no-write-fetch-head' in fetch and ':' not in fetch[-1]


@pytest.mark.parametrize('case', ['unreachable', 'no_api_base', 'not_a_sha'])
def test_unestablished_base_is_a_missing_gap(tmp_path, monkeypatch, capsys, case):
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'],
                             have_base=case != 'unreachable', fetch_code=1,
                             base_sha={'unreachable': BASE, 'no_api_base': None, 'not_a_sha': 'main'}[case])
    assert pr_open.main(delivery_args(tmp_path) + ['--dry-run']) == 0
    body = capsys.readouterr().out.split('---\n', 1)[1]
    assert machine_block(body)['missing'] == ['changed_files']
    assert not any(c[:3] == ['git', '--no-replace-objects', 'diff'] for c in calls)


def test_update_compares_against_the_prs_actual_base(tmp_path, monkeypatch, capsys):
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'], pr_base='release')
    args = delivery_args(tmp_path) + ['--update', '134', '--base', 'main', '--dry-run']
    assert pr_open.main(args) == 0
    assert ['gh', 'api', '--hostname', 'github.com', 'repos/mimukodik/mimukodik-overlay/branches/release'] in calls
    body = capsys.readouterr().out.split('---\n', 1)[1]
    assert machine_block(body)['base'] == 'release'
    assert machine_block(body)['ci_gate_files'] == ['.github/workflows/ci.yml']


def test_update_with_unreadable_pr_base_is_a_missing_gap(tmp_path, monkeypatch, capsys):
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'], pr_base=None)
    assert pr_open.main(delivery_args(tmp_path) + ['--update', '134', '--dry-run']) == 0
    body = capsys.readouterr().out.split('---\n', 1)[1]
    assert machine_block(body)['missing'] == ['changed_files']
    assert not any((c[:2] == ['git', 'fetch'] or c[:3] == ['git', '--no-replace-objects', 'diff']) for c in calls)


def test_real_diff_names_a_workflow_renamed_away(tmp_path, monkeypatch, capsys):
    git, remote, local, real_run = real_git(tmp_path, monkeypatch)
    _, base = workflow_history(git, local)
    git(local, 'checkout', '-q', '-b', BRANCH)
    git(local, 'mv', '.github/workflows/ci.yml', 'ci-disabled.yml')
    git(local, 'commit', '-q', '-m', 'candidate')
    block, _ = run_real_dry_run(tmp_path, monkeypatch, capsys, local, real_run, base)
    assert block['ci_gate_files'] == ['.github/workflows/ci.yml']


def test_stale_local_base_cannot_hide_a_reverted_workflow(tmp_path, monkeypatch, capsys):
    git, remote, local, real_run = real_git(tmp_path, monkeypatch)
    workflow, stale = workflow_history(git, local)
    workflow.write_text('version: 2\n')
    git(local, 'commit', '-q', '-am', 'B')
    git(local, 'push', '-q', 'origin', 'HEAD:main')
    base = git(local, 'rev-parse', 'HEAD')
    git(local, 'update-ref', 'refs/remotes/origin/main', stale)
    git(local, 'checkout', '-q', '-b', BRANCH)
    workflow.write_text('version: 1\n')
    (local / 'README.md').write_text('notes\n')
    git(local, 'add', '.')
    git(local, 'commit', '-q', '-m', 'C')
    block, _ = run_real_dry_run(tmp_path, monkeypatch, capsys, local, real_run, base)
    assert block['ci_gate_files'] == ['.github/workflows/ci.yml']


def test_fetch_source_other_than_the_canonical_base_cannot_supply_it(tmp_path, monkeypatch, capsys):
    git, remote, local, real_run = real_git(tmp_path, monkeypatch)
    workflow, _ = workflow_history(git, local)
    other = tmp_path / 'other'
    git(tmp_path, 'clone', '-q', str(remote), str(other))
    (other / '.github' / 'workflows' / 'ci.yml').write_text('version: 2\n')
    git(other, 'commit', '-q', '-am', 'B')
    base = git(other, 'rev-parse', 'HEAD')
    git(local, 'checkout', '-q', '-b', BRANCH)
    (local / 'README.md').write_text('notes\n')
    git(local, 'add', '.')
    git(local, 'commit', '-q', '-m', 'C')
    git(local, 'remote', 'set-url', '--push', 'origin', 'git@github.com:mimukodik/mimukodik-overlay.git')
    block, _ = run_real_dry_run(tmp_path, monkeypatch, capsys, local, real_run, base)
    assert block['missing'] == ['changed_files']
    assert block['ci_gate_files'] == []


def test_dry_run_fetch_writes_no_ref_even_with_a_configured_refmap(tmp_path, monkeypatch, capsys):
    git, remote, local, real_run = real_git(tmp_path, monkeypatch)
    workflow, first = workflow_history(git, local)
    git(local, 'branch', 'side', first)
    git(local, 'config', '--add', 'remote.origin.fetch', '+refs/heads/main:refs/heads/side')
    other = tmp_path / 'other'
    git(tmp_path, 'clone', '-q', str(remote), str(other))
    (other / '.github' / 'workflows' / 'ci.yml').write_text('version: 2\n')
    git(other, 'commit', '-q', '-am', 'B')
    git(other, 'push', '-q', 'origin', 'HEAD:main')
    base = git(other, 'rev-parse', 'HEAD')
    git(local, 'checkout', '-q', '-b', BRANCH, first)
    workflow.write_text('version: 3\n')
    git(local, 'commit', '-q', '-am', 'C')
    refs_before = git(local, 'for-each-ref', '--format=%(refname) %(objectname)')
    block, calls = run_real_dry_run(tmp_path, monkeypatch, capsys, local, real_run, base)
    assert any(c[:2] == ['git', 'fetch'] for c in calls)
    assert block['missing'] == []
    assert block['ci_gate_files'] == ['.github/workflows/ci.yml']
    assert git(local, 'for-each-ref', '--format=%(refname) %(objectname)') == refs_before
    assert not (local / '.git' / 'FETCH_HEAD').exists()


@pytest.mark.parametrize('replaced', [False, True])
def test_replace_refs_cannot_substitute_the_api_base(tmp_path, monkeypatch, capsys, replaced):
    git, remote, local, real_run = real_git(tmp_path, monkeypatch)
    workflow, first = workflow_history(git, local)
    workflow.write_text('version: 2\n')
    git(local, 'commit', '-q', '-am', 'B')
    git(local, 'push', '-q', 'origin', 'HEAD:main')
    base = git(local, 'rev-parse', 'HEAD')
    git(local, 'checkout', '-q', '-b', BRANCH)
    workflow.write_text('version: 1\n')
    (local / 'README.md').write_text('notes\n')
    git(local, 'add', '.')
    git(local, 'commit', '-q', '-m', 'C')
    if replaced:
        git(local, 'replace', base, first)
    block, _ = run_real_dry_run(tmp_path, monkeypatch, capsys, local, real_run, base)
    assert block['missing'] == []
    assert block['ci_gate_files'] == ['.github/workflows/ci.yml']


def unaccept(args, case):
    if case == 'missing':
        Path(args[args.index('--verdict-file') + 1]).unlink()
    elif case == 'reject':
        change_verdict(args, verdict='REJECT', scope='REJECTED: secret reviewer notes.')
    else:
        change_verdict(args, accepted_commit=BASE)


PENDING_EN = f'**Review:** pending; no independent review has accepted `{HEAD[:12]}` yet.'
PENDING_HU = f'**Ellenőrzés:** folyamatban; független ellenőr még nem fogadta el a `{HEAD[:12]}` commitot.'


@pytest.mark.parametrize('case', ['missing', 'reject', 'stale'])
def test_draft_without_accepting_verdict_publishes_with_review_pending(tmp_path, monkeypatch, capsys, case):
    args = delivery_args(tmp_path)
    unaccept(args, case)
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args + ['--draft']) == 0
    create = next(c for c in calls if c[:3] == ['gh', 'pr', 'create'])
    assert '--draft' in create
    body = published_body(calls)
    assert PENDING_EN in body and PENDING_HU in body
    assert 'secret reviewer notes' not in body
    block = machine_block(body)
    assert block['verdict'] == 'PENDING'
    assert block['accepted_commit'] is None and block['reviewer'] is None and block['scope'] is None
    assert block['missing'] == []
    assert 'Review pending on the draft' in capsys.readouterr().err


def test_pending_draft_with_a_ci_gate_file_still_gets_line_label_and_request(tmp_path, monkeypatch):
    args = delivery_args(tmp_path)
    unaccept(args, 'missing')
    calls = mock_publication(monkeypatch, changed=['.github/workflows/ci.yml'])
    assert pr_open.main(args + ['--draft']) == 0
    body = published_body(calls)
    assert body.index('**Your call:**') < body.index(PENDING_EN)
    edits = [c for c in calls if c[:3] == ['gh', 'pr', 'edit']]
    assert [e[-2:] for e in edits] == [['--add-label', 'post-merge-review'], ['--add-reviewer', 'pixi-mimukodik']]


@pytest.mark.parametrize('case', ['missing', 'reject', 'stale'])
def test_ready_pr_without_accepting_verdict_still_refuses(tmp_path, monkeypatch, case):
    args = delivery_args(tmp_path)
    unaccept(args, case)
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 2
    assert writes(calls) == []


@pytest.mark.parametrize('draft', [False, True])
def test_update_without_verdict_follows_the_prs_own_draft_state(tmp_path, monkeypatch, capsys, draft):
    args = delivery_args(tmp_path)
    unaccept(args, 'missing')
    calls = mock_publication(monkeypatch, pr_draft=draft)
    assert pr_open.main(args + ['--update', '134', '--draft']) == (0 if draft else 2)
    if draft:
        assert PENDING_EN in published_body(calls)
        assert next(c for c in calls if c[:3] == ['gh', 'pr', 'edit'])[3] == '134'
    else:
        assert writes(calls) == []
        assert 'NoAcceptingVerdict' in capsys.readouterr().err


def test_pending_dry_run_prints_the_pending_body_without_effects(tmp_path, monkeypatch, capsys):
    args = delivery_args(tmp_path)
    unaccept(args, 'missing')
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args + ['--draft', '--dry-run']) == 0
    assert PENDING_EN in capsys.readouterr().out
    assert writes(calls) == []


@pytest.mark.parametrize('draft', [False, True])
def test_accepted_review_line_is_one_short_sentence(tmp_path, monkeypatch, draft):
    args = delivery_args(tmp_path)
    change_verdict(args, scope='Whole diff, every caller, the fixtures and the receipts. ' * 12)
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args + (['--draft'] if draft else [])) == 0
    body = published_body(calls)
    visible = body.split('<details><summary>Evidence and context', 1)[0]
    english = next(line for line in visible.splitlines() if line.startswith('**Review:**'))
    hungarian = next(line for line in visible.splitlines() if line.startswith('**Ellenőrzés:**'))
    for line in (english, hungarian):
        assert len(line) <= 200 and '..' not in line and 'every caller' not in line
    assert english == (f'**Review:** Reviewer pane accepted `{HEAD[:12]}`; '
                       'scope and findings are in the machine block.')
    assert machine_block(body)['scope'].startswith('Whole diff, every caller')


def drop_verdict_arg(args):
    index = args.index('--verdict-file')
    return args[:index] + args[index + 2:]


@pytest.mark.parametrize('case, message', [
    ('no_arg', 'no review verdict given; pass --verdict-file once a review has accepted the head'),
    ('missing', 'no review verdict found at '),
    ('empty', 'the review verdict at '),
    ('unreadable', 'cannot read the review verdict at '),
])
def test_ready_pr_names_the_verdict_problem_plainly(tmp_path, monkeypatch, capsys, case, message):
    args = delivery_args(tmp_path)
    path = Path(args[args.index('--verdict-file') + 1])
    if case == 'no_arg':
        args = drop_verdict_arg(args)
    elif case == 'missing':
        path.unlink()
    elif case == 'empty':
        path.write_text('')
    else:
        path.unlink()
        path.mkdir()
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 2
    assert writes(calls) == []
    err = capsys.readouterr().err
    assert f'NoAcceptingVerdict: {message}' in err
    assert 'Expecting value' not in err and 'None:' not in err
    if case in ('missing', 'empty', 'unreadable'):
        assert str(path) in err
    if case == 'empty':
        assert err.rstrip().endswith('is not valid JSON')


def test_draft_dry_run_without_a_verdict_file_argument_is_pending(tmp_path, monkeypatch, capsys):
    args = drop_verdict_arg(delivery_args(tmp_path))
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args + ['--draft', '--dry-run']) == 0
    captured = capsys.readouterr()
    assert PENDING_EN in captured.out
    assert 'no review verdict given' in captured.err
    assert writes(calls) == []


@pytest.mark.parametrize('label', ['Proof', 'Known failure', 'Known limit', 'Your call', 'After merge'])
@pytest.mark.parametrize('form', ['**{}:** a tesztek átmennek.', '**{}**: a tesztek átmennek.',
                                  '{}: a tesztek átmennek.', '- **{}:** a tesztek átmennek.'])
def test_english_label_left_in_hungarian_warns_without_blocking(tmp_path, monkeypatch, label, form):
    args = delivery_args(tmp_path)
    write_arg(args, '--hungarian-file', 'Rövid magyarázat.\n\n' + form.format(label))
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 0
    assert machine_block(published_body(calls))['missing'] == ['hungarian_labels']


HUNGARIAN_BODY = """Rövid magyarázat. A pr-open figyelmeztet, ha angol címke marad, például **Proof:**.

**Bizonyíték:** a tesztek átmennek.

**Ismert hiba:** nincs.

**Ismert korlát:** élesben nem mértük.

**A te döntésed:** nincs.

**Beolvasztás után:** élő ellenőrzés.

```text
**Proof:** egy idézett példa a kódblokkban.
```
"""


def test_hungarian_labels_and_quoted_english_examples_pass(tmp_path, monkeypatch):
    args = delivery_args(tmp_path)
    write_arg(args, '--hungarian-file', HUNGARIAN_BODY)
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 0
    assert machine_block(published_body(calls))['missing'] == []


def media_evidence(commit=HEAD):
    return (EVIDENCE + f'Commit: {commit}\nScenario: open settings and save a name.\n'
            'Source asset: linear-upload-123\n'
            '![After](https://github.com/user-attachments/assets/123)\n')


def check_media_body(tmp_path, monkeypatch, capsys, evidence, visual='![After](https://github.com/user-attachments/assets/123)'):
    args = delivery_args(tmp_path)
    write_arg(args, '--evidence-file', evidence)
    if visual:
        path = tmp_path / 'visual'
        path.write_text(visual)
        args += ['--visual-recap-file', str(path)]
    mock_publication(monkeypatch)
    assert pr_open.main(args + ['--draft', '--dry-run']) == 0
    captured = capsys.readouterr()
    body = captured.out.split('---\n', 1)[1]
    return body, machine_block(body)['missing'], captured.err


def assert_media_gap(result, gap):
    body, missing, warning = result
    assert gap in missing
    en, hu = pr_open.GAPS[gap]
    assert en in body and '**Missing:**' in body
    assert hu in body and '**Hiányzik:**' in body
    assert f'({gap})' in warning


@pytest.mark.parametrize('field', ['Commit', 'Scenario', 'Source asset'])
def test_media_missing_metadata_warns_in_both_languages(tmp_path, monkeypatch, capsys, field):
    evidence = '\n'.join(line for line in media_evidence().splitlines() if not line.startswith(field + ':'))
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, evidence), 'media_metadata')


@pytest.mark.parametrize('commit', [BASE, HEAD[:12], 'not-a-commit'])
def test_media_from_another_commit_warns(tmp_path, monkeypatch, capsys, commit):
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, media_evidence(commit)), 'media_commit')


@pytest.mark.parametrize('url', [
    'https://uploads.linear.app/team/id?signature=expires',
    'https://raw.githubusercontent.com/mimukodik/private/main/after.png',
])
def test_private_only_after_media_warns(tmp_path, monkeypatch, capsys, url):
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, media_evidence(),
                                     f'![After]({url})'), 'media_access')


@pytest.mark.parametrize('url', [
    'https://preview.example/v1/after.MP4?download=1',
    'https://github.com/user-attachments/assets/123',
    'https://uploads.linear.app/team/id',
    'https://www.loom.com/share/123',
])
def test_media_hosts_and_extensions_require_metadata(tmp_path, monkeypatch, capsys, url):
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, EVIDENCE + f'[Capture]({url})', ''),
                     'media_metadata')


def test_media_at_head_with_all_fields_passes(tmp_path, monkeypatch, capsys):
    assert check_media_body(tmp_path, monkeypatch, capsys, media_evidence(),
                            '![After](https://github.com/user-attachments/assets/123)')[1] == []


@pytest.mark.parametrize('reason, expected', [('', ['media_commit']), ('only backend logging changed', ['media_commit'])])
def test_earlier_media_cannot_use_unchanged_ui_reason(tmp_path, monkeypatch, capsys, reason, expected):
    evidence = media_evidence(BASE) + f'Unchanged UI: {reason}\n'
    assert check_media_body(tmp_path, monkeypatch, capsys, evidence)[1] == expected


def test_short_commit_cannot_use_unchanged_ui_exception(tmp_path, monkeypatch, capsys):
    evidence = media_evidence(BASE[:12]) + 'Unchanged UI: only logging changed\n'
    assert check_media_body(tmp_path, monkeypatch, capsys, evidence)[1] == ['media_commit']


def test_metadata_does_not_leak_between_evidence_entries(tmp_path, monkeypatch, capsys):
    evidence = media_evidence() + EVIDENCE.replace('Done when 1', 'Done when 2') + '[Capture](https://a.example/b.png)'
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, evidence), 'media_metadata')


def test_readable_before_does_not_hide_private_after(tmp_path, monkeypatch, capsys):
    visual = '### Before\n![Settings](https://preview.example/v1/before.png)\n### After\n![Settings](https://uploads.linear.app/team/id)'
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, media_evidence(), visual), 'media_access')


def test_readable_after_copy_keeps_source_link(tmp_path, monkeypatch, capsys):
    visual = ('[Source](https://uploads.linear.app/team/id)\n'
              '![After](https://github.com/user-attachments/assets/123)')
    body, missing, _ = check_media_body(tmp_path, monkeypatch, capsys, media_evidence(), visual)
    assert missing == []
    assert 'https://uploads.linear.app/team/id' in body


def test_before_link_on_same_line_does_not_hide_private_after(tmp_path, monkeypatch, capsys):
    visual = '![Before](https://preview.example/v1/before.png) · ![After](https://uploads.linear.app/team/id)'
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, media_evidence(), visual), 'media_access')


def test_source_link_does_not_count_as_readable_after(tmp_path, monkeypatch, capsys):
    visual = '[Source](https://preview.example/v1/source.png) · ![After](https://uploads.linear.app/team/id)'
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, media_evidence(), visual), 'media_access')


@pytest.mark.parametrize('capture', [
    '![After](https://preview.example/capture/123)',
    '![After][screen]\n\n[screen]: https://preview.example/capture/123',
    '![After][]\n\n[After]: docs/capture',
    '![After]\n\n[After]: docs/capture',
    '![After](docs/after.png)',
    '![After](https://preview.example/after(1).png)',
    '![After](https://preview.example/capture?file=after.png)',
    '[After](https://preview.example/after.apng)',
    'Capture: https://preview.example/after.png.',
])
def test_review_f1_images_need_metadata(tmp_path, monkeypatch, capsys, capture):
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, EVIDENCE + capture, ''), 'media_metadata')


@pytest.mark.parametrize('markup,url', [
    ('![After](https://p.example/after(1).png)', 'https://p.example/after(1).png'),
    ('[After](https://p.example/after(1).mp4)', 'https://p.example/after(1).mp4'),
    ('Capture: https://p.example/after(1).png.', 'https://p.example/after(1).png'),
    ('Capture: (https://p.example/after.png).', 'https://p.example/after.png'),
    ('![After](<https://p.example/after(1).png> "caption")', 'https://p.example/after(1).png'),
    ('![After][shot]\n[shot]: https://p.example/a(1).png', 'https://p.example/a(1).png'),
])
def test_review_f1_destinations_stay_intact(tmp_path, monkeypatch, capsys, markup, url):
    markup = markup.replace('https://p.example/', f'https://p.example/{HEAD}/')
    url = url.replace('https://p.example/', f'https://p.example/{HEAD}/')
    evidence = media_evidence().replace('![After](https://github.com/user-attachments/assets/123)', markup)
    evidence += f'\nPreview receipt: {url} | authorization: owner approval | version: {HEAD} | readability: curl returned a decoded image\n'
    result = check_media_body(tmp_path, monkeypatch, capsys, evidence, '### After\n' + markup)
    assert result[1] == []


@pytest.mark.parametrize('link', [
    '[Log](https://raw.githubusercontent.com/mimukodik/repo/main/check.log)',
    '[Source](https://raw.githubusercontent.com/mimukodik/repo/main/backend.py)',
    'https://raw.githubusercontent.com/mimukodik/repo/main/backend.py.',
])
def test_review_f1_backend_links_do_not_require_ui_proof(tmp_path, monkeypatch, capsys, link):
    assert check_media_body(tmp_path, monkeypatch, capsys, EVIDENCE + link, '')[1] == []


@pytest.mark.parametrize('visual', [
    '',
    '![Before](https://github.com/user-attachments/assets/123)',
    '![After](https://private-user-images.githubusercontent.com/1/after.png?jwt=expired)',
    '![After](https://uploads.linear.app/team/id)',
    '![After](https://never-readable.invalid/after.png)',
    '![After](https://uploads.linear.app/team/id)\n![After](https://never-readable.invalid/after.png)',
    '[Source](https://github.com/user-attachments/assets/123)',
])
def test_review_f2_unresolved_after_route_stays_a_gap(tmp_path, monkeypatch, capsys, visual):
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, media_evidence(), visual), 'media_access')


def preview_evidence():
    url = f'https://preview.example/review-assets/{HEAD}/after.png'
    evidence = media_evidence().replace('https://github.com/user-attachments/assets/123', url)
    receipt = (f'Preview receipt: {url} | authorization: issue owner approved this preview | '
               f'version: {HEAD} | readability: curl without credentials returned PNG; decoded 800x600\n')
    return evidence, receipt, f'![After]({url})'


@pytest.mark.parametrize('broken', ['absent', 'authorization', 'readability', 'version', 'url'])
def test_review_f2_preview_needs_complete_receipt(tmp_path, monkeypatch, capsys, broken):
    evidence, receipt, visual = preview_evidence()
    if broken == 'absent':
        receipt = ''
    elif broken == 'url':
        receipt = receipt.replace('/after.png', '/other.png')
    else:
        import re
        receipt = re.sub(rf'{broken}: [^|\n]*', f'{broken}: ', receipt)
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, evidence + receipt, visual), 'media_access')


def test_review_f2_preview_with_receipt_passes(tmp_path, monkeypatch, capsys):
    evidence, receipt, visual = preview_evidence()
    assert check_media_body(tmp_path, monkeypatch, capsys, evidence + receipt, visual)[1] == []


def test_review_f3_baseline_before_has_its_own_commit(tmp_path, monkeypatch, capsys):
    evidence = media_evidence(BASE).replace('[After]', '[Before]')
    evidence += media_evidence().replace('Done when 1', 'Done when 2')
    visual = '![Before](https://github.com/user-attachments/assets/base)\n![After](https://github.com/user-attachments/assets/123)'
    assert check_media_body(tmp_path, monkeypatch, capsys, evidence, visual)[1] == []


def test_review_f3_zero_commit_with_prose_does_not_pass(tmp_path, monkeypatch, capsys):
    evidence = media_evidence('0' * 40) + 'Unchanged UI: x\n'
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, evidence), 'media_commit')


@pytest.mark.parametrize('update', [False, True])
@pytest.mark.parametrize('problem', ['metadata', 'commit', 'access', 'recap_only'])
@pytest.mark.parametrize('draft', [False, True])
def test_review_f4_publication_refuses_unresolved_ready_media(tmp_path, monkeypatch, capsys, update, problem, draft):
    args = delivery_args(tmp_path)
    evidence = media_evidence()
    visual = '![After](https://github.com/user-attachments/assets/123)'
    if problem == 'metadata':
        evidence = evidence.replace('Source asset: linear-upload-123', 'Source asset: ')
    elif problem == 'commit':
        evidence = media_evidence(BASE)
    elif problem == 'access':
        visual = '![After](https://uploads.linear.app/team/id)'
    else:
        evidence = EVIDENCE
    write_arg(args, '--evidence-file', evidence)
    path = tmp_path / 'visual'
    path.write_text(visual)
    args += ['--visual-recap-file', str(path)]
    calls = mock_publication(monkeypatch, pr_draft=draft)
    if update:
        args += ['--update', '134']
    elif draft:
        args += ['--draft']
    assert pr_open.main(args) == (0 if draft else 2)
    error = capsys.readouterr().err
    if draft:
        body = published_body(calls)
        assert '**Missing:**' in body and '**Hiányzik:**' in body
        assert machine_block(body)['missing']
        assert any(call[:2] == ['git', 'push'] for call in calls)
    else:
        assert 'RequiredMediaProof:' in error
        assert writes(calls) == []


@pytest.mark.parametrize('update', [False, True])
@pytest.mark.parametrize('route', ['attachment', 'preview'])
def test_review_f4_complete_proof_publishes_ready(tmp_path, monkeypatch, update, route):
    args = delivery_args(tmp_path)
    evidence = media_evidence()
    visual = '![After](https://github.com/user-attachments/assets/123)'
    if route == 'preview':
        evidence, receipt, visual = preview_evidence()
        evidence += receipt
    write_arg(args, '--evidence-file', evidence)
    path = tmp_path / 'visual'
    path.write_text(visual)
    args += ['--visual-recap-file', str(path)]
    if update:
        args += ['--update', '134']
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 0
    assert machine_block(published_body(calls))['missing'] == []
    assert any(call[:2] == ['git', 'push'] for call in calls)


@pytest.mark.parametrize('markup', [
    '![Source](https://github.com/user-attachments/assets/123)',
    '[Source](https://uploads.linear.app/team/id)',
])
def test_review_f2_source_only_capture_does_not_escape_after_requirement(tmp_path, monkeypatch, capsys, markup):
    result = check_media_body(tmp_path, monkeypatch, capsys, EVIDENCE + markup, markup)
    assert_media_gap(result, 'media_access')
    assert 'media_metadata' in result[1]


@pytest.mark.parametrize('url', [
    'https://github.com/user-attachments/assets/123?jwt=expired',
    'https://github.com/user-attachments/../private/123',
    'https://token@github.com/user-attachments/assets/123',
])
def test_review_f2_attachment_route_cannot_carry_tokens_or_escape(tmp_path, monkeypatch, capsys, url):
    evidence = media_evidence().replace('https://github.com/user-attachments/assets/123', url)
    assert_media_gap(check_media_body(tmp_path, monkeypatch, capsys, evidence, f'![After]({url})'), 'media_access')


@pytest.mark.parametrize('update', [False, True])
def test_review_f4_backend_source_links_publish_ready(tmp_path, monkeypatch, update):
    args = delivery_args(tmp_path)
    write_arg(args, '--evidence-file', EVIDENCE + '[Log](https://raw.githubusercontent.com/mimukodik/repo/main/check.log)')
    if update:
        args += ['--update', '134']
    calls = mock_publication(monkeypatch)
    assert pr_open.main(args) == 0
    assert machine_block(published_body(calls))['missing'] == []
