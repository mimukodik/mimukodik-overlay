from __future__ import annotations

import dataclasses
import re
import string

import pytest
from _mi_issue_forge_fakes import ALL_SECTIONS, FIXTURES, TEMPLATES_FIXTURE, make_cfg, templates, texts

import mi_issue_forge.exec_prompts as xp
import mi_issue_forge.prompts as prompts

OWNER = "mimukodik"  # the value of GITHUB_OWNER that the goldens were written with

GOLDEN_CASES = [
    ("elaborate", "en", None),
    ("elaborate", "hu", None),
    *[("review", lang, t) for lang in ("en", "hu") for t in prompts.ISSUE_TYPES],
]


def golden_name(kind: str, lang: str, type_: str | None) -> str:
    return f"{kind}.{lang}" + (f".{type_}" if type_ else "") + ".md"


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_data_files_equal_spec_package_names() -> None:
    data = make_cfg().data_dir
    assert len(prompts.expected_paths()) == 4
    for rel in prompts.expected_paths():
        assert (data / rel).is_file(), rel
    assert sorted(p.name for p in (data / "prompts").iterdir()) == [
        "elaborate.en.md",
        "elaborate.hu.md",
        "review.en.md",
        "review.hu.md",
    ]
    assert not (data / "templates").exists()


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
@pytest.mark.parametrize(("kind", "lang", "type_"), GOLDEN_CASES)
def test_golden(kind: str, lang: str, type_: str | None) -> None:
    golden = (FIXTURES / "golden" / golden_name(kind, lang, type_)).read_bytes()
    body = prompts.prompt_body(texts(), kind, lang, type_, owner=OWNER)
    assert body.encode("utf-8") == golden


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_golden_fixtures_are_the_ten_spec_files() -> None:
    names = sorted(p.name for p in (FIXTURES / "golden").iterdir())
    assert names == sorted(golden_name(*case) for case in GOLDEN_CASES)


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_load_texts_records_sha256_and_reads_bytes_without_newline_translation(tmp_path) -> None:
    data = make_cfg().data_dir
    loaded = texts()
    assert set(loaded.sha256) == set(prompts.expected_paths())
    assert all(re.fullmatch(r"[0-9a-f]{64}", d) for d in loaded.sha256.values())
    raw = (data / "prompts" / "elaborate.en.md").read_bytes()
    assert loaded.files["prompts/elaborate.en.md"].encode("utf-8") == raw


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_load_texts_fails_on_a_missing_or_undecodable_file(tmp_path) -> None:
    with pytest.raises(prompts.PromptFilesError):
        prompts.load_texts(tmp_path)
    data = make_cfg().data_dir
    copy = tmp_path / "data"
    import shutil

    shutil.copytree(data, copy)
    (copy / "prompts" / "review.en.md").write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(prompts.PromptFilesError):
        prompts.load_texts(copy)


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_placeholder_count_guard() -> None:
    loaded = texts()
    files = dict(loaded.files)
    files["prompts/elaborate.en.md"] += "\n{{templates}}\n"
    files["prompts/review.en.md"] = files["prompts/review.en.md"].replace(
        "{{type_template}}", "no placeholder"
    )
    broken = dataclasses.replace(loaded, files=files)
    with pytest.raises(ValueError):
        prompts.fill(broken, "elaborate", "en", owner=OWNER)
    with pytest.raises(ValueError):
        prompts.fill(broken, "review", "en", "Bug", owner=OWNER)


@pytest.mark.rule("S1-6")
def test_review_needs_one_of_the_four_types() -> None:
    with pytest.raises(ValueError):
        prompts.fill(texts(), "review", "en", None, owner=OWNER)
    with pytest.raises(ValueError):
        prompts.fill(texts(), "review", "en", "Chore", owner=OWNER)


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_heads_recognise_all_four_prompts_and_reject_manual_mention() -> None:
    heads = prompts.prompt_heads(texts())
    assert set(heads) == {("elaborate", "en"), ("elaborate", "hu"), ("review", "en"), ("review", "hu")}
    assert all(0 < len(h) <= prompts.HEAD_CHARS for h in heads.values())
    for kind, lang, type_ in GOLDEN_CASES:
        body = (FIXTURES / "golden" / golden_name(kind, lang, type_)).read_text(encoding="utf-8")
        assert prompts.prompt_kind(body, heads) == kind
    # Linear may store markdown escapes for characters such as "<".
    escaped = prompts.prompt_body(texts(), "elaborate", "en", owner=OWNER).replace("<", "\\<")
    assert prompts.prompt_kind(escaped, heads) == "elaborate"
    # A manual mention with another first line, and a prompt that is not ours.
    assert prompts.prompt_kind("@pixi -rsn=low\n\nBER-961 prototype check 4. Reply OK 4\n", heads) is None
    assert prompts.prompt_kind("Elaborate this issue: rewrite", heads) is None


