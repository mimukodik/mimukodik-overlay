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


def partial_args(tmp_path):
    why = tmp_path / "why.md"
    why.write_text("One bounded slice.\n", encoding="utf-8")
    return ["--repo", "mimukodik/berek", "--issue", "BER-142",
        "--title", "docs: safeguard completion", "--why-file", str(why),
        "--requester", "Greg", "--expected-actor", "greg0x",
        "--head", "greg/ber-142-safeguards", "--partial"]


def test_partial_ber_dry_run_marks_related_incomplete_outcome(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *partial_args(tmp_path), "--dry-run"],
        capture_output=True, text=True, check=True,
    )
    _, _, body = result.stdout.partition("---\n")
    assert body.startswith("Related to BER-142\n\nPartial outcome:")
    assert "does not complete the issue" in body


def test_partial_and_fixes_are_mutually_exclusive(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        pr_open.parse_args([*partial_args(tmp_path), "--fixes"])
    assert exc.value.code == 2
    assert "not allowed with argument --partial" in capsys.readouterr().err


@pytest.mark.parametrize("field,text", [("title", "Closing BER-142"), ("title", "Fixing BER-142"),
    ("title", "Resolving BER-142"), ("title", "Completing BER-142"), ("why", "Implementing BER-142.")])
def test_partial_refuses_closing_reference_in_title_or_body(tmp_path, field, text):
    args = partial_args(tmp_path)
    if field == "title":
        args[args.index("--title") + 1] = text
    else:
        Path(args[args.index("--why-file") + 1]).write_text(text)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *args, "--dry-run"],
        capture_output=True, text=True,
    )
    assert result.returncode == 2
    assert "remove closing issue references from partial PR text" in result.stderr


def test_default_base_is_deploy_for_porta_only():
    assert pr_open.default_base("mimukodik/porta") == "deploy"
    assert pr_open.default_base("mimukodik/muhely") == "main"


def test_dry_run_prints_command_and_body(tmp_path):
    why = tmp_path / "why.md"
    why.write_text("Because the drill says so.\n", encoding="utf-8")
    verify = tmp_path / "verify.md"
    verify.write_text("bash test.sh\n  all green\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable, str(SCRIPT),
            "--repo", "mimukodik/porta", "--expected-actor", "greg0x", "--issue", "PX-653", "--title", "docs: example",
            "--why-file", str(why), "--verification-file", str(verify),
            "--requester", "Greg", "--head", "pixi/px-653-example-1", "--dry-run",
        ],
        capture_output=True, text=True, check=True,
    )
    command, _, body = result.stdout.partition("---\n")
    assert command.startswith("gh pr create --repo mimukodik/porta --base deploy --head pixi/px-653-example-1 --title docs: example --body-file ")
    assert "/pr-open-" in command  # temp file outside any repository
    assert body.startswith("Part of PX-653\n")
    assert "all green" in body and body.rstrip().endswith("Prompted by: Greg")


def test_refuses_branch_without_identifier(tmp_path):
    why = tmp_path / "why.md"
    why.write_text("w\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", "mimukodik/berek", "--issue", "PX-653", "--title", "t",
         "--why-file", str(why), "--head", "pixi/no-identifier-1", "--dry-run"],
        capture_output=True, text=True,
    )
    assert result.returncode == 2
    assert "does not carry PX-653" in result.stderr


def test_refuses_malformed_issue(tmp_path):
    why = tmp_path / "why.md"
    why.write_text("w\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", "mimukodik/berek", "--issue", "653", "--title", "t",
         "--why-file", str(why), "--head", "pixi/px-653-x", "--dry-run"],
        capture_output=True, text=True,
    )
    assert result.returncode == 2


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


def test_dry_run_reads_optional_visual_files(tmp_path):
    content = {
        "why": "A concrete reason.",
        "preview": "[Preview](https://preview.example/)",
        "visual-recap": "![Result](https://preview.example/result.png)\n\n[Mobile](https://preview.example/mobile.png)",
    }
    files = []
    for name, text in content.items():
        path = tmp_path / f"{name}.md"
        path.write_text(text + "\n", encoding="utf-8")
        files.extend([f"--{name}-file", str(path)])
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", "mimukodik/sites", "--issue", "PX-807",
         "--title", "feat: explain work", "--expected-actor", "greg0x", "--requester", "Greg", "--head", "greg/px-807-story", "--dry-run", *files],
        capture_output=True, text=True, check=True,
    )
    _, _, body = result.stdout.partition("---\n")
    assert body.index(content["preview"]) < body.index("## Why")
    assert body.count("### Visual recap") == 1
    assert content["visual-recap"] in body
    assert body.index(content["visual-recap"]) < body.index("## Verification")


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


def test_mimukodik_prs_credit_pixi_by_default(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), *partial_args(tmp_path), "--dry-run"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "Execution agent: Pixi" in result.stdout


def test_mimukodik_prs_refuse_another_agent_label(tmp_path):
    args = [*partial_args(tmp_path), "--agent", "Codex local (Sol orchestrator)", "--dry-run"]
    result = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
    assert result.returncode == 2
    assert "Pixi" in result.stderr
    assert "Execution agent" not in result.stdout
