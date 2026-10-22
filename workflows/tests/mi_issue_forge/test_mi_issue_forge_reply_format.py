"""The json reply formats live in the prompts repository: the loader, its key check, and the prompts that name the files.

The fixtures under ``fixtures/templates/{en,hu}/reply-*.md`` are byte copies of the prompts repository's files. A reader
change that is not followed by new copies fails here, and the prompts repository's own check keeps the two languages
equal; the program checks the live files again before it posts a prompt (``load_reply_format``).
"""

from __future__ import annotations

import shutil

import pytest
from _mi_issue_forge_exec_fakes import ctx_for
from _mi_issue_forge_fakes import FIXTURES, make_cfg, texts

import mi_issue_forge.exec_prompts as xp
import mi_issue_forge.prompts as prompts
from mi_issue_forge.exec_resume import _first_line_fields

TEMPLATES = FIXTURES / "templates"
FENCE = "```"
# step of the file name -> (kind of the program, the keys its reader knows)
STEPS = {
    "elaborate": ("elaborate", prompts.STAGE1_REPLY_KEYS["elaborate"]),
    "review": ("review", prompts.STAGE1_REPLY_KEYS["review"]),
    "implement": ("implement", xp.EXEC_REPLY_KEYS["implement"]),
    "code-review": ("pr_review", xp.EXEC_REPLY_KEYS["pr_review"]),
    "fix": ("fix", xp.EXEC_REPLY_KEYS["fix"]),
}
CASES = [(lang, step) for lang in ("en", "hu") for step in STEPS]
EN_FILE = (TEMPLATES / "en" / "reply-fix.md").read_text(encoding="utf-8")


def copy_templates(tmp_path):
    root = tmp_path / "prompts-repo"
    shutil.copytree(TEMPLATES, root)
    return root


# --- the loader ---------------------------------------------------------------------------------------------------


@pytest.mark.rule("D-100")
@pytest.mark.parametrize(("lang", "step"), CASES)
def test_every_fixture_copy_passes_the_loader_for_the_keys_its_reader_knows(lang: str, step: str) -> None:
    kind, keys = STEPS[step]
    loaded = prompts.load_reply_format(TEMPLATES, kind, lang, keys)
    assert loaded.path == f"{lang}/reply-{step}.md" == prompts.reply_format_rel(kind, lang)
    import hashlib

    assert loaded.sha256 == hashlib.sha256((TEMPLATES / loaded.path).read_bytes()).hexdigest()


@pytest.mark.rule("D-100")
def test_the_five_kinds_have_one_file_each() -> None:
    assert set(prompts.REPLY_FORMAT) == {kind for kind, _ in STEPS.values()}
    assert sorted(prompts.reply_format_rel(k, "en") for k in prompts.REPLY_FORMAT) == sorted(f"en/reply-{s}.md" for s in STEPS)


@pytest.mark.rule("D-100")
def test_a_quoted_word_inside_a_value_or_outside_a_json_block_is_no_key() -> None:
    text = (
        '"Outside": 1\n\n' + FENCE + 'json\n{"A": "x \\"B\\": y", "C": ["\\"D\\":", {"E": 1}]}\n' + FENCE + "\n\n"
        + FENCE + 'text\n{"Plain": 1}\n' + FENCE + "\n\n" + FENCE + 'json\n{"F": "v: \\"G\\""}\n' + FENCE + "\n"
    )
    assert prompts.reply_format_keys(text) == {"A", "C", "E", "F"}


def _break(root, lang: str, step: str, mutate) -> None:
    path = root / lang / f"reply-{step}.md"
    path.write_bytes(mutate(path.read_bytes()))


@pytest.mark.rule("D-100")
@pytest.mark.parametrize(
    ("what", "mutate", "message"),
    [
        ("missing", None, "en/reply-fix.md: cannot be read (FileNotFoundError)"),
        ("empty", lambda raw: b"  \n", "en/reply-fix.md: the file is empty"),
        ("undecodable", lambda raw: b"\xff\xfe\x00bad", "en/reply-fix.md: cannot be read (UnicodeDecodeError)"),
        ("no json block", lambda raw: raw.replace(b"```json", b"```text"), "en/reply-fix.md: no json block with keys"),
        (
            "a key the file has and the reader does not know",
            lambda raw: raw.replace(b'"CI"', b'"Checks"'),
            "en/reply-fix.md: a key the program does not read: Checks",
        ),
        (
            "a key the reader needs and the file lacks",
            lambda raw: raw.replace(b'  "CI": "<green | red: <the failing checks>>",\n', b""),
            "en/reply-fix.md: a key the program needs is missing: CI",
        ),
    ],
)
def test_the_loader_refuses_a_file_that_cannot_be_used_and_says_why(tmp_path, what, mutate, message) -> None:
    root = copy_templates(tmp_path)
    path = root / "en" / "reply-fix.md"
    if mutate is None:
        path.unlink()
    else:
        raw = path.read_bytes()
        path.write_bytes(mutate(raw))
        if what.startswith("a key") or what == "no json block":
            assert path.read_bytes() != raw  # the fixture still holds the text the mutation looks for
    with pytest.raises(prompts.TemplateFilesError) as caught:
        prompts.load_reply_format(root, "fix", "en", xp.EXEC_REPLY_KEYS["fix"])
    assert str(caught.value) == message


@pytest.mark.rule("D-100")
def test_the_values_are_not_compared(tmp_path) -> None:
    """A value change needs a reader change too, but the reader refuses an unknown value itself, with the send-back."""
    root = copy_templates(tmp_path)
    _break(root, "en", "fix", lambda raw: raw.replace(b"<Fixed | Not fixed>", b"<Done | Skipped>"))
    prompts.load_reply_format(root, "fix", "en", xp.EXEC_REPLY_KEYS["fix"])


