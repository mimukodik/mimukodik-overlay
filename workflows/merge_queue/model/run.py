#!/usr/bin/env python3
"""Run one bounded TLC search at a time and retain its inputs, trace and cost."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parent
PINS = {
    "tla2tools.jar": "c57d4d7bbee3ed2c89c32cb9c60cac728f751e80e2570bc4b7368ae39291fc21",
    "CommunityModules-deps.jar": "1c77d512e73ae9fde27103bee9115898fc9d62bea3a99313aeb5eb14c6284af6",
}


def run(config, timeout, graph):
    stamp = datetime.datetime.now(datetime.timezone.utc)
    out = ROOT / "out" / (config.stem + stamp.strftime("-%Y%m%dT%H%M%S%fZ"))
    out.mkdir()
    prefix = config.stem.split("-", 1)[0]
    module = prefix if prefix in {"Design", "ReviewSnapshot", "Lifecycle", "Lanes", "Cutover"} else "Queue"
    if timeout is None:
        timeout = 600 if module == "Design" else 120
    source = module + ".tla"
    module_path = ROOT / source
    # Keep the published Step 2b Spec and WitnessNext entry points replayable.
    # Other Design specs select the current module.
    if module == "Design" and re.search(
        r"^(?:SPECIFICATION Spec|NEXT WitnessNext)$", config.read_text(), re.M
    ):
        module_path = ROOT / "step2b" / source
    dependencies = []
    pending = [module_path]
    while pending:
        body = pending.pop().read_text()
        names = re.findall(r"^\w+ == INSTANCE (\w+)", body, re.M)
        for imports in re.findall(r"^EXTENDS (.+)$", body, re.M):
            names.extend(n.strip() for n in imports.split(","))
        for name in names:
            path = ROOT / (name + ".tla")
            if path.is_file() and path not in dependencies:
                dependencies.append(path)
                pending.append(path)
    for path in (config, module_path, ROOT / "run.py", *dependencies):
        shutil.copyfile(path, out / path.name)
    classpath = os.pathsep.join(str(ROOT / "tools" / jar) for jar in PINS)
    command = [
        "mise", "exec", "java@zulu-17", "--", "java", "-Xmx2g", "-XX:+UseParallelGC",
        "-Djava.io.tmpdir=" + str(out), "-cp", classpath, "tlc2.TLC", "-workers", "1",
        "-fp", "0", "-seed", "1", "-fpmem", "0.15", "-lncheck", "final", "-noGenerateSpecTE",
        "-metadir", "states", "-config", config.name, "-dumpTrace", "json", "trace.json", module,
    ]
    if graph:
        command[-1:-1] = ["-dump", "dot,actionlabels", "graph.dot"]
    start = time.monotonic()
    with (out / "tlc.log").open("w") as log:
        process = subprocess.Popen(command, cwd=out, stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            code = 124
    output = (out / "tlc.log").read_text()
    counts = re.findall(r"([\d,]+) states generated, ([\d,]+) distinct states found", output)
    violation = re.search(r"Invariant (\w+) is violated|Temporal property (\w+) was violated", output)
    rule = next(filter(None, violation.groups())) if violation else None
    if not rule and "Temporal properties were violated" in output:
        properties = [
            name for declaration in re.findall(r"^PROPERTY[ \t]+(.+)$", config.read_text(), re.M)
            for name in declaration.split()
        ]
        if len(properties) == 1:
            rule = properties[0]
    result = dict(utc=stamp.isoformat(), config=config.name, exit=code,
                  states=[int(n.replace(",", "")) for n in counts[-1]] if counts else None,
                  seconds=round(time.monotonic() - start, 3), rule=rule,
                  module_sha256=hashlib.sha256((out / source).read_bytes()).hexdigest(),
                  config_sha256=hashlib.sha256((out / config.name).read_bytes()).hexdigest())
    if dependencies:
        result["dependencies_sha256"] = {p.name: hashlib.sha256((out / p.name).read_bytes()).hexdigest()
                                         for p in dependencies}
    line = json.dumps(result)
    with (ROOT / "cost.log").open("a") as log:
        print(line, file=log)
    print(line, flush=True)
    shutil.rmtree(out / "states", ignore_errors=True)
    if code not in (0, 12, 13):
        print(f"See {out / 'tlc.log'}", flush=True)
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("configs", nargs="*")
    parser.add_argument("--timeout", type=int, choices=range(1, 601), metavar="1..600",
                        help="per-run seconds (defaults: Design 600, Queue 120)")
    parser.add_argument("--graph", action="store_true", help="also retain the explored graph in DOT format")
    args = parser.parse_args()
    for jar, pin in PINS.items():
        if hashlib.sha256((ROOT / "tools" / jar).read_bytes()).hexdigest() != pin:
            parser.error("SHA-256 mismatch for " + jar)
    (ROOT / "out").mkdir(exist_ok=True)
    with (ROOT / "out" / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        configs = args.configs or [p.name for p in sorted(ROOT.glob("*.cfg"))]
        exits = []
        for name in configs:
            if Path(name).name != name or not name.endswith(".cfg"):
                parser.error("expected a config filename in the model directory")
            exits.append(run(ROOT / name, args.timeout, args.graph))
        raise SystemExit(next((code for code in exits if code), 0))
