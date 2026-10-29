"""mi-issue-forge concurrency slots: the pure record logic (slots.py)."""

from __future__ import annotations

from workflows.mi_issue_forge import slots as S

LIMITS = {"regular": 2, "extra": 1}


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


def test_an_older_run_never_changes_or_drops_a_newer_runs_queue_entry():
    # a and b hold the regular slots. The newer run of x (born 10, a new
    # Triage entry) queues; the older run of x (born 5), still queued as a
    # returning issue, looks again.
    record = take(take(S.EMPTY, "a", 0)[0], "b", 0)[0]
    record, kind = take(record, "x", 2, owner="new", born=10.0)
    assert kind == ""
    queued = S.normalized(record)
    record, kind = take(record, "x", 3, returning=True, owner="old", born=5.0)
    assert kind == S.TAKEN  # the older run is superseded
    assert record == queued
    # Leaving the queue (superseded) does not take the newer run's place.
    assert S.release(record, "x", "old") == queued
    assert S.release(record, "x", "old") == queued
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
    assert S.renew(record, "a", "old", 2, born=0) == (record, S.TAKEN)
    assert S.adopt(record, "a", "old", 2, born=0) == (record, S.TAKEN)
    assert S.release(record, "a", "old") == record  # the superseded run frees nothing
    assert S.holding(S.release(record, "a", "new"), "a") == ""
    record, kind = S.adopt(record, "a", "third", 2, born=2)
    assert (kind, record["holders"]["a"]["owner"]) == ("regular", "third")
    assert S.adopt(S.EMPTY, "a", "third", 2) == (S.EMPTY, "")


def test_a_resumed_run_drops_the_queue_entry_of_the_run_it_follows():
    # a and b hold the regular slots, c the extra one. The stopped run of x
    # waited at the head of the queue (returning); the resumed run adopts.
    record = take(take(S.EMPTY, "a", 0)[0], "b", 0)[0]
    record = take(record, "c", 0, returning=True)[0]
    record = take(record, "n", 1)[0]
    record, kind = take(record, "x", 2, returning=True, owner="old", born=1.0)
    assert kind == ""
    assert [e["issue"] for e in record["queue"]] == ["x", "n"]
    adopted, kind = S.adopt(record, "x", "new", 3, born=3.0)
    assert kind == ""  # no slot to take over
    assert [e["issue"] for e in adopted["queue"]] == ["n"]  # x no longer blocks
    # A later run's entry stays.
    assert S.adopt(record, "x", "older", 3, born=0.5)[0] == record


def test_records_stay_held_without_a_state_check():
    record = take(take(S.EMPTY, "a", 0)[0], "b", 0)[0]
    record = take(record, "c", 1)[0]
    record, held = S.renew(record, "a", "task-a", 500)
    assert held == "held"
    record, kind = take(record, "d", 10**15)
    assert kind == ""
    assert set(record["holders"]) == {"a", "b"}
    assert [e["issue"] for e in record["queue"]] == ["c", "d"]


def test_renew_checks_ownership_and_notices_a_lost_slot():
    record = take(S.EMPTY, "a", 0)[0]
    same, held = S.renew(record, "a", "task-a", 100)
    assert held == "held" and same == record
    assert S.renew(record, "a", "later", 400, born=5) == (record, "lost")
    assert S.renew(record, "a", "task-a", 10**15) == (record, "held")
    assert S.renew(S.EMPTY, "a", "task-a", 400) == (S.EMPTY, "lost")
    renewed, held = S.renew(record, "a", "task-a", 100, full=True)
    assert held == "held" and renewed["holders"]["a"]["boundary"] is False


def test_leaving_the_queue_and_dropping_ownerless_holders():
    record = take(take(S.EMPTY, "a", 0)[0], "b", 0)[0]
    record = take(record, "c", 1)[0]
    assert S.release(record, "c", "task-c")["queue"] == []
    assert S.release(record, "c", "other")["queue"] != []
    # A held entry stays: only the entries that name no run go by their issue.
    assert set(S.drop(record, ["a", "x"])["holders"]) == {"a", "b"}
    assert S.holders(record) == {"a": "A", "b": "B"}


def test_drop_leaves_a_named_entry_that_got_an_owner():
    # The engine picked the entry while it named no run; a run took it over
    # before the engine's write, so the write leaves it in place.
    old = {"holders": {"a": {"kind": "regular", "key": "A", "since": 0}}}
    taken = take(old, "a", 1)[0]
    assert taken["holders"]["a"]["owner"] == "task-a"
    assert S.drop(taken, ["a"])["holders"] == taken["holders"]
    assert S.drop(old, ["a"])["holders"] == {}


