"""General docmost-design rules: the ones whose Applies-to in rules.md is
`all`, or that name `how-to` as their first-listed (primary) page kind
alongside others, or the file/round-trip mechanics that hold for every
page. Runbook-, plan- and register-only rows are out of this unit's scope
and belong to the later units named in the brief.

Every rule row is cited by its rules.md ID; SOURCES gives the skill
file:line from that row's Where column so findings can point back to it.
"""

import re

from check_page import (
    BOLD_RE,
    LINK_RE,
    STATUS_BADGE_RE,
    Finding,
    Rule,
    split_leading_glyph,
    is_fixed_glyph,
)

# ---------------------------------------------------------------------------
# Sources (the Where column of each rule's row in rules.md)
# ---------------------------------------------------------------------------

SOURCES = {
    "R014": "SKILL.md:23",
    "R016": "SKILL.md:23",
    "R018": "SKILL.md:23",
    "R022": "SKILL.md:25",
    "R028": "SKILL.md:27",
    "R029": "SKILL.md:27",
    "R032": "SKILL.md:28",
    "R034": "SKILL.md:29",
    "R040": "SKILL.md:36, blocks.md:20, round-trip.md:36",
    "R044": "SKILL.md:43",
    "R045": "SKILL.md:44, blocks.md:51",
    "R055": "design.md:13",
    "R056": "design.md:14",
    "R058": "design.md:104 / blocks.md:44",
    "R059": "blocks.md:44",
    "R064": "design.md:20",
    "R068": "design.md:24",
    "R071": "design.md:43-53",
    "R083": "design.md:55",
    "R084": "design.md:56",
    "R086": "design.md:58",
    "R087": "design.md:62",
    "R088": "design.md:62",
    "R089": "design.md:63",
    "R091": "design.md:91",
    "R094": "design.md:92",
    "R095": "design.md:93",
    "R096": "design.md:97",
    "R098": "design.md:99",
    "R099": "design.md:99",
    "R100": "design.md:100",
    "R102": "design.md:105, SKILL.md:45, blocks.md:44-45",
    "R112": "design.md:108",
    "R115": "design.md:109",
    "R116": "design.md:113",
    "R117": "design.md:114",
    "R118": "design.md:115",
    "R120": "design.md:117",
    "R129": "design.md:130",
    "R142": "design.md:142",
    "R143": "design.md:142",
    "R147": "blocks.md:30",
    "R148": "blocks.md:35",
    "R149": "blocks.md:52",
    "R150": "blocks.md:53-65",
    "R151": "blocks.md:65",
    "R152": "blocks.md:70",
    "R154": "blocks.md:91-105",
    "R155": "blocks.md:112",
    "R159": "blocks.md:135, round-trip.md:37",
    "R163": "blocks-more.md:13-17",
    "R164": "blocks-more.md:19-24",
    "R165": "blocks-more.md:26-30",
    "R166": "blocks-more.md:32-38",
    "R167": "blocks-more.md:36",
    "R168": "blocks-more.md:40-45",
    "R169": "blocks-more.md:47-50",
    "R171": "blocks-more.md:58-61",
    "R175": "blocks-more.md:78-80",
    "R176": "blocks-more.md:82-85",
    "R177": "blocks-more.md:87-89",
    "R181": "round-trip.md:34",
    "R182": "round-trip.md:35",
    "R183": "round-trip.md:38",
}

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

INLINE_CODE_RE = re.compile(r"`[^`]*`")
IN_SHORT_HEADING_RE = re.compile(r"^0\.\s+(In short|Röviden)$")
SOURCES_HEADING_RE = re.compile(r"^\d+\.\s+(Sources|Források)$")


def _norm(glyph):
    return (glyph or "").replace("️", "")


def _strip_bullet(text):
    m = re.match(r"^-\s+(.*)$", text)
    if m:
        return m.group(1)
    m = re.match(r"^\d+\.\s+(.*)$", text)
    if m:
        return m.group(1)
    return text


def _glyph_bold_lead_ok(text):
    glyph, rest = split_leading_glyph(text)
    if glyph is None:
        return False, None, None
    m = re.match(r"^\*\*([^*]+)\*\*", rest)
    if not m:
        return False, glyph, None
    return True, glyph, m.group(1)


def _mask_inline_code_and_links(raw):
    s = INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), raw)
    s = LINK_RE.sub(lambda m: " " * len(m.group(0)), s)
    return s


def _callout_bullets(callout):
    """A callout's body is stored as raw text (blocks.md, "The body ends at
    the first ::: after the opening line"), never re-parsed into list
    items, so a rule that needs the "- " bullets inside a callout (the
    '0. In short' success callout, a note callout's item list) has to
    read them from the body directly. Returns (lineno, glyph, rest)."""
    out = []
    for (ln, raw) in callout.body:
        s = raw.strip()
        m = re.match(r"^-\s+(.*)$", s)
        if not m:
            continue
        glyph, rest = split_leading_glyph(m.group(1))
        out.append((ln, glyph, rest))
    return out


def _in_short_ranges(page):
    ranges = []
    h2 = [h for h in page.headings if h.level == 2]
    for idx, h in enumerate(h2):
        if IN_SHORT_HEADING_RE.match(h.text):
            end = (h2[idx + 1].line - 1) if idx + 1 < len(h2) else page.n
            ranges.append((h.line, end))
    return ranges


def _slugify(text):
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


# ---------------------------------------------------------------------------
# R014, R016, R018, R181, R182, R183 -- the title line and the import file
# ---------------------------------------------------------------------------

TITLE_LINE_RE = re.compile(r"^# .+$")


def check_r014(page, ctx):
    out = []
    if page.n == 0 or not TITLE_LINE_RE.match(page.lines[0]):
        out.append(
            Finding("R014", 1, "write the title as '# <glyph> <subject>' on line 1.", SOURCES["R014"])
        )
        return out
    if page.title_glyph is None:
        out.append(Finding("R014", 1, "start the title with a glyph right after '# '.", SOURCES["R014"]))
    subject = page.title_text.strip().lower()
    if subject:
        for h in page.headings:
            cand = h.text.strip().lower()
            if cand and cand == subject:
                out.append(
                    Finding(
                        "R014",
                        h.line,
                        "drop this heading; it repeats the title, which already lives in 'title'.",
                        SOURCES["R014"],
                    )
                )
    if "·" in page.title_raw and " · " not in page.title_raw:
        out.append(
            Finding(
                "R014",
                1,
                "separate the title's prefix from its subject with ' · ' (space, middle dot, space).",
                SOURCES["R014"],
            )
        )
    return out


BANNED_KIND_WORDS = [
    "plan",
    "terv",
    "runbook",
    "futókönyv",
    "register",
    "nyilvántartás",
    "how-to",
    "útmutató",
    "rework",
    "átdolgozás",
]
BANNED_KIND_WORDS_LOWER = set(BANNED_KIND_WORDS)

# SKILL.md:23: "an issue key stays whenever the page is for an issue,
# because it is information rather than repetition" -- so a title's own
# issue-key prefix (e.g. "PLAN-42") is never a kind word, even though it
# contains one of the banned words as a bare substring.
ISSUE_KEY_RE = re.compile(r"^[A-Z][A-Z0-9]*-\d+$")

# SKILL.md:23's title prefix/subject separator: "<glyph> <prefix> · <subject>".
# A title also reads as segments across a colon ("Subject: detail"), so both
# separators split the title into the segments R016 checks the edges of.
TITLE_SEGMENT_SPLIT_RE = re.compile(r" · |: ")

_WORD_STRIP = ".,;:!?()[]{}\"'"


def _title_segments(title_text):
    return [s.strip() for s in TITLE_SEGMENT_SPLIT_RE.split(title_text) if s.strip()]


