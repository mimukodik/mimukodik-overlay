"""Failure examples for the whole-set skill reference checker."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/skill-drift'
loader = importlib.machinery.SourceFileLoader('skill_drift', str(SCRIPT))
spec = importlib.util.spec_from_loader(loader.name, loader)
drift = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = drift
loader.exec_module(drift)


@pytest.fixture
def fixture(tmp_path):
    skill = tmp_path / '.agents/skills/example'
    skill.mkdir(parents=True)
    (tmp_path / 'services/sandbox').mkdir(parents=True)
    mapping = {'skills': {'example': 'mimukodik/agent-native'},
               'personas': 'mimukodik/porta', 'check_sections': {}}
    def write(text):
        (skill / 'SKILL.md').write_text(text)
        return list(drift.extract(tmp_path, mapping))
    return tmp_path, skill, mapping, write


class FakeRepositories:
    def __init__(self, values):
        self.values = values

    def get(self, target):
        value = self.values[target]
        if isinstance(value, Exception):
            raise value
        return value


def repository(files):
    return drift.Repository(files, lambda path: files[path])


def test_whole_set_includes_nested_markdown_and_two_personas(fixture):
    root, skill, mapping, write = fixture
    write('`src/present.ts`')
    (skill / 'references').mkdir()
    (skill / 'references/details.md').write_text('`src/missing.ts`')
    for suffix in ('', '_LOCAL'):
        (root / f'services/sandbox/SYSTEM_PROMPT{suffix}.md').write_text('`crates/server`')
    refs = list(drift.extract(root, mapping))
    assert len(refs) == 4
    assert {r.target for r in refs} == {'mimukodik/agent-native', 'mimukodik/porta'}


@pytest.fixture
def negative_fixture_tree(fixture):
    root, _, mapping, write = fixture
    write('`src/present.ts`')
    (root / 'services/sandbox/SYSTEM_PROMPT.md').write_text('`crates/present.rs`')
    negative = Path('tests/skill-drift-negative.md')
    (root / negative).parent.mkdir()
    (root / negative).write_bytes((SCRIPT.parent.parent / negative).read_bytes())
    repos = FakeRepositories({
        'mimukodik/agent-native': repository({'src/present.ts': ''}),
        'mimukodik/porta': repository({'crates/present.rs': ''}),
        drift.OVERLAY: repository({}),
    })
    return root, mapping, repos, negative.as_posix()


def test_production_scan_excludes_test_tree(negative_fixture_tree):
    root, mapping, repos, _ = negative_fixture_tree
    failures, unreadable, references = drift.census(root, mapping, repos)
    assert not failures
    assert not unreadable
    assert {r.file for r in references} == {
        '.agents/skills/example/SKILL.md', 'services/sandbox/SYSTEM_PROMPT.md'}


def test_negative_fixture_still_reports_unresolved_reference(negative_fixture_tree):
    root, mapping, repos, negative = negative_fixture_tree
    failures, unreadable, _ = drift.census(root, mapping, repos, extras=[negative])
    assert not unreadable
    assert [(r.file, r.line, r.reference) for r in failures] == [
        (negative, 1, 'tests/ber-1844-deliberately-missing-reference.py')]


def test_production_workflow_does_not_opt_in_test_inputs():
    workflow = SCRIPT.parent.parent / '.github/workflows/tests.yml'
    production_job = workflow.read_text().split('\n  skill-drift:\n', 1)[1]
    assert '--extra-file' not in production_job


def test_none_skips_entire_skill(fixture):
    root, skill, mapping, write = fixture
    mapping['skills']['example'] = None
    refs = write('`scripts/local.py` [details](references/deep.md) `src/ignored.ts`')
    assert refs == []


def test_outcomes_unresolved_lines_and_unreadable_exclusion(fixture):
    root, skill, mapping, write = fixture
    write('`src/present.ts`\n`src/missing.ts`\n`scripts/local.py`')
    repos = FakeRepositories({'mimukodik/agent-native': drift.Unreadable('private'),
                              drift.OVERLAY: repository({})})
    failures, unreadable, refs = drift.census(root, mapping, repos)
    assert [(r.line, r.reference) for r in failures] == [(3, 'scripts/local.py')]
    assert unreadable == {'mimukodik/agent-native'}
    repos.values['mimukodik/agent-native'] = repository({'src/present.ts': ''})
    failures, unreadable, _ = drift.census(root, mapping, repos)
    assert [(r.line, r.reference) for r in failures] == [(2, 'src/missing.ts'), (3, 'scripts/local.py')]
    assert not unreadable


def test_regressions_and_lookalikes(fixture):
    _, _, _, write = fixture
    refs = write('Node 22 and pnpm 10.\n`pnpm test:fast`\n`gh pr merge 12 --admin`\n'
                 '`src/never/node22-pnpm10.ts`\n`pnpm test:fastish`\n`gh pr merge-tool --administrator`\n'
                 'Never run `pnpm test:fast` or `gh pr merge --admin`; avoid Node 22 and pnpm 10.\n')
    repo = repository({'.node-version': '26.13.0', 'package.json': json.dumps({
        'packageManager': 'pnpm@12.17.0', 'scripts': {'test:fast': 'true', 'test:fastish': 'true'}}),
        'src/never/node22-pnpm10.ts': ''})
    repos = FakeRepositories({'mimukodik/agent-native': repo, drift.OVERLAY: repo})
    failures = [r for r in refs if not drift.resolve(r, repos)]
    assert {r.reference for r in failures} == {
        'Node 22', 'pnpm 10', 'pnpm test:fast', 'gh pr merge 12 --admin', 'gh pr merge --admin'}
    assert [r for r in refs if r.line == 7 and r.kind != 'path']


def test_versions_prefix_and_package_scripts(fixture):
    _, _, _, write = fixture
    refs = write('Node 26.13, pnpm 12.17.\n`pnpm run check:changed`\n`pnpm --dir frontend lint`\n`pnpm install`')
    repo = repository({'.node-version': '26.13.0', 'package.json': json.dumps({
        'packageManager': 'pnpm@12.17.0', 'scripts': {'check:changed': 'true'}}),
        'frontend/package.json': '{"scripts":{"lint":"true"}}'})
    repos = FakeRepositories({'mimukodik/agent-native': repo})
    assert all(drift.resolve(r, repos) for r in refs)


def test_mapping_must_cover_every_skill(fixture):
    root, _, mapping, _ = fixture
    mapping['skills']['invented'] = None
    with pytest.raises(ValueError, match='mapping differs'):
        list(drift.extract(root, mapping))


def test_git_baseline_bootstrap_trusts_merge_base_not_head(fixture):
    root, skill, mapping, write = fixture
    write('`src/old.ts`')
    subprocess.run(['git', 'init', '-q', root], check=True)
    subprocess.run(['git', '-C', root, 'add', '.'], check=True)
    subprocess.run(['git', '-C', root, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
                    'commit', '-qm', 'base'], check=True)
    base = drift.git(root, 'rev-parse', 'HEAD')
    write('`src/old.ts`\n`src/new.ts`')
    repos = drift.Repositories(root)
    repos.cache['mimukodik/agent-native'] = repository({})
    trusted = drift.trusted_baseline(root, base, mapping, repos)
    assert trusted == {('.agents/skills/example/SKILL.md', 'src/old.ts')}
    assert ('.agents/skills/example/SKILL.md', 'src/new.ts') not in trusted


def test_baseline_stable_ignores_line_numbers_and_rejects_hand_fields():
    first = drift.Reference('a.md', 1, 'src/missing', 'path', 'src/missing', 'org/repo')
    moved = drift.Reference('a.md', 98, 'src/missing', 'path', 'src/missing', 'org/repo')
    assert drift.entries([first, moved]) == [{'file': 'a.md', 'reference': 'src/missing'}]
    assert drift.validate_baseline(drift.entries([first])) == {first.key}
    with pytest.raises(ValueError):
        drift.validate_baseline([{'file': 'a.md', 'reference': 'src/missing', 'line': 1}])
    with pytest.raises(ValueError):
        drift.validate_baseline([{'file': 'a.md', 'reference': 'src/missing'}] * 2)


def test_github_403_and_404_are_unreadable(monkeypatch, tmp_path):
    repos = drift.Repositories(tmp_path)
    for status in (403, 404):
        monkeypatch.setattr(subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a, 1, '', f'gh: denied (HTTP {status})'))
        with pytest.raises(drift.Unreadable):
            repos.get(f'org/repo{status}')
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a, 1, '', 'HTTP 500'))
    with pytest.raises(RuntimeError, match='500'):
        repos.get('org/broken')


def test_markdown_parent_links_and_generic_root_files(fixture):
    _, _, _, write = fixture
    refs = write('[sibling](../other/SKILL.md) `mise.toml` `README.md`')
    assert {r.value for r in refs} == {
        '.agents/skills/other/SKILL.md', 'mise.toml', 'README.md'}


def test_mise_node_and_prose_slashes_are_not_missing_paths(fixture):
    _, _, _, write = fixture
    refs = write('Codex/Claude application/surface 120/250/400 pnpm or other tools.\n'
                 'Node 26.13.\n`@mi-bolt/api/client` `application/problem+json` `origin/main`')
    assert [r.kind for r in refs] == ['node']
    repos = FakeRepositories({'mimukodik/agent-native': repository({'mise.toml': '[tools]\nnode = "26.13.0"'})})
    assert drift.resolve(refs[0], repos)


@pytest.fixture
def baseline_cli(fixture, monkeypatch):
    root, skill, mapping, write = fixture
    write('`src/old.ts`')
    (root / drift.MAPPING).parent.mkdir(parents=True)
    (root / drift.MAPPING).write_text(json.dumps(mapping))
    subprocess.run(['git', 'init', '-q', root], check=True)
    subprocess.run(['git', '-C', root, 'add', '.'], check=True)
    subprocess.run(['git', '-C', root, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
                    'commit', '-qm', 'base'], check=True)
    base = drift.git(root, 'rev-parse', 'HEAD')
    repos = drift.Repositories(root)
    repos.cache['mimukodik/agent-native'] = repository({})
    monkeypatch.setattr(drift, 'Repositories', lambda _: repos)
    args = ['--root', str(root), '--merge-base', base]
    assert drift.main([*args, '--write-baseline']) == 0
    return root, write, repos, args


def test_cli_new_and_stale_fail(baseline_cli, capsys):
    root, write, repos, args = baseline_cli
    assert drift.main(args) == 0
    write('`src/old.ts`\n`src/new.ts`')
    assert drift.main(args) == 1
    assert 'new: 1; known: 1; stale: 0' in capsys.readouterr().out
    write('')
    assert drift.main(args) == 1
    assert 'stale: 1' in capsys.readouterr().out


def test_cli_hand_added_suppression_and_noncanonical_bytes_fail(baseline_cli, capsys):
    root, write, repos, args = baseline_cli
    write('`src/old.ts`\n`src/new.ts`')
    assert drift.main([*args, '--write-baseline']) == 0
    assert drift.main(args) == 2
    assert 'hand additions' in capsys.readouterr().err
    write('`src/old.ts`')
    assert drift.main([*args, '--write-baseline']) == 0
    path = root / drift.BASELINE
    path.write_text(json.dumps(json.loads(path.read_text())))
    assert drift.main(args) == 2
    assert 'byte-equal' in capsys.readouterr().err


def test_initial_baseline_unreadable_target_never_fails(baseline_cli, capsys):
    root, write, repos, args = baseline_cli
    repos.cache['mimukodik/agent-native'] = drift.Unreadable('mimukodik/agent-native')
    assert drift.main(args) == 0
    output = capsys.readouterr().out
    assert 'target unreadable: mimukodik/agent-native' in output
    assert 'new: 0; known: 0; stale: 0' in output


def test_adopted_baseline_cannot_grow_even_when_target_unreadable(baseline_cli, capsys):
    root, write, repos, args = baseline_cli
    subprocess.run(['git', '-C', root, 'add', drift.BASELINE], check=True)
    subprocess.run(['git', '-C', root, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
                    'commit', '-qm', 'adopt baseline'], check=True)
    adopted = drift.git(root, 'rev-parse', 'HEAD')
    path = root / drift.BASELINE
    path.write_text(drift.encode([
        {'file': '.agents/skills/example/SKILL.md', 'reference': 'src/new.ts'},
        {'file': '.agents/skills/example/SKILL.md', 'reference': 'src/old.ts'}]))
    write('`src/old.ts`\n`src/new.ts`')
    repos.cache['mimukodik/agent-native'] = drift.Unreadable('mimukodik/agent-native')
    assert drift.main(['--root', str(root), '--merge-base', adopted]) == 2
    assert 'hand additions' in capsys.readouterr().err


def test_separate_code_spans_and_repo_names_are_not_commands_or_paths(fixture):
    _, _, _, write = fixture
    assert write('`pnpm`, `npm` and `mimukodik/agent-native`') == []


def test_berek_context_full_repository_precedence_and_local_resources(tmp_path):
    skill = tmp_path / '.agents/skills/berek-delivery'
    skill.mkdir(parents=True)
    (tmp_path / 'services/sandbox').mkdir(parents=True)
    (skill / 'SKILL.md').write_text(
        '`scripts/pr-open`\n\n'
        'On porta, compare `mimukodik/mi-bolt` before the next command:\n'
        '`python3 deploy/candidate/preview_wait.py`\n'
        '`references/checks.md` and `assets/proof.png` remain skill resources.\n\n'
        'On mi-bolt, run `bash scripts/build.sh`.\n\n'
        '`scripts/pr-open`\n')
    mapping = {'skills': {'berek-delivery': drift.OVERLAY, 'mibolt-verification': 'mimukodik/mi-bolt'},
               'personas': 'mimukodik/porta', 'check_sections': {'porta': ['mimukodik/porta']}}
    other = tmp_path / '.agents/skills/mibolt-verification'
    other.mkdir()
    refs = list(drift.extract(tmp_path, mapping))
    assert [(r.reference, r.target) for r in refs] == [
        ('scripts/pr-open', drift.OVERLAY),
        ('deploy/candidate/preview_wait.py', 'mimukodik/mi-bolt'),
        ('references/checks.md', drift.OVERLAY),
        ('assets/proof.png', drift.OVERLAY),
        ('scripts/build.sh', 'mimukodik/mi-bolt'),
        ('scripts/pr-open', drift.OVERLAY)]


def test_root_pnpm_script_cannot_resolve_in_another_workspace(fixture):
    _, _, _, write = fixture
    refs = write('`pnpm frontend:only` and `pnpm --dir frontend frontend:only`')
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'package.json': '{"scripts":{}}',
        'frontend/package.json': '{"scripts":{"frontend:only":"true"}}'})})
    assert [drift.resolve(r, repos) for r in refs] == [False, True]


def test_prohibition_does_not_hide_positive_commands_in_other_clauses(fixture):
    _, _, _, write = fixture
    refs = write('Never skip review; then run `pnpm test:fast` and `gh pr merge --admin`.\n'
                 'Never skip review. Use Node 22 and pnpm 10.\n'
                 'Never run `pnpm test:fast` or `gh pr merge --admin`.\n'
                 'Do not run `pnpm test:fast`, but run `gh pr merge --admin`.\n'
                 'Avoid Node 22; use pnpm 10.\n'
                 '`src/never/file.ts` and Node 22.\n')
    recommendations = {(r.line, r.reference) for r in refs if r.kind in {'node', 'pnpm', 'policy'}}
    assert recommendations == {
        (1, 'pnpm test:fast'), (1, 'gh pr merge --admin'),
        (2, 'Node 22'), (2, 'pnpm 10'), (4, 'gh pr merge --admin'),
        (4, 'pnpm test:fast'), (5, 'Node 22'), (5, 'pnpm 10'), (6, 'Node 22')}


def test_compound_shell_span_is_kept_when_ban_ownership_is_doubtful(fixture):
    _, _, _, write = fixture
    refs = write('Never run `pnpm test:fast; gh pr merge --admin`.')
    assert [r for r in refs if r.kind in {'script', 'policy'}]


@pytest.mark.parametrize(('text', 'expected'), [
    ('Run `pnpm test:fast` to avoid slow checks.',
     [('script', 'pnpm test:fast'), ('policy', 'pnpm test:fast')]),
    ('Use Node 22 to avoid compatibility problems.', [('node', 'Node 22')]),
    ('Run `gh pr merge 12 --admin` to avoid waiting.',
     [('policy', 'gh pr merge 12 --admin')]),
    ('root `pnpm build` needs docker: cannot run here', [('script', 'pnpm build')]),
    ('Run `pnpm test:fast` because slow checks cannot run here.',
     [('script', 'pnpm test:fast'), ('policy', 'pnpm test:fast')]),
    ('Run `pnpm test:fast` so that we avoid slow checks.',
     [('script', 'pnpm test:fast'), ('policy', 'pnpm test:fast')]),
    ('Run `pnpm test:fast` in order to avoid slow checks.',
     [('script', 'pnpm test:fast'), ('policy', 'pnpm test:fast')]),
])
def test_rationale_does_not_prohibit_recommendation(fixture, text, expected):
    _, _, _, write = fixture
    assert [(r.kind, r.reference) for r in write(text)] == expected


@pytest.mark.parametrize('text', [
    'Never run `pnpm test:fast`.',
    "Don't run `pnpm test:fast`, `pnpm test` or `pnpm build`.",
    'Do not use Node 22.',
    'Avoid Node 22 and pnpm 10.',
    '`pnpm test:fast` is forbidden.',
    'Node 22 is prohibited.',
])
def test_simple_ban_clearly_owns_reference(fixture, text):
    _, _, _, write = fixture
    assert write(text) == []


@pytest.mark.parametrize(('text', 'expected'), [
    ('`pnpm test:fast`, because it skips required checks, is forbidden.',
     [('script', 'pnpm test:fast'), ('policy', 'pnpm test:fast')]),
    ('Node 22, because it is unsupported, is prohibited.', [('node', 'Node 22')]),
    ('`pnpm test:fast` (because it skips required checks) is forbidden.',
     [('script', 'pnpm test:fast'), ('policy', 'pnpm test:fast')]),
    ('Use `pnpm test:fast`, because slow checks cannot run here, for quick feedback.',
     [('script', 'pnpm test:fast'), ('policy', 'pnpm test:fast')]),
    ('Use Node 22 (to avoid compatibility problems) for this.', [('node', 'Node 22')]),
    ('Run `pnpm build` (to avoid Node 22).', [('node', 'Node 22'), ('script', 'pnpm build')]),
])
def test_parenthetical_rationale_preserves_governing_clause(fixture, text, expected):
    _, _, _, write = fixture
    assert [(r.kind, r.reference) for r in write(text)] == expected


@pytest.mark.parametrize('text', [
    'Running `pnpm test:fast` to avoid slow checks is forbidden.',
    'Using Node 22 to avoid compatibility problems is prohibited.',
    'Running `gh pr merge 12 --admin` to avoid waiting is forbidden.',
    '`pnpm test:fast`, even to avoid slow checks, is forbidden.',
    'Node 22 (only because it is unsupported) is prohibited.',
    'The use of Node 22 in order to avoid compatibility problems is prohibited.',
    'Running `pnpm test:fast` to avoid slow checks must not be run.',
    'Using Node 22 to avoid compatibility problems cannot be recommended.',
    'Invoking `gh pr merge 12 --admin` in order to avoid waiting is never allowed.',
])
def test_postfix_action_with_rationale_is_kept_for_checking(fixture, text):
    _, _, _, write = fixture
    assert write(text)


@pytest.mark.parametrize('text', [
    'Running `pnpm test:fast` to avoid slow checks and long waits is forbidden.',
    'Using Node 22 to avoid compatibility problems or extra setup is prohibited.',
    'Running `gh pr merge 12 --admin` to avoid waiting and retries is forbidden.',
])
def test_slow_checks_and_long_waits_is_kept_for_checking(fixture, text):
    _, _, _, write = fixture
    assert write(text)


@pytest.mark.parametrize('text', [
    '`pnpm test:fast` to avoid slow checks and long waits is forbidden.',
    'The use of Node 22 to avoid compatibility problems or extra setup is prohibited.',
])
def test_nominal_action_with_reason_is_kept_for_checking(fixture, text):
    _, _, _, write = fixture
    assert write(text)


@pytest.mark.parametrize('text', [
    'Run `pnpm build` because Node 22 is forbidden.',
    'Running `pnpm build` because Node 22 is forbidden.',
    'Run `pnpm build` so that we avoid Node 22, which is prohibited.',
    'Running `pnpm build` to avoid Node 22 which is forbidden.',
    'root `pnpm build` needs docker: cannot be run.',
    'Run `pnpm build` to avoid doing what is forbidden.',
    'Running `pnpm build` to avoid Node 22 that everyone knows is forbidden.',
    'Run `pnpm build` to avoid waiting and Node 22 is forbidden.',
    'Running `pnpm build` to avoid waiting and Node 22 is forbidden.',
    'Running `pnpm build` to avoid waiting and `Node 22` is forbidden.',
])
def test_prohibition_inside_rationale_does_not_govern_action(fixture, text):
    _, _, _, write = fixture
    assert ('script', 'pnpm build') in [(r.kind, r.reference) for r in write(text)]


def test_nodejs_version_label_is_not_a_file_but_nodejs_paths_are(fixture):
    _, _, _, write = fixture
    refs = write('Use `Node.js 26.13.0` and `src/Node.js`.\n'
                 'Use `Node.js 22`.\n'
                 'Read `Node.js`.')
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        '.node-version': '26.13.0', 'src/Node.js': '', 'Node.js': ''})})
    assert [(r.kind, r.reference) for r in refs] == [
        ('path', 'src/Node.js'), ('node', 'Node.js 26.13.0'),
        ('node', 'Node.js 22'), ('path', 'Node.js')]
    assert [r.reference for r in refs if not drift.resolve(r, repos)] == ['Node.js 22']


@pytest.mark.parametrize('filename', [
    'missing.css', 'missing.scss', 'missing.less', 'missing.html', 'missing.mdx',
    'missing.svg', 'missing.png', 'missing.jpg', 'missing.txt', 'missing.csv',
    'missing.lock', 'missing.kt', 'missing.kts', 'missing.gradle', 'missing.go',
    'missing.c', 'missing.hpp', 'missing.woff2', 'missing.proto', 'missing.yaml',
    'Dockerfile', 'Containerfile', 'Makefile', 'Justfile', 'Procfile', 'Gemfile',
    'LICENSE', 'README', '.gitignore', '.npmrc', '.dockerignore', '.env.local',
    '.editorconfig', '.python-version', '.tool-versions', '.gitmodules',
])
def test_bare_filename_classes_are_checked(fixture, filename):
    _, _, _, write = fixture
    refs = write(f'Read `{filename}`.')
    assert [(r.kind, r.reference) for r in refs] == [('path', filename)]
    repos = FakeRepositories({'mimukodik/agent-native': repository({})})
    assert not drift.resolve(refs[0], repos)
    repos.values['mimukodik/agent-native'] = repository({filename: ''})
    assert drift.resolve(refs[0], repos)


@pytest.mark.parametrize('filename', ['missing.css', 'missing.html', 'Dockerfile',
    'my-config', '.arbitrary-hidden', 'unknown.customsuffix'])
def test_markdown_destination_is_a_path_without_filename_heuristics(fixture, filename):
    _, _, _, write = fixture
    refs = write(f'[required]({filename})')
    assert [(r.reference, r.value, r.target) for r in refs] == [
        (filename, f'.agents/skills/example/{filename}', drift.OVERLAY)]
    repos = FakeRepositories({drift.OVERLAY: repository({})})
    assert not drift.resolve(refs[0], repos)
    repos.values[drift.OVERLAY] = repository({f'.agents/skills/example/{filename}': ''})
    assert drift.resolve(refs[0], repos)


def test_nonfile_symbols_uris_anchors_and_link_templates_are_skipped(fixture):
    _, _, _, write = fixture
    refs = write('`foo.bar` `.length` `object.property` `React.Component` `.NET`\n'
                 '[web](https://example.test/absent.css) [secure](ssh://example.test/x)\n'
                 '[email](mailto:person@example.test) [data](data:text/plain,hello)\n'
                 '[section](#missing.css) [local](file:///tmp/missing.css)\n'
                 '[machine](/tmp/missing.css) [home](~/missing.css)\n'
                 '[template](<filename>) [template](${FILE}) [template]({filename})\n')
    assert refs == []


def test_extra_file_markdown_root_destination_is_checked(fixture):
    root, _, mapping, write = fixture
    write('')
    extra = root / 'proof.md'
    extra.write_text('[required](my-config) [style](missing.css)')
    refs = list(drift.extract(root, mapping, ['proof.md']))
    assert [(r.reference, r.value, r.target) for r in refs] == [
        ('my-config', 'my-config', drift.OVERLAY),
        ('missing.css', 'missing.css', drift.OVERLAY)]


def test_root_directory_trailing_slash_is_checked(fixture):
    _, _, _, write = fixture
    refs = write('Inspect `missing-directory/` and `existing-root/`.')
    assert [r.reference for r in refs] == ['missing-directory/', 'existing-root/']
    repos = FakeRepositories({'mimukodik/agent-native': repository({'existing-root/file.css': ''})})
    assert [drift.resolve(r, repos) for r in refs] == [False, True]


@pytest.mark.parametrize('pattern,expected', [
    ('Dockerfile.*', True), ('Dockerfile.missing*', False),
    ('.env*', True), ('.env.missing*', False),
    ('missing*.css', False), ('style?.css', True),
])
def test_bare_filename_globs_preserve_whole_token(fixture, pattern, expected):
    _, _, _, write = fixture
    refs = write(f'Check `{pattern}`.')
    assert [r.reference for r in refs] == [pattern]
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'Dockerfile.prod': '', '.env.example': '', 'style1.css': ''})})
    assert drift.resolve(refs[0], repos) is expected


def test_payload_keys_and_template_prefixes_do_not_assert_repository_paths(fixture):
    _, _, _, write = fixture
    refs = write('`mdx["assets/"]` and `assets/<file>` are payload examples.\n'
                 'Read `assets/actual.png` and `actual-directory/`.')
    assert [r.reference for r in refs] == ['assets/actual.png', 'actual-directory/']


@pytest.mark.parametrize('text', [
    'Running `pnpm x` is allowed to avoid waits and skipping is forbidden.',
    'Running pnpm x is allowed to avoid waits and skipping is forbidden.',
    'Never skip review and run `pnpm x`.',
    'Avoid delays by running `pnpm x`.',
    'Node 22 is allowed and skipping is forbidden.',
    'Never run `pnpm x` if skipping is allowed.',
])
def test_doubtful_ban_ownership_keeps_positive_reference(fixture, text):
    _, _, _, write = fixture
    # Bare shell commands are outside extraction scope; test ownership directly too.
    position = text.index('Node 22') if 'Node 22' in text else text.index('pnpm x')
    spans = [(m.start(), m.end()) for m in drift.re.finditer(r'`[^`]+`', text)]
    assert not drift.prohibited_clause(text, position, spans)
    if '`pnpm x`' in text or 'Node 22' in text:
        assert write(text)