@pytest.mark.rule("D-100")
def test_a_file_of_another_step_is_refused() -> None:
    """The file for the wrong step has other keys: the check catches a mixed-up path as well as a renamed key."""
    with pytest.raises(prompts.TemplateFilesError, match="a key the program does not read"):
        prompts.load_reply_format(TEMPLATES, "fix", "en", xp.EXEC_REPLY_KEYS["implement"])


# --- the prompts name the files -------------------------------------------------------------------------------------------


def stage1_body(kind: str, lang: str, owner: str) -> str:
    return prompts.prompt_body(texts(), kind, lang, "Bug" if kind == "review" else None, owner=owner)


def stage2_body(kind: str, lang: str, owner: str) -> str:
    etexts = xp.load_exec_texts(make_cfg().data_dir)
    return xp.exec_prompt_body(etexts, kind, lang, ctx_for(kind, github_owner=owner))


ALL_PROMPTS = [(kind, lang, stage) for lang in ("en", "hu") for kind, stage in (
    ("elaborate", 1), ("review", 1), ("implement", 2), ("pr_review", 2), ("fix", 2))]


@pytest.mark.rule("D-100")
@pytest.mark.parametrize(("kind", "lang", "stage"), ALL_PROMPTS)
def test_every_prompt_names_its_file_and_asks_for_one_json_block_and_holds_no_format(kind: str, lang: str, stage: int) -> None:
    body = (stage1_body if stage == 1 else stage2_body)(kind, lang, "example-org")
    assert prompts.json_reply_prompt(body)  # the reader of the reply is chosen from this phrase
    assert f"~/github/example-org/mi-issue-forge-prompts/{prompts.reply_format_rel(kind, lang)}" in body
    assert body.count(FENCE + "json") == 1  # only the phrase, no format block
    assert "{{" not in body and "~/github/mimukodik/" not in body  # the owner is the setting's, not a name in a text


@pytest.mark.rule("D-100")
@pytest.mark.parametrize(("kind", "lang", "stage"), ALL_PROMPTS)
def test_the_file_a_prompt_names_is_the_one_the_program_loads(kind: str, lang: str, stage: int) -> None:
    body = (stage1_body if stage == 1 else stage2_body)(kind, lang, "mimukodik")
    rel = prompts.reply_format_rel(kind, lang)
    assert body.count(rel) == 1
    assert prompts.reply_format_path("mimukodik", kind, lang) == f"{prompts.prompts_repo('mimukodik')}/{rel}"


@pytest.mark.rule("D-100", "E13")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_the_number_the_new_findings_go_on_from_is_in_the_prompt_and_read_back(lang: str) -> None:
    for number in (1, 7, 12):
        body = xp.exec_prompt_body(
            xp.load_exec_texts(make_cfg().data_dir), "pr_review", lang, ctx_for("pr_review", next_finding=number)
        )
        assert xp.parse_exec_prompt("pr_review", body).next_finding == number
        last = body.rstrip("\n").split("\n\n")[-1]  # the sentence is the last paragraph of the prompt
        assert last == (
            f"In New findings, the ids are numbered on from F{number}, one per finding." if lang == "en"
            else f"A New findings azonosítói F{number}-tól tovább számozva következnek, hibánként egy."
        )


@pytest.mark.rule("D-100", "E3")
def test_a_prompt_without_an_owner_is_not_built() -> None:
    etexts = xp.load_exec_texts(make_cfg().data_dir)
    for kind in ("implement", "fix", "pr_review"):
        with pytest.raises(ValueError, match="github_owner"):
            xp.exec_prompt_body(etexts, kind, "en", ctx_for(kind, github_owner=None))


@pytest.mark.rule("D-100")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_the_preview_rule_follows_the_repository_and_is_never_empty(lang: str) -> None:
    other = xp.exec_values("fix", lang, ctx_for("fix"))["preview_rule"]
    listed = xp.exec_values("fix", lang, ctx_for("fix", guides=True))["preview_rule"]
    assert other and listed and other != listed
    assert "verified locally as HOW_TO_TEST says" in listed and "verified locally" not in other
    for kind in ("implement", "fix"):
        assert xp.exec_values(kind, lang, ctx_for(kind))["preview_rule"] == other


# --- the stop texts -----------------------------------------------------------------------------------------------------------


@pytest.mark.rule("D-100", "E3")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("step", ["implement", "review", "fix"])
def test_the_stop_comment_names_the_step_the_file_and_the_owner_and_is_read_back(lang: str, step: str) -> None:
    text = xp.exec_program_text(
        "REPLY_FORMAT_UNREADABLE", lang, step=step, path=f"{lang}/reply-fix.md", owner="example-org", detail="a key the program does not read: X"
    )
    assert xp.exec_comment_code(text) == "REPLY_FORMAT_UNREADABLE"
    assert _first_line_fields("REPLY_FORMAT_UNREADABLE", text) == {"step": step}  # the answer continues with this step, in either language
    assert f"{lang}/reply-fix.md" in text and "example-org/mi-issue-forge-prompts" in text and "mimukodik" not in text
    assert "a key the program does not read: X" in text and "pixi-needs-human" in text
    shipped = xp.exec_program_text(
        "REPLY_FORMAT_UNREADABLE", lang, step=step, path=f"{lang}/reply-fix.md", owner="mimukodik", detail="a key the program does not read: X"
    )
    assert shipped == text.replace("example-org", "mimukodik")
