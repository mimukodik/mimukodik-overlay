"""mi-issue-forge concurrency slots: the pure record logic (slots.py)."""

from __future__ import annotations

from workflows.mi_issue_forge import slots as S

LIMITS = {"regular": 2, "extra": 1, "lease": 600.0, "queue_lease": 90.0}


def take(record, issue, now, *, returning=False, owner="", born=0.0):
    return S.take(
        record,
        issue_id=issue,
        key=issue.upper(),
        owner=owner or f"task-{issue}",
        returning=returning,
        now=now,
        born=born,
        **LIMITS,
    )


def test_new_issues_take_regular_slots_until_they_are_gone():
    record, kind = take(S.EMPTY, "a", 0)
    assert kind == "regular"
    record, kind = take(record, "b", 1)
    assert kind == "regular"
    record, kind = take(record, "c", 2)
    assert kind == ""  # a new issue never gets an extra slot
    assert [e["issue"] for e in record["queue"]] == ["c"]
    assert S.holding(record, "a") == "regular"
    assert S.holding(record, "c") == ""


def test_the_oldest_waiting_issue_goes_first():
    record = take(take(S.EMPTY, "a", 0)[0], "b", 0)[0]
    record = take(record, "c", 1)[0]
    record = take(record, "d", 2)[0]
    record = S.release(record, "a", "task-a")
    record, kind = take(record, "d", 3)
    assert kind == ""  # c waits longer
    record, kind = take(record, "c", 4)
    assert kind == "regular"
    assert [e["issue"] for e in record["queue"]] == ["d"]


def test_a_returning_issue_gets_an_extra_slot_and_goes_before_new_ones():
    record = take(take(S.EMPTY, "a", 0)[0], "b", 0)[0]
    record = take(record, "n", 1)[0]  # a new issue waits
    record, kind = take(record, "r", 2, returning=True)
    assert kind == "extra"
    record, kind = take(record, "r2", 3, returning=True)
    assert kind == ""
    order = [e["issue"] for e in record["queue"]]
    assert order == ["r2", "n"]  # returning first, then the older new one
    record = S.release(record, "a", "task-a")
    record, kind = take(record, "n", 4)
    assert kind == ""  # r2 is ahead
    record, kind = take(record, "r2", 5, returning=True)
    assert kind == "regular"


def test_a_fresh_run_of_a_queued_issue_clears_an_older_runs_returning_flag():
    # a and b hold the regular slots, c the extra one. A gate run of x queues
    # as returning, then a new issue y; x goes back to Triage and a fresh run
    # of x takes the entry over without the returning flag.
    record = take(S.EMPTY, "a", 0)[0]
    record = take(record, "b", 0)[0]
    record, kind = take(record, "c", 1, returning=True)
    assert kind == "extra"
    record, kind = take(record, "x", 2, returning=True, owner="old")
    assert kind == ""
    record, kind = take(record, "y", 3)
    assert kind == ""
    assert [e["issue"] for e in record["queue"]] == ["x", "y"]
    record, kind = take(record, "x", 4, returning=False, owner="new")
    assert kind == ""
    entry = next(e for e in record["queue"] if e["issue"] == "x")
    assert entry["returning"] is False
    assert entry["owner"] == "new"
    record = S.release(record, "c", "task-c")
    # The free extra slot goes to nobody: x is no longer a returning issue.
    record, kind = take(record, "x", 5, returning=False, owner="new")
    assert kind == ""
    record, kind = take(record, "y", 6)
    assert kind == ""
    assert record["holders"].get("x") is None


def test_a_later_run_takes_the_slot_over_and_a_release_needs_the_owner():
    record, _ = take(S.EMPTY, "a", 0, owner="old", born=0)
    record, kind = take(record, "a", 1, owner="new", born=1)
    assert kind == "regular"
    assert record["holders"]["a"]["owner"] == "new"
    # The earlier run neither takes it back nor renews it.
    assert take(record, "a", 2, owner="old", born=0) == (record, S.TAKEN)
    assert S.renew(record, "a", "old", 2, 600.0, born=0) == (record, S.TAKEN)
    assert S.adopt(record, "a", "old", 2, 600.0, born=0) == (record, S.TAKEN)
    assert S.release(record, "a", "old") == record  # the superseded run frees nothing
    assert S.holding(S.release(record, "a", "new"), "a") == ""
    assert S.holding(S.release(record, "a", None), "a") == ""
    record, kind = S.adopt(record, "a", "third", 2, 600.0, born=2)
    assert (kind, record["holders"]["a"]["owner"]) == ("regular", "third")
    assert S.adopt(S.EMPTY, "a", "third", 2, 600.0) == (S.EMPTY, "")