def test_a_broken_or_missing_record_counts_as_empty():
    assert S.normalized(None) == S.EMPTY
    assert S.normalized("junk") == S.EMPTY
    assert S.normalized({"holders": [], "queue": {}}) == S.EMPTY
    record, kind = take({"holders": {"x": "junk"}, "queue": ["junk"]}, "a", 0)
    assert kind == "regular"
    assert set(record["holders"]) == {"a"}


# ------------------------------------------------------------------ priority


def ptake(
    record, issue, now, *, priority=None, returning=False, owner="", bell="", known=None
):
    return S.take(
        record,
        issue_id=issue,
        key=issue.upper(),
        owner=owner or f"task-{issue}",
        returning=returning,
        now=now,
        priority=priority,
        bell=bell,
        known=known,
        **LIMITS,
    )


def bnd(record, issue, now, at=S.WORK, priority=None):
    """`at`: WORK (no agent works on the issue), PERSON, or False (a turn)."""
    return S.boundary(
        record,
        issue,
        f"task-{issue}",
        now,
        at=at,
        regular=LIMITS["regular"],
        extra=LIMITS["extra"],
        priority=priority,
    )


def full_record():
    """a and b hold the regular slots, x the extra one; all three are in an
    agent turn (`boundary` False)."""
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
    assert record["holders"]["p"]["priority"] == 3.0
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


def test_a_holder_no_agent_works_on_gives_way_never_one_in_an_agent_turn():
    # A implements (agent turn), B waits for CI, C waits at Gate 2: D takes
    # B's or C's slot, the one whose run started later, never A's.
    record = take(S.EMPTY, "a", 0, born=0.0)[0]
    record = take(record, "b", 1, born=1.0)[0]
    record = S.take(
        record,
        issue_id="c",
        key="C",
        owner="task-c",
        returning=True,
        now=2,
        born=2.0,
        **LIMITS,
    )[0]
    record = bnd(record, "b", 3, S.WORK)[0]
    record = bnd(record, "c", 3, S.PERSON)[0]
    record, kind = ptake(record, "d", 4, priority=4.0)
    assert kind == "extra"  # c's slot: c started after b
    assert set(record["holders"]) == {"a", "b", "d"}
    record, kind = ptake(record, "e", 5, priority=5.0)
    assert kind == "regular" and set(record["holders"]) == {"a", "d", "e"}
    # a never gave way: it was in an agent turn the whole time.
    assert record["holders"]["a"]["boundary"] is False


def test_the_run_that_started_latest_gives_way_not_the_latest_slot_taker():
    # a's run started at 0 and came back for its slot at 5 (after a gate);
    # b's run started at 1. b started later, so b gives way.
    record = take(S.EMPTY, "b", 1, born=1.0)[0]
    record = take(record, "a", 5, returning=True, born=0.0)[0]
    record = take(record, "x", 6, returning=True, born=6.0)[0]
    record = bnd(record, "a", 7)[0]
    record = bnd(record, "b", 7)[0]
    record, kind = ptake(record, "p", 8, priority=8.0)
    assert kind == "regular"
    assert set(record["holders"]) == {"a", "x", "p"}


def test_a_holder_without_the_label_gives_way_before_a_priority_holder():
    # a has no label and started first; q's run started later but q has a
    # pixi-priority added after p's. The issue without the label goes first.
    record = take(S.EMPTY, "a", 0, born=0.0)[0]
    record = take(record, "q", 1, born=5.0)[0]
    record = take(record, "x", 2, returning=True)[0]
    record = bnd(record, "a", 3)[0]
    record = bnd(record, "q", 3, priority=9.0)[0]
    record, kind = ptake(record, "p", 4, priority=8.0)
    assert kind == "regular"
    assert set(record["holders"]) == {"q", "x", "p"}


def test_with_every_holder_in_an_agent_turn_the_first_to_stop_hands_over_and_rings():
    record = full_record()
    record, kind = ptake(record, "p", 3, priority=3.0, bell="bell-p-1")
    assert kind == ""  # every holder runs an agent turn
    record, (status, bell) = bnd(record, "x", 4, S.WORK)
    assert (status, bell) == (S.YIELDED, "bell-p-1")
    assert record["holders"]["p"]["kind"] == "extra"  # handed over at once
    assert record["holders"]["p"]["owner"] == "task-p"
    assert record["holders"]["p"]["priority"] == 3.0
    # x was working (not waiting for a person): it queues at once.
    assert [(e["issue"], e["yielded"]) for e in record["queue"]] == [("x", True)]
    # The priority run takes over the slot it was given.
    record, kind = ptake(record, "p", 5, priority=3.0)
    assert kind == "extra"
    # x takes the next free slot, before any returning issue.
    record = take(record, "r", 6, returning=True)[0]
    record = S.release(record, "a", "task-a")
    assert take(record, "r", 7, returning=True)[1] == ""
    assert take(record, "x", 8, returning=True)[1] == "regular"


