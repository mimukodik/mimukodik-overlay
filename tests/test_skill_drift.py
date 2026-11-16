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
        (root / f'services/sandbox/SYSTEM_PROMPT{suffix}.md').write_text('In mimukodik/porta, read `crates/server`.')
    refs = list(drift.extract(root, mapping))
    assert len(refs) == 4
    assert {r.target for r in refs} == {'mimukodik/agent-native', 'mimukodik/porta'}


@pytest.fixture
def negative_fixture_tree(fixture):
    root, _, mapping, write = fixture
    write('`src/present.ts`')
    (root / 'services/sandbox/SYSTEM_PROMPT.md').write_text('In mimukodik/porta, read `crates/present.rs`.')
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
        (5, 'pnpm 10'), (6, 'Node 22')}


def test_semicolon_inside_code_span_does_not_split_prohibition(fixture):
    _, _, _, write = fixture
    refs = write('Never run `pnpm test:fast; gh pr merge --admin`.')
    assert not [r for r in refs if r.kind in {'script', 'policy'}]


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
    if '*' in pattern:
        assert refs == []
        return
    assert [r.reference for r in refs] == [pattern]
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'Dockerfile.prod': '', '.env.example': '', 'style1.css': ''})})
    assert drift.resolve(refs[0], repos) is expected


def test_payload_keys_and_template_prefixes_do_not_assert_repository_paths(fixture):
    _, _, _, write = fixture
    refs = write('`mdx["assets/"]` and `assets/<file>` are payload examples.\n'
                 'Read `assets/actual.png` and `actual-directory/`.')
    assert [r.reference for r in refs] == ['assets/actual.png', 'actual-directory/']


def test_weak_etag_is_not_a_directory(fixture):
    _, _, _, write = fixture
    refs = write('Cloudflare weakens an `ETag` to `W/"<version>"`.\n'
                 'Read `W/actual.txt` and [directory](W/).')
    assert [r.reference for r in refs] == ['W/actual.txt', 'W/']


def test_java_standard_stream_shorthand_is_not_a_path(fixture):
    _, _, _, write = fixture
    refs = write('Do not log through `System.out/err`.\n'
                 'Read `src/System.out/err` and [file](System.out/err).')
    assert [r.reference for r in refs] == ['src/System.out/err', 'System.out/err']


def test_comment_terminator_is_not_a_directory(fixture):
    _, _, _, write = fixture
    refs = write('```ts\n/* eslint-disable */\n```\nRead `src/actual.ts`.')
    assert [r.reference for r in refs] == ['src/actual.ts']


def test_recursive_glob_prefix_is_not_a_directory_assertion(fixture):
    _, _, _, write = fixture
    refs = write('Use a quoted glob starting with `**/`, such as `src/**/*.ts`.')
    assert refs == []


def test_cut_delimiter_is_not_a_directory(fixture):
    _, _, _, write = fixture
    refs = write('```bash\ngit ls-files src/ | cut -d/ -f10\n```\n'
                 'Read `-d/actual.ts`, `-d/`, and [directory](-d/).')
    assert [r.reference for r in refs] == ['src/', '-d/actual.ts', '-d/']


def test_shell_interpolation_does_not_assert_partial_paths(fixture):
    _, _, _, write = fixture
    refs = write('```bash\nfor s in Controller Service; do git ls-files "src/*$s.java"; done\n'
                 'cat "src/${name}.java" "$name/settings.json"\n```\n'
                 'Read `src/actual.java`.')
    assert [r.reference for r in refs] == ['src/actual.java']


@pytest.mark.parametrize('operator', ['>', '<', '|', '&&', '||'])
def test_shell_operator_keeps_neighboring_concrete_path(fixture, operator):
    _, _, _, write = fixture
    refs = write(f'```bash\ncat src/concrete.ts{operator}$variable\n```')
    assert [r.reference for r in refs] == ['src/concrete.ts']


@pytest.mark.parametrize('path', [
    'System.out/err*.log', 'System.out/err?.log', 'System.out/err+notes.txt',
    'System.out/err@backup', '*System.out/err',
])
def test_java_shorthand_filter_keeps_concrete_filename_tokens(fixture, path):
    _, _, _, write = fixture
    refs = write(f'Read `{path}`.')
    if '*' in path:
        assert refs == []
        assert write(f'Read [directory]({path}).') == []
        return
    assert [r.reference for r in refs] == [path]


@pytest.mark.parametrize('code,expected', [
    ('x@W/"opaque"', 'x@W/'),
    ('W/"opaque"+notes.txt', 'W/'),
    ('W/"opaque"/actual.txt', 'W/'),
])
def test_weak_etag_filter_does_not_remove_parts_of_other_tokens(fixture, code, expected):
    _, _, _, write = fixture
    refs = write(f'Read `{code}`.')
    assert [r.reference for r in refs] == [expected]


@pytest.mark.parametrize('finding', json.loads(
    (Path(__file__).parent / 'fixtures/skill-drift-hyphen-fragments.json').read_text()),
    ids=lambda finding: f'{finding["file"]}:{finding["reference"]}')
def test_hyphenated_census_tokens_do_not_assert_directory_suffixes(fixture, finding):
    _, _, _, write = fixture
    refs = write(finding['text'])
    assert finding['reference'] not in {r.reference for r in refs}


@pytest.mark.parametrize('path', [
    'image-upload/', 'frontend/shared/image-upload/',
    'frontend/**/image-upload/', 'missing-directory/', '-d/',
])
def test_hyphenated_directory_boundary_keeps_complete_path_assertions(fixture, path):
    _, _, _, write = fixture
    refs = write(f'Read `{path}`.')
    if '*' in path:
        assert refs == []
        assert write(f'Read [directory]({path}).') == []
        return
    assert [r.reference for r in refs] == [path]
    repos = FakeRepositories({'mimukodik/agent-native': repository({}),
                              drift.OVERLAY: repository({})})
    assert drift.resolve(refs[0], repos) is False
    links = write(f'Read [directory]({path}).')
    assert [r.reference for r in links] == [path]
    assert drift.resolve(links[0], repos) is False


