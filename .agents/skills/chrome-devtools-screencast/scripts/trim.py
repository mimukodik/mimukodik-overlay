#!/usr/bin/env python3
"""Probe, convert, trim and inspect screencast videos with ffmpeg.

Python >= 3.9, standard library only. ffmpeg and ffprobe must be on PATH.

Subcommands: probe, convert, trim, verify, frames, sheet, sound, make, serve.

Exit codes: 0 ok, 1 findings (verify found a remaining freeze; sound or trim
--events found no sync mark; make found a failed check), 2 bad command
or missing input, 3 ffmpeg or ffprobe failure.
"""
from __future__ import annotations

import argparse
import array
import http.server
import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave
from fractions import Fraction

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2
EXIT_FFMPEG = 3

# Defaults come from earlier recordings: 2.5 s is the hold the trimming rule
# used. -90dB is the threshold a 1906x1080 recording needed: at -80dB the
# overlay cursor's glide (a white arrow over a light page changes very few
# pixels) was classed as frozen and cut, as -60dB had done before.
DEFAULT_MAX_HOLD = 2.5
DEFAULT_NOISE = "-90dB"

# libx264 with yuv420p needs an even width and height; a page with a vertical
# scrollbar records an odd width (1920 - 15), so every encode rounds down.
EVEN_SIZE = "scale=trunc(iw/2)*2:trunc(ih/2)*2"

# A freeze counts as remaining only when it is longer than max-hold + this.
HOLD_MARGIN = 0.1

# convert and trim keep the input's frame rate (the recorder writes 60 fps), never above
# MAX_FPS; DEFAULT_FPS is used when ffprobe reports no rate.
MAX_FPS = 60.0
DEFAULT_FPS = 30.0

PROBE_TIMEOUT = 60
FFMPEG_TIMEOUT = 900

_NOISE_RE = re.compile(r"^-?[0-9]+(\.[0-9]+)?(dB)?$")


class UsageError(Exception):
    """Bad command or missing input (exit 2)."""


class FfmpegError(Exception):
    """ffmpeg or ffprobe failed, timed out or is missing (exit 3)."""


class SyncMissing(Exception):
    """sound and trim --events: the event log has no sync mark or the video has no step (exit 1)."""


# ---------------------------------------------------------------------------
# Running ffmpeg
# ---------------------------------------------------------------------------

def _env():
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    return env


def run(cmd, timeout):
    """Run a command; return (stdout, stderr) as str, or raise FfmpegError."""
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            env=_env(),
        )
    except FileNotFoundError:
        raise FfmpegError("%s not found on PATH" % cmd[0])
    except subprocess.TimeoutExpired:
        raise FfmpegError("%s timed out after %s s" % (cmd[0], timeout))
    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        tail = "\n".join(stderr.strip().splitlines()[-10:])
        raise FfmpegError("%s exited %d:\n%s" % (cmd[0], proc.returncode, tail))
    return stdout, stderr


def require_file(path):
    if not os.path.isfile(path):
        raise UsageError("input file not found: %s" % path)


# ---------------------------------------------------------------------------
# Faststart reader
# ---------------------------------------------------------------------------

def read_top_level_atoms(fileobj):
    """Return [(type, offset, size)] for the top-level MP4 atoms of fileobj."""
    atoms = []
    fileobj.seek(0, os.SEEK_END)
    end = fileobj.tell()
    pos = 0
    while pos + 8 <= end:
        fileobj.seek(pos)
        header = fileobj.read(8)
        if len(header) < 8:
            break
        size, atom_type = struct.unpack(">I4s", header)
        if size == 1:
            ext = fileobj.read(8)
            if len(ext) < 8:
                break
            size = struct.unpack(">Q", ext)[0]
        elif size == 0:
            size = end - pos
        if size < 8:
            break
        atoms.append((atom_type.decode("latin-1"), pos, size))
        pos += size
    return atoms


def is_faststart(path):
    """True when the moov atom comes before the mdat atom."""
    with open(path, "rb") as fh:
        atoms = read_top_level_atoms(fh)
    return faststart_from_atoms(atoms)


def faststart_from_atoms(atoms):
    moov = next((off for t, off, _ in atoms if t == "moov"), None)
    mdat = next((off for t, off, _ in atoms if t == "mdat"), None)
    if moov is None:
        return False
    return mdat is None or moov < mdat


# ---------------------------------------------------------------------------
# Probe
# ---------------------------------------------------------------------------

def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _rate_to_number(rate):
    try:
        frac = Fraction(rate)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return round(float(frac), 3)


def probe(path):
    stdout, _ = run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries",
            "stream=codec_name,profile,pix_fmt,width,height,r_frame_rate,duration"
            ":format=duration",
            "-of", "json", path,
        ],
        PROBE_TIMEOUT,
    )
    try:
        data = json.loads(stdout)
    except ValueError:
        raise FfmpegError("ffprobe printed no JSON for %s" % path)
    streams = data.get("streams") or []
    if not streams:
        raise FfmpegError("no video stream in %s" % path)
    stream = streams[0]
    duration = _to_float((data.get("format") or {}).get("duration"))
    if duration is None:
        duration = _to_float(stream.get("duration"))
    if duration is None:
        raise FfmpegError("cannot determine the duration of %s" % path)
    return {
        "codec": stream.get("codec_name"),
        "profile": stream.get("profile"),
        "pix_fmt": stream.get("pix_fmt"),
        "width": stream.get("width"),
        "height": stream.get("height"),
        "fps": _rate_to_number(stream.get("r_frame_rate")),
        "duration": round(duration, 3),
        "size": os.path.getsize(path),
        "faststart": is_faststart(path),
    }


def output_fps(path):
    """The frame rate to encode path at: its own, at most MAX_FPS, or DEFAULT_FPS when ffprobe reports none."""
    fps = probe(path)["fps"]
    return min(fps, MAX_FPS) if fps else DEFAULT_FPS


# ---------------------------------------------------------------------------
# Freeze detection
# ---------------------------------------------------------------------------

_START_RE = re.compile(r"lavfi\.freezedetect\.freeze_start:\s*(-?[0-9.]+(?:[eE][-+]?[0-9]+)?)")
_END_RE = re.compile(r"lavfi\.freezedetect\.freeze_end:\s*(-?[0-9.]+(?:[eE][-+]?[0-9]+)?)")


