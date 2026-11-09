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
    assert {r.reference for r in failures} == {'Node 22', 'pnpm 10', 'pnpm test:fast', 'gh pr merge 12 --admin'}
    assert not [r for r in refs if r.line == 7 and r.kind != 'path']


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