@pytest.mark.rule("S1-3", "S1-9")
def test_normalize_removes_escapes_and_collapses_whitespace() -> None:
    assert prompts.normalize("a \\<b\\>  c\n\n d \\* e") == "a <b> c d * e"


@pytest.mark.rule("S1-3")
@pytest.mark.parametrize("value", prompts.ISSUE_TYPES)
def test_parse_reply_valid_type(value: str) -> None:
    reply = prompts.parse_reply("elaborate", f"Summary: x\nType: {value}\nAssumptions: none")
    assert reply == ("ok", "Type", value)


@pytest.mark.rule("S1-2", "S1-4", "S1-6", "S1-9")
def test_parse_reply_duplicate_needs_human_and_verdicts() -> None:
    assert prompts.parse_reply("elaborate", "Duplicate of: BER-12") == ("ok", "Duplicate of", "BER-12")
    assert prompts.parse_reply("elaborate", "Needs human: the scope is unknown") == (
        "ok",
        "Needs human",
        "the scope is unknown",
    )
    for verdict in ("Ready", "Fixed", "Needs human"):
        assert prompts.parse_reply("review", f"Verdict: {verdict}") == ("ok", "Verdict", verdict)


@pytest.mark.rule("S1-3", "S1-9")
def test_parse_reply_ignores_a_note_before_the_keyword_line() -> None:
    body = "Porta note: the run was resumed.\n\nVerdict: Ready\n"
    assert prompts.parse_reply("review", body).value == "Ready"


@pytest.mark.rule("S1-11")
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


@pytest.mark.rule("S1-11")
def test_parse_reply_bad_verdict_value_is_unreadable() -> None:
    assert prompts.parse_reply("review", "Verdict: Maybe").status == "unreadable"


@pytest.mark.rule("S1-11")
def test_parse_reply_keyword_inside_a_code_fence_is_ignored() -> None:
    body = "Here is the format:\n```\nVerdict: Fixed\n```\nVerdict: Ready"
    assert prompts.parse_reply("review", body) == ("ok", "Verdict", "Ready")
    only_fenced = "```\nVerdict: Ready\n```"
    assert prompts.parse_reply("review", only_fenced).status == "unreadable"
    assert prompts.parse_reply("review", only_fenced, ignore_fences=False).status == "ok"


@pytest.mark.rule("S1-11")
def test_parse_reply_wrong_step_for_both_kinds() -> None:
    assert prompts.parse_reply("review", "Type: Bug") == ("wrong_step", "Type", "Bug")
    assert prompts.parse_reply("review", "Needs human: x").status == "wrong_step"
    assert prompts.parse_reply("elaborate", "Verdict: Ready") == ("wrong_step", "Verdict", "Ready")


@pytest.mark.rule("S1-3", "S1-9")
def test_summary_and_assumption_lines_are_not_keywords() -> None:
    body = (
        "Summary: Type: it is documented\nAssumptions: a\nOpen questions: Verdict: none\nType: Research"
    )
    # Only a line that STARTS with a keyword counts.
    assert prompts.parse_reply("elaborate", body) == ("ok", "Type", "Research")


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_program_texts_never_mention_pixi() -> None:
    for lang, table in prompts.TEXTS.items():
        for code, text in table.items():
            assert text.startswith("mi-issue-forge:"), (lang, code)
            assert not re.search(r"@\s*pixi", text, re.IGNORECASE), (lang, code)


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_texts_exist_for_both_languages() -> None:
    assert set(prompts.TEXTS["en"]) == set(prompts.TEXTS["hu"])
    params = {
        "rounds": "5", "runs": "3", "expected": "Verdict", "target": "BER-1", "n": "0",
        "type": "Bug", "detail": 'missing "## Proof"',
        "state": "In Review", "state_to": "In Review-be", "todo": "Todo", "todo_to": "Todo-ba",
        "todo_from": "Todo-ból", "triage": "Triage", "triage_to": "Triage-be",
    }
    for lang in prompts.LANGUAGES:
        for code in prompts.TEXTS[lang]:
            assert prompts.program_text(code, lang, **params)