@pytest.mark.parametrize('text,reference,expected', [
    ('Screens: `frontend/features/` (`products/list`, `products/edit`).',
     'products/list', 'frontend/features/products/list'),
    ('Give a path as seen from `frontend/`: `projects/admin/src/page.ts`.',
     'projects/admin/src/page.ts', 'frontend/projects/admin/src/page.ts'),
    ('`frontend/core/` holds three modules: `api.ts`, `session.ts` and `splash.ts`.',
     'api.ts', 'frontend/core/api.ts'),
    ('`npm --prefix frontend run test -- --include tests/**/*.spec.ts`',
     'tests/**/*.spec.ts', 'frontend/tests/**/*.spec.ts'),
    ("`python3 -m unittest discover -s services/sandbox -p 'test_*.py'`",
     'test_*.py', 'services/sandbox/test_*.py'),
    ('Read `frontend/config/settings.json`; later read `settings.json`.',
     'settings.json', 'frontend/config/settings.json'),
])
def test_context_binds_and_validates_missing_target(fixture, text, reference, expected):
    _, _, _, write = fixture
    refs = [r for r in write(text) if r.reference == reference]
    if '*' in reference:
        assert refs == []
        return
    assert refs and {r.value for r in refs} == {expected}
    # A matching basename somewhere else never establishes or repairs this binding.
    unrelated = 'unrelated/' + reference.rsplit('/', 1)[-1].replace('*', 'one')
    repos = FakeRepositories({'mimukodik/agent-native': repository({unrelated: ''})})
    assert all(not drift.resolve(r, repos) for r in refs)
    repos.values['mimukodik/agent-native'] = repository({expected.replace('**/', '').replace('*', 'one'): ''})
    assert all(drift.resolve(r, repos) for r in refs)


@pytest.mark.parametrize('text,token', [
    ('The filename convention is `x.page.ts`. Read `missing.ts`.', 'x.page.ts'),
    ('The lint rules `unicorn/*` and `security/*` are warnings. Read `missing.ts`.', 'unicorn/*'),
    ('The output is written to ignored `build/generated/`. Read `missing.ts`.', 'build/generated/'),
    ('The dependency resource `rulesets/java/quickstart.xml` is in PMD. Read `missing.ts`.', 'rulesets/java/quickstart.xml'),
    ('The GitHub action `example/setup@v1` runs CI. Read `missing.ts`.', 'example/setup@v1'),
    ('The container image `example/server` is external. Read `missing.ts`.', 'example/server'),
    ('The configuration key `dockerfile` selects a build definition. Read `missing.ts`.', 'dockerfile'),
    ('The diagnostic says `FAIL changes/0012-example.yaml`. Read `missing.ts`.', 'changes/0012-example.yaml'),
    ('The route `success/:orderId` is a URL. Read `missing.ts`.', 'success/:orderId'),
])
def test_context_classification_keeps_concrete_links_but_star_citations_are_not_paths(fixture, text, token):
    _, _, _, write = fixture
    refs = write(text + f'\n[assertion]({token})')
    required = [r for r in refs if r.reference in {'missing.ts', token} and
                (r.reference == 'missing.ts' or r.target == drift.OVERLAY)]
    assert len(required) == (1 if '*' in token else 2)
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/missing.ts': ''}),
                              drift.OVERLAY: repository({})})
    assert all(not drift.resolve(r, repos) for r in required)


def test_unbound_basename_remains_root_relative(fixture):
    _, _, _, write = fixture
    ref, = write('Read `settings.json`.')
    assert ref.value == 'settings.json'
    assert not drift.resolve(ref, FakeRepositories({
        'mimukodik/agent-native': repository({'elsewhere/settings.json': ''})}))


@pytest.mark.parametrize('text', [
    'Read `frontend/settings.json` and `backend/settings.json`; then read `settings.json`.',
    'Read `frontend/settings.json`; read root-relative `settings.json`.',
    '# Frontend\nRead `frontend/settings.json`.\n\n# Backend\nRead `settings.json`.',
])
def test_context_does_not_invent_an_abbreviation_binding(fixture, text):
    _, _, _, write = fixture
    ref, = [r for r in write(text) if r.reference == 'settings.json']
    assert ref.value == 'settings.json'
    repos = FakeRepositories({'mimukodik/agent-native': repository({'frontend/settings.json': '',
                                                                  'backend/settings.json': ''})})
    assert not drift.resolve(ref, repos)


@pytest.mark.parametrize('text,path', [
    ('Read `x.page.ts`.', 'x.page.ts'),
    ('Read `xxxx-file.ts`.', 'xxxx-file.ts'),
    ('The filename convention is `x.page.ts`, then read `concrete.ts`.', 'concrete.ts'),
    ('The GitHub action `example/setup@v1` runs beside `src/concrete.ts`.', 'src/concrete.ts'),
    ('Run `npm --prefix frontend run test`; read `backend/concrete.ts`.', 'backend/concrete.ts'),
])
def test_context_does_not_hide_neighboring_concrete_assertion(fixture, text, path):
    _, _, _, write = fixture
    refs = [r for r in write(text) if r.reference == path]
    assert refs and {r.value for r in refs} == {path}
    repos = FakeRepositories({'mimukodik/agent-native': repository({'unrelated/' + path: ''})})
    assert all(not drift.resolve(ref, repos) for ref in refs)


@pytest.mark.parametrize('text,token,source,content,expected', [
    ('The image copies `robots.txt` (`frontend/Dockerfile`).', 'robots.txt',
     'frontend/Dockerfile', '# docker build frontend/\nCOPY nginx/robots.txt /etc/nginx/robots.txt', 'frontend/nginx/robots.txt'),
    ('The config `frontend/lint.config.mjs` selects `tests/**/*.ts`.', 'tests/**/*.ts',
     'frontend/lint.config.mjs', "export default [{files: ['tests/**/*.ts']}];", 'frontend/tests/one.ts'),
    ('The assets `worker.js` come from `frontend/workspace.json`.', 'worker.js',
     'frontend/workspace.json', '{"assets":[{"glob":"worker.js","input":"public","output":"/"}]}',
     'frontend/public/worker.js'),
    ('Run `./ops/scripts/run.sh inventory.yml`.', 'inventory.yml', 'ops/scripts/run.sh',
     'cd "$(dirname "${BASH_SOURCE[0]}")/.."\nexec runner "$@"', 'ops/inventory.yml'),
])
def test_cited_source_bindings_validate_missing_target(fixture, text, token, source, content, expected):
    _, _, _, write = fixture
    if '*' in token:
        assert not [ref for ref in write(text) if ref.reference == token]
        return
    ref, = [ref for ref in write(text) if ref.reference == token]
    files = {source: content, 'unrelated/' + token.rsplit('/', 1)[-1]: ''}
    repos = FakeRepositories({'mimukodik/agent-native': repository(files)})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({**files, expected: ''})
    assert drift.resolve(ref, repos)


def test_conflicting_cited_sources_do_not_choose_existing_target(fixture):
    _, _, _, write = fixture
    ref, = [ref for ref in write('Copies `robots.txt` from `first/Dockerfile` and `second/Dockerfile`.')
            if ref.reference == 'robots.txt']
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'first/Dockerfile': '# docker build first/\nCOPY nginx/robots.txt /etc/nginx/robots.txt',
        'second/Dockerfile': '# docker build second/\nCOPY other/robots.txt /etc/nginx/robots.txt',
        'first/nginx/robots.txt': '', 'robots.txt': ''})})
    assert not drift.resolve(ref, repos)