def _kind_word_or_none(token):
    """token is a kind word to flag, or None: an issue key
    ([A-Z][A-Z0-9]*-\\d+) is never one (SKILL.md:23), whatever banned word
    it contains as a substring."""
    stripped = token.strip(_WORD_STRIP)
    if not stripped or ISSUE_KEY_RE.match(stripped):
        return None
    if stripped.lower() in BANNED_KIND_WORDS_LOWER:
        return stripped
    return None


def check_r016(page, ctx):
    """SKILL.md:23: 'No title names the page kind, as a prefix or a
    suffix.' A kind word only counts at a title's edges: the first or the
    last word of the title's first segment, or the first or the last word
    of its last segment (a single-segment title is both, so all four
    checks land on the same word) -- never a bare substring match anywhere
    in the title, which would also flag an issue key ('PLAN-42') or a
    kind word buried in a middle segment the sentence does not call a
    prefix or a suffix. A middle segment is never checked.

    This flags 'Floor plan · Office move': 'plan' is the last word of the
    prefix segment, indistinguishable by text from a title that actually
    names its kind there ('On-call runbook · Payments webhook: ...', a
    real model output R016 must catch). Accepted as a rare, documented
    false positive rather than missing the real case (see
    test_R016_fail_kind_word_ending_a_compound_prefix in test_rules.py)."""
    out = []
    segments = _title_segments(page.title_text)
    if not segments:
        return out
    hits = []

    def _check(word):
        w = _kind_word_or_none(word)
        if w and w not in hits:
            hits.append(w)

    first_seg_words = segments[0].split()
    if first_seg_words:
        _check(first_seg_words[0])
        _check(first_seg_words[-1])

    last_seg_words = segments[-1].split()
    if last_seg_words:
        _check(last_seg_words[0])
        _check(last_seg_words[-1])

    for w in hits:
        out.append(
            Finding(
                "R016",
                1,
                "drop %r from the title; it names the page kind, which the page already tells the reader."
                % w,
                SOURCES["R016"],
            )
        )
    return out


def check_r181(page, ctx):
    out = []
    if page.n == 0 or not re.match(r"^# .+$", page.lines[0]):
        out.append(
            Finding(
                "R181",
                1,
                "make line 1 exactly '# <title>'; the import turns it into the page title.",
                SOURCES["R181"],
            )
        )
    return out


def check_r018(page, ctx):
    return [Finding("R018", f.line, f.message, SOURCES["R018"]) for f in check_r181(page, ctx)]


def check_r182(page, ctx):
    out = []
    if page.n and page.lines[0].strip() == "---":
        out.append(
            Finding(
                "R182",
                1,
                "do not open the file with '---'; the import strips everything up to the next '---' as front matter.",
                SOURCES["R182"],
            )
        )
    return out


SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*(-\d+)?$")


def check_r183(page, ctx):
    out = []
    path = page.path or ""
    base = path.replace("\\", "/").rsplit("/", 1)[-1]
    if not base.lower().endswith(".md"):
        out.append(
            Finding(
                "R183",
                1,
                "name the file with a '.md' extension; the Markdown import accepts no other.",
                SOURCES["R183"],
            )
        )
        return out
    stem = base[:-3]
    if not SLUG_RE.match(stem):
        out.append(
            Finding(
                "R183",
                1,
                "name the file a lowercase, hyphen-joined slug of the title (e.g. %r), not %r."
                % (_slugify(page.title_text) or "the-title", stem),
                SOURCES["R183"],
            )
        )
    return out


# ---------------------------------------------------------------------------
# R022, R055 -- the opening callout
# ---------------------------------------------------------------------------


def check_r022(page, ctx):
    out = []
    oc = page.opening_callout()
    if oc is None:
        out.append(
            Finding("R022", 1, "open the body with one ':::info' callout right after the title.", SOURCES["R022"])
        )
        return out
    if oc.ctype != "info":
        out.append(
            Finding(
                "R022",
                oc.start_line,
                "the opening callout must be ':::info', not ':::%s'." % oc.ctype,
                SOURCES["R022"],
            )
        )
    content_lines = [(ln, t) for (ln, t) in oc.body if t.strip() != ""]
    if not content_lines:
        out.append(
            Finding(
                "R022",
                oc.start_line,
                "add a '\U0001F4CC' line to the opening callout on what the page is for.",
                SOURCES["R022"],
            )
        )
        return out
    first_ln, first_txt = content_lines[0]
    if not first_txt.strip().startswith("\U0001F4CC **"):
        out.append(
            Finding(
                "R022",
                first_ln,
                "start the opening callout with a '\U0001F4CC **...**' line.",
                SOURCES["R022"],
            )
        )
    seen = []
    for (ln, t) in content_lines[1:]:
        s = t.strip()
        if s.startswith("\U0001F517"):
            seen.append(("link", ln))
        elif s.startswith("\U0001F3AF"):
            seen.append(("goal", ln))
    order = [k for (k, _) in seen]
    if order == ["goal", "link"]:
        out.append(
            Finding(
                "R022",
                seen[0][1],
                "put the '\U0001F517' line before the '\U0001F3AF' line in the opening callout.",
                SOURCES["R022"],
            )
        )
    return out


def check_r055(page, ctx):
    return [Finding("R055", f.line, f.message, SOURCES["R055"]) for f in check_r022(page, ctx)]


# ---------------------------------------------------------------------------
# R028, R029, R056 -- "0. In short"
# ---------------------------------------------------------------------------


def check_r028(page, ctx):
    out = []
    h2 = [h for h in page.headings if h.level == 2]
    non_zero = [h for h in h2 if not re.match(r"^0\.", h.text)]
    if len(non_zero) >= 2 and h2:
        first = h2[0]
        text_ok = IN_SHORT_HEADING_RE.match(first.text) is not None
        glyph_ok = _norm(first.glyph) == "⚡"
        if not (text_ok and glyph_ok):
            out.append(
                Finding(
                    "R028",
                    first.line,
                    "open with the fixed '## ⚡ 0. In short' heading (or its hu label '0. Röviden') before any other section.",
                    SOURCES["R028"],
                )
            )
    return out


def check_r056(page, ctx):
    return [Finding("R056", f.line, f.message, SOURCES["R056"]) for f in check_r028(page, ctx)]


