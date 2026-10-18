from __future__ import annotations

import dataclasses
import re

import pytest
from _mi_issue_forge_fakes import FIXTURES, make_cfg, texts

import mi_issue_forge.prompts as prompts

GOLDEN_CASES = [
    ("elaborate", "en", None),
    ("elaborate", "hu", None),
    *[("review", lang, t) for lang in ("en", "hu") for t in prompts.ISSUE_TYPES],
]


def golden_name(kind: str, lang: str, type_: str | None) -> str:
    return f"{kind}.{lang}" + (f".{type_}" if type_ else "") + ".md"


def test_data_files_equal_spec_package_names() -> None:
    data = make_cfg().data_dir
    assert len(prompts.expected_paths()) == 20
    for rel in prompts.expected_paths():
        assert (data / rel).is_file(), rel
    assert sorted(p.name for p in (data / "prompts").iterdir()) == [
        "elaborate.en.md",
        "elaborate.hu.md",
        "review.en.md",
        "review.hu.md",
    ]
    for lang in prompts.LANGUAGES:
        assert len(list((data / "templates" / lang).iterdir())) == 8


@pytest.mark.parametrize(("kind", "lang", "type_"), GOLDEN_CASES)
def test_golden(kind: str, lang: str, type_: str | None) -> None:
    golden = (FIXTURES / "golden" / golden_name(kind, lang, type_)).read_bytes()
    body = prompts.prompt_body(texts(), kind, lang, type_)
    assert body.encode("utf-8") == golden


def test_golden_fixtures_are_the_ten_spec_files() -> None:
    names = sorted(p.name for p in (FIXTURES / "golden").iterdir())
    assert names == sorted(golden_name(*case) for case in GOLDEN_CASES)


def test_load_texts_records_sha256_and_reads_bytes_without_newline_translation(tmp_path) -> None:
    data = make_cfg().data_dir
    loaded = texts()
    assert set(loaded.sha256) == set(prompts.expected_paths())
    assert all(re.fullmatch(r"[0-9a-f]{64}", d) for d in loaded.sha256.values())
    raw = (data / "prompts" / "elaborate.en.md").read_bytes()
    assert loaded.files["prompts/elaborate.en.md"].encode("utf-8") == raw


def test_load_texts_fails_on_a_missing_or_undecodable_file(tmp_path) -> None:
    with pytest.raises(prompts.PromptFilesError):
        prompts.load_texts(tmp_path)
    data = make_cfg().data_dir
    copy = tmp_path / "data"
    import shutil

    shutil.copytree(data, copy)
    (copy / "templates" / "en" / "bug.md").write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(prompts.PromptFilesError):
        prompts.load_texts(copy)


def test_placeholder_count_guard() -> None:
    loaded = texts()
    files = dict(loaded.files)
    files["prompts/elaborate.en.md"] += "\n{{templates}}\n"
    files["prompts/review.en.md"] = files["prompts/review.en.md"].replace(
        "{{type_template}}", "no placeholder"
    )
    broken = dataclasses.replace(loaded, files=files)
    with pytest.raises(ValueError):
        prompts.fill(broken, "elaborate", "en")
    with pytest.raises(ValueError):
        prompts.fill(broken, "review", "en", "Bug")


def test_review_needs_one_of_the_four_types() -> None:
    with pytest.raises(ValueError):
        prompts.fill(texts(), "review", "en", None)
    with pytest.raises(ValueError):
        prompts.fill(texts(), "review", "en", "Chore")


def test_heads_recognise_all_four_prompts_and_reject_manual_mention() -> None:
    heads = prompts.prompt_heads(texts())
    assert set(heads) == {("elaborate", "en"), ("elaborate", "hu"), ("review", "en"), ("review", "hu")}
    assert all(0 < len(h) <= prompts.HEAD_CHARS for h in heads.values())
    for kind, lang, type_ in GOLDEN_CASES:
        body = (FIXTURES / "golden" / golden_name(kind, lang, type_)).read_text(encoding="utf-8")
        assert prompts.prompt_kind(body, heads) == kind
    # Linear may store markdown escapes for characters such as "<".
    escaped = prompts.prompt_body(texts(), "elaborate", "en").replace("<", "\\<")
    assert prompts.prompt_kind(escaped, heads) == "elaborate"
    # A manual mention with another first line, and a prompt that is not ours.
    assert prompts.prompt_kind("@pixi -rsn=low\n\nBER-961 prototype check 4. Reply OK 4\n", heads) is None
    assert prompts.prompt_kind("Elaborate this issue: rewrite", heads) is None


