"""A temporary owner decision: the setting GUIDES_REPOS and the decisions that carry it into the prompts.

The prompt bytes are pinned by the goldens (``test_mi_issue_forge_exec_prompts`` and ``test_mi_issue_forge_prompts``); this
file tests the setting, its check, and which prompts of an issue point at the repository's HOW_TO guides.
"""

from __future__ import annotations

import dataclasses

import pytest
from _mi_issue_forge_exec_fakes import (
    BUG,
    CFG,
    CHANGES,
    E2_HISTORY,
    IMPL,
    NH,
    PR_URL,
    decide_start,
    gh_view,
    happy_store,
    human,
    impl_reply,
    impl_step,
    issue,
    review_step,
    view,
    with_cfg,
    xsnap,
)
from _mi_issue_forge_exec_resume_fakes import REQUEST, todo
from _mi_issue_forge_fakes import make_cfg

import mi_issue_forge.exec_logic as xl_mod
import mi_issue_forge.workflow as entry
from mi_issue_forge.config import config_from_module

AN = "https://github.com/mimukodik/agent-native/pull/270"
LISTED = ("mimukodik/agent-native",)


def described(repo: str | None) -> str:
    return "## Context\n- Repository: " + (f"mimukodik/{repo}" if repo else "<owner/repo>") + "\n- Code read at: abc\n"


def listed_cfg(*repos: str):
    return with_cfg(guides_repos=repos or LISTED)


# --- the setting -------------------------------------------------------------------------------------------------------------


@pytest.mark.shipped_switches
@pytest.mark.rule("D-96")
def test_the_shipped_list_is_the_one_repository_of_the_owner() -> None:
    assert entry.GUIDES_REPOS == ["mimukodik/agent-native"]
    assert config_from_module(entry).guides_repos == ("mimukodik/agent-native",)


@pytest.mark.rule("D-96")
def test_the_list_is_read_at_call_time_and_may_be_empty(monkeypatch) -> None:
    assert config_from_module(entry).guides_repos == ()  # conftest pins the list empty for the behaviour tests
    monkeypatch.setattr(entry, "GUIDES_REPOS", ["a/b", "c-d/e.f"])
    assert config_from_module(entry).guides_repos == ("a/b", "c-d/e.f")
    monkeypatch.setattr(entry, "GUIDES_REPOS", [])
    assert config_from_module(entry).guides_repos == ()
    assert make_cfg().guides_repos == ()


@pytest.mark.rule("D-96")
@pytest.mark.parametrize(
    ("value", "error"),
    [
        ("mimukodik/agent-native", TypeError),  # one bare string would iterate into characters
        (["agent-native"], ValueError),  # no owner
        (["mimukodik/"], ValueError),
        (["/agent-native"], ValueError),
        (["mimukodik/agent-native/extra"], ValueError),
        (["mimukodik/.."], ValueError),  # a part that is not a repository name
        (["../agent-native"], ValueError),
        (["mimukodik/agent native"], ValueError),
        (["mimukodik/agent-native\n"], ValueError),
        ([""], ValueError),
    ],
)
def test_a_list_that_is_not_owner_slash_name_is_refused(monkeypatch, value, error) -> None:
    monkeypatch.setattr(entry, "GUIDES_REPOS", value)
    with pytest.raises(error):
        config_from_module(entry)


# --- which prompts of an issue point at the guides -----------------------------------------------------------------------------


@pytest.mark.rule("D-96")
def test_the_pull_request_wins_and_the_description_is_used_before_there_is_one() -> None:
    cfg = listed_cfg()
    # no pull request yet (the implement step): the description's Repository line decides
    assert view(xsnap([IMPL], description=described("agent-native")), cfg).guides() is True
    assert view(xsnap([IMPL], description=described("mi-bolt")), cfg).guides() is False
    # a pull request: its repository decides, whatever the description says
    s = xsnap([IMPL], description=described("mi-bolt"))
    assert view(s, cfg).guides(AN) is True
    s = xsnap([IMPL], description=described("agent-native"))
    assert view(s, cfg).guides(PR_URL) is False
    # a pull request URL of another owner is no pull request: the description decides
    assert view(s, cfg).guides("https://github.com/other/agent-native/pull/1") is True
    # the list decides first: empty = never
    assert view(s, CFG).guides() is False and view(s, CFG).guides(AN) is False