def parse_freezedetect(stderr, duration):
    """Parse freezedetect stderr into [(start, end)].

    A freeze that has a start but no end runs to the end of the file, so its
    end is `duration`.
    """
    freezes = []
    open_start = None
    for line in stderr.splitlines():
        m = _START_RE.search(line)
        if m:
            if open_start is not None:
                freezes.append((open_start, duration))
            open_start = float(m.group(1))
            continue
        m = _END_RE.search(line)
        if m and open_start is not None:
            freezes.append((open_start, float(m.group(1))))
            open_start = None
    if open_start is not None:
        freezes.append((open_start, duration))
    return freezes


def detect_freezes(path, max_hold, noise, duration):
    _, stderr = run(
        [
            "ffmpeg", "-hide_banner", "-nostdin", "-i", path,
            "-map", "0:v:0",
            "-vf", "freezedetect=n=%s:d=%s" % (noise, _num(max_hold)),
            "-an", "-f", "null", "-",
        ],
        FFMPEG_TIMEOUT,
    )
    return parse_freezedetect(stderr, duration)


def long_freezes(freezes, max_hold):
    """Freezes longer than max_hold + HOLD_MARGIN."""
    return [(s, e) for s, e in freezes if e - s > max_hold + HOLD_MARGIN]


# ---------------------------------------------------------------------------
# Cut ranges and the select expression
# ---------------------------------------------------------------------------

def _num(x):
    """C-locale number text: never a decimal comma, whatever the locale."""
    return f"{x:.3f}"


def cut_ranges(freezes, max_hold):
    """Keep the first max_hold seconds of each freeze; return the rest as cuts.

    A freeze that runs to the end of the file is capped the same way (the
    parser closes it at the file duration).
    """
    return [(s + max_hold, e) for s, e in freezes if e - (s + max_hold) > 0]


def merge_ranges(ranges):
    """Sort ranges and merge overlapping or touching ones (3-decimal grid)."""
    rounded = sorted((float(_num(a)), float(_num(b))) for a, b in ranges if b > a)
    merged = []
    for a, b in rounded:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def build_select_expr(ranges):
    """ffmpeg select expression that drops the given time ranges.

    Each range is half-open, [a, b). With no ranges every frame is kept.
    """
    merged = merge_ranges(ranges)
    if not merged:
        return "1"
    terms = "+".join(
        "gte(t,%s)*lt(t,%s)" % (_num(a), _num(b)) for a, b in merged
    )
    return "not(%s)" % terms


# ---------------------------------------------------------------------------
# Encoding
# ---------------------------------------------------------------------------

# convert merges near-identical frames (mpdecimate) and refills the rate (fps), so a still page becomes exact
# repeats: a measured recorder recording (3810x2160 VP9) flickers on a still page (YDIF 0.01-0.12 measured),
# which freezedetect at -90dB never classes as frozen, so trim cut nothing and verify failed on the end card. A
# kept frame keeps its time and fps repeats it until the next one, so duration, sync step and click times stay.
def encode(src, dst, fps, crf, select_expr=None, dedupe=False):
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-i", src]
    if select_expr is not None:
        fps_text = f"{fps:g}"
        vf = "fps=%s,select='%s',setpts=N/(%s*TB),%s" % (
            fps_text, select_expr, fps_text, EVEN_SIZE)
    elif dedupe:
        vf = "mpdecimate,fps=%s,%s" % (f"{fps:g}", EVEN_SIZE)
    else:
        vf = EVEN_SIZE
    cmd += ["-vf", vf]
    cmd += [
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", f"{fps:g}",
        "-crf", str(crf), "-movflags", "+faststart", "-an", dst,
    ]
    run(cmd, FFMPEG_TIMEOUT)