def test_ambiguous_textual_binding_fails_even_when_root_file_exists(fixture):
    _, _, _, write = fixture
    ref, = [ref for ref in write('Read `first/settings.json` and `second/settings.json`; then `settings.json`.')
            if ref.reference == 'settings.json']
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'settings.json': '', 'first/settings.json': '', 'second/settings.json': ''})})
    assert not drift.resolve(ref, repos)


def test_docker_copy_uses_declared_build_context_not_dockerfile_directory(fixture):
    _, _, _, write = fixture
    ref, = [ref for ref in write('Copies `robots.txt` in `images/web/Dockerfile`.')
            if ref.reference == 'robots.txt']
    source = '# docker build frontend/\nCOPY nginx/robots.txt /etc/nginx/robots.txt'
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'images/web/Dockerfile': source, 'images/web/nginx/robots.txt': '', 'robots.txt': ''})})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({
        'images/web/Dockerfile': source, 'frontend/nginx/robots.txt': ''})
    assert drift.resolve(ref, repos)


def test_explicit_directory_enumeration_scopes_repeated_short_names(fixture):
    _, _, _, write = fixture
    refs = write('# Checks\n`deploy/tests/` holds two checks: `one.py`, `two.py`.\n\n'
                 'Run `one.py`.\n\n# Unrelated\nRead `one.py`.')
    one = [ref for ref in refs if ref.reference == 'one.py']
    assert [ref.value for ref in one] == ['deploy/tests/one.py', 'deploy/tests/one.py', 'one.py']
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/one.py': ''})})
    assert all(not drift.resolve(ref, repos) for ref in one)
    repos.values['mimukodik/agent-native'] = repository({'deploy/tests/one.py': ''})
    assert [drift.resolve(ref, repos) for ref in one] == [True, True, False]


def test_named_directory_default_binds_only_explicit_key_relationship(fixture):
    _, _, _, write = fixture
    refs = write('Loads `catalog.json` from `app.catalog.path`.\n\n'
                 '`app.catalog.path` defaults to the repository\'s `data/catalog`.\n\n'
                 'Read root-relative `catalog.json`.')
    catalog = [ref for ref in refs if ref.reference == 'catalog.json']
    assert [ref.value for ref in catalog] == ['data/catalog/catalog.json', 'catalog.json']
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/catalog.json': ''})})
    assert all(not drift.resolve(ref, repos) for ref in catalog)


def test_directory_enumeration_conflict_and_root_assertion(fixture):
    _, _, _, write = fixture
    refs = write('# Checks\n`first/` holds `one.py`.\n\n`second/` holds `one.py`.\n\n'
                 'Run `one.py`.\n\nRead root-relative `one.py`.')
    one = [ref for ref in refs if ref.reference == 'one.py']
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'one.py': '', 'first/one.py': '', 'second/one.py': ''})})
    assert not drift.resolve(one[-2], repos)
    assert drift.resolve(one[-1], repos)


def test_copy_source_declaration_scopes_repeated_asset_name(fixture):
    _, _, _, write = fixture
    refs = write('# Assets\nThe browser resolves `worker.js` against its base URI.\n\n'
                 'The build copies `worker.js` and `media/**` from `frontend/public/`.\n\n'
                 'The browser fetches from `media/`.\n\n'
                 '# Elsewhere\nRead `worker.js`.')
    worker = [ref for ref in refs if ref.reference == 'worker.js']
    assert [ref.value for ref in worker] == ['frontend/public/worker.js', 'frontend/public/worker.js', 'worker.js']
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/worker.js': ''})})
    assert all(not drift.resolve(ref, repos) for ref in worker)
    media, = [ref for ref in refs if ref.reference == 'media/']
    assert media.value == 'frontend/public/media/'
    assert not drift.resolve(media, repos)


def test_cited_workflow_command_uses_its_explicit_working_directory(fixture):
    _, _, _, write = fixture
    ref, = [ref for ref in write('The command `docker buildx bake -f compose.yaml` runs in `.github/workflows/build.yml`.')
            if ref.reference == 'compose.yaml']
    source = 'steps:\n  - name: Build\n    working-directory: deploy\n    run: docker buildx bake -f compose.yaml\n'
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        '.github/workflows/build.yml': source, 'elsewhere/compose.yaml': '', 'compose.yaml': ''})})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({
        '.github/workflows/build.yml': source, 'deploy/compose.yaml': ''})
    assert drift.resolve(ref, repos)


@pytest.mark.parametrize('separator', ['\n', ' '])
def test_repeated_token_classifies_each_occurrence(fixture, separator):
    _, _, _, write = fixture
    refs = write('The filename convention is `x.page.ts`.' + separator + 'Read `x.page.ts`.')
    assert refs and all(ref.reference == 'x.page.ts' for ref in refs)
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/x.page.ts': ''})})
    assert all(not drift.resolve(ref, repos) for ref in refs)


def test_action_context_does_not_hide_other_concrete_paths(fixture):
    _, _, _, write = fixture
    refs = write('CI in `.github/workflows/build.yml` executes `frontend/scripts/missing` '
                 'alongside the GitHub action `example/setup@v1`.')
    missing, = [ref for ref in refs if ref.reference == 'frontend/scripts/missing']
    assert missing.value == 'frontend/scripts/missing'
    assert not drift.resolve(missing, FakeRepositories({'mimukodik/agent-native': repository({})}))


def test_explicit_skill_scope_binds_only_declared_file_and_source_prefix(fixture):
    _, _, _, write = fixture
    refs = write('# Scope\nThis skill covers code under `backend/service/src` and wiring in `backend/service/build.gradle`.\n\n'
                 '# Formatting\nCompare `src/test`, `build.gradle` and `settings.json`.\n\n'
                 '# Elsewhere\nRead root-relative `build.gradle`.')
    shortened = [ref for ref in refs if ref.reference in {'src/test', 'build.gradle', 'settings.json'}]
    assert [ref.value for ref in shortened] == ['backend/service/src/test', 'backend/service/build.gradle',
                                               'settings.json', 'build.gradle']
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'elsewhere/test/one.java': '', 'elsewhere/build.gradle': '', 'elsewhere/settings.json': ''})})
    assert all(not drift.resolve(ref, repos) for ref in shortened)


@pytest.mark.parametrize('marker', ['- ', '1. '])
def test_structured_source_catalogue_declares_file_identity(fixture, marker):
    _, _, _, write = fixture
    refs = write('# Sources\n' + marker + '`backend/config/ruleset.xml`: the authoritative rules.\n\n'
                 '# Formatting\nCompare `ruleset.xml`.\n\nRead root-relative `ruleset.xml`.')
    short = [ref for ref in refs if ref.reference == 'ruleset.xml']
    assert [ref.value for ref in short] == ['backend/config/ruleset.xml', 'ruleset.xml']
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/ruleset.xml': ''})})
    assert all(not drift.resolve(ref, repos) for ref in short)
    repos.values['mimukodik/agent-native'] = repository({'backend/config/ruleset.xml': ''})
    assert [drift.resolve(ref, repos) for ref in short] == [True, False]


