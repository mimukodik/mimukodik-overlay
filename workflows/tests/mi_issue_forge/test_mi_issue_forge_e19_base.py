"""The base of the E19 redesign (the base slice): the final tests of the module split and the new comments.

The base slice laid the interfaces that the other slices fill in. The tests of the skeletons are not here: each one is in the
test file of the slice that fills the skeleton in (``exec_prompts``, ``github``, ``merge_gate``, ``exec_logic``,
``exec_resume``), so the slices write disjoint files. This file is final and frozen: only the last (rules) slice writes it. It
holds the import direction, the aliases, the common builders, the first lines of the 9 new program comments, and the
common sentence. The settings and the quiet time are in ``test_mi_issue_forge_quiet_time.py``.

The rule markers for these rules are not in ``rules.json`` yet (the last, rules slice adds them), so every test here is a
``no_rule``.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from _mi_issue_forge_exec_fakes import AM, IMPL, NH, gate_removed, stop_write, xcfg, xsnap
from _mi_issue_forge_fakes import OTHER_HUMAN_ID

import mi_issue_forge.exec_base as xb_mod
import mi_issue_forge.exec_logic as xl_mod
import mi_issue_forge.exec_prompts as xp
import mi_issue_forge.exec_resume as xr_mod
import mi_issue_forge.exec_timeline as xt_mod

PACKAGE = Path(xl_mod.__file__).resolve().parent


# --- the module split --------------------------------------------------------------------------------------------


def _imports(path: Path) -> set[str]:
    """The modules the file imports at its top level (an import inside a function is not one of them)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.module for n in tree.body if isinstance(n, ast.ImportFrom) and n.module}


@pytest.mark.no_rule("S0 base: the import direction exec_resume -> exec_logic -> exec_timeline -> exec_base")
def test_the_modules_import_only_downwards_and_exec_logic_calls_up_only_inside_a_function() -> None:
    names = ("exec_base", "exec_timeline", "exec_logic", "exec_resume")
    rank = {f"mi_issue_forge.{n}": i for i, n in enumerate(names)}
    for name in names:
        for module in _imports(PACKAGE / f"{name}.py") & set(rank):
            assert rank[module] < rank[f"mi_issue_forge.{name}"], (name, module)
    tree = ast.parse((PACKAGE / "exec_logic.py").read_text(encoding="utf-8"))
    top_level = {n.module for n in tree.body if isinstance(n, ast.ImportFrom)}
    assert "mi_issue_forge.exec_resume" not in top_level  # imported inside decide_exec_in_progress only
    assert any(
        isinstance(n, ast.ImportFrom) and n.module == "mi_issue_forge.exec_resume"
        for fn in tree.body if isinstance(fn, ast.FunctionDef) and fn.name == "decide_exec_in_progress"
        for n in ast.walk(fn)
    )


@pytest.mark.no_rule("S0 base: the names the modules moved keep their identity")
def test_exec_logic_re_exports_exec_base_and_the_old_private_names_are_aliases() -> None:
    for name in ("ExecLabels", "ExecPrompt", "actor_of", "parse_pr_url", "exec_session_state", "exec_prompts_of", "reply_of",
                 "TOO_MANY", "BUDGET_STOP_CODE", "GATE_STOP_CODE", "GITHUB_STOP_CODES", "START_STATE_TYPES"):
        assert getattr(xl_mod, name) is getattr(xb_mod, name), name
    assert xl_mod._start_blocker is xl_mod.start_blocker
    assert xl_mod._type_gate is xl_mod.type_gate
    assert xl_mod._manual_only is xl_mod.manual_only
    assert xl_mod._to_needs_human is xl_mod.to_needs_human
    assert xl_mod._build_label_prompt is xl_mod.build_label_prompt
    assert xl_mod._noop is xl_mod.noop and xl_mod._gh_view is xl_mod.gh_view and xl_mod._pr_label is xl_mod.pr_label
    for name in ("flow_timeline", "latest_e1_at", "exec_in_scope", "requests_of", "send_back_missing", "sent_back_at_of",
                 "returning_event", "stage2_put_needs_human", "exec_owns_needs_human", "FlowEvent"):
        assert hasattr(xt_mod, name), name
    for name in ("exec_start_kind", "may_be_returning", "decide_exec_new", "decide_exec_returning", "decide_exec_start"):
        assert hasattr(xr_mod, name), name
    for name in ("exec_start_kind", "may_be_returning", "decide_exec_new", "decide_exec_start"):
        assert not hasattr(xl_mod, name), name  # the starts live in exec_resume only


