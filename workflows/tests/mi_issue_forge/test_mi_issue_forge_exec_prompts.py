"""Stage 2 prompts: assembly bytes, recognition, meta read-back, reply parsers, program texts (BER-980).

The goldens in ``fixtures/golden_execute/`` are produced by the unmodified reference script
``stage-2/tools/assemble.py`` (see the fixtures README) and never by ``exec_prompts``.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
import shutil
import string
from functools import lru_cache

import pytest
from _mi_issue_forge_fakes import FIXTURES, heads as stage1_heads, make_cfg

import mi_issue_forge.exec_prompts as ep
import mi_issue_forge.prompts as prompts

GOLDEN = FIXTURES / "golden_execute"
EXAMPLES = FIXTURES / "execute_examples"
PKG_PROMPTS = FIXTURES / "execute_package_prompts"
PKG_GOLDEN = FIXTURES / "execute_package_golden"

EXAMPLE_KIND = {"implement": "implement", "review": "pr_review", "code-review": "pr_review", "fix": "fix"}
EXAMPLE_NAMES = sorted(p.stem for p in EXAMPLES.glob("*.json"))

# The replacements that turn a package prompt into the data file. D-1 (BER-980): the description is the
# description, "plan" is only the plan document. D-11 (BER-980 K6 and V13, user 2026-10-20), the three last
# pairs of "review": the risk is judged by a separate fresh-context subagent, and a pull request whose last
# commit has no CI run gets the repository's checks run by the reviewer.
PROMPT_REPLACEMENTS = {
    "en": {
        "implement": [
            ("deliver the change its description plans", "deliver the change its description describes"),
            ("The description is the approved plan;", "The description is approved;"),
            ("check that the plan still holds", "check that the description still holds"),
            ("If the plan no longer matches the code", "If the description no longer matches the code"),
        ],
        "review": [
            ("or the plan in the description is itself wrong.", "or the description itself is wrong."),
            (
                "and CI is green on the last commit.",
                "and CI is green on the last commit. If the pull request's last commit has no CI run, run the "
                "repository's checks yourself, as the per-repository checks list of your drill says; a failing "
                "check is a blocking finding.",
            ),
            (
                "- Previous findings: check each one below in the code and on the running app.",
                "- Previous findings: check each one below in the code and on the running app.\n"
                "- Risk: this subagent sees only the diff against the base branch, nothing else, and judges the "
                "risk of merging this without a person. It first quotes the diff lines its judgement rests on, "
                "then decides: HIGH if the change is architectural (a new service or component, a new connection "
                "between systems, a change to the data model); if it touches authentication, permissions, "
                "secrets, payments, data integrity, a database schema or migration, CI, deployment or "
                "infrastructure, a public API contract or dependencies; and whenever it is unsure. LOW otherwise.",
            ),
            (
                "Judge the risk of merging this without a person: first quote the diff lines the judgement rests "
                "on, then decide. HIGH if the change is architectural (a new service or component, a new "
                "connection between systems, a change to the data model); if it touches authentication, "
                "permissions, secrets, payments, data integrity, a database schema or migration, CI, deployment "
                "or infrastructure, a public API contract or dependencies; and whenever you are unsure. LOW "
                "otherwise.",
                "Write the risk subagent's decision into the Risk line, and the diff lines it quoted under Risk "
                "basis. Your verdict doesn't change them.",
            ),
        ],
        "fix": [],
    },
    "hu": {
        "implement": [
            ("a leírásában tervezett változást", "a leírásában szereplő változást"),
            ("A leírás a jóváhagyott terv;", "A leírás jóvá van hagyva;"),
            ("ellenőrizd, hogy a terv még érvényes", "ellenőrizd, hogy a leírás még érvényes"),
            ("Ha a terv már nem egyezik a kóddal", "Ha a leírás már nem egyezik a kóddal"),
        ],
        "review": [
            ("vagy maga a leírásban álló terv hibás.", "vagy maga a leírás hibás."),
            (
                "a CI zöld az utolsó commiton.",
                "a CI zöld az utolsó commiton. Ha a pull request utolsó commitján nem futott CI, a repó "
                "ellenőrzéseit magad futtasd, ahogy a szállítási rended repónkénti ellenőrzéslistája mondja; "
                "egy elbukó ellenőrzés blokkoló hiba.",
            ),
            (
                "- Korábbi hibák: mindegyiket ellenőrizd a kódban és a futó alkalmazáson.",
                "- Korábbi hibák: mindegyiket ellenőrizd a kódban és a futó alkalmazáson.\n"
                "- Kockázat: ez a subagent csak a diffet látja az alapághoz képest, mást nem, és azt ítéli meg, "
                "mekkora a kockázata annak, ha ez ember nélkül kerül be. Előbb idézi a diff azon sorait, "
                "amelyekre az ítélete épül, és csak utána dönt: HIGH, ha a változás architektúrális (új "
                "szolgáltatás vagy komponens, új kapcsolat rendszerek között, az adatmodell változása); ha "
                "hitelesítést, jogosultságot, titkokat, fizetést, adatintegritást, adatbázis-sémát vagy "
                "migrációt, CI-t, deployt vagy infrastruktúrát, nyilvános API-szerződést vagy függőségeket "
                "érint; és minden olyan esetben, amikor bizonytalan. Egyébként LOW.",
            ),
            (
                "Ítéld meg, mekkora a kockázata annak, ha ez ember nélkül kerül be: előbb idézd a diff azon "
                "sorait, amelyekre az ítéleted épül, és csak utána dönts. HIGH, ha a változás architektúrális "
                "(új szolgáltatás vagy komponens, új kapcsolat rendszerek között, az adatmodell változása); ha "
                "hitelesítést, jogosultságot, titkokat, fizetést, adatintegritást, adatbázis-sémát vagy "
                "migrációt, CI-t, deployt vagy infrastruktúrát, nyilvános API-szerződést vagy függőségeket "
                "érint; és minden olyan esetben, amikor bizonytalan vagy. Egyébként LOW.",
                "A kockázati subagent döntését írd a Risk sorba, az általa idézett diff-sorokat pedig a Risk "
                "basis alá. A verdikted ezeken nem változtat.",
            ),
        ],
        "fix": [],
    },
}

# BER-980 M2 (user 2026-10-20): the package assembler knows only the send-back heading. The implement-request
# example is a continuation after pixi-needs-human, so its golden carries the "answered" heading instead.
HEADER_REPLACEMENTS = {
    "en": ("Sent back by ", "Answered by "),
    "hu": ("Visszaküldte: ", "Válaszolt: "),
}

# Checked once by hand against the spec repo ``golden/`` (no cross-repo read at test time).
GOLDEN_SHA256 = {
    "code-review-1.en.md": "4aa28f46133c2c9ab921ac6a976d791741dc4ee7c19dd0893136c1d5c7316947",
    "code-review-1.hu.md": "8a5b060fc8aa02ba3f79ba1829623bdf62c07faab0679823b0e31a9ce7608226",
    "code-review-2.en.md": "6509a474da60f7be1b11ba73e3ab8ba3e9ef9bb4cae1afc887438d5ded7f8f21",
    "code-review-2.hu.md": "e06710185cccfd0f5fe918f29196c5180af8a2e1b1cf271a465f338a9bb5c0d1",
    "code-review-request-nopreview.en.md": "7fcc569f42d894e06dc0564c003ae3dbc303f779a58057035e4f78e9822aa2e1",
    "code-review-request-nopreview.hu.md": "07fc33256f8a548202c9cd7b8174a9441d752d8d1a50ebb4cccad34ae9101c82",
    "fix-1.en.md": "20d950a6f60a38a6aa3946ceb37cf856f89918aaabcd50414d20e28eba277637",
    "fix-1.hu.md": "12cb5371f8307257fafa7842c41d181126a1f710abfecbb248dd78f286821b73",
    "fix-request.en.md": "0ebecee51b340f13805d8e1b94fc424c878e0fd753404ea407ed8ad1461ea1a2",
    "fix-request.hu.md": "2326bc042637e2dd1e1fe600cb2285b242fb4073d4a22b7d9380b5cfd9521f3d",
    "implement-request.en.md": "72988414daa00178be39d5d0c3b98ba4c8e682701b3a5c6446560afb8f2ef831",
    "implement-request.hu.md": "3d49673adf02746555144da43e1b4736fa458753321c634e452f712a19a9cbd6",
    "implement.en.md": "a95c9beaa2aa5d2f8a62efd6cede4e017915dfd9f3b7b24260849afb01a8523c",
    "implement.hu.md": "1f08aee086900820f2dabcb4094f0287b39846e8bcaec88e03bea7f2de5cc337",
}


@lru_cache(maxsize=1)
def etexts() -> ep.ExecTexts:
    return ep.load_exec_texts(make_cfg().data_dir)


@lru_cache(maxsize=1)
def eheads() -> dict[tuple[str, str], str]:
    return ep.exec_heads(etexts())


def load_example(name: str) -> dict:
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


def ctx_from_example(ex: dict) -> tuple[str, str, ep.ExecContext]:
    kind = EXAMPLE_KIND[ex["kind"]]

    def finding(d: dict) -> ep.Finding:
        return ep.Finding(d["id"], d["severity"], d["location"], d["text"], d["evidence"])

    return kind, ex["lang"], ep.ExecContext(
        kind=kind,
        requests=tuple(
            ep.Request(r["name"], r["date"], r["body"], sent_back=r.get("head", "sent_back") != "answered")
            for r in ex.get("requests", [])
        ),
        pr_url=ex.get("pr_url"),
        round=ex.get("round"),
        preview=ex.get("preview"),
        head_sha=ex.get("head_sha"),
        previous_findings=tuple(
            ep.PrevFinding(finding(f), f["fix_status"], f["fix_note"]) for f in ex.get("previous_findings", [])
        ),
        next_finding=ex.get("next_finding"),
        findings=tuple(finding(f) for f in ex.get("findings", [])),
    )


def golden_name(example: str) -> str:
    return f"{example}.md"


def build(example: str) -> str:
    kind, lang, ctx = ctx_from_example(load_example(example))
    return ep.exec_prompt_body(etexts(), kind, lang, ctx)


def escape_markdown(body: str) -> str:
    """What a Markdown store may do: backslash-escape ASCII punctuation (stage 1's ``normalize`` undoes it)."""
    return re.sub(r"([<>\[\]()_*.\-+!#`|])", r"\\\1", body)


# --- files ---------------------------------------------------------------------


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_exec_data_holds_the_six_prompt_files() -> None:
    data = make_cfg().data_dir
    assert len(ep.exec_expected_paths()) == 6
    for rel in ep.exec_expected_paths():
        assert (data / rel).is_file(), rel
    assert sorted(p.name for p in (data / "execute").iterdir()) == [
        "code-review.en.md", "code-review.hu.md", "fix.en.md", "fix.hu.md", "implement.en.md", "implement.hu.md",
    ]
    assert sorted(p.name for p in (data / "prompts").iterdir()) == [
        "elaborate.en.md", "elaborate.hu.md", "review.en.md", "review.hu.md",
    ]  # stage 1 is untouched


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_load_exec_texts_records_sha256_and_translates_no_newlines() -> None:
    loaded = etexts()
    assert set(loaded.sha256) == set(ep.exec_expected_paths())
    assert all(re.fullmatch(r"[0-9a-f]{64}", d) for d in loaded.sha256.values())
    raw = (make_cfg().data_dir / "execute" / "fix.en.md").read_bytes()
    assert loaded.files["execute/fix.en.md"].encode("utf-8") == raw
    assert hashlib.sha256(raw).hexdigest() == loaded.sha256["execute/fix.en.md"]


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_load_exec_texts_fails_on_a_missing_or_undecodable_file(tmp_path) -> None:
    with pytest.raises(prompts.PromptFilesError):
        ep.load_exec_texts(tmp_path)
    copy = tmp_path / "data"
    shutil.copytree(make_cfg().data_dir, copy)
    (copy / "execute" / "code-review.hu.md").write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(prompts.PromptFilesError):
        ep.load_exec_texts(copy)


@pytest.mark.rule("D-1")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("stem", ["implement", "review", "fix"])
def test_exec_data_file_is_the_package_prompt_with_d1(stem: str, lang: str) -> None:
    """The diff test: package text with the exact replacements (D-1, and D-11 for the review), each exactly
    once, is the data file."""
    package = (PKG_PROMPTS / f"{stem}.{lang}.md").read_text(encoding="utf-8")
    data_name = {"review": "code-review"}.get(stem, stem)
    data = (make_cfg().data_dir / "execute" / f"{data_name}.{lang}.md").read_text(encoding="utf-8")
    expected = package
    for old, new in PROMPT_REPLACEMENTS[lang][stem]:
        assert expected.count(old) == 1, old
        expected = expected.replace(old, new)
    assert expected == data
    assert (stem == "fix") == (package == data)  # the fix prompts are the package's, byte for byte


@pytest.mark.rule("D-1")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_d1_set_is_complete(lang: str) -> None:
    assert sum(len(v) for v in PROMPT_REPLACEMENTS[lang].values()) == 5 + 3  # D-1, then K6 and V13


@pytest.mark.rule("D-1")
def test_exec_prompts_use_plan_and_terv_for_nothing_and_never_name_the_plan_app() -> None:
    for rel in ep.exec_expected_paths():
        text = etexts().files[rel]
        assert not re.search(r"\bplan\b|\bterv\b|\bterv[a-zé]*\b", text, re.IGNORECASE), rel
        assert "Plan app" not in text, rel


# --- golden bytes ---------------------------------------------------------------


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_exec_golden_set_is_the_fourteen_examples() -> None:
    assert len(EXAMPLE_NAMES) == 14
    assert sorted(p.name for p in GOLDEN.iterdir()) == sorted(golden_name(n) for n in EXAMPLE_NAMES)
    assert sorted(GOLDEN_SHA256) == sorted(p.name for p in GOLDEN.iterdir())


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
@pytest.mark.parametrize("example", EXAMPLE_NAMES)
def test_exec_golden(example: str) -> None:
    assert build(example).encode("utf-8") == (GOLDEN / golden_name(example)).read_bytes()


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_exec_goldens_equal_spec_repo_goldens() -> None:
    for name, digest in GOLDEN_SHA256.items():
        assert hashlib.sha256((GOLDEN / name).read_bytes()).hexdigest() == digest, name


@pytest.mark.rule("D-1")
def test_exec_golden_is_package_golden_with_d1() -> None:
    """The second, independent check: the package golden with the D-1 replacements is the new golden."""
    assert len(list(PKG_GOLDEN.iterdir())) == 14
    for example in EXAMPLE_NAMES:
        kind, lang, _ = ctx_from_example(load_example(example))
        pkg_name = example.replace("code-review", "review") + ".md"
        text = (PKG_GOLDEN / pkg_name).read_text(encoding="utf-8")
        stem = {"implement": "implement", "pr_review": "review", "fix": "fix"}[kind]
        for old, new in PROMPT_REPLACEMENTS[lang][stem]:
            assert text.count(old) == 1, (example, old)
            text = text.replace(old, new)
        if example.startswith("implement-request"):  # M2: the continuation heading
            old, new = HEADER_REPLACEMENTS[lang]
            assert text.count(old) == 1, (example, old)
            text = text.replace(old, new)
        for stem_other, pairs in PROMPT_REPLACEMENTS[lang].items():
            if stem_other != stem:
                assert all(old not in text for old, _ in pairs), (example, stem_other)
        assert text.encode("utf-8") == (GOLDEN / golden_name(example)).read_bytes(), example
    # the fix goldens are the package's, byte for byte; code-review-request-nopreview keeps "Sent back by"
    for name in ("fix-1.en", "fix-1.hu", "fix-request.en", "fix-request.hu"):
        assert (PKG_GOLDEN / f"{name}.md").read_bytes() == (GOLDEN / f"{name}.md").read_bytes()


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_examples_are_the_package_examples_but_for_the_review_name() -> None:
    for example in EXAMPLE_NAMES:
        ex = load_example(example)
        assert ex["kind"] in EXAMPLE_KIND
        assert ex["lang"] in ("en", "hu")


# --- assembly rules ---------------------------------------------------------------


def review_ctx(**overrides) -> ep.ExecContext:
    base = dict(
        kind="pr_review", pr_url="https://github.com/mimukodik/mi-bolt/pull/431", round=1, preview=None,
        head_sha="a" * 40, next_finding=1,
    )
    base.update(overrides)
    return ep.ExecContext(**base)


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_no_request_drops_the_paragraph_and_its_blank_line() -> None:
    body = ep.exec_prompt_body(etexts(), "implement", "en", ep.ExecContext(kind="implement"))
    assert "{{" not in body and "Sent back by" not in body
    assert "\n\n\n" not in body
    assert body.endswith("\n") and not body.endswith("\n\n")


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_request_blocks_are_quoted_with_empty_lines_and_joined_by_a_blank_line() -> None:
    reqs = (ep.Request("Ada", "2026-10-20", "one\n\ntwo"), ep.Request("Bo", "2026-10-21", "three"))
    out = ep.human_request("en", reqs)
    head = ep.ASSEMBLY_TEXT["en"]["request_head"]
    assert out == (
        head.format(name="Ada", date="2026-10-20") + "\n\n> one\n>\n> two\n\n"
        + head.format(name="Bo", date="2026-10-21") + "\n\n> three"
    )
    assert ep.human_request("hu", ()) == ""


@pytest.mark.rule("E19", "E21", "D-12")
@pytest.mark.parametrize("lang,sent,answered", [
    ("en", "Sent back by Ada on 2026-10-20, with the request below. Follow it; where it conflicts with the description, the request wins:",
     "Answered by Ada on 2026-10-20, with the request below. Follow it; where it conflicts with the description, the request wins:"),
    ("hu", "Visszaküldte: Ada, 2026-10-20. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, a kérés az irányadó:",
     "Válaszolt: Ada, 2026-10-20. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, a kérés az irányadó:"),
])
def test_the_request_heading_follows_the_situation(lang: str, sent: str, answered: str) -> None:
    """BER-980 M2: a send-back says "Sent back by", a continuation after pixi-needs-human "Answered by"; the
    default is the send-back, and the read-back recognises both."""
    assert ep.human_request(lang, (ep.Request("Ada", "2026-10-20", "x"),)).splitlines()[0] == sent
    assert ep.human_request(lang, (ep.Request("Ada", "2026-10-20", "x", sent_back=True),)).splitlines()[0] == sent
    assert ep.human_request(lang, (ep.Request("Ada", "2026-10-20", "x", sent_back=False),)).splitlines()[0] == answered
    for flag in (True, False):
        body = ep.exec_prompt_body(etexts(), "implement", lang, ep.ExecContext(
            kind="implement", requests=(ep.Request("Ada", "2026-10-20", "x", sent_back=flag),)))
        assert ep.parse_exec_prompt("implement", body).has_request
        assert ep.parse_exec_prompt("implement", escape_markdown(body)).has_request
    plain = ep.exec_prompt_body(etexts(), "implement", lang, ep.ExecContext(kind="implement"))
    assert not ep.parse_exec_prompt("implement", plain).has_request


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_round_one_gets_the_first_rule_and_later_rounds_the_later_one() -> None:
    first = ep.exec_fill(etexts(), "pr_review", "en", review_ctx(round=1))
    later = ep.exec_fill(etexts(), "pr_review", "en", review_ctx(round=2))
    assert ep.ASSEMBLY_TEXT["en"]["rule_first"] in first and ep.ASSEMBLY_TEXT["en"]["rule_later"] not in first
    assert ep.ASSEMBLY_TEXT["en"]["rule_later"] in later and ep.ASSEMBLY_TEXT["en"]["rule_first"] not in later


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_preview_sentence_or_the_none_sentence() -> None:
    with_preview = ep.exec_fill(etexts(), "fix", "hu", ep.ExecContext(kind="fix", pr_url="u", round=1, preview="https://p"))
    without = ep.exec_fill(etexts(), "fix", "hu", ep.ExecContext(kind="fix", pr_url="u", round=1))
    assert "A preview-n ellenőrizz: https://p;" in with_preview
    assert ep.ASSEMBLY_TEXT["hu"]["verify_none"] in without


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_missing_context_value_raises_value_error() -> None:
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "pr_review", "en", review_ctx(head_sha=None))
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "pr_review", "en", review_ctx(next_finding=None))
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "fix", "en", ep.ExecContext(kind="fix", round=1))
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "fix", "en", ep.ExecContext(kind="fix", pr_url="u"))


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_unknown_kind_or_language_raises() -> None:
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "elaborate", "en", ep.ExecContext(kind="elaborate"))
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "implement", "de", ep.ExecContext(kind="implement"))


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_placeholder_guards() -> None:
    loaded = etexts()
    ctx = ep.ExecContext(kind="implement")
    for broken, why in (
        (loaded.files["execute/implement.en.md"] + "\n{{human_request}}\n", "twice"),
        (loaded.files["execute/implement.en.md"].replace("{{human_request}}", "gone"), "missing"),
        (loaded.files["execute/implement.en.md"] + "\n{{surprise}}\n", "unknown"),
        (loaded.files["execute/implement.en.md"].replace("{{human_request}}\n\n", "{{human_request}} "), "no blank line"),
    ):
        files = dict(loaded.files)
        files["execute/implement.en.md"] = broken
        with pytest.raises(ValueError):
            ep.exec_fill(dataclasses.replace(loaded, files=files), "implement", "en", ctx)


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_a_value_is_never_read_as_a_template() -> None:
    """The reference script would stop on a request that contains ``{{``, or substitute inside it."""
    request = ep.Request("Ada", "2026-10-20", "use {{round}} and {{verify_on}} literally")
    body = ep.exec_fill(etexts(), "fix", "en", ep.ExecContext(kind="fix", pr_url="u", round=7, requests=(request,)))
    assert "> use {{round}} and {{verify_on}} literally" in body
    assert "this is fix 7" in body