def test_ambiguous_source_catalogue_fails_with_existing_root_file(fixture):
    _, _, _, write = fixture
    refs = write('# Sources\n- `first/settings.json`.\n- `second/settings.json`.\n\n'
                 '# Usage\nCompare `settings.json`.')
    short, = [ref for ref in refs if ref.reference == 'settings.json']
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'settings.json': '', 'first/settings.json': '', 'second/settings.json': ''})})
    assert not drift.resolve(short, repos)


@pytest.mark.parametrize('break_line', ['', '\\\n'])
def test_fenced_command_cwd_binds_concrete_argument(fixture, break_line):
    _, _, _, write = fixture
    refs = write('```bash\nnpm --prefix frontend run test ' + break_line + '--include tests/missing.spec.ts\n```')
    ref, = [ref for ref in refs if ref.reference == 'tests/missing.spec.ts']
    assert ref.value == 'frontend/tests/missing.spec.ts'
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/missing.spec.ts': ''})})
    assert not drift.resolve(ref, repos)


def test_declared_skill_local_script_alias_keeps_overlay_ownership(fixture):
    _, _, _, write = fixture
    refs = write('Use `guard.py --base main`.\n\n# The guard\n'
                 '`scripts/guard.py`, in this skill\'s directory, checks the checkout.')
    ref, = [ref for ref in refs if ref.reference == 'guard.py']
    assert (ref.value, ref.target) == ('.agents/skills/example/scripts/guard.py', drift.OVERLAY)
    repos = FakeRepositories({'mimukodik/agent-native': repository({'guard.py': ''}),
                              drift.OVERLAY: repository({})})
    assert not drift.resolve(ref, repos)
    repos.values[drift.OVERLAY] = repository({'.agents/skills/example/scripts/guard.py': ''})
    assert drift.resolve(ref, repos)


def test_runtime_url_directory_cannot_rebase_checkout_assertion(fixture):
    _, _, _, write = fixture
    refs = write('# Assets\nThe browser finds `worker.js` under `/admin/`.\n\n'
                 'The build copies `worker.js` from `frontend/public/`.')
    worker = [ref for ref in refs if ref.reference == 'worker.js']
    assert worker and {ref.value for ref in worker} == {'frontend/public/worker.js'}


@pytest.mark.parametrize('assertion', [
    'Read `settings.json` from the repository root.',
    'From the repository root, read `settings.json`.',
])
def test_root_assertion_word_order_overrides_catalogue_without_changing_other_cwd(fixture, assertion):
    _, _, _, write = fixture
    refs = write('# Sources\n- `frontend/settings.json`: the frontend config.\n\n# Check\n' +
                 assertion + '\nRun `npm --prefix backend exec cat settings.json`.')
    short = [ref for ref in refs if ref.reference == 'settings.json']
    assert [ref.value for ref in short] == ['settings.json', 'backend/settings.json']
    repos = FakeRepositories({'mimukodik/agent-native': repository({'frontend/settings.json': ''})})
    assert all(not drift.resolve(ref, repos) for ref in short)


@pytest.mark.parametrize('description,token', [
    ('The diagnostic is `runner.sh: no free slot among 20`.', 'runner.sh'),
    ('The route is `success/:orderId`.', 'success/:orderId'),
    ('The source is `src/internal.js` of `@vendor/build`.', 'src/internal.js'),
    ('Use `rulesets/java.xml` in the pinned analyser.', 'rulesets/java.xml'),
    ('Observed pattern: the file is `NNNN-topic.yaml`.', 'NNNN-topic.yaml'),
    ('The union and its `-array.ts` sibling are generated.', '-array.ts'),
    ('The `example/*` rules print warnings.', 'example/*'),
    ('Never put the worktree inside the checkout or under its `.tmp/`.', '.tmp/'),
    ('List the `one/config` and `two/config` nearest the paths you change.', 'two/config'),
])
def test_explicit_concrete_use_is_checked_but_star_citations_are_not_paths(fixture, description, token):
    _, _, _, write = fixture
    assert not [ref for ref in write(description) if ref.reference == token]
    refs = write(description + '\nRead `' + token + '`.\n[required](' + token + ')')
    required = [ref for ref in refs if ref.reference == token]
    assert len(required) == (0 if '*' in token else 2)
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/' + token: ''}),
                              drift.OVERLAY: repository({})})
    assert all(not drift.resolve(ref, repos) for ref in required)


def test_generated_output_description_keeps_its_concrete_input(fixture):
    _, _, _, write = fixture
    refs = write('The generator writes `build/output.json` from `src/input.json`.')
    source, = [ref for ref in refs if ref.reference == 'src/input.json']
    assert source.value == 'src/input.json'
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/input.json': ''})})
    assert not drift.resolve(source, repos)


@pytest.mark.parametrize('identifier,source,content', [
    ('vendor/setup', '.github/workflows/build.yml', 'steps:\n  - uses: vendor/setup@v1\n'),
    ('vendor/setup@v1', '.github/workflows/build.yml', 'steps:\n  - uses: vendor/setup@v1\n'),
    ('vendor/server', 'images/Dockerfile', 'FROM vendor/server:stable\n'),
])
def test_cited_identifier_needs_exact_source_and_explicit_path_use_still_fails(fixture, identifier, source, content):
    _, _, _, write = fixture
    refs = write('The build uses `' + identifier + '` (`' + source + '`).')
    ref, = [ref for ref in refs if ref.reference == identifier]
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/' + identifier: ''})})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({source: 'steps:\n  - uses: different/setup@v1\n'})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({source: content})
    assert drift.resolve(ref, repos)
    explicit, = [ref for ref in write('Read `' + identifier + '` (`' + source + '`).')
                 if ref.reference == identifier]
    assert not drift.resolve(explicit, repos)


def test_unrelated_containment_does_not_rebase_root_citation(fixture):
    _, _, _, write = fixture
    refs = write('The operation list is in `frontend/generator.json`. Nothing in `frontend/generated/` is edited by hand.')
    ref, = [ref for ref in refs if ref.reference == 'frontend/generator.json']
    assert ref.value == 'frontend/generator.json'
    assert drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({'frontend/generator.json': ''})}))


def test_generic_asset_glob_cannot_rebind_unrelated_root_file(fixture):
    _, _, _, write = fixture
    ref, = [ref for ref in write('The config `frontend/workspace.json` references `frontend/settings.json`.')
            if ref.reference == 'frontend/settings.json']
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'frontend/workspace.json': '{"assets":[{"glob":"**/*","input":"public","output":"/"}]}',
        'frontend/settings.json': ''})})
    assert drift.resolve(ref, repos)


