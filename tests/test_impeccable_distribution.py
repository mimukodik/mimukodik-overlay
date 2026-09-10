import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


SKILL = Path(__file__).resolve().parents[1] / ".agents/skills/impeccable"


def test_pinned_distribution_is_complete_and_unchanged():
    manifest = json.loads((SKILL / "UPSTREAM.json").read_text())
    for relative, digest in manifest["sha256"].items():
        path = SKILL / relative
        assert path.is_file() and not path.is_symlink(), relative
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, relative


def test_relocated_context_finds_target_app_without_desktop_paths(tmp_path):
    skill = tmp_path / "installed/impeccable"
    shutil.copytree(SKILL, skill)
    app = tmp_path / "target-app"
    app.mkdir()
    (app / "PRODUCT.md").write_text("# Product\nFixture customer and outcome.\n")
    (app / "DESIGN.md").write_text("# Design\nPreserve the fixture identity.\n")
    result = subprocess.run(
        ["node", str(skill / "scripts/context.mjs"), "--target", str(app)],
        cwd=app, env={**os.environ, "IMPECCABLE_NO_UPDATE_CHECK": "1"},
        text=True, capture_output=True, check=True,
    )
    assert "Fixture customer and outcome" in result.stdout
    assert "Preserve the fixture identity" in result.stdout
    assert "NO_PRODUCT_MD" not in result.stdout
    assert "UPDATE_AVAILABLE" not in result.stdout


def test_relocated_detector_runs_and_reports_a_real_finding(tmp_path):
    skill = tmp_path / "installed/impeccable"
    shutil.copytree(SKILL, skill)
    page = tmp_path / "index.html"
    page.write_text('<h1 style="background:linear-gradient(red,blue);'
                    'background-clip:text;color:transparent">Fixture</h1>')
    result = subprocess.run(
        ["node", str(skill / "scripts/detect.mjs"), "--json", str(page)],
        cwd=tmp_path, env={**os.environ, "IMPECCABLE_NO_UPDATE_CHECK": "1"},
        text=True, capture_output=True,
    )
    assert result.returncode == 2, result.stderr
    findings = json.loads(result.stdout)
    assert any(finding["antipattern"] == "gradient-text" for finding in findings)
