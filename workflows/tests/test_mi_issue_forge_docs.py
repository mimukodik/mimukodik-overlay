"""The documentation pages stay in step with the code.

docs/prompts.html and docs/story.html are built from the golden files; these
tests fail when a page is stale, when an English unit has no Hungarian
translation, or when a translation or caption is no longer used.
"""

from __future__ import annotations

import json
import runpy
import shutil
import sys
from pathlib import Path

import pytest

from workflows.mi_issue_forge.docs import build_docs as B


def test_pages_are_up_to_date() -> None:
    assert B.main(["--check"]) == 0


def test_every_unit_has_a_translation_and_none_is_unused() -> None:
    units = B.units_in_use()
    hu = B.translations()
    assert sorted(u for u in units if u not in hu) == []
    assert sorted(u for u in hu if u not in units) == []
    assert all(text.strip() for text in hu.values())


def test_every_story_step_has_a_caption() -> None:
    captions = json.loads((B.DOCS / "story-captions.json").read_text(encoding="utf-8"))
    index = json.loads((B.GOLDEN / "story" / "index.json").read_text(encoding="utf-8"))
    assert sorted(captions) == sorted(entry["file"] for entry in index)


def test_every_prompt_golden_is_on_the_prompts_page() -> None:
    meta = B.prompts_meta()
    shown = {role["file"] for role in meta["roles"]} | {
        c["file"] for c in meta["comments"]
    }
    golden = {name for name in B.golden_texts() if not name.startswith("story/")}
    assert golden == shown


def test_segments_split_prose_and_code() -> None:
    text = "One\ntwo\n\n```json\n{\n\n}\n```\nThree\n\n\n`x`"
    assert B.segments(text) == [
        ("prose", "One\ntwo"),
        ("code", "```json\n{\n\n}\n```"),
        ("prose", "Three"),
        ("prose", "`x`"),
    ]


def test_bullet_fence_keeps_complete_technical_failure_example() -> None:
    text = (B.GOLDEN / "comments/technical_failure_multiline.md").read_text(
        encoding="utf-8"
    )
    assert B.segments(text) == [
        ("prose", "🛑 **Technical failure in step “plan”, also after retrying.**"),
        ("code", '- ```\n  request failed\n  {"detail":"complete"}\n  ```'),
        (
            "prose",
            (
                "Please help (a fix or guidance in a comment), then remove the "
                "`pixi-needs-human` label and I will continue."
            ),
        ),
        ("prose", "`mi-issue-forge-gate:task0001abcd:human-1`"),
    ]
    page = B.side_by_side(text, B.translations())
    assert "  ```</pre></div>" in page
    assert "Please help (a fix or guidance in a comment)" in page
    assert "`mi-issue-forge-gate:task0001abcd:human-1`" in page


def test_bullet_fence_ignores_shorter_embedded_fence() -> None:
    text = "- ````\n  request failed\n  ```\n  ## detail\n  complete\n  ````\n\nHelp"
    assert B.segments(text) == [
        ("code", text.removesuffix("\n\nHelp")),
        ("prose", "Help"),
    ]


def test_needs_translation_ignores_code_and_urls() -> None:
    assert B.needs_translation("Hello")
    assert not B.needs_translation("`pixi-plan-approved`")
    assert not B.needs_translation("- https://github.com/acme/shop/pull/1")
    assert not B.needs_translation("42")


def test_side_by_side_rows() -> None:
    out = B.side_by_side("Hello <b>\n\n`x`\n\n```\ncode\n```", {"Hello <b>": "Szia"})
    assert '<pre class="en">Hello &lt;b&gt;</pre><pre class="hu">Szia</pre>' in out
    assert '<pre class="en">`x`</pre><pre class="hu">`x`</pre>' in out
    assert '<div class="row code"><pre>```\ncode\n```</pre></div>' in out


def test_inline_escapes_and_marks_code() -> None:
    assert B.inline("a `b<c>` d") == "a <code>b&lt;c&gt;</code> d"


def _copy_docs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    docs = tmp_path / "docs"
    shutil.copytree(B.DOCS, docs, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(B, "DOCS", docs)
    return docs


def test_check_reports_stale_and_missing_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    docs = _copy_docs(tmp_path, monkeypatch)
    (docs / "prompts.html").write_text("old", encoding="utf-8")
    (docs / "story.html").unlink()
    assert B.main(["--check"]) == 1
    assert "stale pages: prompts.html, story.html" in capsys.readouterr().err


def test_build_writes_pages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docs = _copy_docs(tmp_path, monkeypatch)
    (docs / "prompts.html").unlink()
    assert B.main([]) == 0
    assert (docs / "prompts.html").read_text(encoding="utf-8") == (
        B.DOCS / "prompts.html"
    ).read_text(encoding="utf-8")
    assert B.main(["--check"]) == 0


def test_script_entry_point(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["build_docs.py", "--check"])
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(str(B.DOCS / "build_docs.py"), run_name="__main__")
    assert exit_info.value.code == 0