def test_normalize_removes_escapes_and_collapses_whitespace() -> None:
    assert prompts.normalize("a \\<b\\>  c\n\n d \\* e") == "a <b> c d * e"


@pytest.mark.parametrize("value", prompts.ISSUE_TYPES)
def test_parse_reply_valid_type(value: str) -> None:
    reply = prompts.parse_reply("elaborate", f"Summary: x\nType: {value}\nAssumptions: none")
    assert reply == ("ok", "Type", value)


def test_parse_reply_duplicate_needs_human_and_verdicts() -> None:
    assert prompts.parse_reply("elaborate", "Duplicate of: BER-12") == ("ok", "Duplicate of", "BER-12")
    assert prompts.parse_reply("elaborate", "Needs human: the scope is unknown") == (
        "ok",
        "Needs human",
        "the scope is unknown",
    )
    for verdict in ("Ready", "Fixed", "Needs human"):
        assert prompts.parse_reply("review", f"Verdict: {verdict}") == ("ok", "Verdict", verdict)


def test_parse_reply_ignores_a_note_before_the_keyword_line() -> None:
    body = "Porta note: the run was resumed.\n\nVerdict: Ready\n"
    assert prompts.parse_reply("review", body).value == "Ready"


@pytest.mark.parametrize(
    "body",
    [
        "",
        None,
        "no keyword here",
        "Type: Bug\nType: Feature",
        "Type: Bug\nNeeds human: x",
        "Type: Chore",
        "Type:",
        "Duplicate of: ber-1",
        "Duplicate of: BER",
        "**Verdict:** Ready",
        "Verdict: ready",
    ],
)
def test_parse_reply_unreadable(body: str | None) -> None:
    kind = "review" if body and "Verdict" in body else "elaborate"
    assert prompts.parse_reply(kind, body).status == "unreadable"


def test_parse_reply_bad_verdict_value_is_unreadable() -> None:
    assert prompts.parse_reply("review", "Verdict: Maybe").status == "unreadable"


def test_parse_reply_keyword_inside_a_code_fence_is_ignored() -> None:
    body = "Here is the format:\n```\nVerdict: Fixed\n```\nVerdict: Ready"
    assert prompts.parse_reply("review", body) == ("ok", "Verdict", "Ready")
    only_fenced = "```\nVerdict: Ready\n```"
    assert prompts.parse_reply("review", only_fenced).status == "unreadable"
    assert prompts.parse_reply("review", only_fenced, ignore_fences=False).status == "ok"


def test_parse_reply_wrong_step_for_both_kinds() -> None:
    assert prompts.parse_reply("review", "Type: Bug") == ("wrong_step", "Type", "Bug")
    assert prompts.parse_reply("review", "Needs human: x").status == "wrong_step"
    assert prompts.parse_reply("elaborate", "Verdict: Ready") == ("wrong_step", "Verdict", "Ready")


def test_summary_and_assumption_lines_are_not_keywords() -> None:
    body = (
        "Summary: Type: it is documented\nAssumptions: a\nOpen questions: Verdict: none\nType: Research"
    )
    # Only a line that STARTS with a keyword counts.
    assert prompts.parse_reply("elaborate", body) == ("ok", "Type", "Research")


def test_program_texts_never_mention_pixi() -> None:
    for lang, table in prompts.TEXTS.items():
        for code, text in table.items():
            assert text.startswith("mi-issue-forge:"), (lang, code)
            assert not re.search(r"@\s*pixi", text, re.IGNORECASE), (lang, code)


def test_texts_exist_for_both_languages() -> None:
    assert set(prompts.TEXTS["en"]) == set(prompts.TEXTS["hu"])
    params = {"rounds": "5", "runs": "3", "expected": "Verdict", "target": "BER-1", "n": "0"}
    for lang in prompts.LANGUAGES:
        for code in prompts.TEXTS[lang]:
            assert prompts.program_text(code, lang, **params)