# --- recognition ----------------------------------------------------------------


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_exec_heads_are_the_constant_prefixes_and_distinct() -> None:
    heads = eheads()
    assert heads[("pr_review", "en")] == "Review pull request"
    assert heads[("fix", "en")] == "Fix pull request"
    assert heads[("pr_review", "hu")] == "Nézd át ennek az issue-nak a pull requestjét:"
    assert heads[("fix", "hu")] == "Javítsd ennek az issue-nak a pull requestjét:"
    assert heads[("implement", "en")].startswith("Implement this issue: deliver the change its description describes")
    assert heads[("implement", "hu")].startswith("Valósítsd meg ezt az issue-t: a leírásában szereplő változást")
    assert len(heads[("implement", "en")]) == ep.HEAD_CHARS == len(heads[("implement", "hu")])
    assert len(set(heads.values())) == 6
    for a in heads:
        for b in heads:
            if a != b:
                assert not heads[a].startswith(heads[b]), (a, b)


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_exec_heads_distinct_per_kind_and_language() -> None:
    kinds = {(kind, lang): ep.exec_prompt_kind(build(f"{name}"), eheads())
             for name in EXAMPLE_NAMES
             for kind, lang in [(EXAMPLE_KIND[load_example(name)["kind"]], load_example(name)["lang"])]}
    assert sorted(kinds) == sorted((k, lang) for k in ep.EXEC_KINDS for lang in ("en", "hu"))
    assert all(k == key[0] for key, k in kinds.items())


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_lang_markers_and_section_labels_and_patterns_match_the_files() -> None:
    for (kind, lang), head in eheads().items():
        assert head.startswith(ep.LANG_MARKERS[kind][lang]), (kind, lang)
    for (kind, lang), label in ep.SECTION_LABELS.items():
        lines = etexts().files[f"execute/{ep.FILE_STEM[kind]}.{lang}.md"].split("\n")
        placeholder = "{{previous_findings}}" if kind == "pr_review" else "{{findings}}"
        assert lines[lines.index(placeholder) - 1] == label, (kind, lang)
    fragments = {
        "execute/code-review.en.md": ["commit {{head_sha}})", "this is review {{round}}", "numbered on from F{{next_finding}},"],
        "execute/code-review.hu.md": ["(commit: {{head_sha}})", "A review sorszáma: {{round}}.", "F{{next_finding}}-tól tovább számozva"],
        "execute/fix.en.md": ["this is fix {{round}}"],
        "execute/fix.hu.md": ["A javítás sorszáma: {{round}}."],
    }
    for rel, parts in fragments.items():
        for part in parts:
            assert part in etexts().files[rel], (rel, part)
    assert ep.REQUEST_PREFIXES == {"en": ("Sent back by ", "Answered by "), "hu": ("Visszaküldte: ", "Válaszolt: ")}


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_no_prompt_file_has_a_paragraph_that_starts_like_a_request() -> None:
    for rel, text in etexts().files.items():
        lang = "en" if ".en." in rel else "hu"
        assert not any(p.lstrip().startswith(ep.REQUEST_PREFIXES[lang]) for p in re.split(r"\n\s*\n", text)), rel


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
@pytest.mark.parametrize("example", EXAMPLE_NAMES)
def test_every_golden_is_recognised_as_its_own_kind(example: str) -> None:
    kind, _, _ = ctx_from_example(load_example(example))
    body = (GOLDEN / golden_name(example)).read_text(encoding="utf-8")
    assert ep.exec_prompt_kind(body, eheads()) == kind


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_no_stage1_golden_is_an_exec_prompt() -> None:
    goldens = sorted((FIXTURES / "golden").iterdir())
    assert len(goldens) == 10
    for path in goldens:
        assert ep.exec_prompt_kind(path.read_text(encoding="utf-8"), eheads()) is None, path.name


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_no_exec_golden_is_a_stage1_prompt() -> None:
    goldens = sorted(GOLDEN.iterdir())
    assert len(goldens) == 14
    for path in goldens:
        assert prompts.prompt_kind(path.read_text(encoding="utf-8"), stage1_heads()) is None, path.name
    # and the data files themselves
    for rel, text in etexts().files.items():
        assert prompts.prompt_kind(text, stage1_heads()) is None, rel


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_manual_mention_and_other_author_not_recognised() -> None:
    body = (GOLDEN / "code-review-1.en.md").read_text(encoding="utf-8")
    rest = body.partition("\n")[2]
    assert ep.exec_prompt_kind(body, eheads()) == "pr_review"
    assert ep.exec_prompt_kind("hello\n" + rest, eheads()) is None
    assert ep.exec_prompt_kind(rest, eheads()) is None
    assert ep.exec_prompt_kind("Please review pull request https://github.com/mimukodik/mi-bolt/pull/1", eheads()) is None
    assert ep.exec_prompt_kind("", eheads()) is None
    assert ep.exec_prompt_kind("@pixi -rsn=high\n\nSome other request about " + rest[:40], eheads()) is None


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
@pytest.mark.parametrize("example", EXAMPLE_NAMES)
def test_escaped_body_still_recognised(example: str) -> None:
    kind, _, _ = ctx_from_example(load_example(example))
    body = (GOLDEN / golden_name(example)).read_text(encoding="utf-8")
    assert ep.exec_prompt_kind(body.replace("<", "\\<"), eheads()) == kind
    assert ep.exec_prompt_kind(escape_markdown(body), eheads()) == kind


