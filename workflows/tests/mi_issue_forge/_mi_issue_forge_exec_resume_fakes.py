"""Builders of the E1, E2, E19, E21 tests of mi-issue-forge stage 2 (BER-980): an issue where a person took a gate label off.

The leading underscore keeps this module out of host discovery and out of pytest collection. It belongs to the S5b slice
(``exec_resume``, ``exec_timeline``): new builders of the start tests go here, not into ``_mi_issue_forge_exec_fakes``,
which is frozen after the E19 redesign base (S0).
"""

from __future__ import annotations

from _mi_issue_forge_exec_fakes import (
    AM,
    FIX,
    NH,
    OTHER_HUMAN_ID,
    happy_store,
    human,
    pcomment,
    prog,
    returned,
    rounds_steps,
    seconds,
    story,
    xsnap,
)
from _mi_issue_forge_fakes import at, comment

def todo(labels=(), history=(), comments=(), **kw):
    return xsnap(labels, state="unstarted", history=history, comments=comments, **kw)


REQUEST = comment("h", at(6), user_id=OTHER_HUMAN_ID, body="It is a bug, fix the cart button.")


def github_stopped_send_back(
    *stops, base=None, request="Please change the title.", answers=("Use the new copy too.",), via_label=False
):
    """BER-980 (c): a person sent the pull request back (a comment, awaiting_merge off) and the program stopped
    before the fix prompt, only because of a GitHub error (E25_*); the person then removes pixi-needs-human."""
    history, comments, _ = story(*rounds_steps(0, "approve"), gate=AM) if base is None else (list(base.history), list(base.comments), None)
    t = seconds(max(e.at for e in history))
    comments.append(comment("send-back", at(t + 3), user_id=OTHER_HUMAN_ID, body=request))
    history.append(human(t + 5, remove=[AM]))
    t += 10
    if via_label:
        # E21 applied (pixi-fixing on, SENT_BACK posted), the fix prompt was not; the next round's E6 hit the GitHub error
        history.append(prog(t, add=[FIX]))
        comments.append(pcomment("sbk", t + 1, "SENT_BACK"))
        t += 10
    for n, code in enumerate(stops):
        history.append(prog(t, add=[NH], remove=[FIX] if via_label and n == 0 else []))
        comments.append(pcomment(f"stop{n}", t + 1, code))
        comments.append(comment(f"answer{n}", at(t + 5), user_id=OTHER_HUMAN_ID, body=answers[n % len(answers)]))
        history.append(human(t + 10, remove=[NH]))
        t += 20
    return xsnap([], state="started", history=history, comments=comments)


def returned_gate_am(*steps, comment_body="Please change the title.", **kw):
    return returned(*steps, gate=AM, comment_body=comment_body, **kw)


# --- the redesign builders (BER-980, S5b): a stop answered by a person -------------------------------------------


def pr_link(n: int, repo: str = "mi-bolt") -> str:
    return f"https://github.com/mimukodik/{repo}/pull/{n}"


def pr_store(n: int = 431, ident: str | None = None, **changes):
    """The happy store with the pull request ``n`` (the fixtures are the derived mi-bolt#431 payload); with ``ident``
    its branch names that issue."""
    store = happy_store() if n == 431 else happy_store().happy("mi-bolt", n)
    raw = store.prs[("mi-bolt", n)]
    if ident is not None:
        raw["head"]["ref"] = f"eggp/{ident.lower()}-the-fix"
    for key, value in changes.items():
        if key == "base":
            raw["base"]["ref"] = value
        elif key == "head_ref":
            raw["head"]["ref"] = value
        elif key == "head_sha":
            raw["head"]["sha"] = value
        else:
            raw[key] = value
    return store


def answered(
    *steps,
    gate=NH,
    stop=None,
    stop_params=None,
    comments=(("It is done, please go on.", 3),),
    removal=5,
    ident="BER-1",
    state="started",
    after=(),
    **kw,
):
    """An issue where the program stopped on ``gate`` (the last write of ``steps``), wrote the program comment ``stop`` with
    ``stop_params``, and a person wrote ``comments`` ((body, seconds after the stop)) and took the gate label off after
    ``removal`` seconds. ``after`` are more history entries / comments of the test, added as they are."""
    history, comments_, _ = story(*steps, gate=gate)
    t = seconds(max(e.at for e in history))
    if stop:
        comments_.append(pcomment("stop", t + 1, stop, **(stop_params or {})))
    for k, (body, dt) in enumerate(comments):
        comments_.append(comment(f"hq{k}", at(t + dt), user_id=OTHER_HUMAN_ID, body=body))
    history.append(human(t + removal, remove=[gate]))
    for item in after:
        (comments_ if hasattr(item, "body") else history).append(item)
    return xsnap([], state=state, history=history, comments=comments_, identifier=ident, **kw)


def swapped(
    *steps,
    to,
    gate=NH,
    stop=None,
    stop_params=None,
    comments=(("Please go on with this step.", 3),),
    removal=5,
    ident="BER-1",
    state="started",
    **kw,
):
    """Like ``answered``, but the person swapped the gate label for the working label ``to`` in one write (D-40)."""
    history, comments_, _ = story(*steps, gate=gate)
    t = seconds(max(e.at for e in history))
    if stop:
        comments_.append(pcomment("stop", t + 1, stop, **(stop_params or {})))
    for k, (body, dt) in enumerate(comments):
        comments_.append(comment(f"hq{k}", at(t + dt), user_id=OTHER_HUMAN_ID, body=body))
    history.append(human(t + removal, add=[to], remove=[gate]))
    return xsnap([to], state=state, history=history, comments=comments_, identifier=ident, **kw)


def removal_time(s) -> float:
    """The time (seconds) of the person's newest history entry."""
    return seconds(max(e.at for e in s.history if e.actor_id == OTHER_HUMAN_ID))