def test_a_run_that_gave_way_waiting_for_a_person_blocks_nobody_and_keeps_its_rank():
    record = full_record()
    record = bnd(record, "a", 3, S.PERSON)[0]  # a waits at a gate
    record, kind = ptake(record, "p", 4, priority=4.0)
    assert kind == "regular" and "a" not in record["holders"]
    assert record["queue"] == []  # no queue entry: the gate blocks nobody
    assert record["yielded"]["a"] == {"owner": "task-a", "born": 0.0}
    assert S.renew(record, "a", "task-a", 5)[1] == S.YIELDED
    # A state check leaves the mark available for adoption; a returning
    # issue queues, and when a's person decides, a still goes first.
    assert S.prune(record, {"task-a": "cancelled"})["yielded"] == {
        "a": {"owner": "task-a", "born": 0.0}
    }
    record = take(record, "r", 6, returning=True)[0]
    record, kind = take(record, "a", 7, returning=True)
    assert kind == "" and [e["issue"] for e in record["queue"]] == ["a", "r"]
    assert record["queue"][0]["yielded"]
    # It keeps its rank, also without its queue entry, until it gets a
    # slot; then the mark is gone.
    record = S.release(record, "b", "task-b")
    record["queue"] = [e for e in record["queue"] if e["issue"] != "a"]
    record, kind = take(record, "a", 8, returning=True)
    assert kind == "regular" and record["yielded"] == {}
    # Leaving the queue or releasing drops the mark; another run's leave does
    # not, and neither does a drop step that finds no holder for the issue:
    # the mark names a run, which only that run gives back.
    marked = bnd(full_record(), "b", 3, S.PERSON)[0]
    marked = ptake(marked, "p", 4, priority=4.0)[0]
    assert S.release(marked, "b", "task-other")["yielded"] != {}
    assert S.release(marked, "b", "task-b")["yielded"] == {}
    assert S.release(marked, "b", "task-b")["yielded"] == {}
    assert S.drop(marked, ["b"])["yielded"] == {"b": {"owner": "task-b", "born": 0.0}}
    assert S.normalized({"yielded": {"b": {}, "c": 1}})["yielded"] == {}


def test_a_mark_a_takeover_left_stays_when_the_drop_step_finds_no_holder():
    # The engine picked a's entry while no run owned it; before its drop step
    # ran, a new run of a took the entry over and gave way to a priority issue
    # at a person boundary, so the drop finds no holder for a. The new run's
    # mark stays: when the person decides, a still queues ahead of returning
    # issues.
    record = full_record()
    del record["holders"]["a"]["owner"]  # an entry from before owners
    record, kind = take(record, "a", 3, owner="run-2", born=5.0)
    assert kind == "regular"
    record, (status, _) = S.boundary(
        record, "a", "run-2", 4, at=S.PERSON, regular=2, extra=1
    )
    assert status == "held"
    record, kind = ptake(record, "p", 5, priority=5.0)
    assert kind == "regular" and "a" not in record["holders"]
    assert record["yielded"]["a"] == {"owner": "run-2", "born": 5.0}
    dropped = S.drop(record, ["a"])
    assert dropped["yielded"] == {"a": {"owner": "run-2", "born": 5.0}}


def test_a_priority_holder_gives_way_to_an_issue_whose_label_came_earlier():
    # P1 got the label at 14:00 in the Backlog, P2 at 14:05 in Triage and
    # took the last slot; P1 enters Triage at 14:10: P2 gives way at its next
    # step boundary.
    t1400, t1405, t1410 = 100.0, 105.0, 110.0  # label ordering timestamps
    record = take(take(S.EMPTY, "a", 0)[0], "b", 0)[0]
    record, kind = ptake(record, "p2", t1405, priority=t1405)
    assert kind == "extra"
    record, kind = ptake(record, "p1", t1410, priority=t1400, bell="bell-p1")
    assert kind == ""  # everybody is in an agent turn
    record, (status, bell) = bnd(record, "p2", t1410 + 60, priority=t1405)
    assert (status, bell) == (S.YIELDED, "bell-p1")
    assert record["holders"]["p1"]["kind"] == "extra"
    # The other way round, P2 waits: P1's label came first.
    record = S.release(record, "p2", "task-p2")
    record = ptake(record, "p2", t1410 + 61, priority=t1405)[0]
    record, (status, _) = bnd(record, "p1", t1410 + 62, priority=t1400)
    assert status == "held" and "p2" not in record["holders"]
    record, kind = ptake(record, "p2", t1410 + 63, priority=t1405)
    assert kind == "" and record["holders"]["p1"]["boundary"] == S.WORK