# --- description headings (BER-973) ---------------------------------------------------------

EN_BUG = list(templates("en").expected["Bug"])


def description(headings: list[str]) -> str:
    return "\n\n".join(f"{h}\ntext" for h in headings) + "\n"


@pytest.mark.rule("S1-3", "S1-7")
def test_expected_headings_are_common_with_the_type_file_at_the_placeholder() -> None:
    expected = templates("en").expected
    assert list(expected["Bug"])[:3] == ["## Summary", "## Context", "## Scope"]
    assert "## Steps to reproduce" in expected["Bug"] and "## Steps to reproduce" not in expected["Feature"]
    assert expected["Bug"].index("## Steps to reproduce") == 3  # at the placeholder, after Scope
    assert expected["Bug"][-1] == "## Original request"
    assert {"## Proof", "## Scope", "## Context"} <= set(expected["Bug"])
    common = prompts.level2_headings((TEMPLATES_FIXTURE / "en" / "common.md").read_text(encoding="utf-8"))
    assert list(expected["Research"]) == common  # Research has no type file


@pytest.mark.rule("S1-3", "S1-7")
def test_the_check_passes_on_the_exact_headings_for_every_type_and_language() -> None:
    for lang in prompts.LANGUAGES:
        for type_ in prompts.ISSUE_TYPES:
            exact = description(list(templates(lang).expected[type_]))
            assert prompts.heading_problem(templates(lang).expected[type_], exact) is None
            assert prompts.heading_problem(templates(lang).expected[type_], ALL_SECTIONS[lang]) is None


@pytest.mark.rule("S1-3", "S1-7")
def test_the_check_passes_with_an_extra_level_2_heading() -> None:
    extra = list(EN_BUG)
    extra.insert(5, "## My own notes")
    assert prompts.heading_problem(EN_BUG, description(extra)) is None


@pytest.mark.rule("S1-3", "S1-7")
def test_other_heading_levels_and_fenced_headings_do_not_count() -> None:
    body = description(EN_BUG).replace("## Proof\n", "### Proof\n")
    assert prompts.heading_problem(EN_BUG, body) == ("missing", "## Proof")
    fenced = description(EN_BUG).replace("## Proof\ntext", "```\n## Proof\n```")
    assert prompts.heading_problem(EN_BUG, fenced) == ("missing", "## Proof")
    titled = "# Title\n" + description(EN_BUG)
    assert prompts.heading_problem(EN_BUG, titled) is None
    assert prompts.level2_headings("## A  \r\n~~~\n## B\n~~~\n## C") == ["## A", "## C"]


@pytest.mark.rule("S1-3", "S1-7")
def test_a_missing_heading_is_reported_first_in_order() -> None:
    body = description([h for h in EN_BUG if h not in ("## Proof", "## Context")])
    assert prompts.heading_problem(EN_BUG, body) == ("missing", "## Context")
    assert prompts.heading_problem(EN_BUG, description([h for h in EN_BUG if h != "## Proof"])) == (
        "missing",
        "## Proof",
    )
    assert prompts.heading_problem(EN_BUG, "") == ("missing", "## Summary")


@pytest.mark.rule("S1-3", "S1-7")
def test_an_out_of_order_heading_is_reported() -> None:
    swapped = list(EN_BUG)
    i, j = swapped.index("## Scope"), swapped.index("## Context")
    swapped[i], swapped[j] = swapped[j], swapped[i]
    assert prompts.heading_problem(EN_BUG, description(swapped)) == ("out_of_order", "## Scope")
    # Summary moved to the end: Context is now present, but not after Summary.
    moved = [h for h in EN_BUG if h != "## Summary"] + ["## Summary"]
    assert prompts.heading_problem(EN_BUG, description(moved)) == ("out_of_order", "## Context")


