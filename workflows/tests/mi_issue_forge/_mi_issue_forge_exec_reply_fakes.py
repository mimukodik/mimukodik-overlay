"""Builders of the reply and decision tests of mi-issue-forge stage 2 (BER-980): a step in progress, its reply, the merge gate.

The leading underscore keeps this module out of host discovery and out of pytest collection. It belongs to the S5a slice
(``exec_logic``): new builders of the reply tests (the automatic send-back, the formatted problems, the merge gate's new
conditions) go here, not into ``_mi_issue_forge_exec_fakes``, which is frozen after the E19 redesign base (S0).
"""

from __future__ import annotations

from _mi_issue_forge_exec_fakes import (
    AM,
    CHANGES,
    CR,
    FIX,
    IMPL,
    NH,
    ctx_for,
    f,
    impl_step,
    issue,
    review_step,
    rounds_steps,
    xsession,
)


def approve_issue(n_fix=0, **kw):
    return issue(*rounds_steps(n_fix, final="approve"), **kw)


def at_label(label, **kw):
    """An issue that holds ``label`` of stage 2, in a shape that is right for it."""
    if label == IMPL:
        return issue(("implement", xsession("active")), **kw)
    if label == CR:
        return issue(impl_step(), ("pr_review", xsession("active"), ctx_for("pr_review")), **kw)
    if label == FIX:
        return issue(impl_step(), review_step(CHANGES), ("fix", xsession("active"), ctx_for("fix", findings=(f(1),))), **kw)
    if label == AM:
        return issue(*rounds_steps(0, "approve"), gate=AM, **kw)
    if label == NH:
        return issue(impl_step("Needs human: blocked"), gate=NH, **kw)
    raise AssertionError(label)
