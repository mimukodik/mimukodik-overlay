import asyncio
from copy import deepcopy

import pytest

from workflows.merge_queue.domain import Tag
from workflows.merge_queue.engine import Queue
from workflows.merge_queue.logic import (
    TRAIN_CAP,
    identity,
    land_key,
    members,
    normalized,
    refresh,
    release,
    select,
)
from workflows.tests import test_merge_queue as b


def setup(monkeypatch, count=3):
    ctx, t = b.setup(monkeypatch)
    t.batch(count)
    chosen = [{"pr": n, "head_sha": sha} for n, sha in t.batch_members.items()]
    ctx.store["value"] = normalized(None)
    ctx.store["value"]["fifo"] = [
        {**m, "green_at": "2026-11-06T01:10:00Z"} for m in chosen
    ]
    ctx.store["value"]["holder"] = {
        "members": chosen,
        "state": "starting",
        "since": ctx.now,
    }
    params = {"repo": b.REPO, "members": chosen, "reservation": ctx.now}
    return ctx, t, params


def land(ctx, t, params):
    return asyncio.run(Queue(ctx, t.gh).run(params))


def test_selection_cap_lone_fifo_bisect_and_deferral():
    entries = [{**b.entry(n), "digest": "d"} for n in range(1, 7)]
    r = refresh(None, list(reversed(entries)), 0)
    assert [m["pr"] for m in select(r, 0)] == [1, 2, 3, 4]
    assert TRAIN_CAP == 4
    assert len(select(refresh(None, entries[:1], 0), 0)) == 1
    r["deferred"]["1"] = {"head_sha": b.HEAD, "digest": "d", "at": 0}
    assert [m["pr"] for m in select(r, 1)] == [2, 3, 4, 5]
    r["bisect"] = {"members": members({"members": entries[2:5]}), "size": 2}
    assert [m["pr"] for m in select(r, 1)] == [3, 4]


def test_three_members_one_ci_train_pinned_squashes_and_final_tree(monkeypatch):
    ctx, t, params = setup(monkeypatch)
    assert land(ctx, t, params)["success"]
    merges = t.writes("/merges")
    assert [c[2]["head"] for c in merges] == [m["head_sha"] for m in params["members"]]
    trains = t.writes("/pulls")
    assert len(trains) == 1
    body = trains[0][2]["body"]
    terminal = ctx.store["value"]["terminal"]
    assert [m["tag"] for m in terminal["members"]] == ["landed"] * 3
    holders = [e[1]["holder"] for e in ctx.effects if e[0] == "cas" and e[1]["holder"]]
    train = next(h["train"] for h in reversed(holders) if h.get("train"))
    squashes = [i for i in holders[-1]["intents"].values() if i["kind"] == "squash"]
    assert len(squashes) == 3
    parent = b.BASE
    for m, intent in zip(train["members"], squashes):
        assert intent["pins"] == {
            "pr": m["pr"],
            "head": m["head_sha"],
            "base": parent,
            "tree": m["tree"],
        }
        assert f"#{m['pr']} at {m['head_sha']}: prefix tree {m['tree']}" in body
        parent = intent["response"]["sha"]
    assert t.commits[t.refs["main"]]["tree"]["sha"] == train["tree"]
    assert not [
        e
        for e in ctx.effects
        if e[0] == "subscribe" and any(t["kind"] == "github_ci" for t in e[1])
    ]
    assert ctx.store["value"]["fifo"] == []


def test_lone_starts_immediately_and_v1_holder_and_input_normalize(monkeypatch):
    ctx, t = b.setup(monkeypatch)
    assert normalized(ctx.store["value"])["holder"]["members"] == [
        {"pr": 1, "head_sha": b.HEAD}
    ]
    assert b.land(ctx, t)["success"]
    assert len(t.writes("/pulls")) == 1
    assert not any(e[0] in {"event_wait", "sleep"} for e in ctx.effects)


def test_conflict_on_second_drops_it_and_lands_rest(monkeypatch):
    ctx, t, params = setup(monkeypatch)
    t.conflicts = {2}
    land(ctx, t, params)
    assert [n for n in range(1, 4) if t.pulls[n]["merged"]] == [1, 3]
    assert [e["pr"] for e in ctx.store["value"]["fifo"]] == [2]
    assert ctx.store["value"]["terminal"]["members"][1]["tag"] == "retry"
    assert len(t.writes("/git/refs")) == 2