@pytest.mark.rule("S1-3", "S1-7")
def test_description_headings_are_read_without_markdown_escapes() -> None:
    assert prompts.level2_headings("## Steps \\(a\\)", unescape=True) == ["## Steps (a)"]
    assert prompts.heading_problem(["## Steps (a)"], "## Steps \\(a\\)\n") is None


@pytest.mark.rule("S1-3", "S1-7")
def test_research_expects_common_only_and_hu_uses_hu_headings() -> None:
    research = templates("en").expected["Research"]
    assert prompts.heading_problem(research, description(list(research))) is None
    assert "## Steps to reproduce" not in research
    hu = templates("hu").expected["Bug"]
    assert hu[0] == "## Összefoglaló" and "## Igazolás" in hu
    assert prompts.heading_problem(hu, ALL_SECTIONS["hu"]) is None
    assert prompts.heading_problem(hu, ALL_SECTIONS["en"]) == ("missing", "## Összefoglaló")


@pytest.mark.rule("S1-3", "S1-7")
def test_detail_and_fix_sentences_are_exact() -> None:
    missing = prompts.HeadingProblem("missing", "## Proof")
    order = prompts.HeadingProblem("out_of_order", "## Scope")
    assert prompts.heading_detail("en", missing) == 'missing "## Proof"'
    assert prompts.heading_detail("en", order) == '"## Scope" is out of order'
    assert prompts.heading_detail("hu", missing) == "hiányzik: „## Proof”"
    assert prompts.heading_detail("hu", order) == "rossz helyen: „## Scope”"
    assert prompts.fix_sentence("en", "Feature", missing) == (
        'Fix this first: the saved description does not follow the Feature template (missing "## Proof").'
    )
    assert prompts.fix_sentence("hu", "Bug", order) == (
        "Ezt javítsd először: a mentett leírás nem követi a(z) Bug sablont (rossz helyen: „## Scope”)."
    )


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_new_program_texts_are_exact() -> None:
    assert prompts.program_text("R_HEADINGS", "en", type="Bug", detail='missing "## Proof"') == (
        'mi-issue-forge: the saved description does not follow the Bug template (missing "## Proof"), '
        "so I stopped. A person decides next."
    )
    assert prompts.program_text("R_TEMPLATES_UNREADABLE", "en") == (
        "mi-issue-forge: I could not read the template files to check the description, "
        "so I stopped. A person decides next."
    )
    assert prompts.program_text("R_HEADINGS", "hu", type="Bug", detail="hiányzik: „## Igazolás”") == (
        "mi-issue-forge: a mentett leírás nem követi a(z) Bug sablont (hiányzik: „## Igazolás”), "
        "ezért leálltam. Ember dönt a folytatásról."
    )
    assert prompts.program_text("R_TEMPLATES_UNREADABLE", "hu") == (
        "mi-issue-forge: nem tudtam elolvasni a sablonfájlokat a leírás ellenőrzéséhez, "
        "ezért leálltam. Ember dönt a folytatásról."
    )


def copy_templates(tmp_path):
    import shutil

    dest = tmp_path / "prompts-repo"
    shutil.copytree(TEMPLATES_FIXTURE, dest)
    return dest


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_load_templates_reads_the_fixture_for_both_languages() -> None:
    for lang in prompts.LANGUAGES:
        loaded = prompts.load_templates(TEMPLATES_FIXTURE, lang)
        assert set(loaded.expected) == set(prompts.ISSUE_TYPES)


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_load_templates_fails_on_a_missing_dir_or_file(tmp_path) -> None:
    with pytest.raises(prompts.TemplateFilesError):
        prompts.load_templates(tmp_path / "nope", "en")
    for name in ("common.md", "bug.md", "feature.md", "improvement.md"):
        root = copy_templates(tmp_path / name)
        (root / "en" / name).unlink()
        with pytest.raises(prompts.TemplateFilesError):
            prompts.load_templates(root, "en")
        prompts.load_templates(root, "hu")  # the other language is untouched


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
def test_load_templates_fails_on_non_utf8(tmp_path) -> None:
    root = copy_templates(tmp_path)
    (root / "en" / "feature.md").write_bytes(b"## Fine\n\xff\xfe\n")
    with pytest.raises(prompts.TemplateFilesError):
        prompts.load_templates(root, "en")


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
@pytest.mark.parametrize("copies", [0, 2])
def test_load_templates_needs_the_placeholder_exactly_once(tmp_path, copies: int) -> None:
    root = copy_templates(tmp_path)
    path = root / "en" / "common.md"
    text = path.read_text(encoding="utf-8").replace("<type-specific sections>\n", "<type-specific sections>\n" * copies)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(prompts.TemplateFilesError):
        prompts.load_templates(root, "en")