def test_leases_run_out_for_dead_holders_and_waiters():
    record = take(take(S.EMPTY, "a", 0)[0], "b", 0)[0]
    record = take(record, "c", 1)[0]
    # "a" renews its lease, "b" is dead, "c" stopped waiting.
    record, held = S.renew(record, "a", "task-a", 500, 600.0)
    assert held == "held" and record["holders"]["a"]["until"] == 1100
    record, kind = take(record, "d", 700)
    assert kind == "regular"  # b's lease ran out at 600, c's queue entry at 91
    assert set(record["holders"]) == {"a", "d"}
    assert record["queue"] == []


def test_renew_writes_only_in_the_second_half_of_the_lease_and_notices_a_lost_slot():
    record = take(S.EMPTY, "a", 0)[0]
    same, held = S.renew(record, "a", "task-a", 100, 600.0)
    assert held == "held" and same == record
    # An earlier run of the issue holding it (a resumed run's predecessor).
    assert S.renew(record, "a", "later", 400, 600.0, born=5) == (record, "lost")
    assert S.renew(record, "a", "task-a", 700, 600.0) == (record, "lost")
    assert S.renew(S.EMPTY, "a", "task-a", 400, 600.0) == (S.EMPTY, "lost")
    renewed, held = S.renew(record, "a", "task-a", 100, 600.0, full=True)
    assert held == "held" and renewed["holders"]["a"]["until"] == 700


def test_leaving_the_queue_and_dropping_finished_holders():
    record = take(take(S.EMPTY, "a", 0)[0], "b", 0)[0]
    record = take(record, "c", 1)[0]
    assert S.leave_queue(record, "c", "task-c")["queue"] == []
    assert S.leave_queue(record, "c", "other")["queue"] != []
    assert set(S.drop(record, ["a", "x"])["holders"]) == {"b"}
    assert S.holders(record) == {"a": "A", "b": "B"}


def test_a_broken_or_missing_record_counts_as_empty():
    assert S.normalized(None) == S.EMPTY
    assert S.normalized("junk") == S.EMPTY
    assert S.normalized({"holders": [], "queue": {}}) == S.EMPTY
    record, kind = take({"holders": {"x": "junk"}, "queue": ["junk"]}, "a", 0)
    assert kind == "regular"
    assert set(record["holders"]) == {"a"}


# ------------------------------------------------------------------ priority


def ptake(record, issue, now, *, priority=None, returning=False, owner=""):
    return S.take(
        record,
        issue_id=issue,
        key=issue.upper(),
        owner=owner or f"task-{issue}",
        returning=returning,
        now=now,
        priority=priority,
        **LIMITS,
    )


def bnd(record, issue, now, at=True):
    return S.boundary(
        record,
        issue,
        f"task-{issue}",
        now,
        at=at,
        regular=LIMITS["regular"],
        extra=LIMITS["extra"],
        lease=LIMITS["lease"],
    )


def full_record():
    """a and b hold the regular slots, x the extra one."""
    record = take(take(S.EMPTY, "a", 0)[0], "b", 1)[0]
    record, kind = take(record, "x", 2, returning=True)
    assert kind == "extra"
    return record


def test_a_priority_issue_goes_first_and_takes_the_extra_slot_as_a_new_issue():
    record = take(take(S.EMPTY, "a", 0)[0], "b", 0)[0]
    record = take(record, "r", 1, returning=True)[0]  # takes the extra slot
    record = take(record, "n", 2)[0]  # a new issue waits
    record = S.release(record, "r", "task-r")
    record, kind = ptake(record, "p", 3, priority=3.0)
    assert kind == "extra"  # a new priority issue may take the extra slot
    assert record["holders"]["p"]["priority"] is True
    assert [e["issue"] for e in record["queue"]] == ["n"]


def test_priority_issues_go_in_the_order_their_label_was_added():
    record = full_record()
    record = ptake(record, "p2", 5, priority=20.0)[0]
    record = ptake(record, "p1", 6, priority=10.0)[0]
    record = take(record, "r", 7, returning=True)[0]
    assert [e["issue"] for e in record["queue"]] == ["p1", "p2", "r"]
    # The label taken off: the issue goes back to its normal place.
    record = ptake(record, "p2", 8, priority=None)[0]
    assert [e["issue"] for e in record["queue"]] == ["p1", "r", "p2"]