def test_all_members_precheck_rebuilds_before_any_squash(monkeypatch):
    ctx, t, params = setup(monkeypatch)
    moved = False

    def change(m, p, d, q):
        nonlocal moved
        if (
            not moved
            and p == "/actions/runs"
            and q.get("head_sha") not in t.batch_members.values()
        ):
            moved = True
            t.pulls[2]["head"]["sha"] = "f" * 40
        if m == "PUT":
            assert t.next_pr == 102, "squash preceded rebuilt CI"

    t.hook = change
    land(ctx, t, params)
    assert t.pulls[1]["merged"] and t.pulls[3]["merged"]
    assert not t.pulls[2]["merged"]
    assert len(t.writes("/pulls")) == 2


def test_main_moves_outside_mid_landing_stops_remaining(monkeypatch):
    ctx, t, params = setup(monkeypatch)

    def move(m, p, d, q):
        if p == "/git/ref/heads/main" and t.pulls[1]["merged"]:
            t.refs["main"] = "f" * 40

    t.hook = move
    land(ctx, t, params)
    assert (
        t.pulls[1]["merged"] and not t.pulls[2]["merged"] and not t.pulls[3]["merged"]
    )
    assert [e["pr"] for e in ctx.store["value"]["fifo"]] == [2, 3]
    assert ctx.ticks


def test_four_red_bisects_within_two_rounds_and_lands_others(monkeypatch):
    ctx, t, params = setup(monkeypatch, 4)
    t.culprit = 3
    sizes = []
    while True:
        result = land(ctx, t, params)
        sizes.append(len(params["members"]))
        record = ctx.store["value"]
        if len(sizes) == 1:
            assert result["tag"] == "bisect"
            assert record["finished"] == {}
            assert all(
                c[2]["state"] == "pending"
                for c in t.writes()
                if c[1].startswith("/statuses/")
            )
            assert not any(t.pulls[n]["merged"] for n in range(1, 5))
        if not record["fifo"]:
            break
        tick = b.Context(ctx.store, f"tick-{len(sizes)}")
        assert asyncio.run(Queue(tick, t.gh).tick())["started"]
        params = tick.starts[0][0]
        ctx = b.Context(ctx.store, f"land-{len(sizes) + 1}")
        monkeypatch.setattr(b.engine, "clock", lambda: ctx.now)
        assert len(sizes) < 8
    assert sizes == [4, 2, 2, 1, 1]
    assert sizes.count(4) + sizes.count(2) <= 3
    assert ctx.store["value"]["finished"]["3"] == {
        "head": t.batch_members[3], "reds": 1, "red_at": ctx.now, "retry": False, "noticed": 1,
    }
    assert [n for n in range(1, 5) if t.pulls[n]["merged"]] == [1, 2, 4]
    assert ctx.store["value"]["bisect"] is None


def test_bisect_head_change_and_ineligibility_leave_state():
    entries = [b.entry(n, f"{n:040x}") for n in range(1, 5)]
    r = normalized(None)
    r["bisect"] = {"members": members({"members": entries}), "size": 2}
    updated = [{**entries[0], "head_sha": "f" * 40}, entries[2]]
    r = refresh(r, updated, 0)
    assert r["bisect"]["members"] == members({"members": [entries[2]]})
    r = refresh(r, [], 1)
    assert r["bisect"] is None


def test_key_covers_every_member_order_and_reservation():
    holder = {
        "members": [{"pr": n, "head_sha": str(n) * 40} for n in range(1, 5)],
        "since": 1,
    }
    key = land_key(holder)
    assert len(key.encode()) <= 128
    for n in range(4):
        changed = deepcopy(holder)
        changed["members"][n]["head_sha"] = "f" * 40
        assert land_key(changed) != key
    assert land_key({**holder, "since": 2}) != key
    assert land_key({**holder, "members": list(reversed(holder["members"]))}) != key