@pytest.mark.rule("S1-7")
@pytest.mark.parametrize(("lang", "type_"), [("en", "Feature"), ("hu", "Bug")])
def test_prompt_body_with_a_fix_appends_one_blank_line_and_the_sentence(lang: str, type_: str) -> None:
    golden = (FIXTURES / "golden" / golden_name("review", lang, type_)).read_bytes()
    sentence = prompts.fix_sentence(lang, type_, prompts.HeadingProblem("missing", "## Proof"))
    body = prompts.prompt_body(texts(), "review", lang, type_, sentence, owner=OWNER)
    assert body.encode("utf-8") == golden[:-1] + b"\n\n" + sentence.encode("utf-8") + b"\n"
    assert prompts.prompt_kind(body, prompts.prompt_heads(texts())) == "review"
    assert prompts.has_fix(body) and not prompts.has_fix(golden.decode("utf-8"))


@pytest.mark.rule("S1-7")
def test_has_fix_is_false_for_every_golden_file() -> None:
    for case in GOLDEN_CASES:
        assert not prompts.has_fix((FIXTURES / "golden" / golden_name(*case)).read_text(encoding="utf-8"))


# --- BER-980 D-61: the read-back of the stage-1 stop comments -------------------------------------------


def _filled(template: str) -> str:
    fields = {name for _, name, _, _ in string.Formatter().parse(template) if name}
    return template.format(**{name: f"x-{name}" for name in fields})


@pytest.mark.rule("D-61")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("code", sorted(prompts.STAGE1_STOP_CODES))
def test_stop_comment_code_reads_every_stop_text_in_both_languages(code: str, lang: str) -> None:
    body = _filled(prompts.TEXTS[lang][code])
    assert prompts.stop_comment_code(body) == code
    assert prompts.stop_comment_code(body + "\nA second line.") == code  # only the first line counts
    escaped = body.replace("'", "\\'").replace("-", "\\-")  # a Markdown-escaped copy, normalised like the exec reader
    assert prompts.stop_comment_code(escaped) == code


@pytest.mark.rule("D-61")
def test_stop_comment_code_ignores_other_texts() -> None:
    other = [text for lang in prompts.LANGUAGES for code, text in prompts.TEXTS[lang].items() if code.startswith("R14")]
    other += [_filled(text) for lang in xp.EXEC_TEXTS for text in xp.EXEC_TEXTS[lang].values()]
    other += [prompts.prompt_body(texts(), "elaborate", "en", owner=OWNER), "hello", ""]
    assert [body for body in other if prompts.stop_comment_code(body) is not None] == []


@pytest.mark.rule("D-61")
def test_stage1_stop_codes_are_the_texts_that_are_not_r14() -> None:
    """A new stage-1 stop text must be added to ``STAGE1_STOP_CODES``, or the comment after a move out of Triage would not know it."""
    for lang in prompts.LANGUAGES:
        assert {k for k in prompts.TEXTS[lang] if not k.startswith("R14")} == prompts.STAGE1_STOP_CODES


# --- stage 1 evidence rules (BER-985 U2: D-65, D-67) -----------------------------------------------------


def _stage1_text(kind: str, lang: str) -> str:
    return texts().files[f"prompts/{kind}.{lang}.md"]


def _bullet(text: str, start: str) -> str:
    """The one line of ``text`` that starts (after its indent) with ``start``."""
    lines = [line.strip() for line in text.split("\n") if line.strip().startswith(start)]
    assert len(lines) == 1, start
    return lines[0]