@pytest.mark.no_rule("S0 base: the common builders gate_removed and stop_write read back through program_comment_after")
def test_the_common_builders_write_a_stop_and_a_removal_that_the_timeline_reads_back() -> None:
    cfg = xcfg()
    entry_, stop_comment = stop_write(10, NH, "E5_NEEDS_HUMAN", remove=[IMPL], step="implement")
    assert stop_comment is not None and xp.exec_comment_code(stop_comment.body) == "E5_NEEDS_HUMAN"
    removal = gate_removed(30)
    assert (removal.removed, removal.actor_id) == (frozenset({NH}), OTHER_HUMAN_ID)
    s = xsnap([], history=[entry_, removal], comments=[stop_comment])
    assert xt_mod.program_comment_after(s, entry_, cfg) == "E5_NEEDS_HUMAN"
    assert gate_removed(31, AM).removed == frozenset({AM})
    assert stop_write(40, AM)[1] is None
















# --- exec_prompts ------------------------------------------------------------------------------------------------






@pytest.mark.no_rule("S0: the first lines of the new program comments, word for word (plan chapter 5)")
@pytest.mark.parametrize(
    "code, en, hu",
    [
        ("E5_NEEDS_HUMAN", "mi-issue-forge: Pixi stopped in the {step} step and needs a person.",
         "mi-issue-forge: Pixi megállt a(z) {step} lépésben, ember kell."),
        ("E12_NEEDS_HUMAN", "mi-issue-forge: the review could not finish and needs a person.",
         "mi-issue-forge: a review nem tudott befejeződni, ember kell."),
        ("E19_NEEDS_COMMENT", "mi-issue-forge: I need a new comment before I continue.",
         "mi-issue-forge: a folytatás előtt egy új kommentre van szükségem."),
        ("E21_NEEDS_COMMENT", "mi-issue-forge: I need a new comment before I send the pull request back.",
         "mi-issue-forge: a pull request visszaküldése előtt egy új kommentre van szükségem."),
        ("E21_HEAD_MOVED", "mi-issue-forge: the pull request changed after the review, so I did not send it back.",
         "mi-issue-forge: a pull request a review után megváltozott, ezért nem küldtem vissza."),
        ("E23_MANUAL_ONLY_BACK", "mi-issue-forge: pixi-manual-only stays on: tell me which way to go.",
         "mi-issue-forge: a pixi-manual-only rajta marad: írd meg, melyik úton menjek."),
        ("E26_PIXI_IN_PR", "mi-issue-forge: Pixi was asked in the pull request too, so I stopped: two Pixis would work at once.",
         "mi-issue-forge: Pixit a pull requestben is megszólították, ezért megálltam: két Pixi dolgozna egyszerre."),
        ("E6_SWAP_NEEDS_COMMENT", "mi-issue-forge: I need a new comment before I start the step you chose.",
         "mi-issue-forge: a választott lépés előtt egy új kommentre van szükségem."),
        ("E6_SWAP_CHECK_FAILED", "mi-issue-forge: the step you chose cannot start yet.",
         "mi-issue-forge: a választott lépés még nem indulhat."),
    ],
)
def test_the_new_comment_codes_have_the_planned_first_lines_and_the_commented_params(code: str, en: str, hu: str) -> None:
    assert xp.EXEC_TEXTS["en"][code].partition("\n")[0] == en
    assert xp.EXEC_TEXTS["hu"][code].partition("\n")[0] == hu
    params = {"step": "fix", "label": "pixi-needs-human", "pr": "mi-bolt#431", "judged": "f364e44", "head": "9999999",
              "url": "https://github.com/mimukodik/mi-bolt/pull/431#issuecomment-1", "gate": "pixi-needs-human", "failed": "the review has no reply"}
    for lang, first in (("en", en), ("hu", hu)):
        body = xp.exec_program_text(code, lang, **params)
        assert xp.exec_comment_code(body) == code
        assert "pixi-execute" in body  # every stop names the way out
        assert "{" not in body


@pytest.mark.no_rule("S0: the common sentence of the new needs-human comments (D-37, D-45)")
def test_the_new_comments_that_ask_for_a_comment_carry_the_common_sentence() -> None:
    en = "write a new comment on this issue (not a reply in Pixi's thread), then remove"
    hu = "írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le"
    for code in ("E5_NEEDS_HUMAN", "E12_NEEDS_HUMAN", "E19_NEEDS_COMMENT", "E26_PIXI_IN_PR", "E6_SWAP_CHECK_FAILED"):
        assert en in xp.EXEC_TEXTS["en"][code], code
        assert "5 minutes after your last change" in xp.EXEC_TEXTS["en"][code], code
        assert hu in xp.EXEC_TEXTS["hu"][code], code
        assert "5 perccel az utolsó változtatásod után lépek" in xp.EXEC_TEXTS["hu"][code], code
    assert "Do not mention Pixi in the pull requests of mi-issue-forge; ask on the Linear issue." in xp.EXEC_TEXTS["en"]["E26_PIXI_IN_PR"]
    assert "A mi-issue-forge pull requestjeiben ne szólítsd meg Pixit; a Linear-issue-n kérj." in xp.EXEC_TEXTS["hu"]["E26_PIXI_IN_PR"]