@pytest.mark.parametrize(
    "checkpoint",
    [
        "POST:/git/refs",
        "POST:/merges",
        "POST:/pulls",
        "precheck",
        "merge-attempt",
        "POST:/statuses/",
    ],
)
def test_multi_checkpoint_replay_never_lands_twice(monkeypatch, checkpoint):
    ctx, t, params = setup(monkeypatch)
    ctx.crash = lambda name: checkpoint in name
    with pytest.raises(b.Crash):
        land(ctx, t, params)
    ctx.crash = None
    land(ctx, t, params)
    assert all(t.pulls[n]["merged"] for n in range(1, 4))
    assert all(len(t.writes(f"/pulls/{n}/merge")) == 1 for n in range(1, 4))


@pytest.mark.parametrize("bad_member", [2, 3])
def test_wrong_prefix_or_final_tree_stops_without_landing_later(
    monkeypatch, bad_member
):
    ctx, t, params = setup(monkeypatch)
    request = t.gh.request

    def corrupt(method, path, **kwargs):
        value = request(method, path, **kwargs)
        if (method, path) == ("PUT", b.ROOT + f"/pulls/{bad_member}/merge"):
            t.commits[value["sha"]]["tree"]["sha"] = "f" * 40
        return value

    monkeypatch.setattr(t.gh, "request", corrupt)
    result = land(ctx, t, params)
    assert result["tag"] == "stop"
    assert all(t.pulls[n]["merged"] for n in range(1, bad_member + 1))
    assert all(not t.pulls[n]["merged"] for n in range(bad_member + 1, 4))
    assert [e["pr"] for e in ctx.store["value"]["fifo"]] == list(
        range(bad_member + 1, 4)
    )
    assert ctx.store["value"]["holder"] is None
    assert list(t.refs) == ["main"]
    assert all(p["state"] == "closed" for n, p in t.pulls.items() if n >= 100)
    assert (
        t.writes("/statuses/" + t.batch_members[bad_member])[-1][2]["state"]
        == "failure"
    )
    assert (
        "STOP: main"
        in t.writes("/statuses/" + t.batch_members[bad_member])[-1][2]["description"]
    )
    assert ctx.ticks == ["merge-queue:after:land-1"]


@pytest.mark.parametrize(
    "method,path,nth",
    [
        ("POST", "/git/refs", 1),
        *[("POST", "/merges", k) for k in range(1, 4)],
        ("POST", "/pulls", 1),
        *[("PUT", f"/pulls/{k}/merge", 1) for k in range(1, 4)],
        *[("POST", f"/statuses/{k:040x}", 1) for k in range(1, 4)],
        ("PATCH", "/pulls/100", 1),
        ("DELETE", "/git/refs/heads/merge-train/q-1-000000000000-0", 1),
    ],
)
@pytest.mark.parametrize("boundary", ["before", "after"])
def test_multi_transport_replay_each_member_write(
    monkeypatch, method, path, nth, boundary
):
    ctx, t, params = setup(monkeypatch)
    request = t.gh.request
    seen = 0
    armed = True

    def crash(m, p, **kwargs):
        nonlocal seen, armed
        match = False
        if (m, p) == (method, b.ROOT + path):
            seen += 1
            match = armed and seen == nth
        if match:
            armed = False
            if boundary == "before":
                raise b.Crash("before transport")
        value = request(m, p, **kwargs)
        if match and boundary == "after":
            raise b.Crash("after transport")
        return value

    monkeypatch.setattr(t.gh, "request", crash)
    with pytest.raises(b.Crash):
        land(ctx, t, params)
    assert land(ctx, t, params)["success"]
    assert all(len(t.writes(f"/pulls/{n}/merge")) == 1 for n in range(1, 4))
    assert all(t.pulls[n]["merged"] for n in range(1, 4))


def test_replay_at_every_durable_checkpoint(monkeypatch):
    baseline, transport, params = setup(monkeypatch)
    assert land(baseline, transport, params)["success"]
    for checkpoint in baseline.memo:
        ctx, t, params = setup(monkeypatch)
        ctx.crash = lambda name: name == checkpoint
        with pytest.raises(b.Crash):
            land(ctx, t, params)
        ctx.crash = None
        assert land(ctx, t, params)["success"], checkpoint
        assert all(len(t.writes(f"/pulls/{n}/merge")) == 1 for n in range(1, 4)), (
            checkpoint
        )