@pytest.mark.rule("D-65")
@pytest.mark.parametrize(("lang", "start", "must_have"), [
    ("en", "- Find the repository and the code involved.", (
        "resolve it at its own commit first", "`git log -S '<text>'`", "`git show <commit>:<path>`",
        "giving both SHAs", "A function name in an old comment is no evidence of what runs.")),
    ("hu", "- Keresd meg a repót és az érintett kódot.", (
        "előbb a saját commitján oldd fel", "`git log -S '<szöveg>'`", "`git show <commit>:<útvonal>`",
        "mindkét SHA-val", "Egy régi komment függvényneve nem bizonyítja, hogy az a függvény fut.")),
])
def test_elaborate_resolves_old_lines_at_their_own_commit(lang: str, start: str, must_have: tuple[str, ...]) -> None:
    """A line number written for an older version is read at the commit it was written for, and then mapped to the
    Code read at commit; an old function name proves nothing about what runs now (MIM-481)."""
    line = _bullet(_stage1_text("elaborate", lang), start)
    for part in must_have:
        assert part in line, part


@pytest.mark.rule("D-65")
@pytest.mark.parametrize(("lang", "label", "given_as", "rederive"), [
    ("en", "- Facts:", "given as ", "first work the conclusion out from the code yourself"),
    ("hu", "- Tények:", "amely így áll: ", "előbb magad számold ki a kódból"),
])
def test_review_facts_rederives_and_accepts_the_two_sha_form(lang: str, label: str, given_as: str, rederive: str) -> None:
    """The review accepts exactly the older-SHA form the template shows (common.md, Code read at), and it works the
    description's conclusion out from the code before it compares."""
    facts = _bullet(_stage1_text("review", lang), label)
    common = (TEMPLATES_FIXTURE / lang / "common.md").read_text(encoding="utf-8").split("\n")
    code_read = next(line for line in common if line.startswith(("- Code read at:", "- Kód olvasva:")))
    form = code_read.partition(given_as)[2].rstrip(">")
    assert form.count("`") == 4 and " -> " in form and "→" not in form  # renders, and the Trace arrow
    sha_names = ("Code read at SHA", "Kód olvasva SHA")
    in_prompt = form.replace("<this SHA>", "<" + sha_names[0] + ">").replace("<ez a SHA>", "<" + sha_names[1] + ">")
    assert in_prompt in facts, in_prompt
    assert rederive in facts
    assert "not resolved at its own commit" in facts or "saját commitján oldottak fel" in facts


@pytest.mark.rule("D-67")
@pytest.mark.parametrize(("lang", "trace", "limit"), [
    ("en", "(a test, or a Trace)", "Target measurement stands only where the measurement alone decides the criterion."),
    ("hu", "(teszt vagy Követés)", "a Cél mérése csak ott állhat, ahol a mérés egymagában eldönti a feltételt."),
])
def test_review_solution_requires_a_failing_check(lang: str, trace: str, limit: str) -> None:
    solution = _bullet(_stage1_text("review", lang), "- Solution:" if lang == "en" else "- Megoldás:")
    assert trace in solution and limit in solution
    template = (TEMPLATES_FIXTURE / lang / "common.md").read_text(encoding="utf-8")
    assert ("Trace:" if lang == "en" else "Követés:") in template  # the template offers the value the review names


@pytest.mark.no_rule("prompt files, texts and template loading: golden bytes and plumbing")
@pytest.mark.parametrize(("lang", "kind", "start"), [
    ("en", "elaborate", "- Find the repository"), ("hu", "elaborate", "- Keresd meg a repót"),
    ("en", "review", "- Facts:"), ("hu", "review", "- Tények:"),
])
def test_stage1_new_text_uses_plan_only_for_the_plan_document(lang: str, kind: str, start: str) -> None:
    """The evidence rules talk about code, commits and lines: no "plan" or "terv…" sneaks into them in a new sense."""
    line = _bullet(_stage1_text(kind, lang), start)
    assert not re.search(r"\bplan\b|\bterv[a-zé]*\b", line, re.IGNORECASE), line


# --- the review method file (BER-985 U2: D-70) -------------------------------------------------------------


