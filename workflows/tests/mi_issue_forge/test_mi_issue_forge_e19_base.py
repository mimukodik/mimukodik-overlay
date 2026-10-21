"""The base of the E19 redesign (BER-980, slice S0): the module split and the skeletons.

Slice S0 laid the interfaces that the other slices fill in: the split of ``exec_logic`` into ``exec_base`` /
``exec_timeline`` / ``exec_logic`` / ``exec_resume``, the new program comments, and skeletons that give today's
behaviour (``stop_context``, ``put_back``, ``decide_label_swap``, ``auto_retry``, ``needs_human_pr_url``,
``decide_reply``, the new fields of ``GhView``, ``NeedGitHub``, ``ExecContext``, ``PromptMeta``, the replies,
``PrFile``, ``GateResult``, and ``GitHubClient.pr_conversation``). The settings and the quiet time are in
``test_mi_issue_forge_quiet_time.py``.

The tests of a skeleton say what it does until its slice fills it in: that slice deletes or rewrites its test here.
The module-shape tests and the comment texts are final. The rule markers (D-45, D-52, ...) are not in ``rules.json``
yet (the S7 slice adds them), so every test here is a ``no_rule``.
"""

from __future__ import annotations

import ast
import asyncio
import dataclasses
from pathlib import Path

import pytest
from _mi_issue_forge_exec_fakes import (
    AM,
    IMPL,
    NH,
    XL,
    eprompts,
    gate_removed,
    gh_view,
    happy_store,
    impl_step,
    issue,
    prog,
    stop_write,
    view,
    xcfg,
    xsnap,
)
from _mi_issue_forge_fakes import LABELS, OTHER_HUMAN_ID, at, make_cfg
from _mi_issue_forge_github_fakes import FakeGitHub, GhStore, GhWireTransport, ghc, parse_file_with_patch

import mi_issue_forge.exec_base as xb_mod
import mi_issue_forge.exec_logic as xl_mod
import mi_issue_forge.exec_prompts as xp
import mi_issue_forge.exec_resume as xr_mod
import mi_issue_forge.exec_timeline as xt_mod
import mi_issue_forge.merge_gate as mg
from mi_issue_forge.github import GhComment, GitHubClient, PrFile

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


# --- the skeletons of exec_resume and exec_logic -----------------------------------------------------------------


@pytest.mark.no_rule("S0 skeleton: stop_context finds nothing until S5b fills it")
def test_stop_context_is_a_skeleton_that_finds_nothing() -> None:
    s = issue(impl_step("Needs human: no access"), gate=NH)
    assert xr_mod.stop_context(view(s)) is None
    assert {f.name for f in dataclasses.fields(xr_mod.StopContext)} == {
        "gate", "label", "step", "code", "fields", "prompt", "prerun", "signal",
    }


@pytest.mark.no_rule("S0 skeleton: put_back (K7) is final in shape")
def test_put_back_adds_the_gate_takes_the_leftover_off_and_writes_a_comment_without_a_prompt() -> None:
    d = xr_mod.put_back("E19", "E19_NEEDS_COMMENT", NH, "E19_NEEDS_COMMENT", frozenset({LABELS.awaiting}), label="pixi-needs-human")
    assert (d.row, d.reason, d.add, d.remove, d.prompt, d.send_back) == (
        "E19", "E19_NEEDS_COMMENT", frozenset({NH}), frozenset({LABELS.awaiting}), None, False,
    )
    assert d.comment == ("E19_NEEDS_COMMENT", {"label": "pixi-needs-human"})


@pytest.mark.no_rule("S0 skeleton: decide_label_swap is today's E6 until S5b fills it")
def test_decide_label_swap_is_todays_e6_and_the_hook_in_exec_logic_reaches_it() -> None:
    s = xsnap([IMPL], history=[prog(5, add=[IMPL])])  # a working label and no prompt since it
    d = xl_mod.decide_exec_in_progress(s, LABELS, XL, eprompts(s), xcfg(), at(100), None)
    assert (d.row, d.reason) == ("E6", "E6_NO_PROMPT_SINCE_LABEL")
    assert d == xr_mod.decide_label_swap(view(s), IMPL, None)


@pytest.mark.no_rule("S0 skeleton: auto_retry gives the fallback until S5a fills it")
def test_auto_retry_gives_the_fallback_and_needs_human_pr_url_is_none() -> None:
    s = issue(impl_step())
    v = view(s)
    fallback = xl_mod.to_needs_human("E4", "E4_PR_CHECK", IMPL, XL, "E4_PR_CHECK")
    assert xl_mod.auto_retry(v, IMPL, v.p, "draft_base", fallback, pr="mi-bolt#431") is fallback
    assert xl_mod.needs_human_pr_url(v) is None
    assert v.pr_sent_back_before("https://github.com/mimukodik/mi-bolt/pull/431") is False


@pytest.mark.no_rule("S0 skeleton: decide_reply's keywords have no effect yet")
def test_decide_reply_with_recheck_and_wait_since_decides_as_before() -> None:
    s = issue(impl_step())
    gh = gh_view(happy_store())
    v = view(s)
    plain = xl_mod.decide_reply(v, IMPL, v.p, gh)
    assert plain.row == "E3"
    assert xl_mod.decide_reply(v, IMPL, v.p, gh, recheck="person", wait_since=at(1)) == plain
    assert xl_mod.decide_reply(v, IMPL, v.p, gh, recheck="technical") == plain