@pytest.mark.parametrize("change", ["head", "hold", "skip", "coverage", "train", "ci"])
def test_replay_before_first_squash_rechecks_every_member(monkeypatch, change):
    ctx, t, params = setup(monkeypatch)
    request = t.gh.request
    armed = True

    def crash(m, p, **kwargs):
        nonlocal armed
        if armed and m == "PUT":
            armed = False
            raise b.Crash("before first squash")
        return request(m, p, **kwargs)

    monkeypatch.setattr(t.gh, "request", crash)
    with pytest.raises(b.Crash):
        land(ctx, t, params)
    if change == "head":
        t.pulls[3]["head"]["sha"] = "f" * 40
    elif change == "hold":
        t.pulls[3]["labels"] = [{"name": "hold"}]
    elif change == "skip":
        t.pulls[3]["body"] = "[skip ci]\n" + b.review_body(t.pulls[3]["head"]["sha"])
        hook = t.hook

        def messages(m, p, d, q):
            if p == "/pulls/3":
                t.pulls[3]["body"] = "[skip ci]\n" + b.review_body(t.pulls[3]["head"]["sha"])
            if hook:
                return hook(m, p, d, q)

        t.hook = messages
    elif change == "coverage":
        t.member_runs.append(b.run(t.batch_members[3], workflow_id=2, name="new gate"))
    elif change == "train":
        t.pulls[100]["head"]["sha"] = "f" * 40
    else:
        t.train_runs[-1]["conclusion"] = "failure"

    def proof(m, p, d, q):
        if m == "PUT":
            assert t.next_pr >= 102, "member landed on a stale all-member precheck"

    if change != "skip":
        t.hook = proof
    land(ctx, t, params)
    if change in {"train", "ci"}:
        assert not any(t.pulls[n]["merged"] for n in range(1, 4))
    else:
        assert (
            t.pulls[1]["merged"] and t.pulls[2]["merged"] and not t.pulls[3]["merged"]
        )


def test_deferral_is_bound_to_refused_pinned_head_not_replacement(monkeypatch):
    ctx, t, params = setup(monkeypatch)

    def move(m, p, d, q):
        if p == "/actions/runs" and q.get("head_sha") not in t.batch_members.values():
            t.pulls[2]["head"]["sha"] = "f" * 40

    t.hook = move
    land(ctx, t, params)
    assert ctx.store["value"]["deferred"]["2"]["head_sha"] == t.batch_members[2]


def test_bisect_release_and_head_retirement_are_only_chained_ticks(monkeypatch):
    for case, expected in [("red", True), ("withdrawn", False), ("refused", False)]:
        ctx, t, params = setup(monkeypatch)
        if case == "red":
            t.culprit = 2
        elif case == "withdrawn":
            for n in range(1, 4):
                t.pulls[n]["body"] = "[skip ci]\n" + b.review_body(t.pulls[n]["head"]["sha"])
        else:
            t.merge_mode = 405
        land(ctx, t, params)
        assert bool(ctx.ticks) is expected
        replay = b.Context(ctx.store, ctx.task_id)
        land(replay, t, params)
        assert bool(replay.ticks) is expected


def test_dead_holder_holds_all_members_and_release_stop_preserves_state(monkeypatch):
    ctx, t, params = setup(monkeypatch)
    ctx.store["value"]["holder"].update(state="running", task_id="dead")
    tick = b.Context(ctx.store, "tick")
    assert asyncio.run(Queue(tick, t.gh).tick())["stopped"] == "dead"
    assert ctx.store["value"]["holder"]["members"] == params["members"]
    assert len(t.writes()) == 3
    assert all(c[1].startswith("/statuses/") for c in t.writes())
    original = deepcopy(ctx.store["value"])
    operator = b.Context(ctx.store, "operator")
    assert asyncio.run(Queue(operator, t.gh).run({"release_stop": "dead"})) == {
        "released": "dead"
    }
    assert ctx.store["value"]["holder"] is None
    assert all(
        ctx.store["value"][k] == original[k]
        for k in ["fifo", "bisect", "finished", "deferred"]
    )


