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
- Queue: returning issues first, then new ones, each oldest first. Only the
  head of the queue may take a slot, so a new issue never overtakes.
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

EMPTY: dict[str, Any] = {"holders": {}, "queue": []}
#: Returned when a later run of the same issue holds its slot.
TAKEN = "taken"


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
    return {"holders": holders, "queue": queue}


def prune(record: Mapping[str, Any], now: float) -> dict[str, Any]:
    """Drop the holders and queue entries whose lease ran out."""
    result = normalized(record)
    result["holders"] = {
        issue: entry
        for issue, entry in result["holders"].items()
        if float(entry.get("until") or 0) > now
    }
    result["queue"] = [e for e in result["queue"] if float(e.get("until") or 0) > now]
    return result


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
    return (
        0 if entry.get("returning") else 1,
        float(entry.get("since") or 0),
        str(entry["issue"]),
    )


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
) -> tuple[dict[str, Any], str]:
    """Try to take a slot: (new record, "regular" | "extra" | ""). Without a
    slot the issue is (or stays) in the queue, with its lease renewed. A run
    takes over the slot an earlier run of the issue holds; when a later run
    holds it, the record stays as it is and TAKEN is returned."""
    result = prune(normalized(record), now)
    held = result["holders"].get(issue_id)
    if held and _newer_holds(held, owner, born):
        return normalized(record), TAKEN
    if held:
        held.update(owner=owner, born=born, until=now + lease)
        result["queue"] = [e for e in result["queue"] if e["issue"] != issue_id]
        return result, str(held["kind"])
    entry = next((e for e in result["queue"] if e["issue"] == issue_id), None)
    if entry is None:
        entry = {"issue": issue_id, "since": now, "returning": False}
        result["queue"].append(entry)
    entry.update(
        key=key,
        owner=owner,
        until=now + queue_lease,
        # The current run decides: a fresh start of the issue never keeps an
        # older run's returning rank or takes the extra slot.
        returning=returning,
    )
    result["queue"].sort(key=_order)
    if result["queue"][0]["issue"] != issue_id:
        return result, ""
    kinds = [str(e["kind"]) for e in result["holders"].values()]
    kind = ""
    if kinds.count("regular") < regular:
        kind = "regular"
    elif entry["returning"] and kinds.count("extra") < extra:
        kind = "extra"
    if kind:
        result["queue"].pop(0)
        result["holders"][issue_id] = {
            "kind": kind,
            "key": key,
            "owner": owner,
            "born": born,
            "since": now,
            "until": now + lease,
        }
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
        return normalized(record), "lost"
    if full or float(held["until"]) - now < lease / 2:
        held["until"] = now + lease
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
    return result


def leave_queue(record: Any, issue_id: str, owner: str) -> dict[str, Any]:
    result = normalized(record)
    result["queue"] = [
        e
        for e in result["queue"]
        if not (e["issue"] == issue_id and e.get("owner") == owner)
    ]
    return result


def drop(record: Any, issue_ids: Iterable[str]) -> dict[str, Any]:
    """Free the slots of finished issues (closed, or stopped with pixi-skip)."""
    result = normalized(record)
    for issue in issue_ids:
        result["holders"].pop(issue, None)
    return result
