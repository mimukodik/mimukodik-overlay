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
