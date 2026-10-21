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