def trim_video(src, dst, max_hold, noise, passes, fps=None, crf=18, events=None,
               head_keep=None, end_hold=None):
    """Trim frozen stretches; return the report dict.

    head_keep and end_hold default to HEAD_KEEP and END_HOLD, which are defined further down with the other
    cut constants, so the defaults are read here rather than in the signature.
    """
    if head_keep is None:
        head_keep = HEAD_KEEP
    if end_hold is None:
        end_hold = END_HOLD
    in_duration = probe(src)["duration"]
    if fps is None:
        fps = output_fps(src)
    step_t = None
    if events:
        extra, head, end, step_t = event_cuts(src, events, noise, in_duration, head_keep, end_hold)
    else:
        extra, head, end = [], [], []
    out_dir = os.path.dirname(os.path.abspath(dst))
    os.makedirs(out_dir, exist_ok=True)

    pass_reports = []
    remaining = None
    with tempfile.TemporaryDirectory(dir=out_dir, prefix=".trim-") as tmp:
        current = src
        current_duration = in_duration
        for n in range(1, passes + 1):
            found = long_freezes(
                detect_freezes(current, max_hold, noise, current_duration), max_hold
            )
            pass_extra = extra if n == 1 else []  # the click cuts are in the source's time, so pass 1 takes them
            if not found and not pass_extra:
                remaining = []
                break
            cuts = merge_ranges(cut_ranges(found, max_hold) + pass_extra)
            nxt = os.path.join(tmp, "pass%d.mp4" % n)
            encode(current, nxt, fps, crf, build_select_expr(cuts))
            pass_reports.append({
                "pass": n,
                "input_duration": round(current_duration, 3),
                "cuts": [{"start": a, "end": b} for a, b in cuts],
            })
            current = nxt
            current_duration = probe(nxt)["duration"]
        if remaining is None:
            remaining = long_freezes(
                detect_freezes(current, max_hold, noise, current_duration), max_hold
            )
        if current == src:
            encode(src, dst, fps, crf)
        else:
            shutil.move(current, dst)

    report = {
        "input": src,
        "output": dst,
        "max_hold": max_hold,
        "noise": noise,
        "input_duration": in_duration,
        "output_duration": probe(dst)["duration"],
        "passes": pass_reports,
        "click_cuts": [{"start": a, "end": b} for a, b in extra],
        "head_cut": {"start": head[0][0], "end": head[0][1]} if head else None,
        "end_cut": {"start": end[0][0], "end": end[0][1]} if end else None,
        "sync_video_t": step_t,
        "remaining_freezes": freeze_dicts(remaining),
    }
    with open(dst + ".trim.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
        fh.write("\n")
    return report


def freeze_dicts(freezes):
    return [
        {"start": round(s, 3), "end": round(e, 3), "duration": round(e - s, 3)}
        for s, e in freezes
    ]


# ---------------------------------------------------------------------------
# Frames and contact sheet
# ---------------------------------------------------------------------------

def frame_name(index, t):
    return "frame-%02d-t%s.png" % (index, f"{t:g}")


def extract_frames(src, times, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for i, t in enumerate(times, start=1):
        dst = os.path.join(out_dir, frame_name(i, t))
        run(
            [
                "ffmpeg", "-hide_banner", "-nostdin", "-y",
                "-ss", _num(t), "-i", src,
                "-frames:v", "1", "-update", "1", dst,
            ],
            FFMPEG_TIMEOUT,
        )
        if not os.path.isfile(dst):
            raise FfmpegError("no frame at t=%s in %s" % (_num(t), src))
        paths.append(dst)
    return paths


def sheet_rows(start, end, fps, cols):
    frames = max(1, math.ceil(round((end - start) * fps, 6)))
    return max(1, math.ceil(frames / cols))


def make_sheet(src, start, end, out, fps, cols, width):
    rows = sheet_rows(start, end, fps, cols)
    out_dir = os.path.dirname(os.path.abspath(out))
    os.makedirs(out_dir, exist_ok=True)
    vf = "fps=%s,scale=%d:-2,tile=%dx%d" % (f"{fps:g}", width, cols, rows)
    run(
        [
            "ffmpeg", "-hide_banner", "-nostdin", "-y",
            "-ss", _num(start), "-t", _num(end - start), "-i", src,
            "-vf", vf, "-frames:v", "1", "-update", "1", out,
        ],
        FFMPEG_TIMEOUT,
    )
    if not os.path.isfile(out):
        raise FfmpegError("no contact sheet written for %s" % src)
    return rows


# ---------------------------------------------------------------------------
# Sound: click and typing sounds from the page event log
# ---------------------------------------------------------------------------

SAMPLE_RATE = 48000
# The sync mark is intro.js's scrim snapping on: one frame darker than the one before it by at least
# STEP_MIN_DROP luma levels and to at most STEP_MAX_RATIO of it. The intro's scrim takes a light page from
# YAVG 188 to 93 in one frame (measured), so both limits sit far from it and far from encoder noise.
STEP_MIN_DROP = 6
STEP_MAX_RATIO = 0.8
# Typing ticks closer than this blur into a buzz, so a key event that close to the last kept one is skipped.
KEY_MIN_GAP = 0.06
# trim --events keeps HEAD_KEEP s of the page before the intro's sync step and END_HOLD s of the end card after
# its 'end' event, and cuts the rest of the head and tail: the floating cards and any animated page are never
# still, so freezedetect alone would leave every pause between two tool calls in the video. END_HOLD keeps the
# end card on screen for at least 3 s, as the user asked.
HEAD_KEEP = 0.5
END_HOLD = 3.5
# trim.py make: the end card must show for at least END_MIN_S in the final video (the user: "the end caption should
# be visible for at least 3 seconds"). The QA frames are taken QA_CLICK_LAG after a click's placed time, so its
# ripple shows, END_IN_S after the end card's first frame, and END_LAST_S before the video ends.
END_MIN_S = 3.0
QA_CLICK_LAG = 0.05
END_IN_S = 0.3
END_LAST_S = 0.2
SOUND_KINDS = ("click", "key")
# trim.py sound puts a click sound on the first video frame that shows its ripple, not only on the logged time:
# Chrome's screencast once placed a ripple frame 179 ms after the time the page logged for it, and 25-48 ms
# before it in seven other measured clicks. The search runs from SNAP_LEAD before the predicted time to SNAP_TAIL
# after it, inside a SNAP_BOX CSS px square around the ripple centre, decoded from SNAP_CONTEXT earlier so the
# window's first frame has a YDIF of its own. The onset is the first frame there whose YDIF reaches SNAP_MIN_YDIF
# right after at least SNAP_STILL_FRAMES frames below it (first ripple frames measured 0.56-2.8 in a 160 px
# square, a still page at most 0.0006): overlay.js's click() rests the cursor before its ripple, while a glide
# into the square shows at most two still frames in a row in the measured recordings, so a glide frame is never
# taken for the ripple. When no frame qualifies, the first frame that reaches SNAP_MIN_YDIF is the onset.
SNAP_LEAD = 0.07
SNAP_TAIL = 0.4
SNAP_BOX = 160
SNAP_MIN_YDIF = 0.1
SNAP_CONTEXT = 0.1
SNAP_STILL_FRAMES = 4

# Synthesized with ffmpeg lavfi, so no third-party sample and no licence: an 80 ms mouse click. The anoisesrc seed
# (s=) makes every run identical.
SOUND_RECIPES = {
    "click": (
        "anoisesrc=d=0.08:c=pink:r=48000:a=0.9:s=7,highpass=f=1200,lowpass=f=7000,"
        "afade=t=in:d=0.001,afade=t=out:st=0.004:d=0.076:curve=exp",
        "sine=f=140:d=0.08:r=48000,afade=t=out:d=0.05,volume=0.7",
    ),
}

# Typing: one synthesized key voice per intro line (thump Hz, noise low-pass Hz), the problem line deeper than the
# solution line; a key event without a line takes the solution voice. Each key's gain is --key-gain times a value
# drawn from KEY_GAINS by a KEY_SEED-seeded generator, so every run is identical. A voice peaks at 0.5, so a key
# sits at about half the click's level.
KEY_VOICES = {"problem": (110.0, 2200.0), "solution": (150.0, 3400.0)}
KEY_GAINS = (0.22, 0.36)
KEY_SEED = 20260930

_PTS_RE = re.compile(r"pts_time:(-?[0-9.]+)")
_YAVG_RE = re.compile(r"lavfi\.signalstats\.YAVG=([0-9.]+)")
_YDIF_RE = re.compile(r"lavfi\.signalstats\.YDIF=([0-9.eE+-]+)")


def parse_luma(text):
    """[(pts_time, yavg)] from ffmpeg's metadata=print output (a pts_time line, then its YAVG line)."""
    series, t = [], None
    for line in text.splitlines():
        m = _PTS_RE.search(line)
        if m:
            t = float(m.group(1))
            continue
        m = _YAVG_RE.search(line)
        if m and t is not None:
            series.append((t, float(m.group(1))))
            t = None
    return series


def luma_series(path):
    stdout, _ = run([
        "ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-i", path,
        "-vf", "scale=64:36,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
        "-f", "null", "-",
    ], FFMPEG_TIMEOUT)
    return parse_luma(stdout)


def find_step(series):
    """Time of the first frame that is a hard step darker than the frame before it, or None."""
    for (_, y0), (t1, y1) in zip(series, series[1:]):
        if y0 - y1 >= STEP_MIN_DROP and y1 <= y0 * STEP_MAX_RATIO:
            return t1
    return None


def parse_ydif(text):
    """[(pts_time, ydif)] from ffmpeg's metadata=print output (a pts_time line, then its YDIF line)."""
    series, t = [], None
    for line in text.splitlines():
        m = _PTS_RE.search(line)
        if m:
            t = float(m.group(1))
            continue
        m = _YDIF_RE.search(line)
        if m and t is not None:
            series.append((t, float(m.group(1))))
            t = None
    return series


def snap_box(x, y, vw, vh, width, height):
    """(w, h, x0, y0): the SNAP_BOX square around page point (x, y), in video pixels, kept inside the frame."""
    sx, sy = width / vw, height / vh
    w = min(width, int(round(SNAP_BOX * sx)))
    h = min(height, int(round(SNAP_BOX * sy)))
    x0 = max(0, min(width - w, int(round(x * sx - w / 2))))
    y0 = max(0, min(height - h, int(round(y * sy - h / 2))))
    return w, h, x0, y0


def pick_onset(series, start):
    """The time of the first frame at or after start whose YDIF reaches SNAP_MIN_YDIF right after at least
    SNAP_STILL_FRAMES frames below it; failing that, the first frame at or after start that reaches it; else None.
    series is [(t, ydif)] from the first decoded frame on, whose YDIF has no previous frame and never counts as
    still."""
    still, first = 0, None
    for i, (t, ydif) in enumerate(series):
        moving = ydif >= SNAP_MIN_YDIF
        if moving and t >= start - 0.0005:
            if still >= SNAP_STILL_FRAMES:
                return t
            if first is None:
                first = t
        still = 0 if moving or i == 0 else still + 1
    return first


def ripple_onset(src, t_pred, box):
    """pick_onset over the frames from t_pred - SNAP_LEAD to t_pred + SNAP_TAIL inside box, decoded from
    SNAP_CONTEXT earlier, or None."""
    start = max(0.0, t_pred - SNAP_LEAD)
    ctx = max(0.0, start - SNAP_CONTEXT)
    w, h, x0, y0 = box
    stdout, _ = run([
        "ffmpeg", "-hide_banner", "-nostdin", "-v", "error",
        "-ss", "%.3f" % ctx, "-t", "%.3f" % (t_pred + SNAP_TAIL - ctx), "-copyts", "-i", src,
        "-vf", "crop=%d:%d:%d:%d,signalstats,metadata=print:key=lavfi.signalstats.YDIF:file=-" % (w, h, x0, y0),
        "-f", "null", "-",
    ], FFMPEG_TIMEOUT)
    return pick_onset(parse_ydif(stdout), start)


def snap_clicks(src, log, step_t):
    """Return (log, snaps): each click that carries its point gets video_t, the first frame of its ripple in src."""
    sync_ms = log["sync"]["t_ms"]
    info, events, snaps = None, [], []
    for ev in log["events"]:
        point = [ev.get(k) for k in ("x", "y", "vw", "vh")]
        if ev.get("kind") == "click" and all(_is_number(v) for v in point) and point[2] > 0 and point[3] > 0:
            if info is None:
                info = probe(src)
            pred = step_t + (ev["t_ms"] - sync_ms) / 1000.0
            onset = None
            if pred + SNAP_TAIL > 0:
                onset = ripple_onset(src, pred, snap_box(*point, info["width"], info["height"]))
            snaps.append({
                "pred": round(pred, 3),
                "onset": None if onset is None else round(onset, 3),
                "snap_ms": None if onset is None else int(round((onset - pred) * 1000)),
            })
            if onset is not None:
                ev = dict(ev, video_t=onset)
        events.append(ev)
    return dict(log, events=events), snaps


def map_through(t, passes):
    """Map a time of trim's input through every pass's cuts; None when it falls in a cut."""
    for cuts in passes:
        removed = 0.0
        for a, b in sorted((c["start"], c["end"]) for c in cuts):
            if t < a:
                break
            if t < b:
                return None
            removed += b - a
        t -= removed
    return t


def place_events(log, step_t, passes, duration, key_min_gap):
    """Return ([(t, kind, line)] in output time, counts); line is a key's intro line or None; an event's video_t, when present, replaces its synced time."""
    sync_ms = log["sync"]["t_ms"]
    counts = {"in_cut": 0, "out_of_range": 0, "key_gap": 0, "ignored": 0}
    placed, last_key = [], None
    for ev in sorted(log["events"], key=lambda e: e["t_ms"]):
        kind = ev.get("kind")
        if kind not in SOUND_KINDS:
            counts["ignored"] += 1
            continue
        src_t = ev["video_t"] if "video_t" in ev else step_t + (ev["t_ms"] - sync_ms) / 1000.0
        t = map_through(src_t, passes)
        if t is None:
            counts["in_cut"] += 1
            continue
        if t < 0 or t >= duration:
            counts["out_of_range"] += 1
            continue
        if kind == "key":
            if last_key is not None and t - last_key < key_min_gap:
                counts["key_gap"] += 1
                continue
            last_key = t
        placed.append((t, kind, ev.get("line") if kind == "key" else None))
    return placed, counts


def synth_sound(name, out_path):
    noise, tone = SOUND_RECIPES[name]
    run([
        "ffmpeg", "-hide_banner", "-nostdin", "-y", "-v", "error",
        "-f", "lavfi", "-i", noise, "-f", "lavfi", "-i", tone,
        "-filter_complex",
        "[0:a][1:a]amix=inputs=2:normalize=0,aformat=sample_fmts=s16:channel_layouts=mono",
        "-c:a", "pcm_s16le", out_path,
    ], FFMPEG_TIMEOUT)


def synth_key(thump_hz, centre_hz):
    """One 50 ms key voice as s16 samples: a thump_hz sine with a 12 ms decay plus seeded noise low-passed twice at
    centre_hz with a 6 ms decay, scaled to peak 0.5, with 0.5 ms / 4 ms linear edge fades."""
    n = int(0.05 * SAMPLE_RATE)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        out.append(math.sin(2.0 * math.pi * thump_hz * t) * math.exp(-t / 0.012))
    rng = random.Random(KEY_SEED + int(centre_hz))
    noise = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    a = 1.0 - math.exp(-2.0 * math.pi * centre_hz / SAMPLE_RATE)
    for _ in range(2):
        y, filtered = 0.0, []
        for x in noise:
            y += a * (x - y)
            filtered.append(y)
        noise = filtered
    for i in range(n):
        t = i / SAMPLE_RATE
        out[i] += 0.7 * noise[i] * math.exp(-t / 0.006)
    g = 0.5 / max(abs(x) for x in out)
    out = [x * g for x in out]
    fade_in, fade_out = int(round(0.0005 * SAMPLE_RATE)), int(round(0.004 * SAMPLE_RATE))
    for i in range(fade_in):
        out[i] *= i / float(fade_in)
    for i in range(fade_out):
        out[n - 1 - i] *= i / float(fade_out)
    return array.array("h", (int(round(x * 32767)) for x in out))


def read_wav(path):
    with wave.open(path, "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (SAMPLE_RATE, 1, 2):
            raise FfmpegError("unexpected sample format in %s" % path)
        samples = array.array("h")
        samples.frombytes(w.readframes(w.getnframes()))
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def write_track(path, placed, duration, samples, gains):
    """Sum each placed sound into a mono s16 WAV of exactly the video's length; a key takes its line's voice and a
    KEY_GAINS gain from a KEY_SEED-seeded generator."""
    n = int(round(duration * SAMPLE_RATE))
    acc = array.array("i", bytes(4 * n))
    rng = random.Random(KEY_SEED)
    for t, kind, line in placed:
        if kind == "key":
            s = samples["key"][line if line in samples["key"] else "solution"]
            g = gains["key"] * rng.uniform(*KEY_GAINS)
        else:
            s = samples[kind][0]
            g = gains[kind]
        start = int(round(t * SAMPLE_RATE))
        for i in range(min(len(s), n - start)):
            acc[start + i] += int(s[i] * g)
    out = array.array("h", (max(-32768, min(32767, v)) for v in acc))
    if sys.byteorder == "big":
        out.byteswap()
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(out.tobytes())


def _is_number(v):
    """True for a finite int or float; a bool is not a number here, and NaN or an infinity is not usable."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _reject_constant(c):
    """parse_constant hook: json accepts the non-standard NaN, Infinity and -Infinity, so refuse them."""
    raise ValueError("%s is not a number JSON allows" % c)


def load_event_log(path):
    """Read a saved window.__demoEvents JSON; UsageError when malformed, SyncMissing when it has no sync."""
    try:
        with open(path, encoding="utf-8") as fh:
            log = json.load(fh, parse_constant=_reject_constant)
    except (OSError, ValueError) as exc:
        raise UsageError("cannot read the event log %s: %s" % (path, exc))
    # evaluate_script serialises the function's result, so a log saved from () => JSON.stringify(window.__demoEvents)
    # is a JSON string that holds the JSON log: decode it once more.
    if isinstance(log, str):
        try:
            log = json.loads(log, parse_constant=_reject_constant)
        except ValueError as exc:
            raise UsageError("cannot read the event log %s: %s" % (path, exc))
    if not isinstance(log, dict) or log.get("clock") != "epoch_ms" or not isinstance(log.get("events"), list):
        raise UsageError("the event log is not {clock: 'epoch_ms', sync, events: [...]}: %s" % path)
    for i, e in enumerate(log["events"]):
        if not isinstance(e, dict) or not _is_number(e.get("t_ms")):
            raise UsageError("event %d in %s has no numeric t_ms" % (i, path))
    if not isinstance(log.get("sync"), dict) or "t_ms" not in log["sync"]:
        raise SyncMissing("the event log has no sync mark (run intro.js play() at the start of the recording)")
    if not _is_number(log["sync"]["t_ms"]):
        raise UsageError("the sync mark in %s has no numeric t_ms" % path)
    return log


def add_sound(src, trimmed, out, events_path, report_path, gains, key_min_gap, bitrate, dry_run, step_t=None):
    """Find the sync step in src, place the logged events in trimmed's time, mix and mux; return the report."""
    log = load_event_log(events_path)

    if _same_file(src, trimmed):
        passes = []
    else:
        rp = report_path or trimmed + ".trim.json"
        try:
            with open(rp, encoding="utf-8") as fh:
                passes = [p["cuts"] for p in json.load(fh)["passes"]]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise UsageError("cannot read the trim report %s: %s" % (rp, exc))

    if step_t is None:
        step_t = find_step(luma_series(src))
    if step_t is None:
        raise SyncMissing("no sync step found in %s" % src)
    log, snaps = snap_clicks(src, log, step_t)
    duration = probe(trimmed)["duration"]
    placed, counts = place_events(log, step_t, passes, duration, key_min_gap)

    report = {
        "input": src,
        "trimmed": trimmed,
        "output": out,
        "sync": {"page_t_ms": log["sync"]["t_ms"], "video_t": step_t},
        "duration": duration,
        "placed": {k: sum(1 for _, kind, _ in placed if kind == k) for k in SOUND_KINDS},
        "dropped": {k: counts[k] for k in ("in_cut", "out_of_range", "key_gap")},
        "ignored": counts["ignored"],
        "events": [dict({"t": round(t, 3), "kind": kind}, **({"line": line} if line else {})) for t, kind, line in placed],
        "snaps": snaps,
        "unsnapped": sum(1 for ev in log["events"] if ev.get("kind") == "click" and "video_t" not in ev),
    }
    if dry_run:
        return report

    out_dir = os.path.dirname(os.path.abspath(out))
    os.makedirs(out_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_dir, prefix=".sound-") as tmp:
        samples = {}
        for name in SOUND_RECIPES:
            p = os.path.join(tmp, name + ".wav")
            synth_sound(name, p)
            samples[name] = read_wav(p)
        track = os.path.join(tmp, "track.wav")
        write_track(track, placed, duration,
                    {"click": [samples["click"]], "key": {k: synth_key(*v) for k, v in KEY_VOICES.items()}}, gains)
        run([
            "ffmpeg", "-hide_banner", "-nostdin", "-y", "-v", "error",
            "-i", trimmed, "-i", track, "-map", "0:v", "-map", "1:a",
            "-c:v", "copy", "-c:a", "aac", "-b:a", bitrate, "-movflags", "+faststart", out,
        ], FFMPEG_TIMEOUT)
    with open(out + ".sound.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
        fh.write("\n")
    return report


# A real MCP click lands about 0.8 s after the overlay cursor arrives (the agent's tool round trip, measured), which
# leaves a dead hold before every click; the user's rule is that the cursor goes there and clicks at once. Keep
# CLICK_LEAD of the hold after the arrival and CLICK_TAIL before the click, and cut only the still frames between.
CLICK_LEAD = 0.15
CLICK_TAIL = 0.03
CLICK_MIN_CUT = 0.2


def click_windows(log, step_t):
    """[(arrive + CLICK_LEAD, click - CLICK_TAIL)] in source time for each click that follows an arrive."""
    sync_ms = log["sync"]["t_ms"]
    windows, arrive = [], None
    for ev in sorted(log["events"], key=lambda e: e["t_ms"]):
        t = step_t + (ev["t_ms"] - sync_ms) / 1000.0
        kind = ev.get("kind")
        if kind == "arrive":
            arrive = t
        elif kind == "click":
            if arrive is not None and (t - CLICK_TAIL) - (arrive + CLICK_LEAD) >= CLICK_MIN_CUT:
                windows.append((arrive + CLICK_LEAD, t - CLICK_TAIL))
            arrive = None
    return windows


def head_cut(step_t, head_keep):
    """[(0, step_t - head_keep)] when that is at least CLICK_MIN_CUT long, else []."""
    end = step_t - head_keep
    return [(0.0, end)] if end >= CLICK_MIN_CUT else []


def end_cut(log, step_t, end_hold, duration):
    """[(end_t + end_hold, duration)] for the last 'end' event, when that is at least CLICK_MIN_CUT long, else []."""
    sync_ms = log["sync"]["t_ms"]
    ends = [ev["t_ms"] for ev in sorted(log["events"], key=lambda e: e["t_ms"]) if ev.get("kind") == "end"]
    if not ends:
        return []
    end_t = step_t + (ends[-1] - sync_ms) / 1000.0
    start = end_t + end_hold
    return [(start, duration)] if duration - start >= CLICK_MIN_CUT else []


def still_parts(windows, freezes, min_len):
    """The parts of each window that are also frozen, each at least min_len long."""
    parts = []
    for a, b in windows:
        for s, e in freezes:
            lo, hi = max(a, s), min(b, e)
            if hi - lo >= min_len:
                parts.append((lo, hi))
    return parts


def event_cuts(src, events_path, noise, duration, head_keep, end_hold):
    """(cuts, head, end, step_t): the still click holds, the head before the intro and the tail after the end card,
    merged; the head and the tail apart for the report; and the sync step's time in src."""
    log = load_event_log(events_path)
    step_t = find_step(luma_series(src))
    if step_t is None:
        raise SyncMissing("no sync step found in %s" % src)
    still = detect_freezes(src, CLICK_MIN_CUT, noise, duration)
    head = head_cut(step_t, head_keep)
    end = end_cut(log, step_t, end_hold, duration)
    cuts = merge_ranges(still_parts(click_windows(log, step_t), still, CLICK_MIN_CUT) + head + end)
    return cuts, head, end, step_t


def end_time(log, step_t, passes):
    """The final video's time of the last 'end' event, or None when the log has none or it falls in a cut."""
    ends = [ev["t_ms"] for ev in log["events"] if ev.get("kind") == "end"]
    if not ends:
        return None
    return map_through(step_t + (max(ends) - log["sync"]["t_ms"]) / 1000.0, passes)


def qa_moments(sound_report, end_t, duration):
    """[(label, t)]: every placed click, the first key of each intro line, the end card's start and the last frame."""
    moments, clicks = [], 0
    for ev in sound_report["events"]:
        if ev["kind"] == "click":
            clicks += 1
            moments.append(("click-%d" % clicks, ev["t"] + QA_CLICK_LAG))
    for line in ("problem", "solution"):
        first = next((ev["t"] for ev in sound_report["events"] if ev["kind"] == "key" and ev.get("line") == line), None)
        if first is not None:
            moments.append(("key-" + line, first))
    if end_t is not None:
        moments.append(("end-in", end_t + END_IN_S))
    moments.append(("end-last", duration - END_LAST_S))
    return [(label, round(max(0.0, min(t, duration - 0.05)), 3)) for label, t in moments]


def make_video(raw, events, out_dir, max_hold, noise, passes, head_keep, end_hold):
    """convert, trim, sound, probe and QA in one go; return the summary, which is also written to out_dir/make.json."""
    os.makedirs(out_dir, exist_ok=True)
    h264 = os.path.join(out_dir, "rec-h264.mp4")
    trimmed = os.path.join(out_dir, "rec-trim.mp4")
    final = os.path.join(out_dir, "rec-final.mp4")
    qa_dir = os.path.join(out_dir, "qa")
    encode(raw, h264, output_fps(raw), 18, dedupe=True)
    trim_report = trim_video(h264, trimmed, max_hold, noise, passes, events=events,
                             head_keep=head_keep, end_hold=end_hold)
    step_t = trim_report["sync_video_t"]
    sound = add_sound(h264, trimmed, final, events, None, {"click": 1.0, "key": 1.0}, KEY_MIN_GAP, "128k", False,
                      step_t=step_t)
    info = probe(final)
    end_t = end_time(load_event_log(events), step_t, [p["cuts"] for p in trim_report["passes"]])
    moments = qa_moments(sound, end_t, info["duration"])
    sheet = os.path.join(qa_dir, "sheet.png")
    make_sheet(final, 0.0, info["duration"], sheet, 1.0, 6, 480)
    paths = extract_frames(final, [t for _, t in moments], qa_dir)
    end_card_s = None if end_t is None else round(info["duration"] - end_t, 3)
    # trim's last pass already ran freezedetect on its output with the same max_hold and noise, so its
    # remaining_freezes is what `verify` would print: no second decode for it.
    checks = [
        {"name": "freezes", "ok": not trim_report["remaining_freezes"], "value": trim_report["remaining_freezes"]},
        {"name": "unsnapped", "ok": sound["unsnapped"] == 0, "value": sound["unsnapped"]},
        {"name": "end_card_s", "ok": end_card_s is not None and end_card_s >= END_MIN_S, "value": end_card_s},
    ]
    summary = {
        "raw": raw,
        "events": events,
        "outputs": {"h264": h264, "trimmed": trimmed, "final": final, "sheet": sheet},
        "trim": {k: trim_report[k] for k in
                 ("input_duration", "output_duration", "head_cut", "end_cut", "click_cuts", "remaining_freezes")},
        "sound": {k: sound[k] for k in ("sync", "placed", "dropped", "unsnapped", "snaps")},
        "final": info,
        "frames": [{"label": label, "t": t, "path": p} for (label, t), p in zip(moments, paths)],
        "checks": checks,
        "ok": all(c["ok"] for c in checks),
    }
    with open(os.path.join(out_dir, "make.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
        fh.write("\n")
    return summary


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

class _ScriptHandler(http.server.SimpleHTTPRequestHandler):
    """Read-only, no logging, and open to a page on another origin or a private network.

    The demo page fetches overlay.js, intro.js and storyboard.js from here with one evaluate_script call, so every
    response carries the CORS and private-network headers a fetch from a file:// or https:// page needs, and a
    Cache-Control that keeps a page from installing a stale script.
    """

    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript; charset=utf-8",
    }

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def __getattr__(self, name):
        # SimpleHTTPRequestHandler answers a request by looking up do_<METHOD>; anything but GET, HEAD and
        # OPTIONS has no such method here, so it is rejected instead of falling back to the base 501.
        if name.startswith("do_"):
            return self._method_not_allowed
        raise AttributeError(name)

    def _method_not_allowed(self):
        self.send_response(405)
        self.send_header("Allow", "GET, HEAD, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, fmt, *args):
        pass  # the command prints one JSON line and nothing else


def make_server(root, host, port):
    """A read-only ThreadingHTTPServer over root; port 0 picks a free port."""
    class Handler(_ScriptHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=root, **kwargs)

    return http.server.ThreadingHTTPServer((host, port), Handler)


def serve(root, host, port, timeout):
    """Serve root read-only until timeout seconds are up, then return EXIT_OK; UsageError when host:port cannot be bound."""
    try:
        server = make_server(root, host, port)
    except OSError as exc:
        raise UsageError("cannot listen on %s:%d: %s" % (host, port, exc.strerror or exc))
    try:
        bound_port = server.server_address[1]
        print(json.dumps({
            "serving": "http://%s:%d/" % (host, bound_port),
            "root": os.path.abspath(root),
            "timeout": timeout,
        }), flush=True)
        # server.timeout is the wait handle_request() gives up after, so a short slice keeps the deadline sharp.
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            server.timeout = min(1.0, left)
            server.handle_request()
    finally:
        server.server_close()
    return EXIT_OK


def _positive_float(text):
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % text)
    if not value > 0:
        raise argparse.ArgumentTypeError("must be > 0: %r" % text)
    return value


def _non_negative_float(text):
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % text)
    if not value >= 0:
        raise argparse.ArgumentTypeError("must be >= 0: %r" % text)
    return value


def _positive_int(text):
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not an integer: %r" % text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be >= 1: %r" % text)
    return value


def _crf(text):
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not an integer: %r" % text)
    if not 0 <= value <= 51:
        raise argparse.ArgumentTypeError("must be 0..51: %r" % text)
    return value


def _noise(text):
    if not _NOISE_RE.match(text):
        raise argparse.ArgumentTypeError(
            "expected a number with an optional dB suffix, e.g. -80dB: %r" % text
        )
    return text


def build_parser():
    parser = argparse.ArgumentParser(
        prog="trim.py",
        description="Probe, convert, trim and inspect screencast videos.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("probe", help="print stream facts as JSON")
    p.add_argument("input")

    p = sub.add_parser("convert", help="re-encode to H.264 with faststart; near-identical frames become exact repeats")
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--fps", type=_positive_float, default=None, help="output frame rate (default: the input's own, at most 60)")
    p.add_argument("--crf", type=_crf, default=18)

    p = sub.add_parser("trim", help="cut the middle of long frozen stretches")
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--max-hold", type=_positive_float, default=DEFAULT_MAX_HOLD)
    p.add_argument("--noise", type=_noise, default=DEFAULT_NOISE)
    p.add_argument("--passes", type=_positive_int, default=3)
    p.add_argument("--fps", type=_positive_float, default=None, help="output frame rate (default: the input's own, at most 60)")
    p.add_argument("--events", default=None, help="the saved window.__demoEvents JSON: also cut the still hold between the cursor's arrival and each click")
    p.add_argument("--head-keep", type=_non_negative_float, default=HEAD_KEEP, help="seconds of page kept before the intro (with --events)")
    p.add_argument("--end-hold", type=_non_negative_float, default=END_HOLD, help="seconds of end card kept after its 'end' event (with --events)")

    p = sub.add_parser("verify", help="list freezes longer than max-hold + 0.1 s")
    p.add_argument("input")
    p.add_argument("--max-hold", type=_positive_float, default=DEFAULT_MAX_HOLD)
    p.add_argument("--noise", type=_noise, default=DEFAULT_NOISE)

    p = sub.add_parser("frames", help="extract one PNG per time")
    p.add_argument("input")
    p.add_argument("--at", type=_non_negative_float, nargs="+", required=True)
    p.add_argument("--out", required=True)

    p = sub.add_parser("sheet", help="contact sheet over a time range")
    p.add_argument("input")
    p.add_argument("--start", type=_non_negative_float, required=True)
    p.add_argument("--end", type=_positive_float, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--fps", type=_positive_float, default=4)
    p.add_argument("--cols", type=_positive_int, default=4)
    p.add_argument("--width", type=_positive_int, default=480)

    p = sub.add_parser("sound", help="add click and typing sounds from the page event log")
    p.add_argument("input", help="the video trim got as input: the sync step is found here")
    p.add_argument("trimmed", help="trim's output, or the input again when nothing was trimmed")
    p.add_argument("output")
    p.add_argument("--events", required=True, help="the saved window.__demoEvents JSON")
    p.add_argument("--report", default=None, help="the trim report (default: TRIMMED.trim.json)")
    p.add_argument("--click-gain", type=_non_negative_float, default=1.0)
    p.add_argument("--key-gain", type=_non_negative_float, default=1.0)
    p.add_argument("--key-min-gap", type=_non_negative_float, default=KEY_MIN_GAP)
    p.add_argument("--bitrate", default="128k")
    p.add_argument("--dry-run", action="store_true", help="print the placement report, write nothing")

    p = sub.add_parser("make", help="convert, trim, sound and QA frames in one go, from the raw screencast and its event log")
    p.add_argument("input", help="the raw screencast")
    p.add_argument("--events", required=True, help="the saved window.__demoEvents JSON")
    p.add_argument("--out", required=True, help="the directory every output goes to")
    p.add_argument("--max-hold", type=_positive_float, default=DEFAULT_MAX_HOLD)
    p.add_argument("--noise", type=_noise, default=DEFAULT_NOISE)
    p.add_argument("--passes", type=_positive_int, default=3)
    p.add_argument("--head-keep", type=_non_negative_float, default=HEAD_KEEP)
    p.add_argument("--end-hold", type=_non_negative_float, default=END_HOLD)

    p = sub.add_parser("serve", help="serve the skill's scripts/ read-only, so a page can fetch them in one call")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=_positive_int, default=8765)
    p.add_argument("--timeout", type=_positive_float, default=3600, help="seconds before the server stops (default 3600)")

    return parser


def _same_file(a, b):
    return os.path.realpath(a) == os.path.realpath(b)


def dispatch(args):
    if args.command != "serve":  # serve has no input: it serves the scripts beside this file
        require_file(args.input)

    if args.command == "probe":
        print(json.dumps(probe(args.input), indent=2))
        return EXIT_OK

    if args.command == "convert":
        if _same_file(args.input, args.output):
            raise UsageError("output must differ from input")
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        encode(args.input, args.output, args.fps or output_fps(args.input), args.crf, dedupe=True)
        return EXIT_OK

    if args.command == "trim":
        if _same_file(args.input, args.output):
            raise UsageError("output must differ from input")
        if args.events:
            require_file(args.events)
        report = trim_video(
            args.input, args.output, args.max_hold, args.noise, args.passes, fps=args.fps, events=args.events,
            head_keep=args.head_keep, end_hold=args.end_hold,
        )
        print(json.dumps(report, indent=2))
        if report["remaining_freezes"]:
            print(
                "warning: %d freeze(s) longer than max-hold remain after %d pass(es)"
                % (len(report["remaining_freezes"]), args.passes),
                file=sys.stderr,
            )
        return EXIT_OK

    if args.command == "verify":
        duration = probe(args.input)["duration"]
        found = long_freezes(
            detect_freezes(args.input, args.max_hold, args.noise, duration),
            args.max_hold,
        )
        print(json.dumps({
            "max_hold": args.max_hold,
            "noise": args.noise,
            "freezes": freeze_dicts(found),
        }, indent=2))
        return EXIT_FINDINGS if found else EXIT_OK

    if args.command == "frames":
        for path in extract_frames(args.input, args.at, args.out):
            print(path)
        return EXIT_OK

    if args.command == "sheet":
        if args.end <= args.start:
            raise UsageError("--end must be greater than --start")
        make_sheet(
            args.input, args.start, args.end, args.out,
            args.fps, args.cols, args.width,
        )
        print(args.out)
        return EXIT_OK

    if args.command == "sound":
        require_file(args.trimmed)
        require_file(args.events)
        if not args.dry_run and (_same_file(args.input, args.output) or _same_file(args.trimmed, args.output)):
            raise UsageError("output must differ from both inputs")
        report = add_sound(
            args.input, args.trimmed, args.output, args.events, args.report,
            {"click": args.click_gain, "key": args.key_gain}, args.key_min_gap, args.bitrate, args.dry_run,
        )
        print(json.dumps(report, indent=2))
        return EXIT_OK

    if args.command == "make":
        require_file(args.events)
        if _same_file(args.input, os.path.join(args.out, "rec-h264.mp4")):
            raise UsageError("the raw input must not be --out/rec-h264.mp4")
        summary = make_video(args.input, args.events, args.out, args.max_hold, args.noise, args.passes,
                             args.head_keep, args.end_hold)
        print(json.dumps(summary, indent=2))
        return EXIT_OK if summary["ok"] else EXIT_FINDINGS

    if args.command == "serve":
        return serve(os.path.dirname(os.path.abspath(__file__)), args.host, args.port, args.timeout)

    raise UsageError("unknown command: %s" % args.command)


def main(argv=None):
    args = build_parser().parse_args(argv)  # argparse exits 2 on bad usage
    try:
        return dispatch(args)
    except SyncMissing as exc:
        print("sync error: %s" % exc, file=sys.stderr)
        return EXIT_FINDINGS
    except UsageError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return EXIT_USAGE
    except FfmpegError as exc:
        print("ffmpeg error: %s" % exc, file=sys.stderr)
        return EXIT_FFMPEG


if __name__ == "__main__":
    sys.exit(main())