def test_pure_prefix_trees_and_per_member_pins():
    from workflows.merge_queue.logic import combined_tree, landed_matches, squash_pins

    chosen = [{"pr": n, "head_sha": str(n) * 40} for n in range(1, 4)]
    merges = [
        {"sha": f"tip-{n}", "commit": {"tree": {"sha": f"prefix-{n}"}}}
        for n in range(1, 4)
    ]
    train = {"base": "main", **combined_tree(chosen, merges)}
    assert train["tip"] == "tip-3" and train["tree"] == "prefix-3"
    parent = "main"
    for member in train["members"]:
        pins = squash_pins(
            member["pr"], member["head_sha"], {"base": parent, "tree": member["tree"]}
        )
        assert pins == {
            "pr": member["pr"],
            "head": member["head_sha"],
            "base": parent,
            "tree": f"prefix-{member['pr']}",
        }
        commit = {"parents": [{"sha": parent}], "tree": {"sha": pins["tree"]}}
        assert landed_matches(commit, parent, pins["tree"])
        parent = f"squash-{member['pr']}"
    assert commit["tree"]["sha"] == train["tree"]


def test_pure_bisect_bound_two_halvings_then_singletons():
    entries = [b.entry(n) for n in range(1, 5)]
    record = refresh(None, entries, 0)
    sizes = []
    for _ in range(2):
        chosen = select(record, 0)
        sizes.append(len(chosen))
        record["holder"] = {"members": members({"members": chosen})}
        results = [{**m, "tag": "bisect"} for m in chosen]
        record = release(record, results, chosen, 0)
    assert sizes == [4, 2]
    assert record["bisect"]["size"] == 1
    assert len(select(record, 0)) == 1


def test_six_squash_attempts_are_per_member(monkeypatch):
    import httpx

    ctx, t, params = setup(monkeypatch)

    def refuse_first(m, p, d, q):
        if (m, p) == ("PUT", "/pulls/1/merge"):
            return httpx.Response(503, json={"message": "not applied"})

    t.hook = refuse_first
    land(ctx, t, params)
    assert len(t.writes("/pulls/1/merge")) == 6
    assert t.pulls[2]["merged"] and t.pulls[3]["merged"]
    assert all(len(t.writes(f"/pulls/{n}/merge")) == 1 for n in [2, 3])
    assert ctx.store["value"]["deferred"]["1"]["head_sha"] == t.batch_members[1]


@pytest.mark.parametrize("effect", ["train_merge", "squash"])
@pytest.mark.parametrize("boundary", ["before", "after"])
def test_v1_inflight_intent_keys_reconcile(monkeypatch, effect, boundary):
    ctx, t = b.setup(monkeypatch)
    request = t.gh.request
    armed = True
    method, path = (
        ("POST", "/merges") if effect == "train_merge" else ("PUT", "/pulls/1/merge")
    )

    def crash(m, p, **kwargs):
        nonlocal armed
        match = armed and (m, p) == (method, b.ROOT + path)
        if match:
            armed = False
            if boundary == "before":
                raise b.Crash()
        value = request(m, p, **kwargs)
        if match and boundary == "after":
            raise b.Crash()
        return value

    monkeypatch.setattr(t.gh, "request", crash)
    with pytest.raises(b.Crash):
        b.land(ctx, t)
    holder = ctx.store["value"]["holder"]
    holder.pop("members")
    if holder.get("train"):
        holder["train"].pop("members", None)
    intents = holder["intents"]
    key = next(k for k, i in intents.items() if i["kind"] == effect)
    intent = intents.pop(key)
    legacy = (
        "squash:1" if effect == "squash" else "train_merge:" + intent["payload"]["base"]
    )
    intent["key"] = legacy
    intents[legacy] = intent
    assert b.land(ctx, t)["success"]
    assert len(t.writes(path)) == 1


def test_fifo_survivors_stay_in_order_before_new_arrivals():
    first, second = b.entry(1), b.entry(2)
    record = refresh(None, [second, first], 0)
    newer_observation = {**first, "green_at": "2026-11-07T00:00:00Z"}
    record = refresh(record, [b.entry(3), second, newer_observation], 1)
    assert [m["pr"] for m in record["fifo"]] == [1, 2, 3]
    assert record["fifo"][0]["green_at"] == first["green_at"]


