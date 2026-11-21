"""run-guard is the stop-rule guard a Pixi brief sources instead of pasting (BER-1784).

Each case runs the real script under bash with a temporary HOME, and with ``pkill``, ``df`` and
``du`` replaced on PATH: the guard's own pkill would otherwise end this machine's vitest or turbo.
The fake ``df`` can write the external stop file, as a coordinator would while the loop runs.
An ``awk`` wrapper routes kernel reads to fixture files. The guard's polling sleep advances
the readings and the clock without waiting for real memory pressure or a minute of wall time.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "berek-delivery" / "scripts" / "run-guard"


def memory_readings(root: Path, *, node_kills=464, available_kib=15_099_494, events=(0, 0, 0), full=0):
    pressure = "some avg10=0.00 avg60=0.00 avg300=0.00 total=0\nfull avg10={}.00 avg60=0.00 avg300=0.00 total=0\n"
    readings = {
        "proc/vmstat": f"oom_kill {node_kills}\n",
        "proc/meminfo": f"MemAvailable: {available_kib} kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n",
        "proc/pressure/memory": pressure.format(0),
        "proc/pressure/io": pressure.format(0),
        "sys/fs/cgroup/memory.events": "max {}\noom {}\noom_kill {}\n".format(*events),
        "sys/fs/cgroup/memory.pressure": pressure.format(full),
    }
    for name, value in readings.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)


def guard_env(tmp_path: Path, *, du_kib: int = 1024) -> dict[str, str]:
    home = tmp_path / "home"
    bin_dir = tmp_path / "bin"
    for path in (home / "state", bin_dir):
        path.mkdir(parents=True, exist_ok=True)
    kernel = tmp_path / "kernel"
    memory_readings(kernel / "current")
    (kernel / "polls").write_text("0\n")
    fakes = {
        "awk": r'''
args=("$@")
for i in "${!args[@]}"; do
    case "${args[i]}" in
        /proc/*|/sys/fs/cgroup/*) args[i]="$FAKE_KERNEL/current${args[i]}" ;;
    esac
done
exec "$REAL_AWK" "${args[@]}"
''',
        "date": r'''
if [ "$*" = +%s ]; then
    read -r polls < "$FAKE_KERNEL/polls"
    echo "$((100 + 60 * polls))"
else
    exec "$REAL_DATE" "$@"
fi
''',
        "sleep": r'''
if [ "$1" = 2 ]; then
    read -r polls < "$FAKE_KERNEL/polls"
    if [ "$polls" -eq 0 ] && [ -d "$FAKE_KERNEL/next" ]; then
        cp -R "$FAKE_KERNEL/next/." "$FAKE_KERNEL/current/"
    fi
    echo "$((polls + 1))" > "$FAKE_KERNEL/polls.next"
    mv "$FAKE_KERNEL/polls.next" "$FAKE_KERNEL/polls"
    exec "$REAL_SLEEP" 0.02
fi
exec "$REAL_SLEEP" "$@"
''',
        "pkill": 'echo "$*" >> "$FAKE_PKILL_LOG"\n',
        "df": (
            '[ -n "${FAKE_EXTERNAL_STOP:-}" ] && echo "$FAKE_EXTERNAL_STOP" > "$HOME/state/guard.stop"\n'
            "printf 'Filesystem 1024-blocks Used Available Capacity Mounted\\nfake 1 1 209715200 1%% /\\n'\n"
        ),
        "du": f'printf "{du_kib}\\t%s\\n" "${{@: -1}}"\n',
    }
    for name, text in fakes.items():
        tool = bin_dir / name
        tool.write_text("#!/usr/bin/env bash\n" + text)
        tool.chmod(0o755)
    (tmp_path / "scratch").mkdir(exist_ok=True)
    return {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(home),
        "G": str(tmp_path / "guard"),
        "SCRATCH": str(tmp_path / "scratch"),
        "FAKE_KERNEL": str(kernel),
        "FAKE_PKILL_LOG": str(tmp_path / "pkill.log"),
        "REAL_AWK": shutil.which("awk"),
        "REAL_DATE": shutil.which("date"),
        "REAL_SLEEP": shutil.which("sleep"),
    }


def shell(tmp_path: Path, body: str, *, du_kib: int = 1024, extra_env: dict[str, str] | None = None):
    env = {**guard_env(tmp_path, du_kib=du_kib), **(extra_env or {})}
    return subprocess.run(
        ["bash", "-c", f'. "{SCRIPT}"\ntrap \'kill "$GUARD" 2>/dev/null; wait "$GUARD" 2>/dev/null\' EXIT\n{body}'],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def quiet(body: str) -> str:
    return f'kill "$GUARD"; wait "$GUARD" 2>/dev/null; rm -f "$G/stop"\n{body}'


@pytest.mark.parametrize(
    ("readings", "expected_stop"),
    [
        pytest.param({"node_kills": 465}, None, id="other-slice-oom-kill"),
        pytest.param({"node_kills": 465, "events": (0, 0, 1)}, (160, "cgroup_oom=0/1"), id="own-oom-kill"),
        pytest.param({"events": (0, 1, 0)}, (160, "cgroup_oom=1/0"), id="own-oom"),
        pytest.param({"events": (1, 0, 0)}, (160, "cgroup_memory_max_events=1"), id="own-max"),
        pytest.param({"available_kib": 3_145_727}, (160, "memavail_k=3145727"), id="node-floor"),
        pytest.param({"node_kills": 465, "available_kib": 2_097_152}, (160, "memavail_k=2097152"), id="global-oom-low-memory"),
        # Pressure first rises at 160. The guard must wait another 60 seconds.
        pytest.param({"full": 21}, (220, "cgroup_mem_full_avg10=21 for 60s"), id="sustained-pressure"),
    ],
)
def test_memory_stop_rules(tmp_path, readings, expected_stop):
    memory_readings(tmp_path / "kernel" / "next", **readings)
    result = shell(tmp_path, r'''
for ((attempt=0; attempt<200; attempt++)); do
    read -r polls < "$FAKE_KERNEL/polls"
    if [ -s "$FAKE_PKILL_LOG" ] || [ "$polls" -ge 3 ]; then break; fi
    sleep 0.02
done
chk build
[ "$polls" -ge 3 ] && kill -0 "$GUARD" && echo PASSED
''')

    if expected_stop is None:
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout.strip() == "PASSED"
        assert not (tmp_path / "pkill.log").exists()
    else:
        stop_at, reason = expected_stop
        assert result.returncode == 2, result.stdout + result.stderr
        assert re.search(rf"^STOPPED-BEFORE build: {stop_at} .*{re.escape(reason)}(?: |$)", result.stdout, re.M), result.stdout
        assert (tmp_path / "pkill.log").exists()


def test_running_it_as_a_command_is_refused(tmp_path):
    result = subprocess.run(["bash", str(SCRIPT)], env=guard_env(tmp_path), capture_output=True, text=True, timeout=30)

    assert result.returncode == 2
    assert "source it" in result.stderr
    assert not (tmp_path / "guard").exists()
    assert not (tmp_path / "pkill.log").exists()


def test_sourcing_clears_stale_stops(tmp_path):
    (tmp_path / "guard").mkdir()
    (tmp_path / "guard" / "stop").write_text("old\n")
    (tmp_path / "home" / "state").mkdir(parents=True)
    (tmp_path / "home" / "state" / "guard.stop").write_text("old\n")

    result = shell(tmp_path, quiet('[ -e "$HOME/state/guard.stop" ] && echo STALE; echo "guard=$GUARD"'))

    assert result.returncode == 0, result.stderr
    assert "STALE" not in result.stdout
    assert re.search(r"guard=\d+", result.stdout)


def test_a_fired_stop_rule_stops_the_next_step(tmp_path):
    body = """
