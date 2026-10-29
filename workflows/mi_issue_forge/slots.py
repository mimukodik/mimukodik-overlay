"""Concurrency slots: how many issues mi-issue-forge works on at the same time.

One record in the workflow's key-value store holds every holder and the queue.
The engine changes it with compare-and-swap writes (`ctx.kv_put(...,
expected=...)`); the functions here only compute the new record, so they are
pure; timestamps order entries, never expire them.

- Regular slots (`MI_ISSUE_FORGE_REGULAR_SLOTS`, default 2): an issue holds
  one from its start (after the grace period) to the end of its run, except
  while it waits for a person past the grace period.
- Extra slots (`MI_ISSUE_FORGE_EXTRA_SLOTS`, default 1): only for a returning
  issue (a person reacted after it gave its slot up, or a mode switch resumed
  it) when every regular slot is taken. A new issue never gets one.
- Queue: priority issues first (`pixi-priority`, in the order their label was
  added), then issues that gave their slot to a priority issue (`yielded`),
  then returning issues, then new ones, each oldest first. Only the head of
  the queue may take a slot, so a new issue never overtakes.
- Priority: a priority issue (a person added `pixi-priority`) takes a free
  regular slot, else the extra one (also as a new issue). When both are
  taken, a holder that no agent works on right now (`boundary`: WORK or
  PERSON; never during an agent turn) and that stands behind it in label
  order (no label, or a later one) gives it its slot: without the label the
  run that started latest first, then the latest label. With no such holder
  the first one to stop its agent turn or to start waiting for a person
  hands its slot over (`boundary`), and the caller rings the new holder's
  `bell` so it starts at once.
  The holder that gave way gets a `yielded` mark without a time limit: when
  its run asks for a slot again it queues right after the priority issues,
  until it gets a slot. The yielded mark keeps only the run (`owner` and
  `born`). A holder that carried a `pixi-priority` of its own keeps its
  rank: the queue entry a give-way writes carries the label's time, and one
  that gave way while waiting for a person has no queue entry, so its next
  take queues by the label time it reads then. A run that was working also
  queues at once (it asks again at its next check); one waiting for a person
  does not, so it blocks nobody until the person reacts.
- Runs of one issue: a holder or queue entry names the run that holds it
  (`owner`) and when that run began (`born`, its first slot step). A later
  run of the issue (a resumed run, or one for a new Triage entry) takes the
  slot or the queue entry over, but only while the entry is still in the
  record: a run of another issue that looks first drops an ended run's entry
  (see Run state). An older run never takes a later run's entry back.
- Run state: the engine asks the platform about the owners of other issues at
  every look. Inactive runs lose their holders and queue entries; active runs
  keep them. A run that a mode switch started also gets the task ids of every
  run the switch stopped that gets a continuation (`resume_stopped`). Its
  first action in `run()` writes `continuing[issue id] = ctx.task_id` with
  compare-and-swap, in a top-level durable slot step before `resume()` reads
  saved state. Listed owners are left alone while their marked continuation
  is active, and while they have no marker and their issue is still open: the
  engine reads that issue from the tracker, and a closed one (completed or
  canceled) gets no continuation, so the entry is checked like any other and
  goes only if the owner is inactive too. A failed read keeps the entry
  protected and logs `mi_issue_forge_slot_issue_read_failed`. An issue that
  stays open but that the mode no longer handles keeps the slot held until a
  run without the list looks. If the marked continuation is
  inactive and its run is not one this switch lists in `resume_stopped`, the
  listed owner is checked normally and its entries go only if it too is
  inactive. A marker that names a run in `resume_stopped` is a leftover from
  the switch before: the listed owner stays protected and the stale marker
  goes. Every look prunes inactive continuation markers, even
  without a holder or queue entry. A record without `continuing` has an empty
  map. A resumed run that ends without taking its predecessor's entries over
  (for example the issue is closed) removes the entries that the runs it
  continues (`resume_task`, `resume_owners`) left. A run that ends or leaves
  for good clears its own marker when it gives its slot back or drops those
  entries, keeping another run's marker; giving the slot back at a gate does
  not, the run is still alive. The entries of any other run of the issue, a later run
  included, stay. A new issue started in the same seconds gets no list; it may
  drop a stopped run's entry before that run's continuation arrives.

The limit is shared by every issue the workflow handles (the teams in
`MI_ISSUE_FORGE_TEAM_KEYS`), not counted per team.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable, Mapping
from typing import Any

EMPTY: dict[str, Any] = {"holders": {}, "queue": [], "yielded": {}, "continuing": {}}
#: Returned when a later run of the same issue holds its slot.
TAKEN = "taken"
#: Returned when the holder gave its slot to a priority issue.
YIELDED = "yielded"
#: Where a holder is (its `boundary`): False during an agent turn, WORK when
#: no agent works on the issue (CI, GitHub, merge, labels), PERSON while it
#: waits for a person.
WORK = "work"
PERSON = "person"


def _priority_of(value: Any) -> float | None:
    """A holder's or entry's label time; a record from before the time was
    kept stores True for "priority"."""
    if value is None or value is False:
        return None
    if value is True:
        return 0.0
    return float(value)


def normalized(record: Any) -> dict[str, Any]:
    """A copy of the record with only well-formed entries."""
    if not isinstance(record, Mapping):
        return copy.deepcopy(EMPTY)
    raw_holders = record.get("holders")
    holders = {
        str(issue): dict(entry)
        for issue, entry in (
            raw_holders.items() if isinstance(raw_holders, Mapping) else []
        )
        if isinstance(entry, Mapping) and entry.get("kind") in ("regular", "extra")
    }
    for entry in holders.values():
        entry["priority"] = _priority_of(entry.get("priority"))
    raw_queue = record.get("queue")
    queue = [
        dict(entry)
        for entry in (raw_queue if isinstance(raw_queue, list) else [])
        if isinstance(entry, Mapping) and entry.get("issue")
    ]
    raw_yielded = record.get("yielded")
    yielded = {
        str(issue): dict(entry)
        for issue, entry in (
            raw_yielded.items() if isinstance(raw_yielded, Mapping) else []
        )
        if isinstance(entry, Mapping) and entry.get("owner")
    }
    raw_continuing = record.get("continuing")
    continuing = {
        str(issue): owner
        for issue, owner in (
            raw_continuing.items() if isinstance(raw_continuing, Mapping) else []
        )
        if isinstance(owner, str) and owner
    }
    return {
        "holders": holders,
        "queue": queue,
        "yielded": yielded,
        "continuing": continuing,
    }


def set_continuing(record: Any, issue_id: str, owner: str) -> dict[str, Any]:
    """Mark the mode-resume run before it reads the saved state."""
    result = normalized(record)
    result["continuing"][issue_id] = owner
    return result


def clear_continuing(record: Any, issue_id: str, owner: str) -> dict[str, Any]:
    """Remove only this run's marker, keeping another continuation's marker."""
    result = normalized(record)
    if result["continuing"].get(issue_id) == owner:
        del result["continuing"][issue_id]
    return result


def prune_continuing(record: Any, inactive: Iterable[str]) -> dict[str, Any]:
    """Drop markers whose continuation runs were confirmed inactive."""
    result = normalized(record)
    result["continuing"] = {
        issue: owner
        for issue, owner in result["continuing"].items()
        if owner not in inactive
    }
    return result


def prune(record: Mapping[str, Any], inactive: Mapping[str, str]) -> dict[str, Any]:
    """Drop holders and queue places owned by runs confirmed inactive.

    Yielded marks stay available for a resumed run to take over.
    """
    result = normalized(record)
    result["holders"] = {
        issue: entry
        for issue, entry in result["holders"].items()
        if entry.get("owner") not in inactive
    }
    for entry in result["queue"]:
        if entry.get("owner") in inactive and _gave_way(
            result, entry["issue"], entry["owner"]
        ):
            result["yielded"][entry["issue"]].update(
                since=entry.get("since"), born=entry.get("born", 0)
            )
    result["queue"] = [e for e in result["queue"] if e.get("owner") not in inactive]
    return result


def _gave_way(result: Mapping[str, Any], issue_id: str, owner: str) -> bool:
    """This run of the issue gave its slot to a priority issue."""
    mark = result["yielded"].get(issue_id)
    return bool(mark) and mark.get("owner") == owner


def holding(record: Mapping[str, Any], issue_id: str) -> str:
    """The kind of slot the issue holds, or ""."""
    entry = normalized(record)["holders"].get(issue_id)
    return str(entry["kind"]) if entry else ""


def holders(record: Mapping[str, Any]) -> dict[str, str]:
    """Issue id → issue key of every holder."""
    return {
        issue: str(e.get("key") or "")
        for issue, e in normalized(record)["holders"].items()
    }


def _newer_holds(held: Mapping[str, Any], owner: str, born: float) -> bool:
    """Another run of the issue that began later holds the slot."""
    return held.get("owner") != owner and float(held.get("born") or 0) > born


def _order(entry: Mapping[str, Any]) -> tuple[int, float, str]:
    if entry.get("priority") is not None:
        rank, when = 0, float(entry["priority"])
    else:
        rank = 1 if entry.get("yielded") else 2 if entry.get("returning") else 3
        when = float(entry.get("since") or 0)
    return (rank, when, str(entry["issue"]))


def _free_kind(
    holders: Mapping[str, Mapping[str, Any]],
    entry: Mapping[str, Any],
    regular: int,
    extra: int,
) -> str:
    """The slot the queue entry may take now: "regular", "extra" or ""."""
    kinds = [str(e["kind"]) for e in holders.values()]
    if kinds.count("regular") < regular:
        return "regular"
    may_extra = (
        entry.get("returning")
        or entry.get("yielded")
        or entry.get("priority") is not None
    )
    if may_extra and kinds.count("extra") < extra:
        return "extra"
    return ""


def _outranked(held: Mapping[str, Any], priority: float) -> bool:
    """The holder stands behind an issue whose label was added at `priority`:
    it has no label, or its label was added later."""
    own = held.get("priority")
    return own is None or float(own) > priority


def _victim(holders: Mapping[str, Mapping[str, Any]], priority: float) -> str:
    """The holder that gives its slot to the priority issue, or "": one that
    no agent works on and that stands behind it. Holders without the label
    go first, the run that started latest (it has done the least work so
    far); then priority holders, the latest label first."""
    candidates = [
        (
            (1, float(h.get("born") or 0))
            if h.get("priority") is None
            else (0, float(h["priority"])),
            float(h.get("since") or 0),
            issue,
        )
        for issue, h in holders.items()
        if h.get("boundary") and _outranked(h, priority)
    ]
    return max(candidates)[2] if candidates else ""


def _give_way(result: dict[str, Any], victim: str, now: float) -> str:
    """The holder `victim` gives its slot up for a priority issue. It gets a
    `yielded` mark; a run that was working (not waiting for a person) also
    queues at once (see the module docstring). Returns the kind of the freed
    slot."""
    held = result["holders"].pop(victim)
    result["yielded"][victim] = {
        "owner": held.get("owner"),
        "born": held.get("born", 0),
    }
    if held.get("boundary") != PERSON:
        result["queue"].append(
            {
                "issue": victim,
                "key": held.get("key"),
                "owner": held.get("owner"),
                "born": held.get("born"),
                "since": now,
                "returning": True,
                "yielded": True,
                # The label it already has: the run keeps its rank among the
                # priority issues until it takes a slot again.
                "priority": held.get("priority"),
            }
        )
    return str(held["kind"])


def _holder(
    key: str,
    owner: str,
    kind: str,
    born: float,
    now: float,
    priority: float | None,
    at_boundary: str | bool = False,
) -> dict[str, Any]:
    return {
        "kind": kind,
        "key": key,
        "owner": owner,
        "born": born,
        "since": now,
        "priority": priority,
        "boundary": at_boundary,
    }


def take(
    record: Any,
    *,
    issue_id: str,
    key: str,
    owner: str,
    returning: bool,
    now: float,
    regular: int,
    extra: int,
    born: float = 0.0,
    priority: float | None = None,
    at_boundary: str | bool = False,
    bell: str = "",
    known: Mapping[str, float | None] | None = None,
) -> tuple[dict[str, Any], str]:
    """Try to take a slot: (new record, "regular" | "extra" | ""). Without a
    slot the issue is (or stays) in the queue. A run
    takes over the slot or queue entry of an earlier run of the issue; when
    a later run holds the slot or waits for it in the queue, the record stays
    as it is and TAKEN is returned.

    `priority`: when a person added the issue's `pixi-priority` (None: no
    such label). `at_boundary` (WORK, PERSON or False): where the run is
    while it takes the slot. `bell`: the token a holder that hands its slot
    over rings for this waiter. `known`: the label times of other holders as
    the caller just read them, which count over the ones in the record."""
    result = normalized(record)
    for other, when in (known or {}).items():
        if other in result["holders"] and other != issue_id:
            result["holders"][other]["priority"] = _priority_of(when)
    held = result["holders"].get(issue_id)
    mark = result["yielded"].get(issue_id)
    if (held and _newer_holds(held, owner, born)) or (
        mark and _newer_holds(mark, owner, born)
    ):
        return normalized(record), TAKEN
    if held:
        held.update(
            owner=owner,
            born=born,
            boundary=at_boundary,
            priority=priority,
        )
        result["queue"] = [e for e in result["queue"] if e["issue"] != issue_id]
        result["yielded"].pop(issue_id, None)
        return result, str(held["kind"])
    entry = next((e for e in result["queue"] if e["issue"] == issue_id), None)
    if entry is not None and _newer_holds(entry, owner, born):
        # A later run of the issue waits for the slot: like a holder, its
        # entry is never changed (and so never dropped) by an older run.
        return normalized(record), TAKEN
    if entry is None:
        entry = {"issue": issue_id, "since": now, "returning": False}
        if _gave_way(result, issue_id, owner):
            entry["since"] = result["yielded"][issue_id].get("since", now)
        result["queue"].append(entry)
    yielded = (bool(entry.get("yielded")) and entry.get("owner") == owner) or (
        _gave_way(result, issue_id, owner)
    )
    entry.update(
        key=key,
        owner=owner,
        born=born,
        # The current run decides: a fresh start of the issue never keeps an
        # older run's returning rank or takes the extra slot.
        returning=returning,
        yielded=yielded,
        priority=priority,
        bell=bell,
    )
    result["queue"].sort(key=_order)
    if result["queue"][0]["issue"] != issue_id:
        return result, ""
    kind = _free_kind(result["holders"], entry, regular, extra)
    if not kind and priority is not None:
        victim = _victim(result["holders"], priority)
        if victim:
            kind = _give_way(result, victim, now)
    if kind:
        result["queue"] = [e for e in result["queue"] if e is not entry]
        result["yielded"].pop(issue_id, None)
        result["holders"][issue_id] = _holder(
            key, owner, kind, born, now, priority, at_boundary
        )
    result["queue"].sort(key=_order)
    return result, kind


def adopt(
    record: Any,
    issue_id: str,
    owner: str,
    now: float,
    born: float = 0.0,
) -> tuple[dict[str, Any], str]:
    """Take over a predecessor's slot and yielded precedence after a mode switch.

    Ordinary queue entries go; a yielded entry keeps its original position.
    An older run cannot change a newer run's holder or queue entry.
    """
    result = normalized(record)
    held = result["holders"].get(issue_id)
    entry = next((e for e in result["queue"] if e["issue"] == issue_id), None)
    mark = result["yielded"].get(issue_id)
    if (
        (held and _newer_holds(held, owner, born))
        or (entry and _newer_holds(entry, owner, born))
        or (mark and _newer_holds(mark, owner, born))
    ):
        return normalized(record), TAKEN
    if mark:
        mark.update(owner=owner, born=born)
    if entry and entry.get("yielded"):
        entry.update(owner=owner, born=born)
    else:
        result["queue"] = [e for e in result["queue"] if e["issue"] != issue_id]
    if not held:
        return result, ""
    held.update(owner=owner, born=born)
    return result, str(held["kind"])


def renew(
    record: Any,
    issue_id: str,
    owner: str,
    now: float,
    *,
    full: bool = False,
    born: float = 0.0,
    priority: float | None = None,
) -> tuple[dict[str, Any], str]:
    """Check ownership and update priority; `full` starts an agent turn.

    Returns held, lost, YIELDED, or TAKEN for a newer run of the same issue.
    """
    result = normalized(record)
    held = result["holders"].get(issue_id)
    if held and _newer_holds(held, owner, born):
        return normalized(record), TAKEN
    if not held or held.get("owner") != owner:
        gave_way = _gave_way(result, issue_id, owner)
        return normalized(record), YIELDED if gave_way else "lost"
    held["priority"] = priority
    if full:
        held["boundary"] = False
    return result, "held"


def boundary(
    record: Any,
    issue_id: str,
    owner: str,
    now: float,
    *,
    at: str | bool,
    regular: int,
    extra: int,
    priority: float | None = None,
    born: float = 0.0,
) -> tuple[dict[str, Any], tuple[str, str]]:
    """The holder's place changes (`at`: WORK, PERSON, or False for an agent
    turn): (record, (status, bell)), status "held" | "lost" | YIELDED, or
    TAKEN when a later run of the issue (born later) holds the slot. When
    no agent works on the issue and a priority issue it stands behind heads
    the queue without a free slot, it hands that issue its slot at once;
    `bell` is then the token to ring for that issue ("" otherwise)."""
    result = normalized(record)
    held = result["holders"].get(issue_id)
    if held and _newer_holds(held, owner, born):
        return normalized(record), (TAKEN, "")
    if not held or held.get("owner") != owner:
        gave_way = _gave_way(result, issue_id, owner)
        return normalized(record), (YIELDED if gave_way else "lost", "")
    held["boundary"] = at
    held["priority"] = priority
    queue = sorted(result["queue"], key=_order)
    head = queue[0] if queue else None
    if (
        at
        and head is not None
        and head.get("priority") is not None
        and _outranked(held, float(head["priority"]))
        and not _free_kind(result["holders"], head, regular, extra)
    ):
        kind = _give_way(result, issue_id, now)
        result["queue"] = [e for e in result["queue"] if e is not head]
        result["yielded"].pop(str(head["issue"]), None)
        result["holders"][str(head["issue"])] = _holder(
            str(head.get("key") or ""),
            str(head.get("owner") or ""),
            kind,
            float(head.get("born") or 0),
            now,
            float(head["priority"]),
            WORK,
        )
        result["queue"].sort(key=_order)
        return result, (YIELDED, str(head.get("bell") or ""))
    return result, ("held", "")


def release(record: Any, issue_id: str, owner: str) -> dict[str, Any]:
    """Give the slot back and leave the queue. Only that run's hold is
    released (a superseded run frees nothing). The continuing marker stays:
    a gate gives the slot back while the run is still alive, and only an
    end path clears the marker."""
    result = normalized(record)
    held = result["holders"].get(issue_id)
    if held and held.get("owner") == owner:
        del result["holders"][issue_id]
    result["queue"] = [
        e
        for e in result["queue"]
        if not (e["issue"] == issue_id and e.get("owner") == owner)
    ]
    if _gave_way(result, issue_id, owner):
        result["yielded"].pop(issue_id, None)
    return result


def release_earlier(
    record: Any, issue_id: str, owners: Iterable[str]
) -> dict[str, Any]:
    """Remove what the issue's earlier runs (`owners`) left: the holder, the
    queue entries and the yielded mark. Every other owner's entries stay,
    whether they are the calling run's own or a later run's."""
    names = frozenset(owners)
    result = normalized(record)
    held = result["holders"].get(issue_id)
    if held and held.get("owner") in names:
        del result["holders"][issue_id]
    result["queue"] = [
        e
        for e in result["queue"]
        if not (e["issue"] == issue_id and e.get("owner") in names)
    ]
    mark = result["yielded"].get(issue_id)
    if mark and mark.get("owner") in names:
        del result["yielded"][issue_id]
    return result


def drop(record: Any, issue_ids: Iterable[str]) -> dict[str, Any]:
    """Free the named holder entries that name no run, and their yielded
    marks. The engine names only entries without an owner: an entry that
    names a run goes when that run gives it back, or when run state finds the
    run inactive. A run may take the entry over between the engine's look and
    this change and give way at a person boundary, which removes the holder
    and leaves a mark that names that run, so only an entry that is still a
    holder and names no run goes, with its mark."""
    result = normalized(record)
    for issue in issue_ids:
        held = result["holders"].get(issue)
        if not held or held.get("owner"):
            continue
        result["holders"].pop(issue, None)
        result["yielded"].pop(issue, None)
    return result