@pytest.mark.rule("D-70")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_load_review_method_reads_and_hashes_and_fails_like_templates(lang: str, tmp_path) -> None:
    """The review prompt tells the reviewer to read ``<lang>/code-review.md``: the program reads the same file as bytes,
    reports its path and the sha256 of the bytes, and fails like ``load_templates`` when it cannot (a missing file,
    bytes that are not UTF-8, an empty file), so the review is never posted without the method."""
    import hashlib

    assert prompts.REVIEW_METHOD == {"en": "en/code-review.md", "hu": "hu/code-review.md"}
    raw = (TEMPLATES_FIXTURE / lang / "code-review.md").read_bytes()
    method = prompts.load_review_method(TEMPLATES_FIXTURE, lang)
    assert method == prompts.ReviewMethod(f"{lang}/code-review.md", hashlib.sha256(raw).hexdigest())
    # a file with a Windows line ending is hashed as it is (no newline translation)
    root = copy_templates(tmp_path)
    (root / lang).mkdir(exist_ok=True)
    (root / lang / "code-review.md").write_bytes(b"# Method\r\nRead it.\r\n")
    assert prompts.load_review_method(root, lang).sha256 == hashlib.sha256(b"# Method\r\nRead it.\r\n").hexdigest()
    with pytest.raises(prompts.TemplateFilesError, match=r"code-review\.md: FileNotFoundError"):
        prompts.load_review_method(tmp_path / "nope", lang)
    (root / lang / "code-review.md").write_bytes(b"# Method\n\xff\xfe\n")
    with pytest.raises(prompts.TemplateFilesError, match=r"code-review\.md: UnicodeDecodeError"):
        prompts.load_review_method(root, lang)
    (root / lang / "code-review.md").write_bytes(b" \n\n")
    with pytest.raises(prompts.TemplateFilesError, match=r"code-review\.md: empty"):
        prompts.load_review_method(root, lang)
    other = "hu" if lang == "en" else "en"
    (root / other).mkdir(exist_ok=True)
    (root / other / "code-review.md").write_bytes(b"# Other\n")
    assert prompts.load_review_method(root, other).path == f"{other}/code-review.md"  # one language does not need the other


@pytest.mark.rule("D-70", "D-6")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_review_method_fixture_has_the_reviewer_report_and_never_fix(lang: str) -> None:
    """The byte copy of the method file (fixtures README): it ends with the rule that the reviewer reports and does
    not change code, push or merge, which the review prompt's own D-6 sentence says too."""
    text = (TEMPLATES_FIXTURE / lang / "code-review.md").read_text(encoding="utf-8")
    assert text.startswith("# ") and text.count("\n## ") >= 4
    tail = text.rstrip("\n").split("\n")[-2:]
    if lang == "en":
        assert "Do not change code, push, or fix anything yourself" in tail[0]
    else:
        assert "Ne változtass kódot, ne pusholj, és magad ne javíts semmit" in tail[0]


# --- BER-985 task #124 (owner 2026-10-21 19:5x Budapest, "Egy beállításból"): the owner comes from GITHUB_OWNER only ---


OTHER_OWNER = "example-org"


@pytest.mark.no_rule("the one setting GITHUB_OWNER decides every path and text that names the owner (task #124)")
@pytest.mark.parametrize(("kind", "lang", "type_"), GOLDEN_CASES)
def test_the_prompts_repository_of_a_stage_1_prompt_is_the_owners(kind: str, lang: str, type_: str | None) -> None:
    body = prompts.prompt_body(texts(), kind, lang, type_, owner=OTHER_OWNER)
    assert f"~/github/{OTHER_OWNER}/mi-issue-forge-prompts" in body and "mimukodik" not in body
    # nothing else changes: with the shipped owner it is the golden, byte for byte
    golden = (FIXTURES / "golden" / golden_name(kind, lang, type_)).read_bytes()
    assert body.replace(OTHER_OWNER, OWNER).encode("utf-8") == golden


@pytest.mark.rule("D-70")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_the_review_prompt_path_and_the_checked_and_logged_path_are_one_path(lang: str) -> None:
    """The path in the review prompt, the file the program checks and the path it logs come from ``REVIEW_METHOD``."""
    method = prompts.load_review_method(TEMPLATES_FIXTURE, lang)
    assert method.path == prompts.REVIEW_METHOD[lang] == f"{lang}/code-review.md"
    for owner in (OWNER, OTHER_OWNER):
        assert prompts.review_method_path(owner, lang) == f"~/github/{owner}/mi-issue-forge-prompts/{method.path}"