for _ in $(seq 1 100); do [ -s "$FAKE_PKILL_LOG" ] && break; sleep 0.1; done
chk build
echo NOT-REACHED
"""

    result = shell(tmp_path, body, extra_env={"FAKE_EXTERNAL_STOP": "load too high"})

    assert result.returncode == 2, result.stderr
    assert "NOT-REACHED" not in result.stdout
    assert re.search(r"^STOPPED-BEFORE build: \d+ .*external=load too high$", result.stdout, re.M), result.stdout
    assert re.search(r"^END \d+$", result.stdout, re.M)
    assert "vitest|pnpm install|turbo|playwright" in (tmp_path / "pkill.log").read_text()
    assert (tmp_path / "guard" / "psi.log").read_text().strip()


def test_scratch_over_its_cap_stops_the_next_step(tmp_path):
    result = shell(tmp_path, quiet("chk install\necho NOT-REACHED"), du_kib=20 * 1048576)

    assert result.returncode == 2, result.stderr
    assert re.search(r"^STOPPED-BEFORE install: \d+ scratch_gib=20 over cap 15$", result.stdout, re.M), result.stdout


def test_the_scratch_cap_can_be_raised(tmp_path):
    result = shell(tmp_path, quiet("chk install\necho PASSED"), du_kib=20 * 1048576, extra_env={"SCRATCH_CAP_GIB": "25"})

    assert result.returncode == 0, result.stderr
    assert "STOPPED" not in result.stdout
    assert result.stdout.strip().endswith("PASSED")


def test_psi_summary_reports_the_peaks(tmp_path):
    lines = [
        "100 8000000 0 0.10/0.00 1.00/0.50 0.20/0.05",
        "102 6000000 0 2.50/1.25 0.40/3.00 4.00/0.75",
        "104 7000000 0 0.30/0.10 0.20/0.10 0.10/0.00",
    ]
    log = "\\n".join(lines)

    result = shell(tmp_path, quiet(f'printf "{log}\\n" > "$G/psi.log"\npsi_summary'))

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == (
        "PSI node_mem_some/full=2.50/1.25 node_io_some/full=1.00/3.00 "
        "cgroup_mem_some/full=4.00/0.75 min_memavail_k=6000000 samples=3"
    )