def test_owned_replay_does_not_depend_on_a_retired_fifo_prefix(monkeypatch):
    ctx, t, params = setup(monkeypatch)
    ctx.store["value"]["holder"].update(state="running", task_id=ctx.task_id)
    ctx.store["value"]["fifo"] = ctx.store["value"]["fifo"][1:]
    assert asyncio.run(
        Queue(ctx, t.gh).claim(params["members"], params["reservation"])
    ) == {"kind": "owned"}


def test_bisect_member_withdrawal_changes_state_and_chains_tick(monkeypatch):
    ctx, t, params = setup(monkeypatch, 2)
    ctx.store["value"]["bisect"] = {"members": deepcopy(params["members"]), "size": 1}
    params["members"] = params["members"][:1]
    ctx.store["value"]["holder"]["members"] = deepcopy(params["members"])

    def withdraw(m, p, d, q):
        if p == "/actions/runs" and q.get("head_sha") not in t.batch_members.values():
            t.pulls[1]["labels"] = [{"name": "hold"}]

    t.hook = withdraw
    assert land(ctx, t, params)["tag"] == "withdrawn"
    assert [m["pr"] for m in ctx.store["value"]["bisect"]["members"]] == [2]
    assert ctx.ticks == ["merge-queue:after:land-1"]
    replay = b.Context(ctx.store, ctx.task_id)
    land(replay, t, params)
    assert replay.ticks == ctx.ticks


@pytest.mark.parametrize("status", [405, 503])
def test_later_refusal_stops_and_next_train_uses_new_main(monkeypatch, status):
    import httpx

    ctx, t, params = setup(monkeypatch)
    t.hook = lambda m, p, d, q: (
        httpx.Response(status, json={"message": "not applied"})
        if (m, p) == ("PUT", "/pulls/2/merge")
        else None
    )
    land(ctx, t, params)
    assert (
        t.pulls[1]["merged"] and not t.pulls[2]["merged"] and not t.pulls[3]["merged"]
    )
    assert len(t.writes("/pulls/2/merge")) == (6 if status == 503 else 1)
    assert ctx.store["value"]["deferred"]["2"]["head_sha"] == t.batch_members[2]
    assert [m["pr"] for m in ctx.store["value"]["fifo"]] == [2, 3]
    assert ctx.ticks
    t.hook = None
    parent = t.refs["main"]
    tick = b.Context(ctx.store, "next-tick")
    assert asyncio.run(Queue(tick, t.gh).tick())["started"]
    following = tick.starts[0][0]
    assert [m["pr"] for m in following["members"]] == [3]
    next_ctx = b.Context(ctx.store, "next-land")
    monkeypatch.setattr(b.engine, "clock", lambda: next_ctx.now)
    assert land(next_ctx, t, following)["success"]
    assert t.writes("/git/refs")[-1][2]["sha"] == parent


def test_pending_member_verification_does_not_defer_unattempted_suffix(monkeypatch):
    import httpx
    from workflows.merge_queue.domain import PendingVerification

    ctx, t, params = setup(monkeypatch)

    def down(m, p, d, q):
        if (
            t.pulls[2]["merged"]
            and p == "/git/commits/" + t.pulls[2]["merge_commit_sha"]
        ):
            return httpx.Response(503, json={"message": "verification unavailable"})

    t.hook = down
    with pytest.raises(PendingVerification):
        land(ctx, t, params)
    assert ctx.store["value"]["holder"] is not None
    assert [m["tag"] for m in ctx.store["value"]["terminal"]["members"]] == [
        "landed",
        "uncertain",
        "retry",
    ]
    assert not t.pulls[3]["merged"]
    t.hook = None
    land(ctx, t, params)
    assert ctx.store["value"]["holder"] is None
    assert [m["pr"] for m in ctx.store["value"]["fifo"]] == [3]
    assert "3" not in ctx.store["value"]["deferred"]
    assert ctx.ticks
    assert all(len(t.writes(f"/pulls/{n}/merge")) == 1 for n in [1, 2])