@pytest.mark.no_rule("S0 skeleton: the new fields of GhView and NeedGitHub default to today's behaviour")
def test_gh_view_and_need_github_new_fields_default_off() -> None:
    gv = xl_mod.GhView("mi-bolt", 431, None)
    assert (gv.mentions, gv.mentions_checked, gv.unreadable) == ((), False, False)
    n = xl_mod.NeedGitHub("mi-bolt", 431)
    assert (n.gate, n.viewer, n.mentions, n.optional) == (False, False, False, False)
    n2 = xl_mod.NeedGitHub("mi-bolt", 431, mentions=True, optional=True)
    assert (n2.mentions, n2.optional) == (True, True)
    mentioned = gh_view(happy_store(), mentions=[ghc("someone", "@pixi-mimukodik hi")])
    assert mentioned.mentions_checked is True and len(mentioned.mentions) == 1
    assert gh_view(happy_store()).mentions_checked is False


@pytest.mark.no_rule("S0 skeleton: the E4_PR_CHECK comment carries the tries (D-28) from the first one")
def test_the_e4_comment_carries_the_tries_parameter() -> None:
    s = issue(impl_step())
    d = xl_mod.decide_exec_in_progress(s, LABELS, XL, eprompts(s), xcfg(), at(100_000), gh_view(happy_store(), number=431))
    assert d.row == "E3"  # the happy pull request passes
    store = happy_store()
    store.prs[("mi-bolt", 431)]["draft"] = True
    d = xl_mod.decide_exec_in_progress(s, LABELS, XL, eprompts(s), xcfg(), at(100_000), gh_view(store))
    assert d.comment is not None and d.comment[0] == "E4_PR_CHECK" and d.comment[1]["tries"] == "1"
    for lang in ("en", "hu"):
        assert "{tries}" in xp.EXEC_TEXTS[lang]["E4_PR_CHECK"]


# --- exec_prompts ------------------------------------------------------------------------------------------------


@pytest.mark.no_rule("S0 skeleton: the new dataclass fields default to nothing")
def test_the_new_prompt_and_reply_fields_default_to_none() -> None:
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
              "url": "https://github.com/mimukodik/mi-bolt/pull/431#issuecomment-1", "failed": "the review has no reply"}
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


# --- github and the merge gate -------------------------------------------------------------------------------------


@pytest.mark.no_rule("S0 skeleton: PrFile.patch and GhComment")
def test_pr_file_has_an_optional_patch_and_the_fake_hands_it_over() -> None:
    assert PrFile("a.ts", None, 1, 0).patch is None
    item = {"filename": "a.ts", "additions": 1, "deletions": 0, "patch": "@@ -1 +1 @@\n-a\n+b"}
    assert parse_file_with_patch(item).patch == "@@ -1 +1 @@\n-a\n+b"
    assert parse_file_with_patch({"filename": "a.ts"}).patch is None
    assert GhComment("someone", "2026-10-20T10:00:00Z", "hi", "https://github.com/x").author == "someone"


@pytest.mark.no_rule("S0 skeleton: GitHubClient.pr_conversation reads the first page of the three lists")
def test_pr_conversation_skeleton_reads_issue_comments_review_comments_and_reviews() -> None:
    store = GhStore.real().happy("mi-bolt", 431)
    store.conversation_raw[("mi-bolt", 431)] = {
        "issue_comments": [{"user": {"login": "anna"}, "created_at": "2026-10-20T10:00:00Z", "body": "one", "html_url": "u1"}],
        "review_comments": [{"user": {"login": "bela"}, "created_at": "2026-10-20T10:01:00Z", "body": "two", "html_url": "u2"}],
        "reviews": [{"user": None, "submitted_at": "2026-10-20T10:02:00Z", "body": "three", "html_url": "u3"}],
    }
    wire = GhWireTransport(store)
    client = GitHubClient(wire, make_cfg())
    found = asyncio.run(client.pr_conversation("mi-bolt", 431))
    assert [(c.author, c.body, c.created_at) for c in found] == [
        ("anna", "one", "2026-10-20T10:00:00Z"),
        ("bela", "two", "2026-10-20T10:01:00Z"),
        (None, "three", "2026-10-20T10:02:00Z"),
    ]
    assert [r["method"] for r in wire.requests] == ["GET", "GET", "GET"]
    fake = FakeGitHub(store)
    store.conversations[("mi-bolt", 431)] = [ghc("anna", "one")]
    assert asyncio.run(fake.pr_conversation("mi-bolt", 431)) == [ghc("anna", "one")]


@pytest.mark.no_rule("S0 skeleton: merge_gate accepts default_branch and sent_back_reason and decides as before")
def test_merge_gate_accepts_the_new_parameters_without_changing_its_answer() -> None:
    from _mi_issue_forge_github_fakes import FakeReview

    store = happy_store()
    gv = gh_view(store, gate=True)
    cfg = make_cfg()
    base = dict(
        pr=gv.pr, files=gv.files, runs=gv.runs, review=FakeReview(), review_head_sha=gv.pr.head_sha,
        rounds_used=0, sent_back=False, repo_name="mi-bolt", waited_seconds=0.0, cfg=cfg, shadow=True,
    )
    plain = mg.merge_gate(**base)
    assert mg.merge_gate(**base, default_branch="main", sent_back_reason=None) == plain
    assert mg.merge_gate(**base, default_branch=None) == plain  # the base condition comes with S3
    assert plain.risk_quote_missing == ()
    assert mg.CONDITION_NAMES[-1] == "size"  # MF-10 is appended by S3
    sent = mg.merge_gate(**{**base, "sent_back": True}, sent_back_reason=mg.SENT_BACK_ONCE_REASON)
    assert sent.condition("rounds").reason == mg.SENT_BACK_ONCE_REASON and not sent.condition("rounds").passed