def test_a_priority_issue_takes_the_slot_of_the_latest_holder_at_a_step_boundary():
    record = full_record()
    record = bnd(record, "a", 3, True)[0]
    record = bnd(record, "b", 4, True)[0]
    # x runs an agent turn: not at a boundary, so it keeps its slot.
    record, kind = ptake(record, "p", 5, priority=5.0)
    assert kind == "regular"  # b's slot: b started later than a
    assert set(record["holders"]) == {"a", "x", "p"}
    assert record["queue"][0]["issue"] == "b" and record["queue"][0]["yielded"]
    assert S.renew(record, "b", "task-b", 6, 600.0)[1] == S.YIELDED
    # b waits before returning issues; the next priority issue takes a's slot,
    # as a is still at its boundary, and a waits after b.
    record = take(record, "r", 7, returning=True)[0]
    record, kind = ptake(record, "q", 8, priority=8.0)
    assert kind == "regular" and set(record["holders"]) == {"x", "p", "q"}
    assert [e["issue"] for e in record["queue"]] == ["b", "a", "r"]


def test_the_run_that_started_latest_gives_way_not_the_latest_slot_taker():
    # a's run started at 0 and came back for its slot at 5 (after a gate);
    # b's run started at 1. b started later, so b gives way.
    record = take(S.EMPTY, "b", 1)[0]
    record = S.take(
        record,
        issue_id="a",
        key="A",
        owner="task-a",
        returning=True,
        now=5,
        born=0.0,
        **LIMITS,
    )[0]
    record = S.take(
        record,
        issue_id="x",
        key="X",
        owner="task-x",
        returning=True,
        now=6,
        born=6.0,
        **LIMITS,
    )[0]
    record["holders"]["b"]["born"] = 1.0
    record = bnd(record, "a", 7, True)[0]
    record = bnd(record, "b", 7, True)[0]
    record, kind = ptake(record, "p", 8, priority=8.0)
    assert kind == "regular"
    assert set(record["holders"]) == {"a", "x", "p"}


def test_without_a_holder_at_a_boundary_the_first_one_to_reach_one_gives_way():
    record = full_record()
    record, kind = ptake(record, "p", 3, priority=3.0)
    assert kind == ""  # every holder runs an agent turn
    record, status = bnd(record, "x", 4, True)
    assert status == S.YIELDED
    assert record["holders"]["p"]["kind"] == "extra"  # handed over at once
    assert record["holders"]["p"]["owner"] == "task-p"
    assert [e["issue"] for e in record["queue"]] == ["x"]
    # The priority run takes over the slot it was given.
    record, kind = ptake(record, "p", 5, priority=3.0)
    assert kind == "extra"
    # x takes the next free slot, before any returning issue.
    record = take(record, "r", 6, returning=True)[0]
    record = S.release(record, "a", "task-a")
    assert take(record, "r", 7, returning=True)[1] == ""
    assert take(record, "x", 8, returning=True)[1] == "regular"


def test_a_boundary_without_a_waiting_priority_issue_only_marks_the_holder():
    record = full_record()
    record = take(record, "n", 3)[0]  # a new issue waits, no priority
    record, status = bnd(record, "a", 4, True)
    assert status == "held" and record["holders"]["a"]["boundary"] is True
    record, status = bnd(record, "a", 5, False)
    assert status == "held" and record["holders"]["a"]["boundary"] is False
    record = bnd(record, "a", 5, True)[0]
    renewed, held = S.renew(record, "a", "task-a", 6, 600.0, full=True)
    assert held == "held" and renewed["holders"]["a"]["boundary"] is False
    assert bnd(record, "zz", 7, True) == (record, "lost")


def test_priority_holders_never_give_their_slot_to_another_priority_issue():
    record = take(S.EMPTY, "a", 0)[0]
    record = ptake(record, "p1", 1, priority=1.0)[0]
    record = ptake(record, "p2", 2, priority=2.0, returning=True)[0]  # extra
    record = bnd(record, "p1", 3, True)[0]
    record = bnd(record, "p2", 3, True)[0]
    record, kind = ptake(record, "p3", 4, priority=4.0)
    assert kind == ""  # only a, not at a boundary, could give way
    record, status = bnd(record, "a", 5, True)
    assert status == S.YIELDED and record["holders"]["p3"]["kind"] == "regular"