def check_r029(page, ctx):
    out = []
    h2 = [h for h in page.headings if h.level == 2]
    in_short = None
    idx = None
    for i, h in enumerate(h2):
        if IN_SHORT_HEADING_RE.match(h.text):
            in_short = h
            idx = i
            break
    if in_short is None:
        return out
    end = (h2[idx + 1].line - 1) if idx + 1 < len(h2) else page.n
    section_callouts = [c for c in page.callouts if in_short.line < c.start_line <= end]
    if not section_callouts:
        out.append(
            Finding(
                "R029",
                in_short.line,
                "add exactly one ':::success' callout right under '0. In short' with one bullet per takeaway.",
                SOURCES["R029"],
            )
        )
        return out
    cal = section_callouts[0]
    if cal.ctype != "success":
        out.append(
            Finding(
                "R029",
                cal.start_line,
                "the '0. In short' callout must be ':::success', not ':::%s'." % cal.ctype,
                SOURCES["R029"],
            )
        )
    items = _callout_bullets(cal)
    if not items:
        out.append(
            Finding(
                "R029",
                cal.start_line,
                "add at least one '- <glyph> **claim.**' bullet inside the '0. In short' callout.",
                SOURCES["R029"],
            )
        )
    for (ln, glyph, rest) in items:
        if glyph is None:
            out.append(
                Finding(
                    "R029",
                    ln,
                    "start this '0. In short' bullet with a glyph before its bold claim.",
                    SOURCES["R029"],
                )
            )
            continue
        m = re.match(r"^\*\*([^*]+)\*\*", rest)
        if not m:
            out.append(
                Finding(
                    "R029",
                    ln,
                    "start this '0. In short' bullet's text with a bold claim right after its glyph.",
                    SOURCES["R029"],
                )
            )
            continue
        claim = m.group(1)
        if claim.endswith(":"):
            out.append(
                Finding(
                    "R029",
                    ln,
                    "end this '0. In short' bullet's bold claim with a full stop, not a colon.",
                    SOURCES["R029"],
                )
            )
        elif not claim.endswith("."):
            out.append(
                Finding(
                    "R029",
                    ln,
                    "end this '0. In short' bullet's bold claim with a full stop.",
                    SOURCES["R029"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R032, R096, R099, R100 -- sections, numbering, rules
# ---------------------------------------------------------------------------


def check_r032(page, ctx):
    out = []
    h2 = [h for h in page.headings if h.level == 2]
    for h in h2:
        if h.glyph is None:
            out.append(Finding("R032", h.line, "give this '##' heading exactly one leading glyph.", SOURCES["R032"]))
    for i in range(len(h2) - 1):
        a, b = h2[i], h2[i + 1]
        if not any(a.line < d < b.line for d in page.dividers):
            out.append(
                Finding(
                    "R032",
                    b.line,
                    "put a '---' divider between this section and the previous one.",
                    SOURCES["R032"],
                )
            )
    return out


def check_r096(page, ctx):
    out = []
    h2 = [h for h in page.headings if h.level == 2]
    if not h2:
        return out
    if ctx["kind"] == "register":
        # A register's Legend is the one unlettered "##" (R206, out of this
        # unit's scope), so only headings that already carry a single-letter
        # prefix are checked here, for A, B, C... continuity among them.
        lettered = [h for h in h2 if re.match(r"^[A-Z]\.", h.text)]
        for i, h in enumerate(lettered):
            expected = chr(ord("A") + i)
            got = h.text[0]
            if got != expected:
                out.append(
                    Finding(
                        "R096",
                        h.line,
                        "letter the register sections A, B, C... in order; expected %r here." % expected,
                        SOURCES["R096"],
                    )
                )
    else:
        for i, h in enumerate(h2):
            m = re.match(r"^(\d+)\.", h.text)
            got = int(m.group(1)) if m else None
            if got != i:
                out.append(
                    Finding(
                        "R096",
                        h.line,
                        "number the sections 0, 1, 2... in reading order; expected '%d.' here." % i,
                        SOURCES["R096"],
                    )
                )
    return out


def check_r099(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        if re.match(r"^#{4,}\s", raw):
            out.append(
                Finding("R099", lineno, "split this section instead of nesting a fourth heading level.", SOURCES["R099"])
            )
    return out


def check_r100(page, ctx):
    out = []
    oc = page.opening_callout()
    if not oc or not page.headings:
        return out
    first_h = page.headings[0]
    boundary = oc.end_line or oc.start_line
    for d in page.dividers:
        if boundary < d < first_h.line:
            out.append(
                Finding(
                    "R100",
                    d,
                    "remove this '---' divider; none belongs between the opening callout and the first heading.",
                    SOURCES["R100"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R034, R068, R088, R089, R091, R087, R098 -- glyph and bold-lead-in rules
# ---------------------------------------------------------------------------


def check_r034(page, ctx):
    out = []
    for li in page.list_items:
        ok, glyph, bold = _glyph_bold_lead_ok(li.raw)
        if not ok:
            out.append(
                Finding(
                    "R034",
                    li.line,
                    "start this line with one glyph then a bold lead-in ('<glyph> **...**').",
                    SOURCES["R034"],
                )
            )
    for c in page.callouts:
        for (ln, raw) in c.body:
            if raw.strip() == "":
                continue
            content = _strip_bullet(raw.strip())
            ok, glyph, bold = _glyph_bold_lead_ok(content)
            if not ok:
                out.append(
                    Finding(
                        "R034",
                        ln,
                        "start this callout line with one glyph then a bold lead-in ('<glyph> **...**').",
                        SOURCES["R034"],
                    )
                )
    return out


def check_r068(page, ctx):
    return [Finding("R068", f.line, f.message, SOURCES["R068"]) for f in check_r034(page, ctx)]


def check_r088(page, ctx):
    out = []
    ranges = _in_short_ranges(page)

    def in_short(lineno):
        return any(a < lineno <= b for (a, b) in ranges)

    def check_line(text, lineno):
        glyph, rest = split_leading_glyph(text.strip())
        if glyph is None:
            return
        m = re.match(r"^\*\*([^*]+)\*\*", rest)
        if not m:
            return
        claim = m.group(1)
        if in_short(lineno):
            if not claim.endswith("."):
                out.append(
                    Finding(
                        "R088",
                        lineno,
                        "end this '0. In short' bold claim with a full stop, never a label's colon.",
                        SOURCES["R088"],
                    )
                )
        else:
            if not re.search(r"[:?.]$", claim):
                out.append(
                    Finding("R088", lineno, "end this bold lead-in with ':', '?' or '.'.", SOURCES["R088"])
                )

    for li in page.list_items:
        check_line(li.raw, li.line)
    for c in page.callouts:
        for (ln, raw) in c.body:
            if raw.strip() == "":
                continue
            check_line(_strip_bullet(raw.strip()), ln)
    return out


_PLAIN_ARROW_RE = re.compile("[\U00002190-\U000021FF](?!️)")


def check_r089(page, ctx):
    out = []

    def check_text(text, lineno):
        masked = LINK_RE.sub(lambda m: "L" * len(m.group(0)), text)
        glyph, rest = split_leading_glyph(masked)
        if glyph is None:
            return
        # any further emoji cluster later in the (link-masked) remainder is a
        # violation, but a plain typographic arrow such as "→" (U+2192,
        # Arrows block, no emoji variation selector) is prose punctuation,
        # not a glyph (design.md:63); mask it out before scanning so it is
        # never counted as the "second glyph". An arrows-block character
        # written with U+FE0F (e.g. "↩️") keeps its emoji presentation and
        # still counts, as does "➡️" (U+27A1, outside this block).
        from check_page import EMOJI_RE

        rest = _PLAIN_ARROW_RE.sub(" ", rest)
        if EMOJI_RE.search(rest):
            out.append(
                Finding(
                    "R089",
                    lineno,
                    "keep exactly one leading glyph on this line; drop the extra one further in.",
                    SOURCES["R089"],
                )
            )

    for li in page.list_items:
        check_text(li.raw, li.line)
    for h in page.headings:
        check_text(h.raw, h.line)
    for c in page.callouts:
        for (ln, raw) in c.body:
            if raw.strip() == "":
                continue
            check_text(_strip_bullet(raw.strip()), ln)
    return out


FIXED_MARKER_HEADING_RE = re.compile(
    r"^(?:0\.\s+(?:In short|Röviden)"
    r"|\d+\.\s+(?:Decision log|Döntésnapló)"
    r"|\d+\.\s+(?:Risks and open decisions|Kockázatok és nyitott döntések)"
    r"|\d+\.\s+(?:Known gaps|Ismert hiányok)"
    r"|\d+\.\s+(?:Sources|Források)"
    r"|Subpages|Aloldalak)$"
)


def check_r091(page, ctx):
    out = []
    if page.title_glyph and is_fixed_glyph(page.title_glyph):
        out.append(
            Finding(
                "R091",
                1,
                "use a topic icon for the title glyph, not one of the fixed-meaning glyphs.",
                SOURCES["R091"],
            )
        )
    for (start, end) in _in_short_ranges(page):
        for c in page.callouts:
            if not (start < c.start_line <= end):
                continue
            for (ln, glyph, rest) in _callout_bullets(c):
                if glyph and is_fixed_glyph(glyph):
                    out.append(
                        Finding(
                            "R091",
                            ln,
                            "use a topic icon for this '0. In short' bullet, not a fixed-meaning glyph.",
                            SOURCES["R091"],
                        )
                    )
    for h in page.headings:
        if h.level == 2 and h.glyph and is_fixed_glyph(h.glyph) and not FIXED_MARKER_HEADING_RE.match(h.text):
            out.append(
                Finding(
                    "R091",
                    h.line,
                    "use a topic icon for this section heading, not one of the fixed-meaning glyphs (unless it is one of the six fixed-marker headings).",
                    SOURCES["R091"],
                )
            )
    return out


def check_r087(page, ctx):
    out = []
    for h in page.headings:
        if h.level == 2 and h.glyph is None:
            out.append(Finding("R087", h.line, "add a leading glyph to this '##' heading.", SOURCES["R087"]))
    for d in page.details_blocks:
        if d.summary_line is not None:
            glyph, rest = split_leading_glyph((d.summary_text or "").strip())
            if glyph is None:
                out.append(
                    Finding("R087", d.summary_line, "add a leading glyph to this collapsible summary.", SOURCES["R087"])
                )
    for cb in page.code_blocks:
        if cb.lang == "mermaid":
            for (ln, t) in cb.content:
                for m in re.finditer(r'\["([^"]*)"\]', t):
                    label = m.group(1)
                    glyph, rest = split_leading_glyph(label)
                    if glyph is None:
                        out.append(
                            Finding("R087", ln, "add a leading glyph to this mermaid node label.", SOURCES["R087"])
                        )
    return out


def check_r098(page, ctx):
    out = []
    for h in page.headings:
        if h.level != 3:
            continue
        text = h.text.strip()
        if text in ("Subpages", "Aloldalak"):
            continue
        if re.match(r"^\d+\.\d+\s+.+$", text) or re.match(r"^[A-Z]\d+\.\s+.+$", text):
            continue
        out.append(
            Finding(
                "R098",
                h.line,
                "use the '<n>.<m> <title>' subsection heading form (optionally glyph-led).",
                SOURCES["R098"],
            )
        )
    return out


# ---------------------------------------------------------------------------
# R040, R044, R045 -- draft/write mechanics
# ---------------------------------------------------------------------------


def check_r040(page, ctx):
    out = []
    prev_kind = None
    for lineno in range(1, page.n + 1):
        kind = page.line_kind[lineno - 1]
        if kind == "blank":
            prev_kind = "blank"
            continue
        if kind == "paragraph" and prev_kind == "paragraph":
            out.append(
                Finding(
                    "R040",
                    lineno,
                    "put this on its own line, blank-line separated, instead of wrapping the previous paragraph onto it.",
                    SOURCES["R040"],
                )
            )
        prev_kind = kind
    return out


def check_r044(page, ctx):
    out = []
    for c in page.callouts:
        if c.form == "fence" and c.ctype == "note":
            out.append(
                Finding(
                    "R044",
                    c.start_line,
                    "write a note callout in its HTML form from the catalogue, not ':::note'.",
                    SOURCES["R044"],
                )
            )
    return out


VALID_CALLOUT_NAMES = {"info", "success", "warning", "danger"}


def check_r045(page, ctx):
    out = []
    for c in page.callouts:
        if c.form == "fence" and c.ctype not in VALID_CALLOUT_NAMES:
            out.append(
                Finding(
                    "R045",
                    c.start_line,
                    "use ':::info', ':::success', ':::warning' or ':::danger'; ':::%s' is stored as info, so give a note its HTML form."
                    % c.ctype,
                    SOURCES["R045"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R058, R059, R102, R112, R115 -- tables
# ---------------------------------------------------------------------------


COLOUR_GLYPHS = ("\U0001F7E0", "\U0001F7E2", "\U0001F535", "\U0001F7E3")


def _r058_exempt(t):
    """The Check spec's own exclusion list -- "register facts/decision-log/
    risks/comparison/legend table" -- names five table shapes that any page
    kind can carry (a plan's decision log and risks table, a runbook's
    known-gaps table, a register's fact/legend/comparison tables), so this
    is read structurally from the header rather than gated on --kind."""
    header_lower = [c.strip().lower() for c in t.header]
    if set(header_lower) in LEGEND_HEADER_SETS:
        return True
    has = lambda pat: any(re.search(pat, h) for h in header_lower)
    if has(r"dönt|decision") and has(r"ki dönt|who decided"):
        return True
    if has(r"téma|topic") and has(r"javas|propos"):
        return True
    if has(r"hiány|gap") and has(r"teend|what to do"):
        return True
    rest = t.header[1:]
    if len(rest) >= 2 and all(any(c.strip().startswith(g) for g in COLOUR_GLYPHS) for c in rest):
        return True
    return False


def check_r058(page, ctx):
    out = []
    for t in page.tables:
        if ctx["kind"] == "register" or _r058_exempt(t):
            continue
        n = t.data_row_count()
        if 1 <= n <= 2:
            out.append(
                Finding(
                    "R058",
                    t.header_line,
                    "use glyph-led bullets instead of a table for only %d item(s); a table needs three or more." % n,
                    SOURCES["R058"],
                )
            )
    return out


def check_r059(page, ctx):
    out = []
    for t in page.tables:
        n = t.data_row_count()
        if n < 2:
            out.append(
                Finding(
                    "R059",
                    t.header_line,
                    "this table has fewer than two data rows; a single row is never a table.",
                    SOURCES["R059"],
                )
            )
    return out


VERDICT_GLYPHS = ("✅", "❌", "⚠️", "⚠", "⛔", "❓")
STATE_HEADER_WORDS = ("state", "status", "acceptance", "állapot", "elfogadás")


LEGEND_HEADER_SETS = (
    {"mark", "meaning"},
    {"jel", "jelentés"},
)

TOPIC_HEADER_WORDS = ("topic", "téma")


def check_r102(page, ctx):
    out = []
    for t in page.tables:
        header_set = {c.strip().lower() for c in t.header}
        is_legend = header_set in LEGEND_HEADER_SETS
        for cell in t.header:
            if cell.strip() == "":
                out.append(
                    Finding(
                        "R102",
                        t.header_line,
                        "name every table header cell; this table has an empty one.",
                        SOURCES["R102"],
                    )
                )
                break
        if is_legend:
            # A "Mark | Meaning" legend's first column holds the badges
            # themselves by design (skeleton-register.md:18-25); it is not
            # the data table's verdict/state column R102 means.
            continue
        ncols = len(t.header)
        for col in range(ncols):
            header_text = t.header[col].strip().lower() if col < len(t.header) else ""
            if header_text in TOPIC_HEADER_WORDS:
                # A column already named "Topic"/"Téma" (skeleton-plan.md /
                # .hu.md's risk table, e.g.) holds a per-row category the
                # header already names correctly; each row's own glyph
                # (from the fixed set, per design.md's glyph table) marks
                # that one item, not a state shared down the column, so
                # design.md:105 does not ask for a rename here.
                continue
            col_cells = [row[col] for row in t.rows if col < len(row)]
            if not col_cells:
                continue
            badge_like = sum(
                1
                for c in col_cells
                if "data-type=\"status\"" in c or any(c.strip().startswith(g) for g in VERDICT_GLYPHS)
            )
            if badge_like and badge_like >= max(1, len(col_cells) // 2):
                header_text = t.header[col].lower() if col < len(t.header) else ""
                if not any(w in header_text for w in STATE_HEADER_WORDS):
                    out.append(
                        Finding(
                            "R102",
                            t.header_line,
                            "name this state/verdict column 'State', 'Status' or similar instead of %r."
                            % t.header[col],
                            SOURCES["R102"],
                        )
                    )
    return out


def check_r112(page, ctx):
    out = []
    for t in page.tables:
        for ridx, row in enumerate(t.rows):
            for cell in row:
                if cell.count("<br/>") > 1 or cell.count("<br>") > 1:
                    out.append(
                        Finding(
                            "R112",
                            t.row_lines[ridx],
                            "split this table cell into its own section or a collapsible instead of stacking lines in it.",
                            SOURCES["R112"],
                        )
                    )
                    break
                if re.search(r"(?:^|<br/?>)\s*-\s+\S", cell):
                    out.append(
                        Finding(
                            "R112",
                            t.row_lines[ridx],
                            "do not embed a list inside a table cell; give it its own section instead.",
                            SOURCES["R112"],
                        )
                    )
                    break
    return out


def check_r084(page, ctx):
    out = []
    for c in page.callouts:
        oc = page.opening_callout()
        if oc is not None and c.start_line == oc.start_line:
            continue
        if _is_in_short_success(page, c):
            continue
        if _is_section_serving_goal_callout(page, c):
            continue
        if _is_only_content_of_section(page, c):
            continue
        sec = page.section_for_line(c.start_line)
        start = sec.start_line if sec else 1
        earlier_block = False
        for lineno in range(start, c.start_line):
            if page.line_kind[lineno - 1] in ("table", "list", "code"):
                earlier_block = True
                break
        if not earlier_block:
            out.append(
                Finding(
                    "R084",
                    c.start_line,
                    "move this callout after the table, list or code block it comments on.",
                    SOURCES["R084"],
                )
            )
    return out


def _is_in_short_success(page, c):
    for (start, end) in _in_short_ranges(page):
        if start < c.start_line <= end:
            return True
    return False


def _is_first_block_of_section(page, c):
    sec = page.section_for_line(c.start_line)
    if sec is None:
        return False
    for lineno in range(sec.start_line + 1, c.start_line):
        if page.line_kind[lineno - 1] != "blank":
            return False
    return True


def _is_section_serving_goal_callout(page, c):
    if c.ctype != "success":
        return False
    first_ln, first_txt = c.first_content_line()
    if not first_txt or not first_txt.strip().startswith("\U0001F3AF"):
        return False
    return _is_first_block_of_section(page, c)


def _is_only_content_of_section(page, c):
    """True when the callout's own '##' section holds no table, list or
    code block anywhere in it (before or after the callout, and whether or
    not the section also carries a trailing prose paragraph) -- so there is
    no such block for it to "follow" at all. design.md:56's "A callout
    follows the block it comments on" presupposes such a block exists;
    with none present in the section, the rule has nothing to apply to."""
    sec = page.section_for_line(c.start_line)
    if sec is None:
        return False
    end = c.end_line if c.end_line else c.start_line
    for lineno in range(sec.start_line, sec.end_line + 1):
        if c.start_line <= lineno <= end:
            continue
        if page.line_kind[lineno - 1] in ("table", "list", "code"):
            return False
    return True


def check_r115(page, ctx):
    return [Finding("R115", f.line, f.message, SOURCES["R115"]) for f in check_r084(page, ctx)]


# ---------------------------------------------------------------------------
# R064, R129 -- code blocks carry a language
# ---------------------------------------------------------------------------


def check_r064(page, ctx):
    out = []
    for cb in page.code_blocks:
        if not cb.lang:
            out.append(
                Finding(
                    "R064",
                    cb.start_line,
                    "give this fenced code block a language tag (e.g. bash, yaml, text).",
                    SOURCES["R064"],
                )
            )
    return out


def check_r129(page, ctx):
    return [Finding("R129", f.line, f.message, SOURCES["R129"]) for f in check_r064(page, ctx)]


# ---------------------------------------------------------------------------
# R071, R083 -- callouts
# ---------------------------------------------------------------------------

CALLOUT_ALLOWED_GLYPHS = {
    "info": ("\U0001F4CC", "\U0001F3AF", "\U0001F517", "\U0001F9ED"),
    "warning": ("❗", "⚠️", "⚠"),
    "danger": ("❗",),
    "note": ("✋", "\U0001F4AC"),
}


def check_r071(page, ctx):
    out = []
    for c in page.callouts:
        allowed = CALLOUT_ALLOWED_GLYPHS.get(c.ctype)
        if allowed is None:
            continue
        first_ln, first_txt = c.first_content_line()
        if first_txt is None:
            continue
        glyph, rest = split_leading_glyph(first_txt.strip())
        allowed_norm = {_norm(a) for a in allowed}
        if _norm(glyph) not in allowed_norm:
            out.append(
                Finding(
                    "R071",
                    first_ln,
                    "open this ':::%s' callout with one of its assigned glyphs, not %r." % (c.ctype, glyph),
                    SOURCES["R071"],
                )
            )
    return out


def check_r083(page, ctx):
    out = []
    oc = page.opening_callout()
    for c in page.callouts:
        if oc is not None and c.start_line == oc.start_line:
            # design.md's own callout table names the opening `info` callout
            # as carrying three lead glyphs (\U0001F4CC \U0001F3AF \U0001F517), so the
            # "one message per callout" rule does not reach it.
            continue
        content = [(ln, t) for (ln, t) in c.body if t.strip() != ""]
        if not content:
            continue
        openers = []
        has_list = False
        paragraph_count = 0
        for (ln, t) in content:
            s = t.strip()
            if s.startswith("-") or re.match(r"^\d+\.\s", s):
                has_list = True
                continue
            glyph, rest = split_leading_glyph(s)
            if glyph is not None and rest.startswith("**"):
                openers.append((ln, _norm(glyph)))
            paragraph_count += 1
        distinct_glyphs = {g for (_, g) in openers}
        if len(openers) > 1 and len(distinct_glyphs) > 1:
            out.append(
                Finding(
                    "R083",
                    openers[1][0],
                    "keep one message per callout; this box opens a second claim under a different glyph.",
                    SOURCES["R083"],
                )
            )
        if not has_list and paragraph_count > 2:
            out.append(
                Finding(
                    "R083",
                    content[0][0],
                    "shorten this callout to at most two short paragraphs or one list.",
                    SOURCES["R083"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R086, R163 -- blockquote / quote block
# ---------------------------------------------------------------------------

QUOTE_LINE_RE = re.compile(r'^\U0001F4AC \*\*[^*]+:\*\*\s+".*"?\s*$')


def check_r086(page, ctx):
    out = []
    for (start_ln, qlines) in page.blockquote_groups:
        first_ln, first_txt = qlines[0]
        if not QUOTE_LINE_RE.match(first_txt.strip()):
            out.append(
                Finding(
                    "R086",
                    first_ln,
                    'replace this blockquote with a callout; a quote block is only for a verbatim quote in the \'> \U0001F4AC **<name>:** "..."\' form.',
                    SOURCES["R086"],
                )
            )
    return out


def check_r163(page, ctx):
    out = []
    for (start_ln, qlines) in page.blockquote_groups:
        first_ln, first_txt = qlines[0]
        if not QUOTE_LINE_RE.match(first_txt.strip()):
            out.append(
                Finding(
                    "R163",
                    first_ln,
                    'write a quote block as \'> \U0001F4AC **<name>:** "..."\', not this form.',
                    SOURCES["R163"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R094, R095, R142, R143 -- prose
# ---------------------------------------------------------------------------

PATH_TOKEN_RE = re.compile(r"(?<![\w/])(/[\w.\-]+(?:/[\w.\-]+)+)(?![\w])")
FLAG_TOKEN_RE = re.compile(r"(?<![\w-])(--[A-Za-z][\w-]*)(?![\w])")
FILEEXT_TOKEN_RE = re.compile(
    # "js" and "ts" are deliberately left out: they collide too often with a
    # bare product name in prose (Node.js, Deno.ts) rather than a path a
    # reader types, and a false flag on a correct page is worse than a miss.
    r"(?<![\w.])([A-Za-z0-9_-]+\.(?:md|yaml|yml|json|toml|sh|py|sql|env|conf|cfg))(?![\w])"
)


def check_r094(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        kind = page.line_kind[lineno - 1]
        # Line 1 is the import file's title (round-trip.md:34, "The import
        # file"), a plain-text field the import turns into `title`, not
        # body text the inline-code rule (design.md:92) reaches.
        if kind in ("code", "heading", "title"):
            continue
        masked = _mask_inline_code_and_links(raw)
        found = []
        for rx in (PATH_TOKEN_RE, FLAG_TOKEN_RE, FILEEXT_TOKEN_RE):
            for m in rx.finditer(masked):
                if m.group(1) not in found:
                    found.append(m.group(1))
        for tok in found:
            out.append(
                Finding(
                    "R094",
                    lineno,
                    "wrap %r in inline code instead of leaving it bare." % tok,
                    SOURCES["R094"],
                )
            )
    return out


def check_r095(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        # design.md:93's "at most one key term in a sentence" is about a
        # sentence's bold usage; a table cell's own bold (a row-ID label,
        # design.md:106) is a different rule's concern, not this one's.
        if page.line_kind[lineno - 1] in ("code", "table"):
            continue
        spans = BOLD_RE.findall(raw)
        if len(spans) > 2:
            out.append(
                Finding(
                    "R095",
                    lineno,
                    "use at most one bold key term besides this line's lead-in; drop the rest.",
                    SOURCES["R095"],
                )
            )
    return out


# A period straight after a digit is an ordinal-number marker ("2.", "4.
# szakasz"), not a sentence end (design.md:142 counts sentences, not
# ordinals), so it is excluded here.
SENTENCE_END_RE = re.compile(r"(?<!\d)[.!?](?:\s|$)")


def check_r142(page, ctx):
    out = []
    for lineno in page.paragraph_lines:
        raw = page.line(lineno)
        if len(SENTENCE_END_RE.findall(raw)) > 3:
            out.append(
                Finding("R142", lineno, "shorten this paragraph to at most three sentences.", SOURCES["R142"])
            )
    return out


def check_r143(page, ctx):
    out = []
    prev_was_para = False
    for lineno in range(1, page.n + 1):
        kind = page.line_kind[lineno - 1]
        if kind == "blank":
            continue
        if kind == "paragraph":
            if prev_was_para:
                out.append(
                    Finding(
                        "R143",
                        lineno,
                        "shape this into a block instead of stacking a second bare paragraph after the previous one.",
                        SOURCES["R143"],
                    )
                )
            prev_was_para = True
        else:
            prev_was_para = False
    return out


# ---------------------------------------------------------------------------
# R147, R148 -- dividers and nested bullets
# ---------------------------------------------------------------------------


def check_r147(page, ctx):
    out = []
    for d in page.dividers:
        before_ok = d > 1 and page.line(d - 1).strip() == ""
        after_ok = d < page.n and page.line(d + 1).strip() == ""
        if not (before_ok and after_ok):
            out.append(
                Finding(
                    "R147",
                    d,
                    "put a blank line both before and after this '---' divider.",
                    SOURCES["R147"],
                )
            )
    return out


def check_r148(page, ctx):
    out = []
    stack = []
    for li in page.list_items:
        if li.marker not in ("-", "todo"):
            continue
        while stack and stack[-1] >= li.indent:
            stack.pop()
        if stack:
            diff = li.indent - stack[-1]
            if diff != 2:
                out.append(
                    Finding(
                        "R148",
                        li.line,
                        "indent this nested bullet exactly two spaces from its parent, not %d." % diff,
                        SOURCES["R148"],
                    )
                )
        stack.append(li.indent)
    return out


# ---------------------------------------------------------------------------
# R149, R150, R151, R152 -- callout/badge write forms
# ---------------------------------------------------------------------------


def check_r149(page, ctx):
    out = []
    for c in page.callouts:
        if c.form != "fence":
            continue
        in_fence = False
        for (ln, raw) in c.body:
            if re.match(r"^`{3,}", raw.strip()):
                in_fence = not in_fence
                continue
            if not in_fence and ":::" in raw:
                out.append(
                    Finding(
                        "R149",
                        ln,
                        "this ':::' inside the callout body would end it early; keep ':::' text only inside a code block fenced with more than three backticks.",
                        SOURCES["R149"],
                    )
                )
    return out


def check_r150(page, ctx):
    out = []
    for c in page.callouts:
        if c.ctype != "note":
            continue
        if c.form != "html":
            out.append(
                Finding(
                    "R150",
                    c.start_line,
                    "write a note callout in its HTML div form, never ':::note'.",
                    SOURCES["R150"],
                )
            )
            continue
        first_ln, first_txt = c.first_content_line()
        if first_txt is not None:
            ok, glyph, bold = _glyph_bold_lead_ok(first_txt.strip())
            if not ok:
                out.append(
                    Finding(
                        "R150",
                        first_ln,
                        "open the note callout's body with a glyph-led bold label, e.g. '✉️ **Label:**'.",
                        SOURCES["R150"],
                    )
                )
    return out


def check_r151(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        if "data-callout-icon" in raw:
            out.append(
                Finding(
                    "R151",
                    lineno,
                    "remove the 'data-callout-icon' attribute; let the callout type and the body's lead glyph carry the meaning.",
                    SOURCES["R151"],
                )
            )
    return out


VALID_STATUS_COLORS = {"gray", "blue", "green", "yellow", "red", "purple"}
STATUS_SPAN_ANY_RE = re.compile(r'<span data-type="status"([^>]*)>')


def check_r152(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        for m in STATUS_SPAN_ANY_RE.finditer(raw):
            attrs = m.group(1)
            cm = re.search(r'data-color="([a-zA-Z]*)"', attrs)
            if not cm or cm.group(1) == "":
                out.append(
                    Finding(
                        "R152",
                        lineno,
                        "add a data-color attribute to this status badge instead of leaving it to default to gray.",
                        SOURCES["R152"],
                    )
                )
                continue
            color = cm.group(1).lower()
            if color not in VALID_STATUS_COLORS:
                out.append(
                    Finding(
                        "R152",
                        lineno,
                        "use one of gray/blue/green/yellow/red/purple for data-color, not %r." % color,
                        SOURCES["R152"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R116, R117, R118, R120 -- badges
# ---------------------------------------------------------------------------


def check_r116(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        for m in STATUS_BADGE_RE.finditer(raw):
            label = m.group(2).strip()
            words = label.split()
            if label == "" or not (1 <= len(words) <= 3) or label != label.upper():
                out.append(
                    Finding(
                        "R116",
                        lineno,
                        "write this status badge as 1-3 capitalised words, not %r." % label,
                        SOURCES["R116"],
                    )
                )
    return out


BADGE_COLOR_MAP = {
    "PLAN": "blue",
    "PROPOSAL": "blue",
    "TERV": "blue",
    "JAVASLAT": "blue",
    "USER": "green",
    "GIVEN": "green",
    "VERIFIED": "green",
    "FELHASZNÁLÓ": "green",
    "ADOTT": "green",
    "IGAZOLT": "green",
    "PARTLY": "yellow",
    "RÉSZBEN": "yellow",
    "TO MEASURE": "red",
    "MÉRENDŐ": "red",
}


def check_r117(page, ctx):
    out = []
    seen_legend = False
    for lineno, raw in enumerate(page.lines, start=1):
        if re.search(r"Mark\s*\|\s*Meaning", raw) or re.search(r"Jel\s*\|\s*Jelentés", raw):
            seen_legend = True
        for m in STATUS_BADGE_RE.finditer(raw):
            color = (m.group(1) or "gray").lower()
            label = m.group(2).strip()
            expected = BADGE_COLOR_MAP.get(label)
            if expected and color != expected:
                out.append(
                    Finding(
                        "R117",
                        lineno,
                        "use data-color=%r for the %r badge, not %r." % (expected, label, color),
                        SOURCES["R117"],
                    )
                )
            if color == "purple" and not seen_legend:
                out.append(
                    Finding(
                        "R117",
                        lineno,
                        "add a 'Mark | Meaning' legend before the first purple badge, since purple has no fixed meaning.",
                        SOURCES["R117"],
                    )
                )
    return out


def check_r118(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        if not STATUS_BADGE_RE.search(raw):
            continue
        if raw.lstrip().startswith("#"):
            out.append(Finding("R118", lineno, "move this status badge out of the heading.", SOURCES["R118"]))
            continue
        if page.line_kind[lineno - 1] == "table":
            continue
        for m in STATUS_BADGE_RE.finditer(raw):
            before = raw[: m.start()]
            if not re.search(r"\*\*[^*]+\*\*\s*$", before):
                out.append(
                    Finding(
                        "R118",
                        lineno,
                        "place this status badge right after a bold label, not mid-sentence.",
                        SOURCES["R118"],
                    )
                )
    return out


def check_r120(page, ctx):
    out = []
    seen = {}
    flagged = set()
    for lineno, raw in enumerate(page.lines, start=1):
        for m in STATUS_BADGE_RE.finditer(raw):
            label = m.group(2).strip()
            color = (m.group(1) or "gray").lower()
            if label in seen and seen[label][0] != color:
                if label not in flagged:
                    out.append(
                        Finding(
                            "R120",
                            lineno,
                            "keep the %r badge in one colour on the page; it was %r earlier at line %s."
                            % (label, seen[label][0], seen[label][1]),
                            SOURCES["R120"],
                        )
                    )
                    flagged.add(label)
            elif label not in seen:
                seen[label] = (color, lineno)
    return out


# ---------------------------------------------------------------------------
# R154, R155, R159, R164, R165, R166, R167, R168, R169, R171, R175, R176, R177
# ---------------------------------------------------------------------------

COLUMN_LAYOUTS = {
    "two_equal": 2,
    "two_left_sidebar": 2,
    "two_right_sidebar": 2,
    "three_equal": 3,
    "three_left_wide": 3,
    "three_right_wide": 3,
    "three_with_sidebars": 3,
    "four_equal": 4,
    "five_equal": 5,
}


def check_r154(page, ctx):
    out = []
    text = "\n".join(page.lines)
    opens = [
        (m.start(), m.group(1))
        for m in re.finditer(r'<div data-type="columns" data-layout="([a-zA-Z_]+)">', text)
    ]
    for idx, (pos, layout) in enumerate(opens):
        end = opens[idx + 1][0] if idx + 1 < len(opens) else len(text)
        segment = text[pos:end]
        col_count = len(re.findall(r'<div data-type="column">', segment))
        expected = COLUMN_LAYOUTS.get(layout)
        lineno = text[:pos].count("\n") + 1
        if expected is None:
            out.append(
                Finding("R154", lineno, "use a known data-layout value for columns, not %r." % layout, SOURCES["R154"])
            )
        elif col_count != expected:
            out.append(
                Finding(
                    "R154",
                    lineno,
                    "this %r layout needs %d column divs; found %d." % (layout, expected, col_count),
                    SOURCES["R154"],
                )
            )
    return out


def check_r155(page, ctx):
    out = []
    for cb in page.code_blocks:
        if cb.fence_len < 4 and "```" in cb.content_text():
            out.append(
                Finding(
                    "R155",
                    cb.start_line,
                    "open this fence with four or more backticks; its content itself contains a triple-backtick sequence.",
                    SOURCES["R155"],
                )
            )
    return out


def check_r159(page, ctx):
    out = []
    for l in page.links:
        if l.url.strip() != "" and l.text.strip() == l.url.strip():
            out.append(
                Finding(
                    "R159",
                    l.line,
                    "give this link a human title instead of repeating its bare URL as the text.",
                    SOURCES["R159"],
                )
            )
    return out


def check_r164(page, ctx):
    out = []
    for img in page.images:
        lineno = img.line
        own_line = page.line(lineno)
        idx = own_line.find("![")
        before = own_line[:idx] if idx >= 0 else ""
        glyph, _rest = split_leading_glyph(before.strip()) if before.strip() else (None, "")
        if glyph is not None:
            continue
        j = lineno - 1
        while j >= 1 and page.line(j).strip() == "":
            j -= 1
        if j < 1:
            out.append(
                Finding("R164", lineno, "add a glyph-led line above this image saying what it shows.", SOURCES["R164"])
            )
            continue
        prev = page.line(j).strip()
        glyph, _rest = split_leading_glyph(prev)
        if glyph is None:
            out.append(
                Finding("R164", lineno, "add a glyph-led line above this image saying what it shows.", SOURCES["R164"])
            )
    return out


def check_r165(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        if re.search(r"<audio\b", raw, re.I):
            out.append(
                Finding(
                    "R165",
                    lineno,
                    "do not write an <audio> tag; audio has no markdown-writable form, ask the user to upload it and name it with a \U0001F4C4 line.",
                    SOURCES["R165"],
                )
            )
        if re.search(r"\.pdf[\"'\)]", raw, re.I) and re.search(r"<(embed|iframe|object)\b", raw, re.I):
            out.append(
                Finding(
                    "R165",
                    lineno,
                    "do not embed a PDF inline; it has no markdown-writable form, ask the user to upload it and name it with a \U0001F4C4 line.",
                    SOURCES["R165"],
                )
            )
        vm = re.search(r"<video\b([^>]*)>(.*?)</video>", raw, re.I)
        if vm and vm.group(2).strip() != "":
            out.append(
                Finding("R165", lineno, "write '<video src=\"<URL>\"></video>' with nothing between the tags.", SOURCES["R165"])
            )
        vm2 = re.search(r"<video\b([^>]*)/?>", raw, re.I)
        if vm2 and "src=" not in vm2.group(1):
            out.append(Finding("R165", lineno, "give the <video> tag a src attribute.", SOURCES["R165"]))
    return out


EMBED_PROVIDERS = {
    "youtube",
    "vimeo",
    "loom",
    "figma",
    "miro",
    "airtable",
    "typeform",
    "framer",
    "gdrive",
    "gsheets",
    "iframe",
}


def check_r166(page, ctx):
    out = []
    per_section = {}
    for lineno, raw in enumerate(page.lines, start=1):
        m = re.search(r'<div data-type="embed"([^>]*)>', raw)
        if not m:
            continue
        attrs = m.group(1)
        has_src = 'data-src="' in attrs
        pm = re.search(r'data-provider="([a-zA-Z]+)"', attrs)
        provider = pm.group(1) if pm else None
        if not has_src or provider not in EMBED_PROVIDERS:
            out.append(
                Finding(
                    "R166",
                    lineno,
                    'write the embed as \'<div data-type="embed" data-src="<URL>" data-provider="<provider>"></div>\' with a known provider.',
                    SOURCES["R166"],
                )
            )
        sec = page.section_for_line(lineno)
        key = sec.heading.line if sec else 0
        per_section[key] = per_section.get(key, 0) + 1
    for key, count in per_section.items():
        if count > 1:
            out.append(
                Finding(
                    "R166",
                    key if key else 1,
                    "keep at most one embed per section; this section has %d." % count,
                    SOURCES["R166"],
                )
            )
    return out


PROVIDER_DOMAINS = (
    "youtube.com",
    "youtu.be",
    "vimeo.com",
    "loom.com",
    "figma.com",
    "miro.com",
    "airtable.com",
    "typeform.com",
    "framer.com",
    "drive.google.com",
    "docs.google.com",
)


def check_r167(page, ctx):
    out = []
    for l in page.links:
        if l.text.strip() != l.url.strip() or l.url.strip() == "":
            continue
        for domain in PROVIDER_DOMAINS:
            if domain in l.url:
                out.append(
                    Finding(
                        "R167",
                        l.line,
                        "give this link a title instead of its bare URL; the import turns it into an embed because the domain matches a provider.",
                        SOURCES["R167"],
                    )
                )
                break
    return out


def check_r168(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        if page.line_kind[lineno - 1] == "code":
            continue
        masked = INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), raw)
        dollars = [i for i, ch in enumerate(masked) if ch == "$"]
        if len(dollars) % 2 != 0:
            out.append(
                Finding(
                    "R168",
                    lineno,
                    "wrap a bare '$' (a price or shell variable) in inline code so it cannot pair into an accidental formula.",
                    SOURCES["R168"],
                )
            )
            continue
        for m in re.finditer(r"\$([^$]+)\$", masked):
            body = m.group(1)
            if re.search(r"(?<!\\)\\(?!\\)[A-Za-z]", body):
                out.append(
                    Finding("R168", lineno, "double every backslash inside this formula (e.g. \\\\frac).", SOURCES["R168"])
                )
    return out


FOOTREF_RE = re.compile(r"\[\^([\w-]+)\](?!:)")
FOOTDEF_RE = re.compile(r"^\[\^([\w-]+)\]:\s")


def check_r169(page, ctx):
    out = []
    refs = {}
    defs = {}
    for lineno, raw in enumerate(page.lines, start=1):
        for m in FOOTREF_RE.finditer(raw):
            refs.setdefault(m.group(1), lineno)
        dm = FOOTDEF_RE.match(raw)
        if dm:
            defs.setdefault(dm.group(1), lineno)
    for name, ln in refs.items():
        if name not in defs:
            out.append(
                Finding("R169", ln, "add a matching '[^%s]: ...' definition at the page's end." % name, SOURCES["R169"])
            )
    for name, ln in defs.items():
        if name not in refs:
            out.append(
                Finding(
                    "R169",
                    ln,
                    "remove this unused footnote definition or reference it with '[^%s]' in the text." % name,
                    SOURCES["R169"],
                )
            )
    return out


def check_r171(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        if 'data-type="pageBreak"' not in raw:
            continue
        next_nonblank = lineno + 1
        while next_nonblank <= page.n and page.line(next_nonblank).strip() == "":
            next_nonblank += 1
        if next_nonblank <= page.n and re.match(r"^##\s", page.line(next_nonblank)):
            out.append(
                Finding("R171", lineno, "use a '---' divider between sections, not a page break.", SOURCES["R171"])
            )
    return out


SHORTCODE_RE = re.compile(r"(?<!\w):[a-z0-9_+\-]{2,40}:(?!\w)")


def check_r175(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        if page.line_kind[lineno - 1] == "code":
            continue
        masked = INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), raw)
        for m in SHORTCODE_RE.finditer(masked):
            out.append(
                Finding(
                    "R175",
                    lineno,
                    "write the literal emoji character instead of the %r shortcode." % m.group(0),
                    SOURCES["R175"],
                )
            )
        if re.search(r"<time\b", raw, re.I):
            out.append(Finding("R175", lineno, "write the date or time as plain text, not a <time> widget.", SOURCES["R175"]))
    return out


def check_r176(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        if re.search(r"<u>", raw, re.I) or re.search(r"<mark>", raw, re.I) or re.search(r'<span\s+style="color:', raw, re.I):
            out.append(
                Finding(
                    "R176",
                    lineno,
                    "remove this underline/highlight/colour markup; colour meaning belongs to callouts and badges.",
                    SOURCES["R176"],
                )
            )
    return out


def check_r177(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        if re.search(r"text-align\s*:", raw, re.I) or re.search(r"text-indent\s*:", raw, re.I):
            out.append(
                Finding("R177", lineno, "remove this alignment/indent styling; every block stays left-aligned.", SOURCES["R177"])
            )
    return out


# ---------------------------------------------------------------------------
# Rules whose Applies-to lists how-to first alongside other kinds
# (how-to, runbook, plan[, rework]): general/frame content, not a
# runbook/plan skeleton rule, so it belongs to this unit.
# ---------------------------------------------------------------------------

HOW_TO_FIRST_KINDS = {"how-to", "runbook", "plan", "rework"}

RULES = [
    Rule("R014", SOURCES["R014"], check_r014),
    Rule("R016", SOURCES["R016"], check_r016),
    Rule("R018", SOURCES["R018"], check_r018),
    Rule("R022", SOURCES["R022"], check_r022),
    Rule("R028", SOURCES["R028"], check_r028, kinds=HOW_TO_FIRST_KINDS),
    Rule("R029", SOURCES["R029"], check_r029, kinds=HOW_TO_FIRST_KINDS),
    Rule("R032", SOURCES["R032"], check_r032),
    Rule("R034", SOURCES["R034"], check_r034),
    Rule("R040", SOURCES["R040"], check_r040),
    Rule("R044", SOURCES["R044"], check_r044),
    Rule("R045", SOURCES["R045"], check_r045),
    Rule("R055", SOURCES["R055"], check_r055),
    Rule("R056", SOURCES["R056"], check_r056, kinds=HOW_TO_FIRST_KINDS),
    Rule("R058", SOURCES["R058"], check_r058),
    Rule("R059", SOURCES["R059"], check_r059),
    Rule("R064", SOURCES["R064"], check_r064),
    Rule("R068", SOURCES["R068"], check_r068),
    Rule("R071", SOURCES["R071"], check_r071),
    Rule("R083", SOURCES["R083"], check_r083),
    Rule("R084", SOURCES["R084"], check_r084),
    Rule("R086", SOURCES["R086"], check_r086),
    Rule("R087", SOURCES["R087"], check_r087),
    Rule("R088", SOURCES["R088"], check_r088),
    Rule("R089", SOURCES["R089"], check_r089),
    Rule("R091", SOURCES["R091"], check_r091),
    Rule("R094", SOURCES["R094"], check_r094),
    Rule("R095", SOURCES["R095"], check_r095),
    Rule("R096", SOURCES["R096"], check_r096),
    Rule("R098", SOURCES["R098"], check_r098),
    Rule("R099", SOURCES["R099"], check_r099),
    Rule("R100", SOURCES["R100"], check_r100),
    Rule("R102", SOURCES["R102"], check_r102),
    Rule("R112", SOURCES["R112"], check_r112),
    Rule("R115", SOURCES["R115"], check_r115),
    Rule("R116", SOURCES["R116"], check_r116),
    Rule("R117", SOURCES["R117"], check_r117),
    Rule("R118", SOURCES["R118"], check_r118),
    Rule("R120", SOURCES["R120"], check_r120),
    Rule("R129", SOURCES["R129"], check_r129),
    Rule("R142", SOURCES["R142"], check_r142),
    Rule("R143", SOURCES["R143"], check_r143),
    Rule("R147", SOURCES["R147"], check_r147),
    Rule("R148", SOURCES["R148"], check_r148),
    Rule("R149", SOURCES["R149"], check_r149),
    Rule("R150", SOURCES["R150"], check_r150),
    Rule("R151", SOURCES["R151"], check_r151),
    Rule("R152", SOURCES["R152"], check_r152),
    Rule("R154", SOURCES["R154"], check_r154),
    Rule("R155", SOURCES["R155"], check_r155),
    Rule("R159", SOURCES["R159"], check_r159),
    Rule("R163", SOURCES["R163"], check_r163),
    Rule("R164", SOURCES["R164"], check_r164),
    Rule("R165", SOURCES["R165"], check_r165),
    Rule("R166", SOURCES["R166"], check_r166),
    Rule("R167", SOURCES["R167"], check_r167),
    Rule("R168", SOURCES["R168"], check_r168),
    Rule("R169", SOURCES["R169"], check_r169, kinds=HOW_TO_FIRST_KINDS),
    Rule("R171", SOURCES["R171"], check_r171),
    Rule("R175", SOURCES["R175"], check_r175),
    Rule("R176", SOURCES["R176"], check_r176),
    Rule("R177", SOURCES["R177"], check_r177),
    Rule("R181", SOURCES["R181"], check_r181),
    Rule("R182", SOURCES["R182"], check_r182),
    Rule("R183", SOURCES["R183"], check_r183),
]

# ---------------------------------------------------------------------------
# NOT_CHECKED: in-scope rows this unit does not implement, with why.
# ---------------------------------------------------------------------------

NOT_CHECKED = [
    (
        "R092",
        "S/M composite (design.md:91), all. Its Check spec's M part is explicitly "
        "\"any line a rule fixes to a specific marker (✅ final check, \U0001F527 part bullet, "
        "etc.) keeps that marker regardless of subject — duplicate of R135, R216\". R135 "
        "(a mutating command's ✅/\U0001F9EA check-line glyph) and R216 (a register's ➡️ "
        "conclusion row) are both runbook/register-only rows this unit does not implement, "
        "so once they are excluded there is no general-page mechanical content left for "
        "R092 to check on its own; coding a fresh general-purpose version would be "
        "guessing rather than following the row's own Check spec.",
    ),
]