def test_read_root_path_does_not_use_unrelated_cited_source_binding(fixture):
    _, _, _, write = fixture
    ref, = [ref for ref in write('Read `robots.txt` (`images/Dockerfile`).') if ref.reference == 'robots.txt']
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'images/Dockerfile': '# docker build frontend/\nCOPY nginx/robots.txt /etc/nginx/robots.txt',
        'frontend/nginx/robots.txt': ''})})
    assert not drift.resolve(ref, repos)


def test_command_cwd_uses_complete_argument_not_filename_suffix(fixture):
    _, _, _, write = fixture
    refs = write('Run `npm --prefix frontend exec cat other.settings.json`; compare `settings.json`.\n'
                 'Run `npm --prefix frontend exec cat ./settings.json`.')
    settings = [ref for ref in refs if ref.reference == 'settings.json']
    assert [ref.value for ref in settings] == ['settings.json', 'frontend/settings.json']


def test_parenthetical_source_citation_is_not_child_enumeration(fixture):
    _, _, _, write = fixture
    ref, = [ref for ref in write('Files are under `frontend/public/` (`assets` in `frontend/angular.json`).')
            if ref.reference == 'frontend/angular.json']
    assert ref.value == 'frontend/angular.json'
    assert drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({'frontend/angular.json': ''})}))


def test_cited_wrapper_does_not_rebase_neighboring_root_assertions(fixture):
    _, _, _, write = fixture
    refs = write('Use `deploy/compose.sh` after reading `docs/start.md` and `config/settings.json`.')
    files = {'deploy/compose.sh': 'cd "$(dirname "${BASH_SOURCE[0]}")/.."\nexec runner "$@"',
             'docs/start.md': '', 'config/settings.json': ''}
    repos = FakeRepositories({'mimukodik/agent-native': repository(files)})
    for ref in refs:
        if ref.reference in {'docs/start.md', 'config/settings.json'}:
            assert 'deploy/compose.sh' not in ref.sources
            assert drift.resolve(ref, repos)


def test_scope_root_does_not_duplicate_existing_root_prefix(fixture):
    _, _, _, write = fixture
    refs = write('This skill covers `frontend/`.\n\nRead `frontend/settings.json`.')
    ref, = [ref for ref in refs if ref.reference == 'frontend/settings.json']
    assert ref.value == 'frontend/settings.json'
    assert drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({'frontend/settings.json': ''})}))


@pytest.mark.parametrize('gap', [' ', '\n  '])
def test_star_citation_is_not_a_path_but_concrete_neighbor_is_checked(fixture, gap):
    _, _, _, write = fixture
    refs = write('`module/resources/` holds no' + gap + 'other `application*.properties`; read `positive.properties`.')
    assert not any(ref.reference == 'application*.properties' for ref in refs)
    by_name = {ref.reference: ref for ref in refs}
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/positive.properties': ''})})
    assert not drift.resolve(by_name['module/resources/'], repos)
    assert not drift.resolve(by_name['positive.properties'], repos)
    repos.values['mimukodik/agent-native'] = repository({'module/resources/input.txt': '', 'positive.properties': ''})
    assert drift.resolve(by_name['module/resources/'], repos)
    assert drift.resolve(by_name['positive.properties'], repos)


def test_route_colon_does_not_hide_other_concrete_path_in_clause(fixture):
    _, _, _, write = fixture
    refs = write('The HTTP route `/api/:id` invokes `backend/scripts/concrete.sh`: it handles the request.')
    ref, = [ref for ref in refs if ref.reference == 'backend/scripts/concrete.sh']
    assert not drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/concrete.sh': ''})}))


def test_config_table_output_cell_uses_its_own_source(fixture):
    _, _, _, write = fixture
    refs = write('| Key | `frontend/one.json` (first) | `tools/two.json` (second) |\n'
                 '|---|---|---|\n| `output` | `generated/client` | `out/client` |')
    first, = [ref for ref in refs if ref.reference == 'generated/client']
    second, = [ref for ref in refs if ref.reference == 'out/client']
    files = {'frontend/one.json': '{"output":"generated/client"}', 'tools/two.json': '{"output":"out/client"}',
             'elsewhere/generated/client/api.ts': '', 'elsewhere/out/client/api.ts': ''}
    repos = FakeRepositories({'mimukodik/agent-native': repository(files)})
    assert not drift.resolve(first, repos)
    assert not drift.resolve(second, repos)
    repos.values['mimukodik/agent-native'] = repository({**files, 'frontend/generated/client/api.ts': '', 'tools/out/client/api.ts': ''})
    assert drift.resolve(first, repos)
    assert drift.resolve(second, repos)
    repos.values['mimukodik/agent-native'] = repository({**files, 'frontend/one.json': '{"output":"different"}',
                                                       'frontend/generated/client/api.ts': ''})
    assert not drift.resolve(first, repos)


def test_explicit_both_generator_outputs_require_both_targets_and_respect_roles(fixture):
    _, _, _, write = fixture
    refs = write('## The two client generator configurations\n\nBoth run the generator.\n\n'
                 '| Key | `frontend/one.json` (first) | `tools/two.json` (second) |\n'
                 '|---|---|---|\n| `output` | `generated/client` | `out/client` |\n\n'
                 '## What the client generator writes\n\n'
                 '- `shared.ts` re-exports the models.\n'
                 '- `one.ts` (first) or `two.ts` (second) is the service.\n\n'
                 '## Other files\n\nRead `shared.ts`.')
    shared, other = [ref for ref in refs if ref.reference == 'shared.ts']
    one, = [ref for ref in refs if ref.reference == 'one.ts']
    two, = [ref for ref in refs if ref.reference == 'two.ts']
    assert not other.output_sources
    files = {'frontend/one.json': '{"output":"generated/client"}', 'tools/two.json': '{"output":"out/client"}',
             'frontend/generated/client/shared.ts': '', 'frontend/generated/client/one.ts': '',
             'tools/out/client/two.ts': '', 'elsewhere/shared.ts': ''}
    repos = FakeRepositories({'mimukodik/agent-native': repository(files)})
    assert not drift.resolve(shared, repos)
    assert not drift.resolve(other, repos)
    assert drift.resolve(one, repos)
    assert drift.resolve(two, repos)
    repos.values['mimukodik/agent-native'] = repository({**files, 'tools/out/client/shared.ts': ''})
    assert drift.resolve(shared, repos)
    repos.values['mimukodik/agent-native'] = repository({k:v for k,v in files.items() if k != 'tools/two.json'})
    assert not drift.resolve(shared, repos)


