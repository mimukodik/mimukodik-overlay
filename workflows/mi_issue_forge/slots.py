"""Concurrency slots: how many issues mi-issue-forge works on at the same time.

One record in the workflow's key-value store holds every holder and the queue.
The engine changes it with compare-and-swap writes (`ctx.kv_put(...,
expected=...)`); the functions here only compute the new record, so they are
pure and take the time as an argument.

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
- Priority: a priority issue takes a free regular slot, else the extra one
  (also as a new issue). When both are taken, a holder at a step boundary
  (waiting for CI or for a person, never during an agent turn) gives it its
  slot: the one that started latest among those at a boundary, or else the
  first holder to reach one (`boundary`). A priority holder never gives way.
  The holder that gave way gets a mark (`yielded`, for one holder lease);
  when its run asks for a slot again it queues right after the priority
  issues, so it gets the next free slot. A run that gave way at a CI wait
  also gets a queue entry with an ordinary queue lease (it asks again at its
  next check); one at a person's step does not, so it blocks nobody until
  the person reacts.
- Runs of one issue: a holder entry names the run that holds it (`owner`)
  and when that run began (`born`, its first slot step). A later run of the
  issue (a resumed run, or one for a new Triage entry) takes the slot over;
  an older one never takes it back.
- Leases: a holder renews `until`; a holder that stops renewing (a dead run)
  is dropped when its lease runs out, and so is a queue entry nobody renews.

The limit is shared by every issue the workflow handles (the teams in
`MI_ISSUE_FORGE_TEAM_KEYS`), not counted per team.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable, Mapping
from typing import Any

EMPTY: dict[str, Any] = {"holders": {}, "queue": [], "yielded": {}}
#: Returned when a later run of the same issue holds its slot.
TAKEN = "taken"
#: Returned when the holder gave its slot to a priority issue.
YIELDED = "yielded"
#: Step boundaries a holder can be at (its `boundary`; False: none).
CI = "ci"
PERSON = "person"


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
    return {"holders": holders, "queue": queue, "yielded": yielded}


def prune(record: Mapping[str, Any], now: float) -> dict[str, Any]:
    """Drop the holders and queue entries whose lease ran out."""
    result = normalized(record)
    result["holders"] = {
        issue: entry
        for issue, entry in result["holders"].items()
        if float(entry.get("until") or 0) > now
    }
    result["queue"] = [e for e in result["queue"] if float(e.get("until") or 0) > now]
    result["yielded"] = {
        issue: entry
        for issue, entry in result["yielded"].items()
        if float(entry.get("until") or 0) > now
    }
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


def _give_way(
    result: dict[str, Any], victim: str, now: float, lease: float, queue_lease: float
) -> str:
    """The holder `victim` gives its slot up for a priority issue. It gets a
    `yielded` mark for one lease; at a CI wait it also queues (see the module
    docstring). Returns the kind of the freed slot."""
    held = result["holders"].pop(victim)
    result["yielded"][victim] = {"owner": held.get("owner"), "until": now + lease}
    if held.get("boundary") == CI:
        result["queue"].append(
            {
                "issue": victim,
                "key": held.get("key"),
                "owner": held.get("owner"),
                "born": held.get("born"),
                "since": now,
                "returning": True,
                "yielded": True,
                "until": now + queue_lease,
            }
        )
    return str(held["kind"])


def _holder(
    key: str,
    owner: str,
    kind: str,
    born: float,
    now: float,
    lease: float,
    priority: bool,
    at_boundary: str | bool = False,
) -> dict[str, Any]:
    return {
        "kind": kind,
        "key": key,
        "owner": owner,
        "born": born,
        "since": now,
        "until": now + lease,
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
    lease: float,
    queue_lease: float,
    born: float = 0.0,
    priority: float | None = None,
    at_boundary: str | bool = False,
) -> tuple[dict[str, Any], str]:
    """Try to take a slot: (new record, "regular" | "extra" | ""). Without a
    slot the issue is (or stays) in the queue, with its lease renewed. A run
    takes over the slot an earlier run of the issue holds; when a later run
    holds it, the record stays as it is and TAKEN is returned. `priority` is
    when the issue's `pixi-priority` label was added (None: no label);
    `at_boundary` (CI, PERSON or False): the step boundary the run is at
    while it takes the slot (after a reaction at a gate, for example)."""
    result = prune(normalized(record), now)
    held = result["holders"].get(issue_id)
    if held and _newer_holds(held, owner, born):
        return normalized(record), TAKEN
    if held:
        held.update(owner=owner, born=born, until=now + lease, boundary=at_boundary)
        result["queue"] = [e for e in result["queue"] if e["issue"] != issue_id]
        return result, str(held["kind"])
    entry = next((e for e in result["queue"] if e["issue"] == issue_id), None)
    if entry is None:
        entry = {"issue": issue_id, "since": now, "returning": False}
        result["queue"].append(entry)
    yielded = (bool(entry.get("yielded")) and entry.get("owner") == owner) or (
        _gave_way(result, issue_id, owner)
    )
    result["yielded"].pop(issue_id, None)
    entry.update(
        key=key,
        owner=owner,
        born=born,
        until=now + queue_lease,
        # The current run decides: a fresh start of the issue never keeps an
        # older run's returning rank or takes the extra slot.
        returning=returning,
        yielded=yielded,
        priority=priority,
    )
    result["queue"].sort(key=_order)
    if result["queue"][0]["issue"] != issue_id:
        return result, ""
    kind = _free_kind(result["holders"], entry, regular, extra)
    if not kind and priority is not None:
        # The run that started latest gives way (then the latest to take
        # its slot): it has done the least work so far.
        candidates = [
            (float(h.get("born") or 0), float(h.get("since") or 0), issue)
            for issue, h in result["holders"].items()
            if h.get("boundary") and not h.get("priority")
        ]
        if candidates:
            kind = _give_way(result, max(candidates)[2], now, lease, queue_lease)
    if kind:
        result["queue"] = [e for e in result["queue"] if e is not entry]
        result["holders"][issue_id] = _holder(
            key, owner, kind, born, now, lease, priority is not None, at_boundary
        )
    result["queue"].sort(key=_order)
    return result, kind


def adopt(
    record: Any,
    issue_id: str,
    owner: str,
    now: float,
    lease: float,
    born: float = 0.0,
) -> tuple[dict[str, Any], str]:
    """A resumed run takes the slot its predecessor held, if it still has one
    (and no later run of the issue holds it)."""
    result = prune(normalized(record), now)
    held = result["holders"].get(issue_id)
    if not held:
        return normalized(record), ""
    if _newer_holds(held, owner, born):
        return normalized(record), TAKEN
    held.update(owner=owner, born=born, until=now + lease)
    return result, str(held["kind"])


def renew(
    record: Any,
    issue_id: str,
    owner: str,
    now: float,
    lease: float,
    *,
    full: bool = False,
    born: float = 0.0,
) -> tuple[dict[str, Any], str]:
    """Renew the holder's lease once half of it is gone, or always with
    `full` (before an agent turn, which may last the whole turn limit):
    (record, "held" | "lost" | TAKEN when a later run of the issue holds it)."""
    result = normalized(record)
    held = result["holders"].get(issue_id)
    alive = bool(held) and float(held.get("until") or 0) > now
    if alive and _newer_holds(held, owner, born):
        return normalized(record), TAKEN
    if not alive or held.get("owner") != owner:
        gave_way = _gave_way(prune(result, now), issue_id, owner)
        return normalized(record), YIELDED if gave_way else "lost"
    if full:
        # Before an agent turn: the run leaves its step boundary.
        held.update(until=now + lease, boundary=False)
    elif float(held["until"]) - now < lease / 2:
        held["until"] = now + lease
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
    lease: float,
    queue_lease: float,
) -> tuple[dict[str, Any], str]:
    """The holder reaches a step boundary (`at`: CI or PERSON) or leaves it
    (False): (record, "held" | "lost" | YIELDED). Reaching one while a
    priority issue heads the queue without a free slot, it gives that issue
    its slot at once."""
    result = prune(normalized(record), now)
    held = result["holders"].get(issue_id)
    if not held or held.get("owner") != owner:
        gave_way = _gave_way(result, issue_id, owner)
        return normalized(record), YIELDED if gave_way else "lost"
    held["boundary"] = at
    queue = sorted(result["queue"], key=_order)
    head = queue[0] if queue else None
    if (
        at
        and not held.get("priority")
        and head is not None
        and head.get("priority") is not None
        and not _free_kind(result["holders"], head, regular, extra)
    ):
        kind = _give_way(result, issue_id, now, lease, queue_lease)
        result["queue"] = [e for e in result["queue"] if e is not head]
        result["holders"][str(head["issue"])] = _holder(
            str(head.get("key") or ""),
            str(head.get("owner") or ""),
            kind,
            float(head.get("born") or 0),
            now,
            lease,
            True,
        )
        result["queue"].sort(key=_order)
        return result, YIELDED
    return result, "held"


def release(record: Any, issue_id: str, owner: str | None) -> dict[str, Any]:
    """Give the slot back and leave the queue. With an owner, only that run's
    hold is released (a superseded run frees nothing)."""
    result = normalized(record)
    held = result["holders"].get(issue_id)
    if held and (owner is None or held.get("owner") == owner):
        del result["holders"][issue_id]
    result["queue"] = [
        e
        for e in result["queue"]
        if not (e["issue"] == issue_id and (owner is None or e.get("owner") == owner))
    ]
    if owner is None or _gave_way(result, issue_id, owner):
        result["yielded"].pop(issue_id, None)
    return result


def leave_queue(record: Any, issue_id: str, owner: str) -> dict[str, Any]:
    result = normalized(record)
    result["queue"] = [
        e
        for e in result["queue"]
        if not (e["issue"] == issue_id and e.get("owner") == owner)
    ]
    if _gave_way(result, issue_id, owner):
        result["yielded"].pop(issue_id, None)
    return result


def drop(record: Any, issue_ids: Iterable[str]) -> dict[str, Any]:
    """Free the slots of finished issues (closed, or stopped with pixi-skip)."""
    result = normalized(record)
    for issue in issue_ids:
        result["holders"].pop(issue, None)
    return result