def test_a_label_counts_from_when_it_was_added_also_on_a_slot_taken_without_it():
    # b took its slot without the label; a person added it at 14:00. q's
    # label came at 14:05: b does not give way to q.
    record = full_record()
    record = bnd(record, "b", 5)[0]  # b waits for CI, record says no label
    record, kind = ptake(record, "q", 6, priority=200.0, known={"b": 100.0})
    assert kind == "" and "b" in record["holders"]
    assert record["holders"]["b"]["priority"] == 100.0
    # The holder's own renewal and boundary write its label time too.
    renewed = S.renew(full_record(), "a", "task-a", 7, priority=150.0)[0]
    assert renewed["holders"]["a"]["priority"] == 150.0
    marked = bnd(full_record(), "a", 7, priority=150.0)[0]
    assert marked["holders"]["a"]["priority"] == 150.0
    # A label read for an issue that holds no slot, or for the caller, is
    # ignored.
    record = ptake(full_record(), "q", 6, priority=200.0, known={"zz": 1.0, "q": 1.0})[
        0
    ]
    assert "zz" not in record["holders"]


def test_a_record_from_before_label_times_counts_a_priority_holder_as_first():
    record = full_record()
    record["holders"]["a"]["priority"] = True
    record["holders"]["b"]["priority"] = False
    normal = S.normalized(record)
    assert normal["holders"]["a"]["priority"] == 0.0
    assert normal["holders"]["b"]["priority"] is None


def test_a_slot_taken_while_waiting_for_a_person_is_marked_and_can_be_given_way():
    record = take(S.EMPTY, "a", 0)[0]
    record = take(record, "b", 0)[0]
    record, kind = S.take(
        record,
        issue_id="g",
        key="G",
        owner="task-g",
        returning=True,
        now=1,
        at_boundary=S.PERSON,  # back at a gate after a reaction
        **LIMITS,
    )
    assert kind == "extra" and record["holders"]["g"]["boundary"] == S.PERSON
    record, kind = ptake(record, "p", 2, priority=2.0)
    assert kind == "extra" and "g" not in record["holders"]


def test_a_boundary_uses_only_confirmed_active_entries():
    record = ptake(full_record(), "p", 3, priority=3.0)[0]
    record = S.prune(record, {"task-p": "cancelled"})
    record, (status, _) = bnd(record, "b", 4)
    assert status == "held" and "p" not in record["holders"]
    record = ptake(full_record(), "q", 4, priority=4.0)[0]
    record = S.prune(record, {"task-a": "failed"})
    record, (status, _) = bnd(record, "x", 5)
    assert status == "held" and "q" not in record["holders"]
    assert "a" not in record["holders"]


def test_a_boundary_without_a_waiting_priority_issue_only_marks_the_holder():
    record = full_record()
    record = take(record, "n", 3)[0]  # a new issue waits, no priority
    record, (status, _) = bnd(record, "a", 4)
    assert status == "held" and record["holders"]["a"]["boundary"] == S.WORK
    record, (status, _) = bnd(record, "a", 5, False)
    assert status == "held" and record["holders"]["a"]["boundary"] is False
    record = bnd(record, "a", 5)[0]
    renewed, held = S.renew(record, "a", "task-a", 6, full=True)
    assert held == "held" and renewed["holders"]["a"]["boundary"] is False
    assert bnd(record, "zz", 7) == (record, ("lost", ""))


def test_a_priority_holder_that_gave_way_keeps_its_rank_in_the_queue():
    # a holds a slot with its pixi-priority added at 50 and gives way to p1
    # (label at 40). It queues with that label time, so a second priority
    # issue, labelled later (60), stands behind it until a's run looks again.
    record = take(S.EMPTY, "a", 0, born=0.0)[0]
    record = take(record, "b", 1, born=1.0)[0]
    record = take(record, "x", 2, returning=True)[0]
    assert S.holding(record, "x") == "extra"
    record = bnd(record, "a", 3, S.WORK, priority=50.0)[0]
    record, kind = ptake(record, "p1", 4, priority=40.0)
    assert kind == "regular"
    record = ptake(record, "p2", 5, priority=60.0)[0]
    entry = next(e for e in record["queue"] if e["issue"] == "a")
    assert entry["priority"] == 50.0
    assert [e["issue"] for e in record["queue"]] == ["a", "p2"]