def test_historical_quoted_paths_preserve_source_and_positive_assertions(fixture):
    _, _, _, write = fixture
    refs = write('Written before implementation: `docs/testing.md` records "Playwright under `historical/e2e/`, written only by". '
                 'Read `current/e2e/`. [old citation](old/e2e/)')
    assert not any(ref.reference == 'historical/e2e/' for ref in refs)
    source, = [ref for ref in refs if ref.reference == 'docs/testing.md']
    current, = [ref for ref in refs if ref.reference == 'current/e2e/']
    link, = [ref for ref in refs if ref.reference == 'old/e2e/']
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/testing.md': ''}),
                              drift.OVERLAY: repository({})})
    assert not drift.resolve(source, repos)
    assert not drift.resolve(current, repos)
    assert not drift.resolve(link, repos)


@pytest.mark.parametrize('header,row', [
    ('| Name | `frontend/one.json` |', '| `output` | `generated/client` |'),
    ('| Key | frontend/one.json |', '| `output` | `generated/client` |'),
    ('| Key | `frontend/one.json` |', '| `output` | maybe `generated/client` |'),
])
def test_config_output_table_requires_explicit_shape(fixture, header, row):
    _, _, _, write = fixture
    refs = write(header + '\n|---|---|\n' + row)
    ref, = [ref for ref in refs if ref.reference == 'generated/client']
    assert not ref.output_sources
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'frontend/one.json': '{"output":"generated/client"}', 'frontend/generated/client/api.ts': ''})})
    assert not drift.resolve(ref, repos)


def test_generator_output_context_does_not_override_explicit_root(fixture):
    _, _, _, write = fixture
    refs = write('## The two client generator configurations\n\nBoth run the generator.\n\n'
                 '| Key | `frontend/one.json` (first) | `tools/two.json` (second) |\n'
                 '|---|---|---|\n| `output` | `generated/client` | `out/client` |\n\n'
                 '## What the client generator writes\n\n'
                 'Read `shared.ts` from the repository root.')
    ref, = [ref for ref in refs if ref.reference == 'shared.ts']
    assert not ref.output_sources
    repos = FakeRepositories({'mimukodik/agent-native': repository({
        'frontend/one.json': '{"output":"generated/client"}', 'tools/two.json': '{"output":"out/client"}',
        'frontend/generated/client/shared.ts': '', 'tools/out/client/shared.ts': ''})})
    assert not drift.resolve(ref, repos)


def test_historical_quote_does_not_hide_repeated_current_quote(fixture):
    _, _, _, write = fixture
    refs = write('Written before implementation: `docs/old.md` records "use `old/file.ts`". '
                 'The current document records "use `old/file.ts`".')
    ref, = [ref for ref in refs if ref.reference == 'old/file.ts']
    assert not drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/file.ts': ''})}))


def test_literal_bare_catalogue_identity_keeps_root_default(fixture):
    _, _, _, write = fixture
    refs = write('# Sources\n- `README.md`\n- `first/README.md`\n- `second/README.md`\n\n# Checks\nRead `README.md`.')
    ref, = [ref for ref in refs if ref.reference == 'README.md' and ref.line > 6]
    assert not ref.ambiguous and ref.value == 'README.md'
    repos = FakeRepositories({'mimukodik/agent-native': repository({'first/README.md': '', 'second/README.md': ''})})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({'README.md': ''})
    assert drift.resolve(ref, repos)


def test_explicit_the_root_precedes_token_among_full_targets(fixture):
    _, _, _, write = fixture
    ref, = [ref for ref in write('The root `settings.json` and area files `first/settings.json`, `second/settings.json` configure this.')
            if ref.reference == 'settings.json']
    assert not ref.ambiguous and ref.value == 'settings.json'
    repos = FakeRepositories({'mimukodik/agent-native': repository({'first/settings.json': '', 'second/settings.json': ''})})
    assert not drift.resolve(ref, repos)


def test_workflow_checkout_path_is_repository_root_only_for_own_job(fixture):
    _, _, _, write = fixture
    ref, = [ref for ref in write('Workflow `.github/workflows/build.yml` runs `app/check.py`.')
            if ref.reference == 'app/check.py']
    source = ('jobs:\n  publish:\n    steps:\n      - uses: actions/checkout@v1\n'
              '        with:\n          path: trusted\n'
              '      - run: python app/check.py\n        working-directory: trusted\n')
    files = {'.github/workflows/build.yml': source, 'elsewhere/check.py': ''}
    repos = FakeRepositories({'mimukodik/agent-native': repository(files)})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({**files, 'app/check.py': ''})
    assert drift.resolve(ref, repos)
    foreign = source.replace('path: trusted', 'repository: vendor/other\n          path: trusted')
    repos.values['mimukodik/agent-native'] = repository({**files, '.github/workflows/build.yml': foreign, 'app/check.py': ''})
    assert not drift.resolve(ref, repos)
    other_job = source.replace('      - run:', '  other:\n    steps:\n      - run:')
    repos.values['mimukodik/agent-native'] = repository({**files, '.github/workflows/build.yml': other_job, 'app/check.py': ''})
    assert not drift.resolve(ref, repos)


@pytest.mark.parametrize('text,token', [
    ('The ignore pattern `generated/**` accompanies a CI check of `tests/real.ts`.', 'tests/real.ts'),
    ('The diagnostic is `runner.sh: no free slot`, while CI executes `runner.sh`.', 'runner.sh'),
    ('The selector `tests/absent.ts` selects no spec, while CI executes `tests/real.ts`.', 'tests/real.ts'),
])
def test_classification_is_local_to_exact_token_occurrence(fixture, text, token):
    _, _, _, write = fixture
    refs = [ref for ref in write(text) if ref.reference == token]
    assert refs
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/' + token.rsplit('/', 1)[-1]: ''})})
    assert all(not drift.resolve(ref, repos) for ref in refs)


def test_bare_catalogue_identity_survives_full_citations_in_same_paragraph(fixture):
    _, _, _, write = fixture
    refs = write('# Sources\n- `README.md`\n- `first/README.md`\n- `second/README.md`\n\n'
                 '# Check\n`README.md` explains startup; `first/README.md` explains one app and `second/README.md` explains another.')
    ref, = [ref for ref in refs if ref.reference == 'README.md' and ref.line > 6]
    assert not ref.ambiguous and ref.value == 'README.md'
    repos = FakeRepositories({'mimukodik/agent-native': repository({'first/README.md': '', 'second/README.md': ''})})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({'README.md': '', 'first/README.md': '', 'second/README.md': ''})
    assert drift.resolve(ref, repos)


@pytest.mark.parametrize('definition', [
    '# helper.py\n\n`module/helper.py` is the validation command.',
    '- **`helper.py`.** Update `module/helper.py` when validation changes.',
])
def test_explicit_filename_definition_binds_other_sections(fixture, definition):
    _, _, _, write = fixture
    refs = write(definition + '\n\n# Running\nRun `helper.py`.')
    ref = [ref for ref in refs if ref.reference == 'helper.py'][-1]
    assert ref.value == 'module/helper.py'
    repos = FakeRepositories({'mimukodik/agent-native': repository({'helper.py': '', 'elsewhere/helper.py': ''})})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({'module/helper.py': ''})
    assert drift.resolve(ref, repos)
    explicit = [ref for ref in write(definition + '\n\n# Running\nRead `helper.py` from the repository root.')
                if ref.reference == 'helper.py'][-1]
    assert not drift.resolve(explicit, repos)


