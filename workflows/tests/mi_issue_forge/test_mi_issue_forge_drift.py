"""BER-985 D-71: the code-changes check of E1 (``drift.py``): reading the references of a description, searching the
quotes on the files as they are now, the outcome of each reference, the paragraph in both languages.

The description is an excerpt of a real one (``fixtures/s2_linear_MIM-474_description.json``): the Context bullets and every
section that holds references, with the signed upload links left out. The exact text of the paragraph, against the example paragraphs the spec draft holds, is
tested next to the goldens (``test_mi_issue_forge_exec_prompts.py``).
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
from _mi_issue_forge_fakes import FIXTURES

import mi_issue_forge.drift as drift
from mi_issue_forge.drift import FileState, Outcome, Ref, Report

pytestmark = pytest.mark.rule("D-71")

SHA = "02570dca"
DESCRIPTION = json.loads((FIXTURES / "s2_linear_MIM-474_description.json").read_text(encoding="utf-8"))["description"]


def refs_of(text: str) -> list[Ref]:
    return drift.parse_refs(text)


def one(text: str) -> Ref:
    (ref,) = refs_of(text)
    return ref


def file_of(*lines: str, changed: bool | None = True, **kw) -> FileState:
    return FileState("a.ts", changed, text="\n".join(lines), **kw)


# --- reading the description -------------------------------------------------------------------------------------


def test_parse_context_reads_star_bullets_in_both_languages() -> None:
    assert drift.parse_context(DESCRIPTION) == ("mimukodik/agent-native", SHA)
    hu = "## Háttér\n\n- Repó: mimukodik/agent-native\n- Kód olvasva: 02570dca\n"
    assert drift.parse_context(hu) == ("mimukodik/agent-native", SHA)
    assert drift.parse_context("* Repository: a/b\n* Code read at: Unverified") == ("a/b", None)
    assert drift.parse_context("no bullets here") == (None, None)


def test_parse_refs_real_description_forms() -> None:
    refs = refs_of(DESCRIPTION)
    by = {(r.path, r.lines_text): r for r in refs}
    # a path in backticks, the @ outside
    plain = by[("templates/plan/app/pages/PlansPage.tsx", "6941")]
    assert plain.quotes == ("pointer-events-none absolute left-3 top-3 z-10 flex items-center gap-1.5",)
    assert plain.lines == ((6941, 6941),) and not plain.inherited and plain.sha == SHA
    # no path: the previous reference's; two quotes joined with " / "
    inherited = by[("templates/plan/e2e/vitest-plan-app.ts", "244-261")]
    assert inherited.inherited and inherited.quotes == ("hosted: true", 'PLAN_LOCAL_MODE: "0"')
    assert inherited.lines == ((244, 261),)
    # a list of lines, five quotes
    listed = by[(".github/workflows/ci.yml", "76,167,411,723,931")]
    assert listed.lines == ((76, 76), (167, 167), (411, 411), (723, 723), (931, 931))
    assert listed.quotes[0] == "name: Lint & format" and len(listed.quotes) == 5
    # inside parentheses
    assert by[("templates/plan/app/components/plan/read/ReadEditToggle.tsx", "11-12")].quotes == (
        'get("mode") === "edit" ? "edit" : "read"',
    )
    # no quote right after the SHA: a reference with nothing to search for
    assert by[("templates/plan/app/components/plan/read/PlanStaticReadView.tsx", "484-538")].quotes == ()
    # ``:7064`` without ``@ sha`` is no reference, but the same lines with it are (7064 appears once with a quote)
    assert [r.lines_text for r in refs if r.path.endswith("PlansPage.tsx")].count("7064") == 1
    assert len(refs) == 28 and len({(r.path, r.lines_text, r.quotes) for r in refs}) == 28


def test_parse_refs_without_sha_is_no_reference_and_a_path_less_one_before_any_path_is_skipped() -> None:
    assert refs_of("`:7064` gates Send to agent with `bundle` and a/b.ts:3 alone") == []
    assert refs_of("first `:12-13` @ 02570dca `x` then `a/b.ts:3` @ 02570dca `y`") == [
        Ref("a/b.ts", ((3, 3),), "3", SHA, ("y",), False)
    ]


def test_a_path_less_reference_takes_the_path_of_the_one_before_it_even_when_that_was_path_less_too() -> None:
    refs = refs_of("`a/b.ts:3` @ 02570dca `x`; `:10-12` @ 02570dca `y`; `:20` @ 02570dca `z`")
    assert [(r.path, r.lines_text, r.inherited) for r in refs] == [
        ("a/b.ts", "3", False), ("a/b.ts", "10-12", True), ("a/b.ts", "20", True),
    ]


def test_parse_refs_two_sha_form() -> None:
    text = (
        "`src/a.ts:10` @ 1111111 `old line` -> `src/a.ts:42` @ 02570dca `old line`\n"
        "`src/a.ts:10` @ 1111111 `old line` → src/a.ts:42 @ 02570dca `old line`"
    )
    refs = refs_of(text)
    assert [(r.lines_text, r.sha, r.quotes) for r in refs] == [
        ("10", "1111111", ("old line",)),
        ("42", SHA, ("old line",)),
    ]  # the second line repeats both, so they are listed once
    out = drift.check(refs, SHA, {"src/a.ts": FileState("src/a.ts", True, text="\n" * 41 + "old line")}, 30)
    assert [(o.kind, o.why) for o in out] == [("not_checked", "older_commit"), ("same", None)]


def test_a_quote_never_takes_the_path_of_the_next_reference() -> None:
    refs = refs_of("`a/b.ts:3` @ 02570dca `q1` `c/d.ts:9` @ 02570dca `q2`")
    assert [(r.path, r.quotes) for r in refs] == [("a/b.ts", ("q1",)), ("c/d.ts", ("q2",))]


def test_same_commit_is_a_prefix_either_way() -> None:
    assert drift.same_commit("02570dca", "02570dcad9f7e2d5") and drift.same_commit("02570dcad9", "02570dca")
    assert not drift.same_commit("02570dca", "02570dcb")


# --- searching ---------------------------------------------------------------------------------------------------


def outcome(ref_text: str, state: FileState, max_files: int = 30) -> Outcome:
    refs = refs_of(ref_text)
    (out,) = drift.check(refs, SHA, {refs[0].path: state}, max_files)
    return out


REF = "`a.ts:3-4` @ 02570dca `needle`"


def test_match_same_moved_wrong_line_not_found() -> None:
    inside = file_of("", "", "needle here", "")
    assert outcome(REF, inside, ).kind == "same"
    shifted = FileState("a.ts", True, text="\n".join([""] * 11 + ["a needle", "", "x needle"]))
    moved = outcome(REF, shifted)
    assert (moved.kind, moved.line, moved.also) == ("moved", 12, (14,))  # the nearest hit first, the other as "also"
    unchanged = FileState("a.ts", False, text="\n".join([""] * 8 + ["needle"]))
    wrong = outcome(REF, unchanged)
    assert (wrong.kind, wrong.line) == ("wrong_line", 9)  # 3/7: an unchanged file's wrong number is reported as such
    gone = outcome(REF, FileState("a.ts", True, text="nothing\nhere"))
    assert (gone.kind, gone.quote) == ("not_found", None)
    unknown = outcome(REF, FileState("a.ts", None, text="\n".join([""] * 8 + ["needle"])))
    assert unknown.kind == "moved"  # a cut-short compare reads the file as changed


def test_the_hit_nearest_to_the_cited_line_is_the_one_reported() -> None:
    state = FileState("a.ts", True, text="\n".join(["needle"] + [""] * 8 + ["", "needle"] + [""] * 8 + ["needle"]))
    # hits at 1, 11 and 20; the reference cites line 10: the hit at 11 is the nearest, the other two are listed after it
    found = outcome("`a.ts:10` @ 02570dca `needle`", state)
    assert (found.kind, found.line) == ("moved", 11) and set(found.also) == {1, 20} and len(found.also) == 2


def test_match_squashes_whitespace_and_takes_a_quote_per_line() -> None:
    state = FileState("a.ts", False, text="  foo\t\t  bar   baz  \nfoo\nbar baz")
    assert outcome("`a.ts:1` @ 02570dca `foo bar baz`", state).kind == "same"
    # a quote does not run over two lines
    assert outcome("`a.ts:1` @ 02570dca `foo bar baz qux`", state).kind == "not_found"


def test_match_elided_quote_and_line_list() -> None:
    state = FileState("a.ts", False, text="\n".join(["x"] * 9 + ["const a = 1; const b = 2;", "y", "z needle"]))
    assert outcome("`a.ts:10` @ 02570dca `const a…const b`", state).kind == "same"
    assert outcome("`a.ts:10` @ 02570dca `const b...const a`", state).kind == "not_found"  # parts in the given order
    # a line list: a hit on any listed line is in place; every quote must have one
    listed = "`a.ts:10,12` @ 02570dca `z needle` / `const a`"
    assert outcome(listed, state).kind == "same"
    missing = outcome("`a.ts:10,12` @ 02570dca `z needle` / `absent` / `also absent`", state)
    assert (missing.kind, missing.quote) == ("not_found", "absent")  # more than one quote: the first missing one


def test_renamed_file_is_searched_at_its_new_path_and_a_gone_file_is_reported() -> None:
    moved = outcome(REF, FileState("a.ts", True, new_path="b/a.ts", text="\n\n\nneedle"))
    assert (moved.kind, moved.new_path, moved.line) == ("moved_file", "b/a.ts", 4)
    assert outcome(REF, FileState("a.ts", True, new_path="b/a.ts", text="nothing")).kind == "not_found"
    assert outcome(REF, FileState("a.ts", True, gone=True)).kind == "gone"
    assert outcome(REF, FileState("a.ts", False, too_large=True)) == Outcome(
        refs_of(REF)[0], "not_checked", why="too_large"
    )


def test_a_reference_with_no_quote_or_at_an_older_commit_is_not_checked() -> None:
    state = FileState("a.ts", False, text="needle")
    assert outcome("`a.ts:3` @ 02570dca — no quote after it", state).why == "no_quote"
    assert outcome("`a.ts:3` @ 1111111 `needle`", state).why == "older_commit"


def test_over_thirty_files_not_checked() -> None:
    text = "\n".join(f"`f{i}.ts:1` @ 02570dca `q`" for i in range(35))
    refs = refs_of(text)
    files = {f"f{i}.ts": FileState(f"f{i}.ts", False, text="q") for i in range(35)}
    out = drift.check(refs, SHA, files, 30)
    assert [o.kind for o in out[:30]] == ["same"] * 30
    assert [(o.kind, o.why) for o in out[30:]] == [("not_checked", "too_many")] * 5
    assert drift.paths_to_read(refs, SHA, 30) == [f"f{i}.ts" for i in range(30)]
    # a limit of 2 takes the first two files in the order of their first reference, whatever the later references say
    again = refs_of("`b.ts:1` @ 02570dca `q` `a.ts:1` @ 02570dca `q` `b.ts:2` @ 02570dca `q` `c.ts:1` @ 02570dca `q`")
    assert drift.paths_to_read(again, SHA, 2) == ["b.ts", "a.ts"]


def test_paths_to_read_skips_a_file_with_nothing_to_check() -> None:
    refs = refs_of("`a.ts:1` @ 02570dca nothing quoted, `b.ts:1` @ 1111111 `q`, `c.ts:1` @ 02570dca `q`")
    assert drift.paths_to_read(refs, SHA, 30) == ["c.ts"]
    assert drift.cited_paths(refs) == ["a.ts", "b.ts", "c.ts"]


def test_change_of_reads_the_compare() -> None:
    entries = [("x.ts", None, "modified"), ("new.ts", "old.ts", "renamed"), ("gone.ts", None, "removed")]
    assert drift.change_of("x.ts", entries, False) == (True, None, False)
    assert drift.change_of("old.ts", entries, False) == (True, "new.ts", False)
    assert drift.change_of("gone.ts", entries, False) == (True, None, True)
    assert drift.change_of("same.ts", entries, False) == (False, None, False)
    assert drift.change_of("same.ts", entries, True) == (None, None, False)  # cut short: unknown


def test_report_counts_the_files_that_changed_or_may_have() -> None:
    refs = refs_of("`a.ts:1` @ 02570dca `q` `b.ts:1` @ 02570dca `q` `c.ts:1` @ 02570dca `q`")
    files = {
        "a.ts": FileState("a.ts", False, text="q"),
        "b.ts": FileState("b.ts", True, text="q"),
        "c.ts": FileState("c.ts", None, text="q"),
    }
    rep = drift.report(refs, SHA, "main", "70359acb", files, 30)
    assert (rep.cited, rep.changed) == (3, 2)
    assert rep.counts() == {"same": 3, "moved": 0, "wrong_line": 0, "not_found": 0, "not_checked": 0}


def test_the_recorded_repository_agrees_with_the_description() -> None:
    """The matcher on real data: the description's 28 references against the recorded main (no cited file changed in the
    recorded comparison): 27 are where the description says, one has no quote to search for."""
    import base64

    compare = json.loads((FIXTURES / "s2_gh_compare_agentnative_02570dca.json").read_text(encoding="utf-8"))
    contents = json.loads((FIXTURES / "s2_gh_contents_agentnative_cited.json").read_text(encoding="utf-8"))
    entries = [(f["filename"], f.get("previous_filename"), f["status"]) for f in compare["files"]]
    refs = refs_of(DESCRIPTION)
    files = {}
    for path in drift.cited_paths(refs):
        changed, new_path, removed = drift.change_of(path, entries, False)
        assert (changed, new_path, removed) == (False, None, False), path
        files[path] = FileState(path, changed, text=base64.b64decode(contents[path]["content"]).decode("utf-8"))
    rep = drift.report(refs, SHA, "main", "70359acb", files, 30)
    assert (rep.cited, rep.changed) == (13, 0)
    assert rep.counts() == {"same": 27, "moved": 0, "wrong_line": 0, "not_found": 0, "not_checked": 1}
    assert [o.why for o in rep.outcomes if o.kind == "not_checked"] == ["no_quote"]
    assert drift.paths_to_read(refs, SHA, 30) == drift.cited_paths(refs)


# --- BER-985 D-92 (task #121): a path or repository name that could leave the repository --------------------------------


SAFE_PATHS = ["a/b.py", ".github/workflows/ci.yml", "src/x-y_z@2.ts", "dir with space/a.ts", "a..b/c", "..a/b", "a/b.."]
UNSAFE_PATHS = [
    "", "/etc/passwd", "../x", "a/../b", "a/./b", "a//b", "a/", "a\\b", "a%2e%2e/b", "a\nb", "a\u202eb", "a\x7fb", "..", ".",
    "a/..", "a\tb", "a\u2028b", "a\u200bb",
]


@pytest.mark.rule("D-92")
def test_safe_path_table() -> None:
    assert [drift.safe_path(p) for p in SAFE_PATHS] == [True] * len(SAFE_PATHS)
    assert [drift.safe_path(p) for p in UNSAFE_PATHS] == [False] * len(UNSAFE_PATHS)


@pytest.mark.rule("D-92")
def test_safe_repo_name_table() -> None:
    assert all(drift.safe_repo_name(n) for n in ("mi-bolt", "agent_native", "a.b", "...", "x1", ".github"))
    assert not any(drift.safe_repo_name(n) for n in ("", ".", "..", "a/b", "x%2Fy", "a b", "mi-bolt\n", "a?x=1", "a#b", "a\\b"))


@pytest.mark.rule("D-92")
def test_parse_refs_marks_an_unsafe_path_and_it_is_not_checked() -> None:
    text = f"`../../etc/passwd:1 @ {SHA}` `root`\n`a/./b.py:3 @ {SHA}` `x`\n`ok/c.py:5 @ {SHA}` `y`\n"
    bad1, bad2, good = refs_of(text)
    assert (bad1.bad_path, bad2.bad_path, good.bad_path) == (True, True, False)
    outcomes = drift.check([bad1, bad2, good], SHA, {"ok/c.py": FileState("ok/c.py", True, text="y")}, 30)
    assert [(o.kind, o.why) for o in outcomes[:2]] == [("not_checked", "bad_path")] * 2
    assert outcomes[2].kind != "not_checked"  # a plain path next to them is still checked
    for lang, want in (
        ("en", "not checked: the path is not a plain path inside the repository"),
        ("hu", "nincs ellenőrizve: a fájlút nem egyszerű, repón belüli útvonal"),
    ):
        rep = drift.report([bad1, bad2], SHA, "main", "70359acb", {}, 30)
        lines = drift.render(lang, rep).split("\n")
        assert [l.rpartition(" — ")[2] for l in lines[1:-1]] == [want, want]
        assert lines[1].startswith("- `../../etc/passwd:1 @ ")


@pytest.mark.rule("D-92")
def test_an_inherited_reference_of_an_unsafe_path_is_unsafe_too() -> None:
    first, second = refs_of(f"`../x.py:1 @ {SHA}` `a`; `:2 @ {SHA}` `b`")
    assert (first.inherited, second.inherited) == (False, True)
    assert second.path == "../x.py" and first.bad_path and second.bad_path


@pytest.mark.rule("D-92")
def test_cited_paths_and_paths_to_read_skip_unsafe_paths() -> None:
    refs = refs_of(f"`../x.py:1 @ {SHA}` `a`\n`a/b.py:2 @ {SHA}` `b`\n")
    assert drift.cited_paths(refs) == ["a/b.py"]
    assert drift.paths_to_read(refs, SHA, 30) == ["a/b.py"]
    rep = drift.report(refs, SHA, "main", "70359acb", {"a/b.py": FileState("a/b.py", True, text="b")}, 30)
    assert rep.cited == 1 and rep.changed == 1  # the unsafe reference is not a cited file
    assert [o.why for o in rep.outcomes] == ["bad_path", None]


@pytest.mark.rule("D-92")
def test_a_renamed_path_that_is_unsafe_is_not_checked() -> None:
    (ref,) = refs_of(f"`a/b.py:2 @ {SHA}` `b`")
    outcome = drift.check([ref], SHA, {"a/b.py": FileState("a/b.py", True, None, bad_path=True)}, 30)[0]
    assert (outcome.kind, outcome.why) == ("not_checked", "bad_path")


# --- the paragraph -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("lang", ["en", "hu"])
def test_render_other_outcomes_and_the_short_sentence(lang: str) -> None:
    ref = Ref("a.ts", ((3, 3),), "3", SHA, ("q",), False)
    rep = Report(
        SHA, "main", "70359acb", 2, 1,
        (
            Outcome(ref, "moved_file", 7, new_path="b/a.ts"),
            Outcome(ref, "gone"),
            Outcome(ref, "not_checked", why="older_commit"),
            Outcome(ref, "not_checked", why="too_many"),
            Outcome(ref, "not_checked", why="too_large"),
        ),
    )
    lines = drift.render(lang, rep).split("\n")
    expected = {
        "en": ["moved to b/a.ts, line 7", "not found: the file is gone on main", "not checked: points at an older commit",
               "not checked: too many cited files", "not checked: the file is too large to read"],
        "hu": ["átkerült ide: b/a.ts, 7. sor", "nem található: a fájl már nincs a(z) main ágon", "nincs ellenőrizve: régebbi commitra mutat",
               "nincs ellenőrizve: túl sok hivatkozott fájl", "nincs ellenőrizve: a fájl túl nagy az olvasáshoz"],
    }[lang]
    assert [l.rpartition(" — ")[2] for l in lines[1:-1]] == expected
    quiet = Report(SHA, "main", "70359acb", 3, 0, (Outcome(ref, "same"), Outcome(ref, "same")))
    short = drift.render(lang, quiet)
    assert "\n" not in short and short.startswith(drift.PREFIXES[lang])
    assert short == {
        "en": "Code changes since the description was read (Code read at 02570dca, now main at 70359acb): none of the 3 files it cites changed, and every quoted reference is at its line.",
        "hu": "Kódváltozás a leírás olvasása óta (Kód olvasva: 02570dca, most: main, 70359acb): a leírás 3 hivatkozott fájlja közül egy sem változott, és minden idézett hivatkozás a saját során áll.",
    }[lang]
    # a changed file, or one reference that is not in place, brings the whole list back
    assert drift.render(lang, Report(SHA, "main", "70359acb", 3, 1, (Outcome(ref, "same"),))).count("\n") == 2
    assert drift.render(lang, Report(SHA, "main", "70359acb", 3, 0, (Outcome(ref, "same"), Outcome(ref, "not_found")))).count("\n") == 3


def test_render_rejects_an_unknown_language() -> None:
    with pytest.raises(ValueError):
        drift.render("de", Report(SHA, "main", "70359acb", 0, 0, ()))
    with pytest.raises(ValueError):
        drift.render_failure("de", SHA, "x")


def test_the_module_is_pure_and_knows_no_project() -> None:
    source = Path(drift.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
    }
    assert imported <= {"__future__", "re", "collections.abc", "dataclasses"}
    for word in ("agent-native", "mimukodik", "templates/", "pnpm", "MIM-"):
        assert word not in source, word
