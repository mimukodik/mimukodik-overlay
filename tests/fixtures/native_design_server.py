#!/usr/bin/env python3
"""No-network app-server fixture for the native design verification probe."""
import json
import os
from pathlib import Path
import signal
import sys
import time

options = json.loads(os.environ.get("NATIVE_PROBE_FIXTURE", "{}"))
if options.get("ignore_term"):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
Path(os.environ["CODEX_HOME"], "fixture.pid").write_text(str(os.getpid()))
initialized = False


def emit(value):
    print(json.dumps(value), flush=True)


def events():
    emit({"method": "thread/started", "params": {"thread": {"preview": "PRIVATE CONTENT"}}})
    for child in options.get("children", ["child"]):
        emit({"method": "item/completed", "params": {
            "threadId": "parent", "item": {"type": "subAgentActivity", "kind": "started",
            "agentThreadId": child, "prompt": "PRIVATE CONTENT"}}})
    # Neither another thread nor a stale parent turn may complete this run.
    for thread, turn in [("unrelated", "turn-parent"), ("parent", "stale-turn")]:
        emit({"method": "turn/completed", "params": {"threadId": thread,
            "turn": {"id": turn, "status": "completed"}}})
    if not options.get("no_terminal"):
        emit({"method": "turn/completed", "params": {"threadId": "parent",
            "turn": {"id": "turn-parent", "status": options.get("parent_status", "completed")}}})


for line in sys.stdin:
    request = json.loads(line)
    method = request["method"]
    if method == "initialized":
        assert "id" not in request
        initialized = True
        continue
    if method != "initialize":
        assert initialized, "missing initialized notification"
    if options.get("stall") == method:
        time.sleep(30)
    if options.get("rpc_error") == method:
        emit({"id": request["id"], "error": {"message": "PRIVATE CONTENT"}})
        continue
    if options.get("exit") == method:
        sys.exit(1)
    result = {}
    if method == "thread/start":
        result = {"thread": {"id": "parent"}}
    elif method == "turn/start":
        result = {"turn": {"id": "turn-parent"}}
        if options.get("early"):
            events()
    elif method == "thread/read":
        child = request["params"]["threadId"]
        turns = [] if options.get("empty_turns") else [{
            "id": "turn-" + child, "status": options.get("child_status", "completed"),
            "items": ["PRIVATE CONTENT" * 8000]}]
        result = {"thread": {"id": options.get("readback_id", child), "turns": turns}}
    emit({"id": request["id"], "result": result})
    if method == "turn/start" and not options.get("early"):
        events()