def test_filename_heading_without_definition_does_not_create_alias(fixture):
    _, _, _, write = fixture
    refs = write('# helper.py\n\nRead `module/helper.py`.\n\n# Running\nRun `helper.py`.')
    ref = [ref for ref in refs if ref.reference == 'helper.py'][-1]
    assert ref.value == 'helper.py'
    assert not drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({'module/helper.py': ''})}))


def test_conflicting_filename_definitions_do_not_choose_existing_target(fixture):
    _, _, _, write = fixture
    refs = write('- **`helper.py`.** Update `first/helper.py`.\n\n'
                 '- **`helper.py`.** Update `second/helper.py`.\n\n# Running\nRun `helper.py`.')
    ref = [ref for ref in refs if ref.reference == 'helper.py'][-1]
    assert ref.ambiguous
    assert not drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({'first/helper.py': '', 'helper.py': ''})}))


def test_containing_directory_abbreviation_uses_complete_path_components(fixture):
    _, _, _, write = fixture
    refs = write('The entry point is `frontend/packages/core/src/main.ts`; inspect `packages/core/src/`.')
    ref, = [ref for ref in refs if ref.reference == 'packages/core/src/']
    assert ref.value == 'frontend/packages/core/src'
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/packages/core/src/main.ts': ''})})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({'frontend/packages/core/src/main.ts': ''})
    assert drift.resolve(ref, repos)
    explicit, = [ref for ref in write('The entry is `frontend/packages/core/src/main.ts`; read `packages/core/src/` from the repository root.')
                 if ref.reference == 'packages/core/src/']
    assert not drift.resolve(explicit, repos)


def test_conflicting_containing_directories_remain_ambiguous(fixture):
    _, _, _, write = fixture
    refs = write('See `first/packages/core/src/main.ts`, `second/packages/core/src/main.ts` and `packages/core/src/`.')
    ref, = [ref for ref in refs if ref.reference == 'packages/core/src/']
    assert ref.ambiguous
    assert not drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({'packages/core/src/main.ts': '', 'first/packages/core/src/main.ts': ''})}))


def test_named_files_under_explicit_glob_bind_only_matching_names(fixture):
    _, _, _, write = fixture
    refs = write('All three `module/tests/*.py` checks run the same way, `one.py`, `two.py` and `settings.json`.')
    one, = [ref for ref in refs if ref.reference == 'one.py']
    settings, = [ref for ref in refs if ref.reference == 'settings.json']
    assert one.value == 'module/tests/one.py'
    assert settings.value == 'settings.json'
    repos = FakeRepositories({'mimukodik/agent-native': repository({'module/tests/two.py': '', 'elsewhere/one.py': '', 'module/tests/settings.json': ''})})
    assert not drift.resolve(one, repos)
    assert not drift.resolve(settings, repos)
    repos.values['mimukodik/agent-native'] = repository({'module/tests/one.py': ''})
    assert drift.resolve(one, repos)


@pytest.mark.parametrize('description,token', [
    ("The matcher is `http.get('*/api/v1/cart', handler)`.", '*/api/v1/cart'),
    ('No path with an `admin/` or `storefront/` segment is allowed.', 'admin/'),
    ('Every `unicorn/*` and `sonarjs/*` rule is switched off.', 'unicorn/*'),
])
def test_contextual_identifier_fragments_preserve_explicit_uses(fixture, description, token):
    _, _, _, write = fixture
    assert not any(ref.reference == token for ref in write(description))
    refs = [ref for ref in write(description + '\nRead `' + token + '`.\n[required](' + token + ')') if ref.reference == token]
    if '*' in token:
        assert refs == []
        return
    assert len(refs) == 2
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/' + token.rstrip('/').rsplit('/', 1)[-1]: ''}), drift.OVERLAY: repository({})})
    assert all(not drift.resolve(ref, repos) for ref in refs)


def test_diagnostic_basename_is_not_resurrected_by_full_command_target(fixture):
    _, _, _, write = fixture
    description = 'The diagnostic is `stack.sh: no free slots`, while `deploy/stack.sh slots` lists the state.'
    refs = write(description)
    assert not any(ref.reference == 'stack.sh' for ref in refs)
    refs = write(description + '\n\nRead `stack.sh`.')
    bare, = [ref for ref in refs if ref.reference == 'stack.sh']
    repos = FakeRepositories({'mimukodik/agent-native': repository({'deploy/stack.sh': '', 'elsewhere/stack.sh': ''})})
    assert not drift.resolve(bare, repos)


def test_normalized_dot_relative_assertions_keep_occurrence_identity(fixture):
    _, _, _, write = fixture
    refs = write('Read `./config/settings.json` from the repository root.')
    ref, = [ref for ref in refs if ref.reference == 'config/settings.json']
    assert ref.assert_path and ref.value == 'config/settings.json'
    assert not drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({'other/config/settings.json': ''})}))


@pytest.mark.parametrize('declaration', [
    'The wrapper creates the gitignored `.env` from `deploy/.env.example`.',
    'The `.env` creation uses `deploy/.env.example`.',
])
def test_resource_without_named_generator_remains_a_checkout_assertion(fixture, declaration):
    _, _, _, write = fixture
    refs = write(declaration + '\n\nLater Compose reads that `.env`.')
    assert any(ref.reference == '.env' for ref in refs)
    template, = [ref for ref in refs if ref.reference == 'deploy/.env.example']
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/.env.example': ''}), drift.OVERLAY: repository({})})
    assert not drift.resolve(template, repos)
    refs = write(declaration + '\n\nRead `.env`. The root `.env` is required.\n[required](.env)')
    required = [ref for ref in refs if ref.reference == '.env']
    assert len(required) == 3
    assert all(not drift.resolve(ref, repos) for ref in required)


@pytest.mark.parametrize('declaration', [
    'The warning is used when this run wrote no `result.json`.',
    'The `result.json` a full unit run leaves is a report.',
])
def test_report_without_named_generator_remains_a_checkout_assertion(fixture, declaration):
    _, _, _, write = fixture
    assert any(ref.reference == 'result.json' for ref in write(declaration))
    refs = write(declaration + '\n\nRead `result.json`.\n[required](result.json)')
    required = [ref for ref in refs if ref.reference == 'result.json']
    assert len(required) == 3
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/result.json': ''}), drift.OVERLAY: repository({})})
    assert all(not drift.resolve(ref, repos) for ref in required)


