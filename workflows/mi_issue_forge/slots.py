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
) -> tuple[dict[str, Any], str]:
    """Try to take a slot: (new record, "regular" | "extra" | ""). Without a
    slot the issue is (or stays) in the queue, with its lease renewed. An issue
    that already holds a slot takes it over (a new run of the same issue)."""
    result = prune(normalized(record), now)
    held = result["holders"].get(issue_id)
    if held:
        held.update(owner=owner, until=now + lease)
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
        returning=bool(entry.get("returning")) or returning,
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
            "since": now,
            "until": now + lease,
        }
    return result, kind


def adopt(
    record: Any, issue_id: str, owner: str, now: float, lease: float
) -> tuple[dict[str, Any], str]:
    """A resumed run takes the slot its predecessor held, if it still has one."""
    result = prune(normalized(record), now)
    held = result["holders"].get(issue_id)
    if not held:
        return normalized(record), ""
    held.update(owner=owner, until=now + lease)
    return result, str(held["kind"])


def renew(
    record: Any,
    issue_id: str,
    owner: str,
    now: float,
    lease: float,
    *,
    full: bool = False,
) -> tuple[dict[str, Any], bool]:
    """Renew the holder's lease once half of it is gone, or always with
    `full` (before an agent turn, which may last the whole turn limit):
    (record, still held)."""
    result = normalized(record)
    held = result["holders"].get(issue_id)
    if not held or held.get("owner") != owner or float(held.get("until") or 0) <= now:
        return normalized(record), False
    if full or float(held["until"]) - now < lease / 2:
        held["until"] = now + lease
    return result, True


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