@pytest.mark.rule("D-96")
def test_a_description_without_a_readable_repository_falls_back_to_the_pull_request_the_issue_follows() -> None:
    cfg = listed_cfg()
    s = issue(impl_step(impl_reply(pr=AN, preview=None)), description=described(None))
    assert view(s, cfg).guides() is True
    s = issue(impl_step(), description=described(None))  # the follow pull request is mi-bolt#431
    assert view(s, cfg).guides() is False
    assert view(xsnap([IMPL], description=described(None)), cfg).guides() is False  # nothing to read: today's prompt


@pytest.mark.rule("D-96")
def test_the_contexts_carry_the_decision() -> None:
    cfg = listed_cfg()
    store = happy_store()
    pr = gh_view(store).pr
    s = issue(impl_step(impl_reply(pr=AN, preview=None)), description=described("agent-native"))
    v = view(s, cfg)
    assert v.ctx_implement().guides is True
    assert v.ctx_implement(requests=()).guides is True
    assert v.ctx_review(AN, pr).guides is True and v.ctx_review(PR_URL, pr).guides is False
    assert v.ctx_fix(AN).guides is True and v.ctx_fix(PR_URL).guides is False
    other = view(s, CFG)
    assert not (other.ctx_implement().guides or other.ctx_review(AN, pr).guides or other.ctx_fix(AN).guides)


@pytest.mark.rule("D-96", "E1")
def test_e1_starts_with_the_guides_of_the_described_repository() -> None:
    d = decide_start(todo(description=described("agent-native")), cfg=listed_cfg())
    assert (d.row, d.reason) == ("E1", "E1_START") and d.prompt[1].guides is True
    d = decide_start(todo(description=described("mi-bolt")), cfg=listed_cfg())
    assert d.reason == "E1_START" and d.prompt[1].guides is False
    d = decide_start(todo(description=described("agent-native")))  # CFG: the list is empty
    assert d.prompt[1].guides is False


@pytest.mark.rule("D-96", "E19")
def test_e19_first_start_carries_the_guides_too() -> None:
    history = [*E2_HISTORY, human(8, add=[BUG], remove=[NH])]
    s = xsnap([], state="unstarted", code_type=BUG, history=history, comments=[REQUEST], description=described("agent-native"))
    d = decide_start(s, cfg=listed_cfg())
    assert d.reason == "E19_E2_FIRST_START" and d.prompt[1].guides is True and d.prompt[1].requests
    d = decide_start(s)
    assert d.reason == "E19_E2_FIRST_START" and d.prompt[1].guides is False


@pytest.mark.rule("D-96", "E14")
def test_a_retry_of_a_prompt_keeps_the_decision_of_its_repository() -> None:
    """``retry_context`` rebuilds the context of a prompt that is posted again: the guides come with it."""
    cfg = listed_cfg()
    s = issue(impl_step(impl_reply(pr=AN, preview=None)), review_step(CHANGES, pr_url=AN),
              description=described("mi-bolt"))
    v = view(s, cfg)
    review = next(p for p in v.ep if p.kind == "pr_review")
    gh = xl_mod.GhView("agent-native", 270, gh_view(happy_store()).pr)
    ctx = xl_mod.retry_context(v, review, gh)
    assert ctx is not None and ctx.guides is True  # the pull request is agent-native, the description says mi-bolt
    plain = xl_mod.retry_context(view(s, CFG), next(p for p in view(s, CFG).ep if p.kind == "pr_review"), gh)
    assert plain is not None and plain.guides is False
    assert dataclasses.replace(ctx, guides=False) == plain