@pytest.mark.parametrize('text,token,expected', [
    ('The app (`frontend/app/`, except its `public/media/`) owns the view.', 'public/media/', 'frontend/app/public/media'),
    ('`frontend/public/` holds the files copied by the build: `worker.js`. Its `media/` folder is separate.', 'worker.js', 'frontend/public/worker.js'),
    ('`frontend/public/` holds the files copied by the build: `worker.js`. Its `media/` folder is separate.', 'media/', 'frontend/public/media'),
])
def test_explicit_possessive_container_validates_missing_target(fixture, text, token, expected):
    _, _, _, write = fixture
    ref, = [ref for ref in write(text) if ref.reference == token]
    assert ref.value == expected
    repos = FakeRepositories({'mimukodik/agent-native': repository({'elsewhere/' + token.rstrip('/').rsplit('/', 1)[-1]: ''})})
    assert not drift.resolve(ref, repos)
    repos.values['mimukodik/agent-native'] = repository({expected: ''})
    assert drift.resolve(ref, repos)


def test_possessive_container_conflict_and_later_assertion_keep_root_default(fixture):
    _, _, _, write = fixture
    refs = write('The apps (`first/` and `second/`, except its `media/`) own the view.')
    ref, = [ref for ref in refs if ref.reference == 'media/']
    assert ref.ambiguous
    assert not drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({'first/media/file.png': '', 'media/file.png': ''})}))
    refs = write('`frontend/public/` holds the files copied by the build: `worker.js`; read `settings.json`.')
    root, = [ref for ref in refs if ref.reference == 'settings.json']
    assert root.value == 'settings.json'
    assert not drift.resolve(root, FakeRepositories({'mimukodik/agent-native': repository({'frontend/public/settings.json': ''})}))


@pytest.mark.parametrize('case', json.loads(
    (Path(__file__).parent / 'fixtures/skill-drift-classes.json').read_text()),
    ids=lambda case: case['class'])
def test_nonpath_class_rules_keep_explicit_missing_assertions(fixture, case):
    _, _, _, write = fixture
    refs = write(case['text'])
    assert not set(case['excluded']) & {ref.reference for ref in refs}
    assert set(case['inputs']) <= {ref.reference for ref in refs}
    protected = case['protected']
    refs = write(case['text'] + '\n\nRead `' + protected + '`.\n' +
                 'Read `missing.ts`. Root-relative `root-missing.ts`.\n' +
                 '[required](linked-missing.ts)\n')
    controls = {protected, 'missing.ts', 'root-missing.ts', 'linked-missing.ts'}
    observed = [ref for ref in refs if ref.reference in controls]
    assert {ref.reference for ref in observed} == controls
    repos = FakeRepositories({'mimukodik/agent-native': repository({}), drift.OVERLAY: repository({})})
    assert all(not drift.resolve(ref, repos) for ref in observed)


def test_nine_vendored_mibolt_targets_are_disabled_until_ber_715():
    mapping = json.loads((SCRIPT.parent / 'lib/skill-drift-targets.json').read_text())
    vendored = {path.name for path in (SCRIPT.parent.parent / '.agents/skills').glob('mibolt-*') if path.is_dir()}
    assert len(vendored) == 9
    assert all(mapping['skills'][name] is None for name in vendored)
    assert 'BER-715' in mapping['skip_reasons']['mibolt-*']


def test_repository_labelled_list_item_routes_exact_mibolt_preview_bullet(tmp_path):
    skill = tmp_path / '.agents/skills/berek-delivery'
    skill.mkdir(parents=True)
    (tmp_path / '.agents/skills/mibolt-verification').mkdir()
    (tmp_path / 'services/sandbox').mkdir(parents=True)
    delivery = (SCRIPT.parent.parent / '.agents/skills/berek-delivery/SKILL.md').read_text()
    bullet = '- mi-bolt:' + delivery.split('- mi-bolt:', 1)[1].split('\n- legroom:', 1)[0]
    assert 'from the mi-bolt clone' in bullet
    (skill / 'SKILL.md').write_text(
        '- porta: Read `prior-only.txt`.\n' + bullet + '\n'
        '- agent-native and muhely: Read `shared-only.txt`; porta is discussed here.\n'
        '  Read `continued-only.txt`.\n'
        '- Run `unscoped/missing.txt`.\n')
    mapping = {'skills': {'berek-delivery': drift.OVERLAY, 'mibolt-verification': None},
               'personas': 'mimukodik/porta',
               'check_sections': {'apps': ['mimukodik/agent-native', 'mimukodik/muhely'],
                                  'other': ['dhammaorg/identity-server']}}
    refs = list(drift.extract(tmp_path, mapping))
    path = 'deploy/candidate/preview_wait.py'
    preview, = [ref for ref in refs if ref.reference == path]
    assert preview.target == 'mimukodik/mi-bolt'
    for name in ('shared-only.txt', 'continued-only.txt'):
        assert {ref.target for ref in refs if ref.reference == name} == {
            'mimukodik/agent-native', 'mimukodik/muhely'}
    assert not [ref for ref in refs if ref.reference == 'unscoped/missing.txt']
    repos = FakeRepositories({'mimukodik/mi-bolt': repository({}),
                              'mimukodik/porta': repository({path: ''})})
    assert not drift.resolve(preview, repos)
    repos.values['mimukodik/mi-bolt'] = repository({path: ''})
    assert drift.resolve(preview, repos)


@pytest.mark.parametrize('text', [
    'The generator writes `build/output.json` from `tools/build/schema.json`.',
    '`python3 scripts/generate.py` writes `build/output.json` from `tools/build/schema.json`.',
    'Generated input: `tools/build/schema.json`.',
])
def test_generated_output_never_hides_missing_build_directory_input(fixture, text):
    _, _, _, write = fixture
    refs = write(text)
    source, = [ref for ref in refs if ref.reference == 'tools/build/schema.json']
    repos = FakeRepositories({'mimukodik/agent-native': repository({})})
    assert not drift.resolve(source, repos)


@pytest.mark.parametrize('path', ['dist/input.json', 'coverage/input.json', 'node_modules/input.json', 'build/input.json'])
def test_output_looking_directory_without_named_generator_is_checked(fixture, path):
    _, _, _, write = fixture
    ref, = [ref for ref in write('Generated input: `' + path + '`.') if ref.reference == path]
    assert not drift.resolve(ref, FakeRepositories({'mimukodik/agent-native': repository({})}))


def test_named_command_exempts_only_its_output_occurrence(fixture):
    _, _, _, write = fixture
    text = '`python3 scripts/generate.py` writes `build/output.json` from `tools/build/schema.json`.'
    refs = write(text)
    assert not any(ref.reference == 'build/output.json' for ref in refs)
    assert any(ref.reference == 'tools/build/schema.json' for ref in refs)
    refs = write(text + '\n\nThe consumer uses `build/output.json` as an input.')
    required, = [ref for ref in refs if ref.reference == 'build/output.json']
    assert not drift.resolve(required, FakeRepositories({'mimukodik/agent-native': repository({})}))
