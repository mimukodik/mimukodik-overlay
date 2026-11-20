"""Replay one pending v1 effect across two real handler versions and a mock KV."""
import asyncio
from copy import deepcopy
import importlib
from pathlib import Path
import subprocess
import sys

import pytest
import workflows
from workflows.merge_queue.engine import Queue
from workflows.tests import test_merge_queue as fixture


V1 = "50af23fc9e774bd8e6a854ff0d3e16899dbabad7"


def load_v1(tmp_path, monkeypatch):
    """Resolve the old engine's imports against the same pinned Git tree."""
    package = tmp_path / "workflows" / "merge_queue"
    package.mkdir(parents=True)
    root = Path(__file__).resolve().parents[3]
    for module in ("__init__", "engine", "logic", "domain", "effects", "github"):
        name = f"{module}.py"
        (package / name).write_bytes(subprocess.check_output(
            ["git", "show", f"{V1}:workflows/merge_queue/{name}"], cwd=root
        ))
    with monkeypatch.context() as patch:
        patch.setattr(workflows, "__path__", [str(package.parent)])
        patch.delattr(workflows, "merge_queue")
        for name in list(sys.modules):
            if name == "workflows.merge_queue" or name.startswith("workflows.merge_queue."):
                patch.delitem(sys.modules, name)
        return importlib.import_module("workflows.merge_queue.engine")


def test_new_reader_resolves_v1_write_while_old_ack_is_pending(tmp_path, monkeypatch):
    v1 = load_v1(tmp_path, monkeypatch)
    old, remote = fixture.setup(monkeypatch)
    new = fixture.Context(old.store, task=old.task_id)
    params = {"pr": 1, "head_sha": fixture.HEAD, "reservation": old.now}
    monkeypatch.setattr(v1, "clock", lambda: old.now)
    put = old.kv_put

    async def overlap():
        waiting = asyncio.Event()
        resume = asyncio.Event()

        async def delay_old_ack(key, value, *, expected, notify_slot=None):
            intents = (value.get("holder") or {}).get("intents", {})
            if not waiting.is_set() and any(
                i["kind"] == "train_merge" and i["state"] == "done" for i in intents.values()
            ):
                waiting.set()
                await resume.wait()
                assert not await put(key, value, expected=expected, notify_slot=notify_slot)
                raise fixture.Crash("old reader stopped after losing the receipt CAS")
            return await put(key, value, expected=expected, notify_slot=notify_slot)

        monkeypatch.setattr(old, "kv_put", delay_old_ack)
        task = asyncio.create_task(v1.Queue(old, v1.GitHub(remote.gh.http)).run(params))
        waiter = asyncio.create_task(waiting.wait())
        try:
            done, _ = await asyncio.wait((task, waiter), timeout=5,
                                         return_when=asyncio.FIRST_COMPLETED)
            if task in done:
                pytest.fail(f"v1 exited before the pending receipt: {task.result()}")
            assert waiter in done
            holder = old.store["value"]["holder"]
            assert "members" not in holder
            pending = [i for i in holder["intents"].values() if i["kind"] == "train_merge"]
            assert len(pending) == 1 and pending[0]["state"] == "unresolved"
            assert len(remote.writes("/merges")) == 1
            assert (await Queue(new, remote.gh).run(params))["success"]
            released = deepcopy(new.store["value"])
            assert released["holder"] is None
            resume.set()
            with pytest.raises(fixture.Crash, match="losing the receipt CAS"):
                await task
            assert new.store["value"] == released
            assert len(remote.writes("/merges")) == len(remote.writes("/pulls/1/merge")) == 1
        finally:
            resume.set()
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            waiter.cancel()
            await asyncio.gather(waiter, return_exceptions=True)

    asyncio.run(overlap())
