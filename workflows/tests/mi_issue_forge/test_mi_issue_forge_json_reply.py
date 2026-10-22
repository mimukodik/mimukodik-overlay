"""Pixi's reply as one json block at the end: the block finder, the readers of the five formats, the prompts that ask for the
block, and the choice of the reader by the posted prompt.

The line readers stay for the replies to prompts posted before the switch; their own tests are in the prompt tests. Here each
json reader is held to the same result as the line reader on the same content (the dataclasses are byte-equal), and to the
problem codes of the block.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest
from _mi_issue_forge_exec_fakes import (
    CFG as XCFG,
    HEAD,
    exec_heads,
    fix_reply,
    impl_reply,
    needs_human_reply,
    review_reply,
    xsnap,
)
from _mi_issue_forge_fakes import (
    FIXTURES,
    LABELS,
    OTHER_HUMAN_ID,
    PROGRAM_ID,
    TEAM,
    Store,
    at,
    heads,
    hist,
    install,
    j_dup,
    j_human,
    j_type,
    j_verdict,
    make_cfg,
    reply_block,
    run_schedule,
    session,
    snap,
    templates,
)
from _mi_issue_forge_exec_fakes import issue
from _mi_issue_forge_exec_reply_fakes import decide
from _support import FakeContext

import mi_issue_forge.exec_logic as xl
import mi_issue_forge.exec_prompts as xp
import mi_issue_forge.logic as logic
import mi_issue_forge.prompts as prompts
from mi_issue_forge.exec_base import ExecPrompt, exec_prompts_of, reply_of
from mi_issue_forge.logic import Comment

BEFORE = FIXTURES / "golden_before_json"
GOLDEN = FIXTURES / "golden"
GOLDEN_EXEC = FIXTURES / "golden_execute"
PR_URL = "https://github.com/mimukodik/mi-bolt/pull/431"
CFG = make_cfg()
EL, PRV, NH = LABELS.elaborating, LABELS.plan_review, LABELS.needs_human
FENCE = "```"


def fenced(text: str) -> str:
    return f"A few words for the person.\n\n{FENCE}json\n{text}\n{FENCE}"


def problem_of(body: str | None) -> tuple[str, dict[str, str]]:
    got = prompts.json_reply(body)
    assert isinstance(got, prompts.ReplyProblem), got
    return got.code, dict(got.params)


# --- the block finder --------------------------------------------------------------------------------------------


@pytest.mark.rule("D-98", "E15_UNREADABLE")
@pytest.mark.parametrize(
    ("body", "code", "params"),
    [
        (None, "empty", {}),
        ("  \n ", "empty", {}),
        (fenced("{}") + "\n[truncated]", "truncated", {}),
        ("Done, nothing to add.", "no_block", {}),
        (f"Done.\n{FENCE}json\n" + '{"PR": "x"}', "no_block", {}),  # never closed
        (f'Done.\n{FENCE}json\n{{"PR": "x"}}\n{FENCE}\nLinear-Status: In Review', "after_block", {"line": "Linear-Status: In Review"}),
        (fenced('{"PR": "x"}') + "\n\nThanks!", "after_block", {"line": "Thanks!"}),
        (fenced('{"PR": "x",}'), "bad_json", None),
        (fenced("[1, 2]"), "bad_json", {"error": "the block holds list, not an object"}),
        (fenced('"just a string"'), "bad_json", {"error": "the block holds str, not an object"}),
        (fenced('{"a": NaN}'), "bad_json", None),
        (fenced('{"PR": "x", "PR": "y"}'), "twice", {"keyword": "PR"}),
        (fenced('{"Fixes": [{"id": "F1", "id": "F2"}]}'), "twice", {"keyword": "id"}),
        # the last fence is not a json block's: another fence between the opening line and the end
        (f'{FENCE}json\n{{"PR": "x"}}\n{FENCE}\n\n{FENCE}bash\nls\n{FENCE}', "no_block", {}),
    ],
)
def test_the_block_finder_names_what_is_wrong(body, code, params) -> None:
    got_code, got_params = problem_of(body)
    assert got_code == code
    if params is not None:
        assert got_params == params
    else:
        assert got_params["error"]  # the decoder's own words, one line
        assert "\n" not in got_params["error"]


@pytest.mark.rule("D-98")
def test_the_last_json_block_counts_and_an_earlier_fence_is_ignored() -> None:
    body = (
        f'Draft:\n{FENCE}json\n{{"PR": "old"}}\n{FENCE}\n\nA command I ran:\n{FENCE}bash\nls\n{FENCE}\n\n'
        f'Final answer:\n{FENCE}json\n{{"PR": "new"}}\n{FENCE}\n\n  \n'
    )
    assert prompts.json_reply(body) == {"PR": "new"}


@pytest.mark.rule("D-98")
def test_the_fences_may_be_indented_and_the_block_may_be_the_whole_reply() -> None:
    assert prompts.json_reply(f'   {FENCE}json\n  {{"Needs human": "x"}}\n   {FENCE}   \n') == {"Needs human": "x"}
    assert prompts.json_reply(f'{FENCE}json\r\n{{"Needs human": "x"}}\r\n{FENCE}\r\n') == {"Needs human": "x"}


@pytest.mark.rule("D-98")
def test_a_long_quoted_text_in_a_problem_is_cut() -> None:
    code, params = problem_of(f"{FENCE}json\n{{}}\n{FENCE}\n" + "x" * 400)
    assert code == "after_block" and len(params["line"]) == prompts.BAD_LINE_MAX and params["line"].endswith("…")


# --- the five reply formats: same content, same result as the line readers --------------------------------------------

IMPLEMENT_PAIRS = [
    (
        f"PR: {PR_URL}\nPreview: https://p.example/431\nTranslation-only: no",
        {"PR": PR_URL, "Preview": "https://p.example/431", "Translation-only": "no"},
    ),
    (
        f"PR: {PR_URL}\nPreview: None: every preview slot is taken\nTranslation-only: yes: pnpm check → 2 passed",
        {"PR": PR_URL, "Preview": "None: every preview slot is taken", "Translation-only": "yes: pnpm check → 2 passed"},
    ),
    (
        f"Needs human: the preview needs a login, see {PR_URL} please",
        {"Needs human": f"the preview needs a login, see {PR_URL} please"},
    ),
]


@pytest.mark.rule("D-98", "S1-11")
@pytest.mark.parametrize(("lines", "obj"), IMPLEMENT_PAIRS)
def test_the_implement_json_reader_gives_the_result_of_the_line_reader(lines, obj) -> None:
    assert xp.parse_implement_json(fenced(json.dumps(obj))) == xp.parse_implement_reply(lines)


FIX_LINES = (
    "Fixes:\n- F1: Fixed — wrapped the label\n- F3: Not fixed — it is not a bug\n- Request: Fixed — done as asked\n"
    "CI: red: lint\nPreview: https://p.example/431\nTranslation-only: no"
)
FIX_OBJ = {
    "Fixes": [
        {"id": "F1", "status": "Fixed", "note": "wrapped the label"},
        {"id": "F3", "status": "Not fixed", "note": "it is not a bug"},
        {"id": "Request", "status": "Fixed", "note": "done as asked"},
    ],
    "CI": "red: lint",
    "Preview": "https://p.example/431",
    "Translation-only": "no",
}


@pytest.mark.rule("D-98")
def test_the_fix_json_reader_gives_the_result_of_the_line_reader() -> None:
    want = xp.parse_fix_reply(FIX_LINES, True, frozenset({1, 3}), True)
    assert want.status == "ok"
    assert xp.parse_fix_json(fenced(json.dumps(FIX_OBJ)), frozenset({1, 3}), True) == want
    nothing = xp.parse_fix_reply("Fixes:\nCI: green\nPreview: None: x\nTranslation-only: no", True, frozenset(), False)
    obj = {"Fixes": [], "CI": "green", "Preview": "None: x", "Translation-only": "no"}
    assert xp.parse_fix_json(fenced(json.dumps(obj)), frozenset(), False) == nothing
    human = xp.parse_fix_reply(f"Needs human: {PR_URL} stays a draft", True, frozenset({1}), False)
    assert xp.parse_fix_json(fenced(json.dumps({"Needs human": f"{PR_URL} stays a draft"})), frozenset({1}), False) == human


REVIEW_LINES = (
    "Verdict: Changes requested\nRisk: HIGH\nRisk basis:\n- `+  return total` (src/cart.ts) — a local computation\n"
    "- `-  auth(req)` (src/auth.ts) — removes a check\n"
    "Needs a person: yes — `-  auth(req)` (src/auth.ts) — it changes who may log in\n"
    "Previous findings:\n- F1: Resolved — the null check is in src/cart.ts:12\n- F2: Open — still wrong in src/cart.ts:30\n"
    "New findings:\n- F3 [blocking] src/cart.ts:40 — the discount is applied twice — Evidence: src/cart.ts:40 `total -= discount`\n"
    "- F4 [non-blocking] - — a loose word — Evidence: seen in the app\n"
    "Blocked by: None\nTranslation-only: not confirmed"
)
REVIEW_OBJ = {
    "Verdict": "Changes requested",
    "Risk": "HIGH",
    "Risk basis": ["`+  return total` (src/cart.ts) — a local computation", "`-  auth(req)` (src/auth.ts) — removes a check"],
    "Needs a person": "yes — `-  auth(req)` (src/auth.ts) — it changes who may log in",
    "Previous findings": [
        {"id": "F1", "state": "Resolved", "note": "the null check is in src/cart.ts:12"},
        {"id": "F2", "state": "Open", "note": "still wrong in src/cart.ts:30"},
    ],
    "New findings": [
        {
            "id": "F3", "severity": "blocking", "location": "src/cart.ts:40", "problem": "the discount is applied twice",
            "Evidence": "src/cart.ts:40 `total -= discount`",
        },
        {"id": "F4", "severity": "non-blocking", "location": "-", "problem": "a loose word", "Evidence": "seen in the app"},
    ],
    "Blocked by": "None",
    "Translation-only": "not confirmed",
}


def review_json(**changes) -> str:
    return fenced(json.dumps({**REVIEW_OBJ, **changes}))


@pytest.mark.rule("D-98")
def test_the_review_json_reader_gives_the_result_of_the_line_reader() -> None:
    want = xp.parse_review_reply(REVIEW_LINES, True, frozenset({1, 2}), 3)
    assert want.status == "ok" and want.risk_basis[0].startswith("- `")
    assert xp.parse_review_json(review_json(), frozenset({1, 2}), 3) == want
    # nothing found: empty lists (the line reader's "- None")
    quiet_lines = (
        "Verdict: Approve\nRisk: LOW\nRisk basis:\n- `x` (a.py) — small\nNeeds a person: no — `x` (a.py) — small\n"
        "Previous findings:\n- None\nNew findings:\n- None\nBlocked by: None\nTranslation-only: confirmed"
    )
    quiet = {
        **REVIEW_OBJ, "Verdict": "Approve", "Risk": "LOW", "Risk basis": ["`x` (a.py) — small"], "Needs a person": "no — `x` (a.py) — small",
        "Previous findings": [], "New findings": [], "Translation-only": "confirmed",
    }
    assert xp.parse_review_json(fenced(json.dumps(quiet))) == xp.parse_review_reply(quiet_lines)
    wait = {**quiet, "Verdict": "Needs human", "Blocked by": "the app does not start"}
    assert xp.parse_review_json(fenced(json.dumps(wait))).blocked_by == "the app does not start"


@pytest.mark.rule("D-98")
def test_strings_of_the_block_are_read_as_one_line() -> None:
    obj = {**FIX_OBJ, "Fixes": [{"id": "F1", "status": "Fixed", "note": "  wrapped\nthe label  "}, *FIX_OBJ["Fixes"][2:]]}
    got = xp.parse_fix_json(fenced(json.dumps(obj)), frozenset({1}), True)
    assert got.status == "ok" and got.fixes[0].note == "wrapped the label"
    human = xp.parse_implement_json(fenced(json.dumps({"Needs human": "  two\n\nlines "})))
    assert human.needs_human == "two lines"


@pytest.mark.rule("D-98", "E15_UNREADABLE")
@pytest.mark.parametrize(
    ("name", "reply", "status", "code", "params"),
    [
        ("empty", xp.parse_implement_json(""), "unreadable", "empty", {}),
        ("truncated", xp.parse_review_json(review_json() + "\n[truncated]"), "truncated", "truncated", {}),
        ("no block", xp.parse_fix_json("Fixed it all."), "unreadable", "no_block", {}),
        ("text after", xp.parse_implement_json(impl_reply() + "\nLinear-Status: x"), "unreadable", "after_block", {"line": "Linear-Status: x"}),
        ("missing PR", xp.parse_implement_json(fenced('{"Preview": "None: x", "Translation-only": "no"}')), "unreadable", "missing", {"keyword": "PR"}),
        ("missing Translation-only", xp.parse_implement_json(fenced(json.dumps(IMPLEMENT_PAIRS[0][1] | {}).replace(', "Translation-only": "no"', ""))),
         "unreadable", "missing", {"keyword": "Translation-only"}),
        ("empty object", xp.parse_fix_json(fenced("{}")), "unreadable", "missing", {"keyword": "Fixes"}),
        ("empty review", xp.parse_review_json(fenced("{}")), "unreadable", "missing", {"keyword": "Verdict"}),
        ("unknown key", xp.parse_implement_json(fenced(json.dumps(IMPLEMENT_PAIRS[0][1] | {"Head": HEAD}))), "unreadable", "unknown_key", {"keyword": "Head"}),
        ("needs human beside PR", xp.parse_implement_json(fenced(json.dumps(IMPLEMENT_PAIRS[0][1] | {"Needs human": "x"}))), "unreadable", "unknown_key", {"keyword": "PR"}),
        ("bad PR", xp.parse_implement_json(fenced(json.dumps(IMPLEMENT_PAIRS[0][1] | {"PR": "a b"}))), "unreadable", "bad_value", {"keyword": "PR", "value": "a b"}),
        ("PR not a string", xp.parse_implement_json(fenced(json.dumps(IMPLEMENT_PAIRS[0][1] | {"PR": 431}))), "unreadable", "bad_value", {"keyword": "PR", "value": "431"}),
        ("bad Preview", xp.parse_implement_json(fenced(json.dumps(IMPLEMENT_PAIRS[0][1] | {"Preview": "soon"}))), "unreadable", "bad_value", {"keyword": "Preview", "value": "soon"}),
        ("bad Translation-only", xp.parse_implement_json(fenced(json.dumps(IMPLEMENT_PAIRS[0][1] | {"Translation-only": "yes"}))), "unreadable", "bad_value", {"keyword": "Translation-only", "value": "yes"}),
        ("empty Needs human", xp.parse_implement_json(fenced('{"Needs human": "  "}')), "unreadable", "bad_value", {"keyword": "Needs human", "value": "  "}),
        ("bad CI", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ | {"CI": "blue"})), frozenset({1, 3}), True), "unreadable", "bad_value", {"keyword": "CI", "value": "blue"}),
        ("fixes not a list", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ | {"Fixes": "F1 fixed"}))), "unreadable", "bad_value", {"keyword": "Fixes", "value": "F1 fixed"}),
        ("fix entry a string", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ | {"Fixes": ["F1: Fixed — x"]}))), "unreadable", "bad_value", {"keyword": "Fixes #1", "value": "F1: Fixed — x"}),
        ("fix entry key", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ | {"Fixes": [{"id": "F1", "status": "Fixed", "text": "x"}]}))), "unreadable", "unknown_key", {"keyword": "Fixes #1 text"}),
        ("fix entry missing", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ | {"Fixes": [{"id": "F1", "status": "Fixed"}]}))), "unreadable", "missing", {"keyword": "Fixes #1 note"}),
        ("fix status", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ | {"Fixes": [{"id": "F1", "status": "Done", "note": "x"}]}))), "unreadable", "bad_value", {"keyword": "Fixes #1 status", "value": "Done"}),
        ("fix id", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ | {"Fixes": [{"id": 1, "status": "Fixed", "note": "x"}]}))), "unreadable", "bad_value", {"keyword": "Fixes #1 id", "value": "1"}),
        ("request twice", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ | {"Fixes": [FIX_OBJ["Fixes"][2]] * 2})), frozenset(), True), "unreadable", "twice", {"keyword": "Request"}),
        ("fix ids", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ)), frozenset({1, 2}), True), "unreadable", "fix_ids", {"expected": "[F1, F2]", "got": "[F1, F3]"}),
        ("request wanted", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ | {"Fixes": FIX_OBJ["Fixes"][:2]})), frozenset({1, 3}), True), "unreadable", "request_line", {"expected": "request"}),
        ("request not wanted", xp.parse_fix_json(fenced(json.dumps(FIX_OBJ)), frozenset({1, 3}), False), "unreadable", "bad_value", {"keyword": "Fixes", "value": "Request, but there is no request above"}),
        ("bad verdict", xp.parse_review_json(review_json(Verdict="Maybe"), frozenset({1, 2}), 3), "unreadable", "bad_value", {"keyword": "Verdict", "value": "Maybe"}),
        ("bad risk", xp.parse_review_json(review_json(Risk="MEDIUM"), frozenset({1, 2}), 3), "unreadable", "bad_value", {"keyword": "Risk", "value": "MEDIUM"}),
        ("empty basis", xp.parse_review_json(review_json(**{"Risk basis": []}), frozenset({1, 2}), 3), "unreadable", "risk_basis_empty", {}),
        ("needs a person", xp.parse_review_json(review_json(**{"Needs a person": "maybe"}), frozenset({1, 2}), 3), "unreadable", "bad_value", {"keyword": "Needs a person", "value": "maybe"}),
        ("previous state", xp.parse_review_json(review_json(**{"Previous findings": [{"id": "F1", "state": "Gone", "note": "x"}]}), frozenset({1}), 3), "unreadable", "bad_value", {"keyword": "Previous findings #1 state", "value": "Gone"}),
        ("new severity", xp.parse_review_json(review_json(**{"New findings": [{**REVIEW_OBJ["New findings"][0], "severity": "major"}]}), frozenset({1, 2}), 3), "unreadable", "bad_value", {"keyword": "New findings #1 severity", "value": "major"}),
        ("new location", xp.parse_review_json(review_json(**{"New findings": [{**REVIEW_OBJ["New findings"][0], "location": "a b"}]}), frozenset({1, 2}), 3), "unreadable", "bad_value", {"keyword": "New findings #1 location", "value": "a b"}),
        ("new evidence missing", xp.parse_review_json(review_json(**{"New findings": [{k: v for k, v in REVIEW_OBJ["New findings"][0].items() if k != "Evidence"}]}), frozenset({1, 2}), 3), "unreadable", "missing", {"keyword": "New findings #1 Evidence"}),
        ("blocked by", xp.parse_review_json(review_json(**{"Blocked by": ""}), frozenset({1, 2}), 3), "unreadable", "bad_value", {"keyword": "Blocked by", "value": ""}),
        ("review translation", xp.parse_review_json(review_json(**{"Translation-only": "yes"}), frozenset({1, 2}), 3), "unreadable", "bad_value", {"keyword": "Translation-only", "value": "yes"}),
        ("previous ids", xp.parse_review_json(review_json(), frozenset({1}), 3), "unreadable", "previous_ids", {"expected": "[F1]", "got": "[F1, F2]"}),
        ("new ids", xp.parse_review_json(review_json(), frozenset({1, 2}), 5), "unreadable", "new_ids", {"from": "F5"}),
        ("verdict", xp.parse_review_json(review_json(Verdict="Approve"), frozenset({1, 2}), 3), "unreadable", "verdict_mismatch", {"verdict": "Approve"}),
    ],
    ids=lambda v: v if isinstance(v, str) else "",
)
def test_the_json_readers_name_the_problem(name, reply, status, code, params) -> None:
    assert reply.status == status, name
    assert reply.problem is not None and reply.problem.code == code, name
    assert dict(reply.problem.params) == params, name
    for lang in ("en", "hu"):
        text = xp.reply_problem_text(lang, reply.problem)
        assert text and "{" not in text.replace("{}", "")


@pytest.mark.rule("D-98", "E15_WRONG_STEP")
def test_a_block_of_another_step_is_the_wrong_step() -> None:
    review = review_reply("Approve")
    assert xp.parse_implement_json(review).status == "wrong_step"
    assert dict(xp.parse_implement_json(review).problem.params)["keywords"].startswith("Verdict, Risk, Risk basis")
    assert xp.parse_fix_json(impl_reply()).status == "wrong_step"
    assert xp.parse_review_json(fix_reply()).problem.params == {"keywords": "Fixes, CI"}
    # Needs human and Preview belong to two formats: they never decide it alone
    assert xp.parse_review_json(needs_human_reply("x")).problem.code == "unknown_key"
    assert xp.parse_fix_json(fenced('{"Preview": "None: x"}')).problem.code == "missing"


@pytest.mark.rule("D-98", "E15_UNREADABLE")
def test_every_problem_code_of_the_block_is_given_by_a_reader_and_has_both_texts() -> None:
    codes = {"no_block", "after_block", "bad_json", "unknown_key", "bad_value", "twice", "missing", "empty", "truncated", "wrong_step"}
    given = set()
    for body in (
        "", fenced("{}") + "\n[truncated]", "plain", fenced("{}") + "\nmore", fenced("[]"), fenced('{"a": 1, "a": 2}'), review_reply("Approve"),
        fenced(json.dumps({"PR": "x", "Preview": "None: y", "Translation-only": "no", "Head": "1"})),
        fenced(json.dumps({"PR": "a b", "Preview": "None: y", "Translation-only": "no"})),
    ):
        given.add(xp.parse_implement_json(body).problem.code)
    given |= {xp.parse_implement_json(fenced("{}")).problem.code}
    assert codes <= given | {"twice"}
    for lang in ("en", "hu"):
        for code in ("no_block", "after_block", "bad_json", "unknown_key", "bad_value"):
            assert code in xp.REPLY_PROBLEM_TEXT[lang]
    assert xp.reply_problem_text("en", "no_block") == "the reply does not end with a ```json block"
    assert xp.reply_problem_text("hu", "bad_value", {"keyword": "CI", "value": "blue"}) == "a(z) CI értéke nem olvasható: blue"


# --- stage 1 -----------------------------------------------------------------------------------------------------------


@pytest.mark.rule("D-98", "S1-3", "S1-4", "S1-2")
def test_the_elaborate_json_reader() -> None:
    assert prompts.parse_reply_json("elaborate", j_type("Feature")) == prompts.Reply("ok", "Type", "Feature")
    assert prompts.parse_reply_json("elaborate", j_dup("BER-123")) == prompts.Reply("ok", "Duplicate of", "BER-123")
    assert prompts.parse_reply_json("elaborate", j_human(" which API? ")) == prompts.Reply("ok", "Needs human", "which API?")
    for bad in (
        reply_block({"Type": "Story", "Summary": "s", "Assumptions": 0, "Open questions": 0}),
        reply_block({"Type": "Bug", "Assumptions": 0, "Open questions": 0}),  # no Summary
        reply_block({"Type": "Bug", "Summary": "  ", "Assumptions": 0, "Open questions": 0}),
        reply_block({"Type": "Bug", "Summary": "s", "Assumptions": -1, "Open questions": 0}),
        reply_block({"Type": "Bug", "Summary": "s", "Assumptions": True, "Open questions": 0}),
        reply_block({"Type": "Bug", "Summary": "s", "Assumptions": 1.5, "Open questions": 0}),
        reply_block({"Type": "Bug", "Summary": "s", "Assumptions": 0, "Open questions": 0, "Duplicate of": "BER-1"}),
        reply_block({"Duplicate of": "ber-1"}),
        reply_block({"Duplicate of": "BER-1", "Needs human": "x"}),
        reply_block({"Needs human": ""}),
        reply_block({"Needs human": 3}),
        reply_block({}),
        "Type: Bug",
        "",
        None,
    ):
        assert prompts.parse_reply_json("elaborate", bad).status == "unreadable", bad


@pytest.mark.rule("D-98", "S1-5", "S1-6", "S1-7", "S1-8")
def test_the_description_review_json_reader() -> None:
    for verdict in ("Ready", "Fixed", "Needs human"):
        assert prompts.parse_reply_json("review", j_verdict(verdict, ("a",), ("b",))) == prompts.Reply("ok", "Verdict", verdict)
    for bad in (
        reply_block({"Verdict": "Maybe", "Changed": [], "Unresolved": []}),
        reply_block({"Verdict": "Ready", "Changed": []}),
        reply_block({"Verdict": "Ready", "Changed": "none", "Unresolved": []}),
        reply_block({"Verdict": "Ready", "Changed": [""], "Unresolved": []}),
        reply_block({"Verdict": "Ready", "Changed": [], "Unresolved": [], "Summary": "s"}),
        "Verdict: Ready",
    ):
        assert prompts.parse_reply_json("review", bad).status == "unreadable", bad


@pytest.mark.rule("D-98", "S1-3", "S1-4", "S1-5")
def test_the_stage_1_json_values_are_trimmed_as_the_line_reader_trimmed_them() -> None:
    """A value that differs only by white space reads as the line reader read it; a value with a second word does not."""
    assert prompts.parse_reply("elaborate", "Duplicate of: BER-1 ") == prompts.Reply("ok", "Duplicate of", "BER-1")
    assert prompts.parse_reply_json("elaborate", j_dup("BER-1 ")) == prompts.Reply("ok", "Duplicate of", "BER-1")
    assert prompts.parse_reply_json("elaborate", j_dup("BER-1\n")) == prompts.Reply("ok", "Duplicate of", "BER-1")  # not "BER-1\n"
    assert prompts.parse_reply_json("elaborate", j_dup("  BER-1")) == prompts.Reply("ok", "Duplicate of", "BER-1")
    assert prompts.parse_reply_json("elaborate", j_type("Bug ")) == prompts.Reply("ok", "Type", "Bug")
    assert prompts.parse_reply_json("elaborate", j_type(" Feature\n")) == prompts.Reply("ok", "Type", "Feature")
    assert prompts.parse_reply_json("review", j_verdict("Ready ")) == prompts.Reply("ok", "Verdict", "Ready")
    assert prompts.parse_reply_json("review", j_verdict("\nNeeds human ")) == prompts.Reply("ok", "Verdict", "Needs human")
    for kind, bad in (
        ("elaborate", j_dup("BER-1\nBER-2")),
        ("elaborate", j_dup("BER-1 BER-2")),
        ("elaborate", j_type("Bug\nFeature")),
        ("review", j_verdict("Ready\nFixed")),
        ("review", j_verdict("Ready Fixed")),
    ):
        assert prompts.parse_reply_json(kind, bad).status == "unreadable", bad


@pytest.mark.rule("D-98")
def test_the_review_json_reader_trims_verdict_and_risk() -> None:
    ids = (frozenset({1, 2}), 3)
    want = xp.parse_review_json(review_json(), *ids)
    assert want.status == "ok"
    assert xp.parse_review_json(review_json(Verdict=" Changes requested\n", Risk="HIGH "), *ids) == want
    assert xp.parse_review_json(review_json(Verdict="Changes requested\nApprove"), *ids).status == "unreadable"
    assert xp.parse_review_json(review_json(Risk="LOW\nHIGH"), *ids).status == "unreadable"


@pytest.mark.rule("D-98")
def test_a_risk_basis_entry_that_keeps_the_dash_of_the_old_line_is_stored_once_with_it() -> None:
    entry = "`x` (a.py) — r"
    quiet = {"Verdict": "Approve", "Risk": "LOW", "Needs a person": "no — `x` (a.py) — r", "Previous findings": [], "New findings": []}
    plain = xp.parse_review_json(review_json(**quiet, **{"Risk basis": [entry]}))
    dashed = xp.parse_review_json(review_json(**quiet, **{"Risk basis": ["- " + entry]}))
    assert plain.status == "ok" and plain.risk_basis == ("- " + entry,)
    assert dashed.risk_basis == ("- " + entry,)  # not "- - ..."
    assert dashed == plain
    # the line reader's result for the same content
    lines = "Verdict: Approve\nRisk: LOW\nRisk basis:\n- `x` (a.py) — r\nNeeds a person: no — `x` (a.py) — r\nPrevious findings:\n- None\nNew findings:\n- None\nBlocked by: None\nTranslation-only: not confirmed"
    assert xp.parse_review_reply(lines).risk_basis == dashed.risk_basis


@pytest.mark.rule("D-98", "S1-11")
def test_a_block_of_the_other_stage_1_step_is_the_wrong_step() -> None:
    assert prompts.parse_reply_json("elaborate", j_verdict("Ready")).status == "wrong_step"
    assert prompts.parse_reply_json("review", j_type("Bug")).status == "wrong_step"
    assert prompts.parse_reply_json("review", j_human("x")).status == "wrong_step"
    assert prompts.parse_reply_json("review", j_dup("BER-1")).status == "wrong_step"


# --- the prompts ask for the block, and the program reads that off the posted prompt -------------------------------------


def stage1_goldens() -> list[Path]:
    return sorted(GOLDEN.iterdir())


def stage2_goldens() -> list[Path]:
    return sorted(GOLDEN_EXEC.iterdir())


@pytest.mark.rule("D-98")
@pytest.mark.parametrize("path", stage1_goldens() + stage2_goldens(), ids=lambda p: p.name)
def test_every_prompt_the_program_posts_asks_for_the_block(path) -> None:
    body = path.read_text(encoding="utf-8")
    assert prompts.json_reply_prompt(body)
    assert prompts.json_reply_prompt(body.replace("`", "\\`").replace("_", "\\_"))  # a store may escape punctuation
    # the sentence holds one inline fence only, so a Markdown store cannot turn it into a code span
    sentence = next(line for line in body.split("\n") if "json block" in line or "json blokkban" in line)
    assert sentence.count(FENCE) == 1


@pytest.mark.rule("D-98")
@pytest.mark.parametrize("path", sorted(BEFORE.iterdir()), ids=lambda p: p.name)
def test_a_prompt_posted_before_the_block_does_not_ask_for_it(path) -> None:
    body = path.read_text(encoding="utf-8")
    assert not prompts.json_reply_prompt(body)
    kind = prompts.prompt_kind(body, heads()) or xp.exec_prompt_kind(body, exec_heads())
    assert kind is not None  # the old prompt is still recognised as the program's own, so its reply is still fetched


@pytest.mark.rule("D-98")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("name", ["implement", "code-review-1", "fix-1"])
def test_the_posted_prompt_tells_which_reader_its_reply_needs(name: str, lang: str) -> None:
    kind = {"implement": "implement", "code-review-1": "pr_review", "fix-1": "fix"}[name]
    new = xp.parse_exec_prompt(kind, (GOLDEN_EXEC / f"{name}.{lang}.md").read_text(encoding="utf-8"))
    old = xp.parse_exec_prompt(kind, (BEFORE / f"{name}.{lang}.md").read_text(encoding="utf-8"))
    assert new.json_reply is True and old.json_reply is False
    # everything else the program reads back is the same for both
    assert dataclasses.replace(new, json_reply=False) == old


@pytest.mark.rule("D-98")
def test_the_number_the_review_numbers_on_from_is_still_read_back() -> None:
    for lang, text in (("en", "numbered on from F7,"), ("hu", "F7-tól tovább számozva")):
        ctx = dataclasses.replace(XCTX_REVIEW, next_finding=7)
        body = xp.exec_prompt_body(xl_texts(), "pr_review", lang, ctx)
        assert text in body and xp.parse_exec_prompt("pr_review", body).next_finding == 7


# --- the reader is chosen by the posted prompt ----------------------------------------------------------------------------


def xl_texts() -> xp.ExecTexts:
    return xp.load_exec_texts(make_cfg().data_dir)


XCTX_REVIEW = xp.ExecContext(
    kind="pr_review", pr_url=PR_URL, head_sha="a" * 40, round=1, next_finding=1, github_owner="mimukodik"
)


def old_prompt(name: str) -> str:
    return (BEFORE / f"{name}.md").read_text(encoding="utf-8")


def stage1_comment(body: str, reply: str, cid: str = "p1", when: float = 1) -> Comment:
    return Comment(cid, at(when), None, PROGRAM_ID, body, session("complete", body=reply))


def stage1_decision(prompt_body: str, reply: str, kind: str = "elaborate"):
    labels = [EL] if kind == "elaborate" else [PRV, LABELS.types["Bug"]]
    s = snap(labels, history=[hist(0, PROGRAM_ID, add=[labels[0]])], comments=[stage1_comment(prompt_body, reply)])
    ps = logic.prompts_of(s, heads(), CFG)
    assert [p.kind for p in ps] == [kind]
    return logic.decide_in_progress(s, LABELS, TEAM, ps, CFG, logic.MISSING, templates(), None)


NEW_ELAB = (GOLDEN / "elaborate.en.md").read_text(encoding="utf-8")
OLD_ELAB = old_prompt("elaborate.en")
NEW_ELAB_HU = (GOLDEN / "elaborate.hu.md").read_text(encoding="utf-8")
OLD_ELAB_HU = old_prompt("elaborate.hu")


@pytest.mark.rule("D-98", "S1-3", "S1-11")
@pytest.mark.parametrize(
    ("prompt_body", "reply", "row"),
    [
        (NEW_ELAB, j_type("Bug"), "3"),
        (NEW_ELAB_HU, j_type("Bug"), "3"),
        (OLD_ELAB, "Summary: s\nType: Bug", "3"),
        (OLD_ELAB_HU, "Summary: s\nType: Bug", "3"),
        # the reader is the prompt's: a reply in the other shape is unreadable
        (NEW_ELAB, "Summary: s\nType: Bug", "11"),
        (OLD_ELAB, j_type("Bug"), "11"),
    ],
    ids=["new+json", "new+json hu", "old+lines", "old+lines hu", "new+lines", "old+json"],
)
def test_the_stage_1_decision_reads_the_reply_with_the_reader_of_its_prompt(prompt_body, reply, row) -> None:
    assert stage1_decision(prompt_body, reply).row == row


@pytest.mark.rule("D-98", "S1-11")
def test_the_stage_1_wrong_step_is_found_by_either_reader() -> None:
    new = stage1_decision(NEW_ELAB, j_verdict("Ready"))
    old = stage1_decision(OLD_ELAB, "Verdict: Ready")
    assert (new.row, new.reason) == (old.row, old.reason) == ("11", "R11_WRONG_STEP")


def stopped_in_triage(prompt_body: str, reply: str):
    """The program put pixi-needs-human on in Triage after the reply (row 4 writes no comment), then a person moved the issue to
    Backlog."""
    return snap(
        [NH], state="backlog",
        history=[hist(10, PROGRAM_ID, add=[NH]), hist(20, OTHER_HUMAN_ID, to_state="backlog", from_state="triage")],
        comments=[stage1_comment(prompt_body, reply, when=5)],
    )


@pytest.mark.rule("D-98", "D-61", "S1-4")
@pytest.mark.parametrize(
    ("prompt_body", "reply", "written"),
    [
        (NEW_ELAB, j_human("which API?"), "R14B_OTHER"),
        (OLD_ELAB, "Needs human: which API?", "R14B_OTHER"),
        (NEW_ELAB, j_type("Bug"), None),
        (OLD_ELAB, "Type: Bug", None),
        (OLD_ELAB, j_human("which API?"), None),  # an old prompt's reply is read by the line reader only
        (NEW_ELAB, "Needs human: which API?", None),
    ],
    ids=["new question", "old question", "new answer", "old answer", "old prompt json reply", "new prompt line reply"],
)
def test_the_removal_after_a_question_reads_the_old_reply_with_the_reader_of_its_prompt(prompt_body, reply, written) -> None:
    s = stopped_in_triage(prompt_body, reply)
    ps = logic.prompts_of(s, heads(), CFG)
    d = logic.decide_in_progress(s, LABELS, TEAM, ps, make_cfg(execute_enabled=True), logic.MISSING, None, None)
    assert d.reason == "R14_NEEDS_HUMAN_OUTSIDE_TRIAGE" and d.program_comment == written


@pytest.mark.rule("D-98", "S1-3")
@pytest.mark.parametrize(
    ("old", "reply"),
    [(False, j_type("Bug")), (True, "Summary: s\nType: Bug")],
    ids=["new prompt", "old prompt"],
)
def test_a_whole_round_fetches_and_reads_the_reply_of_either_prompt(monkeypatch, old: bool, reply: str) -> None:
    store = Store()
    issue = store.add_issue("BER-1", age_seconds=3600)
    store.human_change(issue, add=[EL], actor=PROGRAM_ID)
    rec = store.add_prompt(issue, "elaborate", status="complete", terminal_kind="response", terminal_body=reply)
    if old:
        rec.body = OLD_ELAB
    install(monkeypatch, store)
    run_schedule(FakeContext())
    assert PRV in issue.label_ids and EL not in issue.label_ids  # row 3, whichever prompt it answered


# --- stage 2 -------------------------------------------------------------------------------------------------------------


def exec_prompt_of(kind: str, body: str, reply: str) -> ExecPrompt:
    c = Comment("x1", at(1), None, PROGRAM_ID, body, session("complete", body=reply))
    prompts_ = exec_prompts_of(xsnap([], comments=[c]), exec_heads(), XCFG)
    assert [p.kind for p in prompts_] == [kind]
    return prompts_[0]


@pytest.mark.rule("D-98", "E15_UNREADABLE")
@pytest.mark.parametrize(
    ("kind", "name", "json_text", "line_text"),
    [
        ("implement", "implement.en", impl_reply(), f"PR: {PR_URL}\nPreview: https://p.example/431"),
        ("implement", "implement.hu", impl_reply(), f"PR: {PR_URL}\nPreview: https://p.example/431"),
        ("fix", "fix-1.en", fix_reply([(1, "Fixed", "x"), (2, "Fixed", "y")]), "Fixes:\n- F1: Fixed — x\n- F2: Fixed — y\nCI: green\nPreview: https://p.example/431"),
        ("pr_review", "code-review-1.en", review_reply("Approve"), None),
    ],
)
def test_the_stage_2_reply_is_read_with_the_reader_of_its_prompt(kind, name, json_text, line_text) -> None:
    old_body = old_prompt(name)
    new_body = (GOLDEN_EXEC / f"{name}.md").read_text(encoding="utf-8")
    new, old = exec_prompt_of(kind, new_body, json_text), exec_prompt_of(kind, old_body, json_text)
    assert new.meta.json_reply and not old.meta.json_reply
    assert reply_of(new, XCFG).status == "ok"
    assert reply_of(old, XCFG).status == "unreadable"  # a json reply to an old prompt is not a line reply
    if line_text is not None:
        assert reply_of(exec_prompt_of(kind, old_body, line_text), XCFG).status == "ok"
        assert reply_of(exec_prompt_of(kind, new_body, line_text), XCFG).status == "unreadable"


@pytest.mark.rule("D-98", "E15_UNREADABLE")
def test_the_stage_2_decision_says_what_the_prompt_expected() -> None:
    new = issue(("implement", "I opened a pull request."))
    old = dataclasses.replace(
        new, comments=tuple(dataclasses.replace(c, body=old_prompt("implement.en")) if c.user_id == PROGRAM_ID else c for c in new.comments)
    )
    for s, expected in ((new, xl.EXPECTED_REPLY["implement"]), (old, xl.EXPECTED_REPLY_LINES["implement"])):
        d = decide(s, tries=3, code="format")
        assert d.reason == "E15_UNREADABLE" and d.comment[1]["expected"] == expected
    assert xl.EXPECTED_REPLY.keys() == xl.EXPECTED_REPLY_LINES.keys()


@pytest.mark.rule("D-98")
def test_a_needs_human_block_keeps_the_pull_request_link_of_its_text() -> None:
    got = xp.parse_implement_json(needs_human_reply(f"the pull request {PR_URL} stays a draft"))
    assert got.status == "ok" and got.needs_human_pr_url == PR_URL
    assert xp.parse_fix_json(needs_human_reply("no link here")).needs_human_pr_url is None


def keys_of(reply: str) -> list[str]:
    return list(json.loads(reply.split(f"{FENCE}json\n", 1)[1].rsplit(f"\n{FENCE}", 1)[0]))


@pytest.mark.rule("D-98")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize(
    ("name", "reply"),
    [("implement", impl_reply()), ("fix-1", fix_reply([(1, "Fixed", "x")])), ("code-review-1", review_reply("Approve"))],
)
def test_the_reply_format_file_names_the_keys_the_reader_wants(name: str, lang: str, reply: str) -> None:
    """The formats are in the prompts repository (the fixture copy), not in the prompt; the prompt names the file."""
    step = {"implement": "implement", "fix-1": "fix", "code-review-1": "code-review"}[name]
    body = (FIXTURES / "templates" / lang / f"reply-{step}.md").read_text(encoding="utf-8")
    for key in keys_of(reply):
        assert f'"{key}"' in body, key
    prompt = (GOLDEN_EXEC / f"{name}.{lang}.md").read_text(encoding="utf-8")
    assert f"/{lang}/reply-{step}.md" in prompt and "```json\n{" not in prompt


# --- prompts posted with the formats inside them stay readable (the formats moved to the prompts repository) ------------------

INLINE = FIXTURES / "golden_inline_format"


@pytest.mark.rule("D-101", "S1-3", "S1-9")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize(
    ("kind", "reply", "row"), [("elaborate", j_type("Bug"), "3"), ("review", j_verdict("Needs human"), "9")]
)
def test_a_stage_1_prompt_with_the_format_inside_is_still_recognised_and_its_reply_read(lang, kind, reply, row) -> None:
    name = f"{kind}.{lang}.md" if kind == "elaborate" else f"review.{lang}.Bug.md"
    body = (INLINE / name).read_text(encoding="utf-8")
    new = (GOLDEN / name).read_text(encoding="utf-8")
    assert prompts.json_reply_prompt(body) and prompts.json_reply_prompt(new)
    assert "reply-" in new and "reply-" not in body  # the new one names a file, the old one holds the formats
    assert stage1_decision(body, reply, kind).row == row


@pytest.mark.rule("D-101", "E15_UNREADABLE")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize(
    ("kind", "name", "json_text"),
    [
        ("implement", "implement", impl_reply()),
        ("fix", "fix-1", fix_reply([(1, "Fixed", "x"), (2, "Fixed", "y")])),
        ("pr_review", "code-review-1", review_reply("Approve")),
    ],
)
def test_a_stage_2_prompt_with_the_formats_inside_is_still_read_back_and_its_reply_read(kind, name, json_text, lang) -> None:
    inline = (INLINE / f"{name}.{lang}.md").read_text(encoding="utf-8")
    new = (GOLDEN_EXEC / f"{name}.{lang}.md").read_text(encoding="utf-8")
    meta_inline, meta_new = xp.parse_exec_prompt(kind, inline), xp.parse_exec_prompt(kind, new)
    assert meta_inline.json_reply and meta_new.json_reply
    assert meta_inline == meta_new  # the pull request, the round, the commit, the findings and the next number: all unchanged
    assert reply_of(exec_prompt_of(kind, inline, json_text), XCFG).status == "ok"
    assert reply_of(exec_prompt_of(kind, new, json_text), XCFG).status == "ok"


@pytest.mark.rule("D-101", "E15_UNREADABLE")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("kind", ["implement", "pr_review", "fix"])
def test_a_send_back_appended_to_a_prompt_that_names_a_file_is_read_back(kind: str, lang: str) -> None:
    """The send-back paragraph is read from the end of the posted prompt: it still is, after the formats left the prompt."""
    from _mi_issue_forge_exec_fakes import ctx_for

    sent = xp.FixFirst(2, 3, "format", xp.fix_first_text("format", kind, lang, problem=xp.ReplyProblem("no_block", {})))
    body = xp.exec_prompt_body(xl_texts(), kind, lang, ctx_for(kind, fix_first=sent))
    meta = xp.parse_exec_prompt(kind, body)
    assert meta.json_reply and meta.fix_first is not None
    assert (meta.fix_first.try_no, meta.fix_first.max_tries) == (2, 3)