@pytest.mark.rule("E15_UNREADABLE")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("kind", ["pr_review", "fix"])
def test_review_and_fix_need_a_url_after_the_head(kind: str, lang: str) -> None:
    head = eheads()[(kind, lang)]
    url = "https://github.com/mimukodik/mi-bolt/pull/431"
    for linked in (url, f"<{url}>", f"[{url}]({url})"):
        assert ep.exec_prompt_kind(f"@pixi\n\n{head} {linked}. More.", eheads()) == kind
    for bad in (head, f"{head}.", f"{head} the pull request", f"{head}{url}", f"{head} {url[:7]}", f"{head} http://x"):
        assert ep.exec_prompt_kind(f"@pixi\n\n{bad}", eheads()) is None


# --- meta read-back ----------------------------------------------------------------


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
@pytest.mark.parametrize("example", EXAMPLE_NAMES)
@pytest.mark.parametrize("escaped", [False, True])
def test_meta_round_trip_for_every_golden(example: str, escaped: bool) -> None:
    ex = load_example(example)
    kind, lang, _ = ctx_from_example(ex)
    body = (GOLDEN / golden_name(example)).read_text(encoding="utf-8")
    meta = ep.parse_exec_prompt(kind, escape_markdown(body) if escaped else body)
    assert meta.lang == lang
    assert meta.has_request == bool(ex.get("requests"))
    assert meta.pr_url == ex.get("pr_url")
    assert meta.head_sha == ex.get("head_sha")
    assert meta.round == ex.get("round")
    assert meta.next_finding == ex.get("next_finding")
    assert meta.previous_ids == frozenset(f["id"] for f in ex.get("previous_findings", []))
    assert meta.finding_ids == frozenset(f["id"] for f in ex.get("findings", []))


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_the_read_back_follows_the_github_owner_of_the_config() -> None:
    # The prompt read-back does not hard-code the owner: parse_pr_url (GITHUB_OWNER) decides what is valid.
    from mi_issue_forge.exec_logic import parse_pr_url

    other = dataclasses.replace(make_cfg(), github_owner="other-org")
    url = "https://github.com/other-org/mi-bolt/pull/431"
    body = (GOLDEN / "code-review-1.en.md").read_text(encoding="utf-8").replace(
        "https://github.com/mimukodik/mi-bolt/pull/431", url
    )
    assert url in body
    meta = ep.parse_exec_prompt("pr_review", body)
    assert meta.pr_url == url and parse_pr_url(meta.pr_url, other) == ("mi-bolt", 431)
    assert parse_pr_url(meta.pr_url, make_cfg()) is None  # the default owner refuses a foreign URL


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_meta_non_empty_sets_are_covered_by_the_goldens() -> None:
    metas = [ep.parse_exec_prompt(*(ctx_from_example(load_example(n))[0], (GOLDEN / f"{n}.md").read_text(encoding="utf-8")))
             for n in EXAMPLE_NAMES]
    assert any(m.previous_ids for m in metas) and any(m.finding_ids for m in metas)
    assert any(m.has_request for m in metas) and any(not m.has_request for m in metas)


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_meta_reads_the_posted_body_not_the_current_files() -> None:
    """A reworded label falls back to every finding line of the body; a different body is read as posted."""
    ids = frozenset(f["id"] for f in load_example("fix-1.en")["findings"])
    body = (GOLDEN / "fix-1.en.md").read_text(encoding="utf-8")
    assert ep.parse_exec_prompt("fix", body).finding_ids == ids
    assert ep.parse_exec_prompt("fix", body.replace("Findings to resolve:", "Reworded label:")).finding_ids == ids
    more = body.replace("\n\n1. Reproduce", "\n- F9 [blocking] a.py:1 — x — Evidence: y\n\n1. Reproduce")
    assert more != body and ep.parse_exec_prompt("fix", more).finding_ids == ids | {9}


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_request_lines_and_format_lines_are_not_findings() -> None:
    request = ep.Request("Ada", "2026-10-20", "- F5 [blocking] a.py:1 — a quoted line — Evidence: none\nand more")
    ctx = review_ctx(round=2, previous_findings=(), requests=(request,))
    body = ep.exec_prompt_body(etexts(), "pr_review", "en", ctx)
    meta = ep.parse_exec_prompt("pr_review", body)
    assert meta.previous_ids == frozenset() and meta.has_request
    assert meta.next_finding == 1


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_meta_refuses_a_body_of_another_kind() -> None:
    body = (GOLDEN / "fix-1.en.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        ep.parse_exec_prompt("pr_review", body)
    with pytest.raises(ValueError):
        ep.parse_exec_prompt("elaborate", body)


@pytest.mark.rule("E19", "E21", "D-12")
def test_is_sent_back_reads_the_fixed_first_line_for_any_round_count() -> None:
    assert ep.SENT_BACK_LINE.format(extra=2) == "mi-issue-forge: sent back (+2 rounds, once per issue)"
    for extra in (1, 2, 5, 12):
        for lang in ("en", "hu"):
            assert ep.is_sent_back(ep.exec_program_text("SENT_BACK", lang, extra=extra, kind="fix"))
    assert ep.is_sent_back("mi-issue-forge: sent back (\\+2 rounds, once per issue)\nrest")
    assert not ep.is_sent_back("mi-issue-forge: sent back (+x rounds, once per issue)")
    assert not ep.is_sent_back("Note: mi-issue-forge: sent back (+2 rounds, once per issue)")
    assert not ep.is_sent_back("first\nmi-issue-forge: sent back (+2 rounds, once per issue)")
    assert not ep.is_sent_back("")


# --- reply parsers ---------------------------------------------------------------


def reply_body(name: str) -> str:
    doc = json.loads((FIXTURES / f"s2_synthetic_reply_{name}.json").read_text(encoding="utf-8"))
    assert "_synthetic" in doc
    nodes = doc["data"]["agentSession"]["activities"]["nodes"]
    return next(n["content"]["body"] for n in nodes if n["content"]["__typename"] == "AgentActivityResponseContent")


PR = "PR: https://github.com/mimukodik/mi-bolt/pull/431"
PV = "Preview: https://bolt-pr-431.mimukodik.hu"


@pytest.mark.rule("E3")
def test_implement_reply_ok_pr_preview_url_and_none() -> None:
    r = ep.parse_implement_reply(reply_body("implement_pr"))
    assert r == ep.ImplementReply("ok", "https://github.com/mimukodik/mi-bolt/pull/431", "https://bolt-pr-431.mimukodik.hu")
    r = ep.parse_implement_reply("PR: https://github.com/mimukodik/mi-bolt/pull/431\nPreview: None: the repository has no preview")
    assert r.status == "ok" and r.preview is None and r.preview_note == "the repository has no preview"
    # text before and after the block, blank lines between the two lines
    r = ep.parse_implement_reply(f"Summary text.\n\n{PR}\n\n{PV}\n\nThanks.")
    assert r.status == "ok"
    # the URL form is the PR check's business, not the parser's
    assert ep.parse_implement_reply("PR: not-a-url\nPreview: None: x").pr_url == "not-a-url"


@pytest.mark.rule("E5")
def test_implement_reply_needs_human() -> None:
    r = ep.parse_implement_reply(reply_body("implement_needs_human"))
    assert r.status == "ok" and r.needs_human.startswith("the description names two repositories")
    assert r.pr_url is None


@pytest.mark.rule("E15_UNREADABLE")
@pytest.mark.parametrize(
    "body",
    [
        f"{PR}",  # no Preview
        f"{PV}",  # no PR
        f"{PR}\nOne line in between.\n{PV}",  # Preview not on the next line
        f"{PV}\n{PR}",  # wrong order
        f"{PR}\nPreview: soon",  # neither a URL nor None: <why>
        f"{PR}\nPreview: None:",  # no reason
        f"{PR} extra\n{PV}",  # PR value is not one token
        f"{PR}\n{PV}\nNeeds human: both",  # both formats
        "Needs human:",  # no reason
        "Needs human: a\nNeeds human: b",
        "",
        "   \n  ",
        "OK",
    ],
)
def test_implement_reply_unreadable(body: str) -> None:
    assert ep.parse_implement_reply(body).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_two_blocks_are_unreadable_implement() -> None:
    other = "PR: https://github.com/mimukodik/mi-bolt/pull/432\nPreview: None: x"
    assert ep.parse_implement_reply(f"{PR}\n{PV}\n\n{other}").status == "unreadable"
    assert ep.parse_implement_reply(f"{PR}\n{PV}\n{PV}").status == "unreadable"
    assert ep.parse_implement_reply("Needs human: a\n\n" + f"{PR}\n{PV}").status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_two_blocks_are_unreadable_review() -> None:
    body = reply_body("review_changes")
    assert ep.parse_review_reply(body, True, frozenset(), 1).status == "ok"
    assert ep.parse_review_reply(body + "\n\n" + body, True, frozenset(), 1).status == "unreadable"
    assert ep.parse_review_reply(body + "\nBlocked by: None", True, frozenset(), 1).status == "unreadable"
    assert ep.parse_review_reply(body.replace("Verdict:", "Verdict: Approve\nVerdict:", 1), True, frozenset(), 1).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_two_blocks_are_unreadable_fix() -> None:
    body = reply_body("fix")
    assert ep.parse_fix_reply(body, True, frozenset({1}), False).status == "ok"
    assert ep.parse_fix_reply(body + "\n\n" + body, True, frozenset({1}), False).status == "unreadable"
    assert ep.parse_fix_reply(body + "\nCI: red: x", True, frozenset({1}), False).status == "unreadable"
    assert ep.parse_fix_reply(body + "\nNeeds human: x", True, frozenset({1}), False).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_keyword_in_fence_ignored_implement() -> None:
    fenced = f"```\n{PR}\n{PV}\n```\n{PR}\n{PV}"
    assert ep.parse_implement_reply(fenced).status == "ok"
    assert ep.parse_implement_reply(fenced, ignore_fences=False).status == "unreadable"
    assert ep.parse_implement_reply(f"```\n{PR}\n{PV}\n```").status == "unreadable"
    assert ep.parse_implement_reply(f"```text\nNeeds human: no\n```\n{PR}\n{PV}").status == "ok"


@pytest.mark.rule("E15_UNREADABLE")
def test_keyword_in_fence_ignored_review() -> None:
    body = reply_body("review_changes")
    with_example = "Here is what I would write:\n```\nVerdict: Approve\nRisk: HIGH\n```\n" + body
    assert ep.parse_review_reply(with_example, True, frozenset(), 1).status == "ok"
    assert ep.parse_review_reply(with_example, False, frozenset(), 1).status == "unreadable"
    assert ep.parse_review_reply(f"```\n{body}\n```", True, frozenset(), 1).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_keyword_in_fence_ignored_fix() -> None:
    body = reply_body("fix")
    with_example = "```\nFixes:\nCI: red: x\n```\n" + body
    assert ep.parse_fix_reply(with_example, True, frozenset({1}), False).status == "ok"
    assert ep.parse_fix_reply(with_example, False, frozenset({1}), False).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_markdown_bold_is_unreadable() -> None:
    assert ep.parse_implement_reply(f"**PR:** https://x/pull/1\n{PV}").status == "unreadable"
    assert ep.parse_implement_reply(f"{PR}\n**Preview:** https://x").status == "unreadable"
    assert ep.parse_review_reply(reply_body("review_changes").replace("Verdict:", "**Verdict:**"), True, frozenset(), 1).status == "unreadable"
    assert ep.parse_fix_reply(reply_body("fix").replace("CI:", "**CI:**"), True, frozenset({1}), False).status == "unreadable"


@pytest.mark.rule("E15_TRUNCATED")
def test_truncated_suffix() -> None:
    assert ep.parse_implement_reply(reply_body("truncated")).status == "truncated"
    ok = reply_body("implement_pr")
    assert ep.parse_implement_reply(ok + "\n[truncated]").status == "truncated"
    assert ep.parse_review_reply(reply_body("review_changes") + "\n[truncated]", True, frozenset(), 1).status == "truncated"
    assert ep.parse_fix_reply(reply_body("fix") + "\n[truncated]", True, frozenset({1}), False).status == "truncated"
    assert ep.parse_implement_reply(ok + "\n[truncated]\n").status == "truncated"
    assert ep.parse_implement_reply("[truncated] is a word I use").status == "unreadable"


@pytest.mark.rule("E15_WRONG_STEP")
def test_wrong_step_each_direction() -> None:
    impl, review, fix = reply_body("implement_pr"), reply_body("review_changes"), reply_body("fix")
    review_args = (True, frozenset(), 1)
    assert ep.parse_implement_reply(review).status == "wrong_step"
    assert ep.parse_implement_reply(fix).status == "wrong_step"
    assert ep.parse_review_reply(impl, *review_args).status == "wrong_step"
    assert ep.parse_review_reply(fix, *review_args).status == "wrong_step"
    assert ep.parse_review_reply("Needs human: cannot", *review_args).status == "unreadable"
    assert ep.parse_fix_reply(impl, True, frozenset({1}), False).status == "wrong_step"
    assert ep.parse_fix_reply(review, True, frozenset({1}), False).status == "wrong_step"
    assert ep.parse_implement_reply("Verdict: Approve").status == "wrong_step"
    # a shared keyword alone never decides, and a good reply of the own step is not touched by a stray line
    assert ep.parse_implement_reply("Needs human: x\nCI: red").status == "ok"
    assert ep.parse_fix_reply("Needs human: x\nPR: none").status == "ok"
    assert ep.parse_implement_reply("Preview: https://x").status == "unreadable"


REVIEW_HEAD = "Verdict: {v}\nRisk: LOW\nRisk basis:\n- `+ a` (f.py) — small\n"
NEW1 = "- F1 [blocking] f.py:3 — wrong — Evidence: ran it"


def review(v: str = "Changes requested", previous: str = "- None", new: str = NEW1, blocked: str = "Blocked by: None") -> str:
    return REVIEW_HEAD.format(v=v) + f"Previous findings:\n{previous}\nNew findings:\n{new}\n{blocked}"


def parse_review(body: str, prev: frozenset[int] = frozenset(), nxt: int = 1) -> ep.ReviewReply:
    return ep.parse_review_reply(body, True, prev, nxt)


@pytest.mark.rule("E15_UNREADABLE")
def test_review_grammar_order() -> None:
    r = parse_review(reply_body("review_changes"))
    assert r.status == "ok" and r.verdict == "Changes requested" and r.risk == "LOW"
    assert r.risk_basis == ("- `+ width: 100%;` (frontend/src/cart/CartButton.tsx) — a style change in one component",)
    assert [f.id for f in r.new_findings] == [1, 2] and r.blocked_by == "None"
    approve = parse_review(reply_body("review_approve"), frozenset({1}), 3)
    assert approve.status == "ok" and approve.verdict == "Approve" and approve.previous[0] == ep.PreviousResult(
        1, "Resolved", "rechecked at 360 px on the preview; the label wraps"
    )
    good = review()
    assert parse_review(good).status == "ok"
    lines = good.split("\n")
    # swap Risk and Risk basis, drop a line, put the sections in another order
    swapped = "\n".join([lines[0], lines[2], lines[1], *lines[3:]])
    assert parse_review(swapped).status == "unreadable"
    for drop in range(len(lines)):
        assert parse_review("\n".join(lines[:drop] + lines[drop + 1 :])).status == "unreadable", lines[drop]
    reorder = good.replace("Previous findings:\n- None\nNew findings:\n" + NEW1, "New findings:\n" + NEW1 + "\nPrevious findings:\n- None")
    assert parse_review(reorder).status == "unreadable"
    assert parse_review("Some summary.\n\nMore text.\n\n" + good + "\n\nThat is all.").status == "ok"


@pytest.mark.rule("E15_UNREADABLE")
@pytest.mark.parametrize(
    "mutate",
    [
        lambda s: s.replace("Verdict: Changes requested", "Verdict: Maybe"),
        lambda s: s.replace("Risk: LOW", "Risk: MEDIUM"),
        lambda s: s.replace("Risk basis:\n- `+ a` (f.py) — small\n", "Risk basis:\n"),
        lambda s: s.replace("- `+ a` (f.py) — small", "`+ a` (f.py) — small"),
        lambda s: s.replace("Blocked by: None", "Blocked by:"),
        lambda s: s.replace(" — Evidence: ran it", " - Evidence: ran it"),
        lambda s: s.replace(" — wrong — ", " - wrong - "),
        lambda s: s.replace("[blocking]", "[major]"),
        lambda s: s.replace("- F1 [blocking] f.py:3", "- F1 [blocking]"),
        lambda s: s.replace("Previous findings:\n- None", "Previous findings:\nNone"),
    ],
)
def test_review_format_violations_are_unreadable(mutate) -> None:
    assert parse_review(mutate(review())).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_1_previous_ids_exact() -> None:
    prev = "- F1: Resolved — saw it\n- F2: Open — still there"
    body = review(previous=prev, new="- None")
    assert parse_review(body, frozenset({1, 2})).status == "ok"
    assert parse_review(body, frozenset({1})).status == "unreadable"  # an id the program did not pass
    assert parse_review(body, frozenset({1, 2, 3})).status == "unreadable"  # a passed finding is missing
    assert parse_review(review(previous="- None", new="- None", v="Approve"), frozenset({1})).status == "unreadable"
    assert parse_review(review(previous=prev + "\n- F2: Open — twice", new="- None"), frozenset({1, 2})).status == "unreadable"
    assert parse_review(review(previous="- F1: Resolved — a", new=NEW1.replace("F1", "F2")), frozenset(), 2).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_2_numbering_from_next_finding() -> None:
    two = "- F4 [blocking] a.py — x — Evidence: y\n- F5 [non-blocking] - — z — Evidence: w"
    assert parse_review(review(new=two), frozenset(), 4).status == "ok"
    assert parse_review(review(new=two), frozenset(), 3).status == "unreadable"
    gap = "- F4 [blocking] a.py — x — Evidence: y\n- F6 [non-blocking] - — z — Evidence: w"
    assert parse_review(review(new=gap), frozenset(), 4).status == "unreadable"
    swapped = "- F5 [blocking] a.py — x — Evidence: y\n- F4 [non-blocking] - — z — Evidence: w"
    assert parse_review(review(new=swapped), frozenset(), 4).status == "unreadable"
    assert parse_review(review(), frozenset(), 2).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_3_approve_with_blocking_is_unreadable() -> None:
    assert parse_review(review(v="Approve", new=NEW1)).status == "unreadable"
    open_prev = "- F1: Open — still broken"
    assert parse_review(review(v="Approve", previous=open_prev, new="- None"), frozenset({1})).status == "unreadable"
    ok = review(v="Approve", new="- F1 [non-blocking] - — nit — Evidence: seen")
    assert parse_review(ok).status == "ok"
    assert parse_review(review(v="Approve", new="- None")).status == "ok"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_4_changes_requested_needs_one() -> None:
    assert parse_review(review(v="Changes requested", new="- None")).status == "unreadable"
    assert parse_review(review(v="Changes requested", new="- F1 [non-blocking] - — nit — Evidence: seen")).status == "unreadable"
    open_prev = "- F1: Open — still broken"
    assert parse_review(review(previous=open_prev, new="- None"), frozenset({1})).status == "ok"
    assert parse_review(review(previous="- F1: Resolved — fine", new="- None"), frozenset({1})).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_5_non_blocking_new_finding_in_a_later_review_is_allowed() -> None:
    body = review(v="Approve", previous="- F1: Resolved — ok", new="- F3 [non-blocking] a.py:9 — nit — Evidence: read")
    r = parse_review(body, frozenset({1}), 3)
    assert r.status == "ok" and r.new_findings[0].severity == "non-blocking"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_6_blocked_by_is_required_and_not_checked() -> None:
    assert parse_review(review(blocked="Blocked by: anything at all")).status == "ok"
    no_blocked = review().rsplit("\n", 1)[0]
    assert parse_review(no_blocked).status == "unreadable"
    assert parse_review(review(v="Needs human", new="- None", blocked="Blocked by: the app does not start")).status == "ok"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_location_forms() -> None:
    for loc in ("src/a.ts:42", "src/a.ts", "-", "a:b.ts:7"):
        r = parse_review(review(new=f"- F1 [blocking] {loc} — wrong — Evidence: ran it"))
        assert r.status == "ok" and r.new_findings[0].location == loc, loc


@pytest.mark.rule("E15_UNREADABLE")
def test_review_em_dash_split() -> None:
    new = "- F1 [blocking] a.py:1 — first — second — Evidence: ran it — Evidence: and again"
    f = parse_review(review(new=new)).new_findings[0]
    assert f.location == "a.py:1"
    assert f.text == "first — second — Evidence: ran it"  # starts after the first dash after the location
    assert f.evidence == "and again"  # and ends before the last " — Evidence: "
    assert ep.finding_line(f) == "- F1 [blocking] a.py:1 — first — second — Evidence: ran it — Evidence: and again"
    assert parse_review(review(new="- F1 [blocking] a.py:1 — no evidence here")).status == "unreadable"


@pytest.mark.rule("MF-4")
def test_review_risk_basis_lines_are_kept_raw() -> None:
    body = REVIEW_HEAD.format(v="Approve").replace("- `+ a` (f.py) — small", "- `+ a` (f.py) — small\n- plain line") + (
        "Previous findings:\n- None\nNew findings:\n- None\nBlocked by: None"
    )
    assert parse_review(body).risk_basis == ("- `+ a` (f.py) — small", "- plain line")


def fix_body(lines: str = "- F1: Fixed — done", request: str = "", ci: str = "CI: green", preview: str = PV) -> str:
    return f"Fixes:\n{lines}\n{request}{ci}\n{preview}"


def parse_fix(body: str, ids=frozenset({1}), has_request: bool = False) -> ep.FixReply:
    return ep.parse_fix_reply(body, True, ids, has_request)


@pytest.mark.rule("E15_UNREADABLE")
def test_fix_ids_exact() -> None:
    r = parse_fix(reply_body("fix"))
    assert r.status == "ok" and r.fixes == (ep.FixResult(1, "Fixed", "the button wraps its label below 400 px (CartButton.tsx:42)"),)
    assert r.ci == "green" and r.preview == "https://bolt-pr-431.mimukodik.hu" and r.request is None
    two = "- F2: Not fixed — it is not a bug\n- F1: Fixed — done"
    assert parse_fix(fix_body(two), frozenset({1, 2})).status == "ok"  # order is free; Not fixed is not an error
    assert parse_fix(fix_body(), frozenset({1, 2})).status == "unreadable"  # a finding is missing
    assert parse_fix(fix_body(two), frozenset({1})).status == "unreadable"  # an extra one
    assert parse_fix(fix_body("- F1: Fixed — a\n- F1: Fixed — b")).status == "unreadable"
    assert parse_fix(fix_body("- F1: Done — a")).status == "unreadable"
    assert parse_fix(fix_body("", ci="CI: green"), frozenset()).status == "ok"  # nothing was passed on (E21)
    assert parse_fix(fix_body("- F1: Fixed — a\nstray line")).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_fix_request_line_required_iff_request() -> None:
    request = "- Request: Fixed — kept the old label\n"
    assert parse_fix(fix_body(request=request), has_request=True).status == "ok"
    assert parse_fix(fix_body(request=request), has_request=True).request == ep.FixResult(0, "Fixed", "kept the old label")
    assert parse_fix(fix_body(), has_request=True).status == "unreadable"
    assert parse_fix(fix_body(request=request), has_request=False).status == "unreadable"
    both = request + "- Request: Not fixed — twice\n"
    assert parse_fix(fix_body(request=both), has_request=True).status == "unreadable"
    assert parse_fix(fix_body("", request=request), frozenset(), True).status == "ok"
    assert parse_fix(fix_body("", request=request.replace("Fixed", "Not fixed", 1)), frozenset(), True).request.status == "Not fixed"


@pytest.mark.rule("E15_UNREADABLE")
def test_fix_ci_and_preview_forms() -> None:
    assert parse_fix(fix_body(ci="CI: red: the e2e job")).ci == "red: the e2e job"
    assert parse_fix(fix_body(preview="Preview: None: no preview here")).preview_note == "no preview here"
    for bad in ("CI: yellow", "CI: red", "CI:", "CI green"):
        assert parse_fix(fix_body(ci=bad)).status == "unreadable", bad
    assert parse_fix(fix_body(preview="Preview: soon")).status == "unreadable"
    assert parse_fix(f"Fixes:\n- F1: Fixed — a\n{PV}\nCI: green").status == "unreadable"  # order
    assert parse_fix("Fixes:\n- F1: Fixed — a\nCI: green").status == "unreadable"
    assert parse_fix("Fixes: yes\n- F1: Fixed — a\nCI: green\n" + PV).status == "unreadable"


@pytest.mark.rule("E5")
def test_fix_needs_human() -> None:
    r = parse_fix("Needs human: the preview cannot be deployed")
    assert r.status == "ok" and r.needs_human == "the preview cannot be deployed" and r.fixes == ()
    assert parse_fix("Needs human: a\n" + fix_body()).status == "unreadable"
    assert parse_fix("Needs human:").status == "unreadable"


@pytest.mark.rule("E3", "E13", "E9")
def test_synthetic_reply_fixtures_parse() -> None:
    assert ep.parse_implement_reply(reply_body("implement_pr")).status == "ok"
    assert ep.parse_implement_reply(reply_body("implement_needs_human")).status == "ok"
    assert parse_review(reply_body("review_changes")).status == "ok"
    assert parse_review(reply_body("review_approve"), frozenset({1}), 3).status == "ok"
    assert parse_fix(reply_body("fix")).status == "ok"
    assert ep.parse_implement_reply(reply_body("truncated")).status == "truncated"
    # each reply is checked against its own prompt's values, so the other prompt's values fail it
    assert parse_review(reply_body("review_approve"), frozenset(), 1).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_replies_are_checked_against_the_values_read_back_from_their_prompt() -> None:
    """End to end for one round: build the prompt, read its meta back, parse the reply with it."""
    prompt = ep.exec_prompt_body(
        etexts(), "pr_review", "en",
        review_ctx(
            round=2, next_finding=3, preview="https://bolt-pr-431.mimukodik.hu",
            previous_findings=(ep.PrevFinding(ep.Finding(1, "blocking", "a.py:1", "x", "y"), "Fixed", "done"),),
        ),
    )
    meta = ep.parse_exec_prompt("pr_review", prompt)
    assert (meta.previous_ids, meta.next_finding) == (frozenset({1}), 3)
    assert ep.parse_review_reply(reply_body("review_approve"), True, meta.previous_ids, meta.next_finding).status == "ok"
    fix_prompt = ep.exec_prompt_body(
        etexts(), "fix", "hu",
        ep.ExecContext(kind="fix", pr_url="https://github.com/mimukodik/mi-bolt/pull/431", round=1,
                       findings=(ep.Finding(1, "blocking", "a.py:1", "x", "y"),)),
    )
    fmeta = ep.parse_exec_prompt("fix", fix_prompt)
    assert ep.parse_fix_reply(reply_body("fix"), True, fmeta.finding_ids, fmeta.has_request).status == "ok"


# --- program texts -----------------------------------------------------------------


def fields(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


@pytest.mark.no_rule("comment texts: language parity and no @-mention of Pixi (text rules)")
def test_exec_texts_never_mention_pixi_with_at_and_start_with_the_program_name() -> None:
    for lang, table in ep.EXEC_TEXTS.items():
        for code, text in table.items():
            assert text.startswith("mi-issue-forge:"), (lang, code)
            assert not re.search(r"@\s*pixi", text, re.IGNORECASE), (lang, code)
            assert "Plan app" not in text, (lang, code)


EXEC_CODES = {
    "E1_TYPE_LABEL", "E2_RESEARCH", "E4_PR_CHECK", "E4_NO_PR", "E24_PR_NOT_OPEN", "E19_MANUAL_ONLY",
    "E21_MANUAL_ONLY", "E15_THIRD_ERROR", "E15_RUN_LIMIT", "E15_TOO_MANY_ACTIVITIES", "E15_PIXI_MOVED",
    "E15_QUESTION", "E15_STOPPED", "E15_TRUNCATED", "E15_UNREADABLE", "E15_WRONG_STEP",
    "E10_ROUNDS_SEND_BACK_LEFT", "E11_MANUAL_ONLY", "SENT_BACK", "E8_NOT_MERGED", "E7_MERGED",
    "E25_GITHUB_UNREADABLE", "E25_GITHUB_UNAVAILABLE", "E25_GITHUB_UNREADABLE_GATE",
    # BER-980 E19 redesign (S0): the comments of the stops that ask a person for a new comment
    "E5_NEEDS_HUMAN", "E12_NEEDS_HUMAN", "E19_NEEDS_COMMENT", "E21_NEEDS_COMMENT", "E21_HEAD_MOVED",
    "E23_MANUAL_ONLY_BACK", "E26_PIXI_IN_PR", "E6_SWAP_NEEDS_COMMENT", "E6_SWAP_CHECK_FAILED",
}
PARTS = {
    "en": ("What happened:", "What I did:", "What you can do:"),
    "hu": ("Mi történt:", "Mit tettem:", "Mit tehetsz:"),
}
HAND_OVERS = EXEC_CODES - {"SENT_BACK", "E7_MERGED"}  # every comment that hands the issue to a person


def render(code: str, lang: str, **override: object) -> str:
    template = ep.EXEC_TEXTS[lang][code]
    params = {name: "merged" if name == "state" else "fix" if name in ("step", "kind") else "x" for name in fields(template)}
    return ep.exec_program_text(code, lang, **{**params, **override})


@pytest.mark.no_rule("comment texts: language parity and no @-mention of Pixi (text rules)")
def test_exec_texts_exist_for_both_languages_with_the_same_parameters() -> None:
    assert set(ep.EXEC_TEXTS["en"]) == set(ep.EXEC_TEXTS["hu"]) == EXEC_CODES
    for code in ep.EXEC_TEXTS["en"]:
        assert fields(ep.EXEC_TEXTS["en"][code]) == fields(ep.EXEC_TEXTS["hu"][code]), code
    for lang in ("en", "hu"):
        for code in ep.EXEC_TEXTS[lang]:
            text = render(code, lang)
            assert "{" not in text and text.startswith("mi-issue-forge:"), (lang, code)


@pytest.mark.rule("D-16", "E10", "E15")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_every_hand_over_has_the_three_part_form_and_no_mention(lang: str) -> None:
    """BER-980 M1: what happened, what the program did, what you can do; no text asks Pixi (no ``@``)."""
    for code in HAND_OVERS:
        text = render(code, lang)
        assert text.startswith("mi-issue-forge:") and "@" not in text, (lang, code)
        blocks = text.split("\n\n")
        assert len(blocks) == 4, (lang, code)
        assert blocks[1].startswith(PARTS[lang][0]), (lang, code)
        assert blocks[2].startswith(PARTS[lang][1]), (lang, code)
        assert blocks[3].startswith(PARTS[lang][2] + "\n- "), (lang, code)


@pytest.mark.rule("E4", "E4_PR_CHECK", "D-16")
def test_the_agreed_e4_example_renders_exactly() -> None:
    text = ep.exec_program_text(
        "E4_PR_CHECK", "en", pr="mi-bolt#431", failed="is still a draft (check: not draft)", fix="mark it ready",
        next=ep.NEXT_TEXT["en"]["review"], tries="1",
    )
    assert text == (
        "mi-issue-forge: the pull request in Pixi's reply did not pass the check.\n"
        "\n"
        "What happened: pull request mi-bolt#431 is still a draft (check: not draft). Pixi's tries so far: 1.\n"
        "\n"
        "What I did: I did not start the review; the issue is now pixi-needs-human.\n"
        "\n"
        "What you can do:\n"
        "- fix the pull request (mark it ready), then remove pixi-needs-human: the review starts next round;\n"
        "- or remove pixi-execute to stop execution."
    )


@pytest.mark.rule("E19_MANUAL_ONLY", "E21_MANUAL_ONLY")
def test_first_lines_are_recognised_back_to_their_code() -> None:
    """The program reads its own comments back by their first line (placeholders there are wildcards)."""
    assert "@" not in "".join(ep.EXEC_FIRST_LINES["en"].values())
    unique = {code: set() for code in EXEC_CODES}
    for lang in ("en", "hu"):
        for code in EXEC_CODES:
            for body in (render(code, lang), escape_markdown(render(code, lang))):
                want = "E19_MANUAL_ONLY" if code == "E21_MANUAL_ONLY" else code
                assert ep.exec_comment_code(body) == want, (lang, code)
            unique[code].add(ep.EXEC_FIRST_LINES[lang][code])
    lines = {ep.EXEC_FIRST_LINES[lang][c] for lang in ("en", "hu") for c in EXEC_CODES if c != "E21_MANUAL_ONLY"}
    # one per code and language; the shared MANUAL_ONLY counted once, and SENT_BACK's first line is English in both
    assert len(lines) == 2 * (len(EXEC_CODES) - 1) - 1
    for other in ("hello", "", "mi-issue-forge: something else", "@pixi\n\nReview pull request x"):
        assert ep.exec_comment_code(other) is None
    # Stage 1's own comments are not stage 2 codes
    assert ep.exec_comment_code(prompts.program_text("R11_THIRD_ERROR", "en", runs="3")) is None


@pytest.mark.rule("E4", "D-16")
def test_the_github_and_e4_building_blocks_cover_every_case() -> None:
    causes = {"repo_not_visible", "gone", "invalid", "refused", "network", "server", "auth", "forbidden", "timeout", "rate_limit", "not_found", "no_client"}
    for lang in ("en", "hu"):
        assert set(ep.GITHUB_CAUSES[lang]) == causes
        assert set(ep.GITHUB_READS[lang]) == {"pull", "repo", "pull_files", "workflow_runs", "user"}
    assert ep.GITHUB_READS["en"]["workflow_runs"] == "the GitHub Actions runs"
    assert ep.GITHUB_READS["hu"]["workflow_runs"] == "a GitHub Actions-futásokat"
    for lang in ("en", "hu"):
        assert set(ep.PR_CHECK_TEXT[lang]) == {
            "url", "not_found", "no_pr", "not_open", "draft", "base", "base_unknown", "head_ref",
        }
        for code, (what, check, fix) in ep.PR_CHECK_TEXT[lang].items():
            assert what and (bool(check) == bool(fix)), (lang, code)
    assert set(ep.NEXT_TEXT["en"]) == set(ep.NEXT_TEXT["hu"]) == {"review", "continue"}
    assert fields(ep.PR_CHECK_TEXT["en"]["base"][0]) == fields(ep.PR_CHECK_TEXT["hu"]["base"][0]) == {"base", "default"}
    assert fields(ep.PR_CHECK_TEXT["en"]["head_ref"][0]) == fields(ep.PR_CHECK_TEXT["hu"]["head_ref"][0]) == {"head", "identifier"}


@pytest.mark.rule("E24", "E4", "E4_NO_PR", "D-16")
def test_exec_program_text_shows_the_localized_words() -> None:
    assert "already merged, so I did not post the review prompt" in ep.exec_program_text(
        "E24_PR_NOT_OPEN", "en", state="merged", step="review", pr="mi-bolt#431")
    assert "a pull request már lezárva, ezért nem írtam ki a(z) javító promptot." in ep.exec_program_text(
        "E24_PR_NOT_OPEN", "hu", state="closed", step="fix", pr="mi-bolt#431")
    assert "a(z) merge-ellenőrző lépést" in ep.exec_program_text("E4_NO_PR", "hu", failed="x", step="merge check")
    assert "did not start the merge check step" in ep.exec_program_text("E4_NO_PR", "en", failed="x", step="merge check")
    hu = ep.exec_program_text("SENT_BACK", "hu", extra=2, kind="implement")
    assert hu.splitlines()[0] == ep.SENT_BACK_LINE.format(extra=2) and "megvalósító" in hu.splitlines()[1]


@pytest.mark.rule("E10", "E11", "D-16")
def test_multi_line_texts_keep_the_docs_layout() -> None:
    text = ep.exec_program_text(
        "E10_ROUNDS_SEND_BACK_LEFT", "en", pr="mi-bolt#431", rounds=3,
        findings="- F4 [blocking] a.py:1 — x — Evidence: y", extra=2,
    )
    assert text == (
        "mi-issue-forge: the fix rounds are used up.\n"
        "\n"
        "What happened: after 3 fix rounds, pull request mi-bolt#431 still has open blocking findings:\n"
        "- F4 [blocking] a.py:1 — x — Evidence: y\n"
        "\n"
        "What I did: I did not start another fix; the issue is now pixi-needs-human.\n"
        "\n"
        "What you can do:\n"
        "- send it back once (+2 rounds, once per issue): comment what you want, then remove pixi-needs-human; the next prompt carries your comment;\n"
        "- or take the pull request further by hand, and remove pixi-execute;\n"
        "- or remove pixi-execute to stop execution."
    )
    text = ep.exec_program_text("E11_MANUAL_ONLY", "en", pr="mi-bolt#431", findings="- F4 [blocking] a.py:1 — x — Evidence: y")
    assert text.splitlines()[0].endswith("execution has stopped for good.") and "- F4 [blocking]" in text
    assert text.splitlines()[-1].endswith("and remove pixi-execute.")
    assert ep.exec_program_text("SENT_BACK", "en", extra=2, kind="fix") == (
        "mi-issue-forge: sent back (+2 rounds, once per issue)\n"
        "The next fix prompt carries the request; after these rounds there is no further send-back."
    )


@pytest.mark.rule("E25", "E25_GITHUB_UNREADABLE", "E25_GITHUB_UNREADABLE_GATE", "D-16")
def test_the_github_texts_carry_the_answer_the_cause_and_the_fix() -> None:
    cause, fix = (t.format(repo="mi-bolt") for t in ep.GITHUB_CAUSES["en"]["repo_not_visible"])
    text = ep.exec_program_text(
        "E25_GITHUB_UNREADABLE", "en", pr="mi-bolt#431", what=ep.GITHUB_READS["en"]["pull"],
        answer="HTTP 404: Not Found", cause=cause, fix=fix,
    )
    assert "GitHub answered HTTP 404: Not Found when I read the pull request for pull request mi-bolt#431." in text
    assert "Likely cause: the token cannot see the repository mi-bolt." in text
    assert "- give the GitHub token (GH_PAT_AGENT_REPOS) read access to mi-bolt, then remove pixi-needs-human" in text
    gate = ep.exec_program_text("E25_GITHUB_UNREADABLE_GATE", "hu", pr="mi-bolt#431", answer="HTTP 410: Gone", cause="c", fix="f")
    assert gate.startswith("mi-issue-forge: a GitHub nem ad választ erre a pull requestre, ezért nem látom, merge-elték-e.")
    assert "pixi-awaiting-merge marad" in gate


@pytest.mark.rule("E8", "D-4")
def test_the_shadow_comment_has_one_source_and_it_is_not_here() -> None:
    """The merge-jelzes comment is formatted by merge_gate.shadow_comment only (tested byte for byte there)."""
    assert not [code for code in ep.EXEC_TEXTS["en"] if "SHADOW" in code]


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_module_is_pure() -> None:
    import ast
    from pathlib import Path

    tree = ast.parse(Path(ep.__file__).read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
    }
    assert imported <= {"__future__", "hashlib", "re", "collections.abc", "dataclasses", "pathlib", "typing", "mi_issue_forge.prompts"}


# --- S0 skeleton tests (BER-980): this slice deletes or rewrites them when it fills the skeleton in ---



@pytest.mark.no_rule("S0 skeleton: the new dataclass fields default to nothing")
def test_the_new_prompt_and_reply_fields_default_to_none() -> None:
    import mi_issue_forge.exec_prompts as xp
    import dataclasses
    ctx = xp.ExecContext(kind="implement")
    assert (ctx.fix_first, ctx.stopped) == (None, None)
    meta = xp.PromptMeta(None, None, None, "en", None, frozenset(), frozenset(), False)
    assert (meta.fix_first, meta.stopped) == (None, None)
    for reply in (xp.ImplementReply("ok"), xp.FixReply("ok")):
        assert (reply.needs_human_pr_url, reply.problem) == (None, None)
    assert xp.ReviewReply("ok").problem is None
    assert xp.fix_first_text("draft_base", "implement", "en", pr="x") == ""
    assert xp.FixFirst(2, 3, "format", "text").try_no == 2 and xp.StopLine("fix", "why", "pixi").source == "pixi"
    assert xp.ReplyProblem("truncated", {}).code == "truncated"
    # the skeleton changes no prompt: a context with the new fields renders as one without
    plain = xp.exec_prompt_body(xp_texts(), "implement", "en", ctx)
    carried = dataclasses.replace(ctx, fix_first=xp.FixFirst(2, 3, "format", "x"), stopped=xp.StopLine("fix", "y", "pixi"))
    assert xp.exec_prompt_body(xp_texts(), "implement", "en", carried) == plain


def xp_texts():
    from _mi_issue_forge_exec_fakes import exec_texts

    return exec_texts()
