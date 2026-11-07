"""run-guard is the stop-rule guard a Pixi brief sources instead of pasting (BER-1784).

Each case runs the real script under bash with a temporary HOME, and with ``pkill``, ``df`` and
``du`` replaced on PATH: the guard's own pkill would otherwise end this machine's vitest or turbo.
The fake ``df`` can write the external stop file, as a coordinator would while the loop runs.
/proc and /sys are read as they are; off Linux they are missing and the memory floor fires at
once, so the cases that need a quiet guard stop its loop before they look.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "berek-delivery" / "scripts" / "run-guard"
HEADER_LINES = 13
BOB_GUARD_SHA256 = "89d48376a7e85580865f52f40c6f91d4979540150e00fa00177632038bcdc114"


def guard_env(tmp_path: Path, *, du_kib: int = 1024) -> dict[str, str]:
    home = tmp_path / "home"
    bin_dir = tmp_path / "bin"
    for path in (home / "state", bin_dir):
        path.mkdir(parents=True, exist_ok=True)
    fakes = {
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
        "FAKE_PKILL_LOG": str(tmp_path / "pkill.log"),
    }


def shell(tmp_path: Path, body: str, *, du_kib: int = 1024, extra_env: dict[str, str] | None = None):
    env = {**guard_env(tmp_path, du_kib=du_kib), **(extra_env or {})}
    return subprocess.run(
        ["bash", "-c", f'. "{SCRIPT}"\n{body}'],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def quiet(body: str) -> str:
    return f'kill "$GUARD"; wait "$GUARD" 2>/dev/null; rm -f "$G/stop"\n{body}'


def test_the_body_is_bobs_guard_unchanged():
    body = b"".join(SCRIPT.read_bytes().splitlines(keepends=True)[HEADER_LINES:])

    assert hashlib.sha256(body).hexdigest() == BOB_GUARD_SHA256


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
