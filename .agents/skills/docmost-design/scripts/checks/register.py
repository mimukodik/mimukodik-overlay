"""Fact register rules: the rows whose Applies-to in rules.md is `register`
that this unit owns (R031, R106, R201-R211, R213-R215, R217-R218; R212 and
R216 belong to other units, and R096's A/B/C continuity for already-lettered
headings is core-unit work in checks/common.py -- this module only adds "no
other unlettered heading except the Legend", per that unit's own note).

Every rule row is cited by its rules.md ID; SOURCES gives the skill
file:line from that row's Where column so findings can point back to it.
"""

import re

from check_page import (
    BOLD_RE,
    STATUS_BADGE_RE,
    Finding,
    Rule,
    split_leading_glyph,
    _norm_glyph,
)
from checks.common import IN_SHORT_HEADING_RE, VERDICT_GLYPHS

# ---------------------------------------------------------------------------
# Sources (the Where column of each rule's row in rules.md)
# ---------------------------------------------------------------------------

SOURCES = {
    "R031": "SKILL.md:27",
    "R106": "design.md:106",
    "R201": "skeleton-register.md:9",
    "R202": "skeleton-register.md:18-25",
    "R203": "skeleton-register.md:28-34",
    "R204": "skeleton-register.md:41-45",
    "R205": "skeleton-register.md:49-77",
    "R206": "skeleton-register.md:81",
    "R207": "skeleton-register.md:82",
    "R208": "skeleton-register.md:83",
    "R209": "skeleton-register.md:84",
    "R210": "skeleton-register.md:84",
    "R211": "skeleton-register.md:85",
    "R213": "skeleton-register.md:86",
    "R214": "skeleton-register.md:86",
    "R215": "skeleton-register.md:87",
    "R217": "skeleton-register.md:89",
    "R218": "skeleton-register.md:90",
}

REGISTER_KIND = {"register"}


def _norm(g):
    return (g or "").replace("️", "")


# ---------------------------------------------------------------------------
# Shared structural helpers
# ---------------------------------------------------------------------------

LETTER_SECTION_RE = re.compile(r"^([A-Z])\.\s+(.*)$")
LEGEND_TEXTS = ("Legend", "Jelmagyarázat")
COMPARISON_TEXTS = ("comparison", "összevetés")
FACT_COL_NAMES = ("fact", "tény")
PRIMARY_COL_NAMES = ("primary source", "elsődleges forrás")
CONF_COL_NAMES = ("confirmation", "megerősítés")
STATE_HEADER_WORDS = ("state", "status", "állapot")
LEGEND_HEADER_SETS = ({"mark", "meaning"}, {"jel", "jelentés"})
COLOUR_GLYPHS = ("\U0001F7E0", "\U0001F7E2", "\U0001F535", "\U0001F7E3")  # 🟠 🟢 🔵 🟣
COLOUR_GLYPHS_NORM = {_norm(g) for g in COLOUR_GLYPHS}
VERDICT_GLYPHS_NORM = {_norm(g) for g in VERDICT_GLYPHS}
ARROW = "\U000027A1️"  # ➡️
FACT_HEADER_EN = ["#", "fact", "primary source", "confirmation", "state"]
FACT_HEADER_HU = ["#", "tény", "elsődleges forrás", "megerősítés", "állapot"]


def _h2(page):
    return [h for h in page.headings if h.level == 2]


def _section_for_heading(page, heading):
    for s in page.sections():
        if s.heading is heading:
            return s
    return None


def _tables_in_section(page, section):
    return [t for t in page.tables if section.start_line <= t.header_line <= section.end_line]


def _looks_like_fact_table(t):
    if not t.header:
        return False
    if t.header[0].strip() != "#":
        return False
    if len(t.header) < 4:
        return False
    last = t.header[-1].strip().lower()
    return any(w in last for w in STATE_HEADER_WORDS)


def _col_index(header, names):
    for i, c in enumerate(header):
        if c.strip().lower() in names:
            return i
    return None


def _fact_col_index(header):
    return _col_index(header, FACT_COL_NAMES)


def _primary_col_index(header):
    return _col_index(header, PRIMARY_COL_NAMES)


def _conf_col_index(header):
    return _col_index(header, CONF_COL_NAMES)


def _is_comparison_heading(rest_text):
    return rest_text.strip().lower() in COMPARISON_TEXTS


def _is_purpose_section(page, sec, letter):
    for c in page.callouts:
        if not (sec.start_line < c.start_line <= sec.end_line):
            continue
        if c.ctype != "success":
            continue
        first_ln, first_txt = c.first_content_line()
        if first_txt and first_txt.strip().startswith("\U0001F3AF"):
            return True
    for h in page.headings:
        if h.level == 3 and sec.start_line <= h.line <= sec.end_line:
            if re.match(r"^%s\d+\." % re.escape(letter), h.text.strip()):
                return True
    return False


def _classify_lettered_sections(page):
    """Returns (subjects, comparisons, purposes), each a list of
    (heading, letter, rest_title, section)."""
    subjects, comparisons, purposes = [], [], []
    for h in _h2(page):
        m = LETTER_SECTION_RE.match(h.text.strip())
        if not m:
            continue
        letter, rest = m.group(1), m.group(2).strip()
        sec = _section_for_heading(page, h)
        if sec is None:
            continue
        item = (h, letter, rest, sec)
        if _is_comparison_heading(rest):
            comparisons.append(item)
        elif _is_purpose_section(page, sec, letter):
            purposes.append(item)
        else:
            subjects.append(item)
    return subjects, comparisons, purposes


def _legend_heading(page):
    for h in _h2(page):
        if h.text.strip() in LEGEND_TEXTS:
            return h
    return None


# ---------------------------------------------------------------------------
# R031, R206 -- no "0. In short"; the Legend is the one unlettered heading
# ---------------------------------------------------------------------------


def check_r031(page, ctx):
    out = []
    h2 = _h2(page)
    for h in h2:
        if IN_SHORT_HEADING_RE.match(h.text.strip()):
            out.append(
                Finding(
                    "R031",
                    h.line,
                    "drop this '0. In short' heading; a register's legend takes its place.",
                    SOURCES["R031"],
                )
            )
    if h2 and h2[0].text.strip() not in LEGEND_TEXTS:
        out.append(
            Finding(
                "R031",
                h2[0].line,
                "make the page's first '##' heading the Legend ('🏷️ Legend' / hu '🏷️ Jelmagyarázat').",
                SOURCES["R031"],
            )
        )
    return out


def check_r206(page, ctx):
    out = []
    for h in _h2(page):
        text = h.text.strip()
        if text in LEGEND_TEXTS:
            continue
        if not LETTER_SECTION_RE.match(text):
            out.append(
                Finding(
                    "R206",
                    h.line,
                    "letter this '##' heading (e.g. 'A. <Subject>'); only the Legend stays unlettered.",
                    SOURCES["R206"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R201 -- title glyph
# ---------------------------------------------------------------------------


def check_r201(page, ctx):
    out = []
    if page.n == 0:
        return out
    glyph = page.title_glyph
    if glyph is None or _norm_glyph(glyph) != _norm_glyph("\U0001F4D2"):
        out.append(
            Finding(
                "R201",
                1,
                "start the register's title with the fixed glyph '📒', not %r." % (glyph,),
                SOURCES["R201"],
            )
        )
    return out


# ---------------------------------------------------------------------------
# R202, R207 -- the Legend
# ---------------------------------------------------------------------------

_LANG_BADGES = {
    "en": (("VERIFIED", "green"), ("PARTLY", "yellow"), ("TO MEASURE", "red")),
    "hu": (("IGAZOLT", "green"), ("RÉSZBEN", "yellow"), ("MÉRENDŐ", "red")),
}


def _legend_table(page, legend_heading):
    sec = _section_for_heading(page, legend_heading)
    if sec is None:
        return None
    for t in _tables_in_section(page, sec):
        if {c.strip().lower() for c in t.header} in LEGEND_HEADER_SETS:
            return t
    return None


def check_r202(page, ctx):
    out = []
    h2 = _h2(page)
    if not h2:
        return out
    first = h2[0]
    if first.text.strip() not in LEGEND_TEXTS or _norm(first.glyph) != _norm("\U0001F3F7"):
        out.append(
            Finding(
                "R202",
                first.line,
                "make the page's first '##' heading '🏷️ Legend' (or hu '🏷️ Jelmagyarázat').",
                SOURCES["R202"],
            )
        )
        return out
    t = _legend_table(page, first)
    if t is None:
        out.append(
            Finding(
                "R202",
                first.line,
                "add a two-column 'Mark | Meaning' table under the Legend heading.",
                SOURCES["R202"],
            )
        )
        return out
    badge_colors = {}
    for row in t.rows:
        if not row:
            continue
        m = STATUS_BADGE_RE.search(row[0])
        if m:
            badge_colors[m.group(2).strip()] = (m.group(1) or "").lower()
    wanted = _LANG_BADGES.get(ctx.get("lang"), _LANG_BADGES["en"])
    for label, color in wanted:
        if label not in badge_colors:
            out.append(
                Finding(
                    "R202",
                    t.header_line,
                    "add the %r badge (%s) to the Legend table." % (label, color),
                    SOURCES["R202"],
                )
            )
        elif badge_colors[label] != color:
            out.append(
                Finding(
                    "R202",
                    t.header_line,
                    "give the %r badge data-color=%r in the Legend table, not %r."
                    % (label, color, badge_colors[label]),
                    SOURCES["R202"],
                )
            )
    return out


def check_r207(page, ctx):
    out = []
    legend = _legend_heading(page)
    h2 = _h2(page)
    lettered = [h for h in h2 if LETTER_SECTION_RE.match(h.text.strip())]
    if legend and lettered and legend.line > lettered[0].line:
        out.append(
            Finding(
                "R207",
                legend.line,
                "put the Legend section before the first lettered subject section.",
                SOURCES["R207"],
            )
        )
    if not legend:
        return out
    t = _legend_table(page, legend)
    defined = set()
    if t is not None:
        for row in t.rows:
            if not row:
                continue
            m = STATUS_BADGE_RE.search(row[0])
            if m:
                defined.add(m.group(2).strip())
    subjects, _comparisons, _purposes = _classify_lettered_sections(page)
    for (_h, _letter, _rest, s) in subjects:
        for tbl in _tables_in_section(page, s):
            if not _looks_like_fact_table(tbl):
                continue
            state_col = len(tbl.header) - 1
            for ridx, row in enumerate(tbl.rows):
                if state_col >= len(row):
                    continue
                m = STATUS_BADGE_RE.search(row[state_col])
                if not m:
                    continue
                label = m.group(2).strip()
                if label not in defined:
                    out.append(
                        Finding(
                            "R207",
                            tbl.row_lines[ridx],
                            "define the %r state badge in the Legend; it is used here but not defined there."
                            % label,
                            SOURCES["R207"],
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# R203, R106 -- fact table column set and row IDs
# ---------------------------------------------------------------------------


def check_r203(page, ctx):
    out = []
    subjects, _comparisons, _purposes = _classify_lettered_sections(page)
    for (h, letter, _rest, s) in subjects:
        for t in _tables_in_section(page, s):
            if not _looks_like_fact_table(t):
                continue
            norm_header = [c.strip().lower() for c in t.header]
            if norm_header != FACT_HEADER_EN and norm_header != FACT_HEADER_HU:
                out.append(
                    Finding(
                        "R203",
                        t.header_line,
                        "use the fixed fact-table header '# | Fact | Primary source | Confirmation | State' "
                        "(or its hu equivalent), not %r." % (t.header,),
                        SOURCES["R203"],
                    )
                )
            for ridx, row in enumerate(t.rows):
                if not row:
                    continue
                rid = row[0].strip()
                if not re.match(r"^%s\d+$" % re.escape(letter), rid):
                    out.append(
                        Finding(
                            "R203",
                            t.row_lines[ridx],
                            "number this row's ID with the section's own letter (e.g. %r), not %r."
                            % (letter + str(ridx + 1), rid),
                            SOURCES["R203"],
                        )
                    )
    return out


def check_r106(page, ctx):
    out = []
    subjects, _comparisons, _purposes = _classify_lettered_sections(page)
    for (h, letter, _rest, s) in subjects:
        for t in _tables_in_section(page, s):
            if not _looks_like_fact_table(t):
                continue
            for ridx, row in enumerate(t.rows):
                if not row:
                    continue
                rid = row[0].strip()
                if not re.match(r"^%s\d+$" % re.escape(letter), rid):
                    out.append(
                        Finding(
                            "R106",
                            t.row_lines[ridx],
                            "number this row with the subject's own letter (e.g. %r), not %r."
                            % (letter + str(ridx + 1), rid),
                            SOURCES["R106"],
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# R204, R217 -- the Comparison section
# ---------------------------------------------------------------------------


def check_r204(page, ctx):
    out = []
    _subjects, comparisons, _purposes = _classify_lettered_sections(page)
    for (_h, _letter, _rest, s) in comparisons:
        tables = _tables_in_section(page, s)
        if not tables:
            continue
        t = tables[0]
        for cell in t.header[1:]:
            glyph, _rest_txt = split_leading_glyph(cell.strip())
            if glyph is None or _norm(glyph) not in COLOUR_GLYPHS_NORM:
                out.append(
                    Finding(
                        "R204",
                        t.header_line,
                        "lead each subject column's header with its colour glyph (🟠/🟢/🔵/🟣), not %r." % cell,
                        SOURCES["R204"],
                    )
                )
        for ridx, row in enumerate(t.rows):
            for cidx, cell in enumerate(row):
                if cidx == 0:
                    continue
                glyph, _rest_txt = split_leading_glyph(cell.strip())
                if glyph is None or _norm(glyph) not in VERDICT_GLYPHS_NORM:
                    out.append(
                        Finding(
                            "R204",
                            t.row_lines[ridx],
                            "open this comparison cell with a verdict glyph (✅/❌/⚠️/⛔/❓), not %r." % cell,
                            SOURCES["R204"],
                        )
                    )
    return out


def check_r217(page, ctx):
    out = []
    subjects, comparisons, _purposes = _classify_lettered_sections(page)
    if not comparisons or not subjects:
        return out
    last_subject_line = max(h.line for (h, _l, _r, _s) in subjects)
    for (h, _letter, _rest, _s) in comparisons:
        if h.line < last_subject_line:
            out.append(
                Finding(
                    "R217",
                    h.line,
                    "move the Comparison section after every lettered subject section.",
                    SOURCES["R217"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R208 -- one fact table per lettered section, no single-row table
# ---------------------------------------------------------------------------


def check_r208(page, ctx):
    out = []
    subjects, _comparisons, _purposes = _classify_lettered_sections(page)
    for (h, _letter, _rest, s) in subjects:
        tables = [t for t in _tables_in_section(page, s) if _looks_like_fact_table(t)]
        if len(tables) == 0:
            out.append(
                Finding(
                    "R208",
                    h.line,
                    "add exactly one fact table to this lettered section.",
                    SOURCES["R208"],
                )
            )
            continue
        if len(tables) > 1:
            out.append(
                Finding(
                    "R208",
                    tables[1].header_line,
                    "keep exactly one fact table per lettered section; this section has %d." % len(tables),
                    SOURCES["R208"],
                )
            )
        for t in tables:
            if t.data_row_count() == 1:
                out.append(
                    Finding(
                        "R208",
                        t.header_line,
                        "this section's table has only one data row; group it with another subject "
                        "instead (a one-row table is no table).",
                        SOURCES["R208"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R209, R210 -- the Fact cell's bold term
# ---------------------------------------------------------------------------


def check_r209(page, ctx):
    out = []
    subjects, _comparisons, _purposes = _classify_lettered_sections(page)
    for (_h, _letter, _rest, s) in subjects:
        for t in _tables_in_section(page, s):
            if not _looks_like_fact_table(t):
                continue
            col = _fact_col_index(t.header)
            if col is None:
                continue
            for ridx, row in enumerate(t.rows):
                if col >= len(row):
                    continue
                cell = row[col].strip()
                glyph, _rest_txt = split_leading_glyph(cell)
                if glyph is not None and _norm(glyph) == _norm(ARROW):
                    continue  # the ➡️ conclusion row is R210's, not R209's
                bolds = BOLD_RE.findall(cell)
                if len(bolds) > 1:
                    out.append(
                        Finding(
                            "R209",
                            t.row_lines[ridx],
                            "bold only the fact's one key term in this cell; it currently bolds %d spans."
                            % len(bolds),
                            SOURCES["R209"],
                        )
                    )
                    continue
                if re.match(r"^\*\*[^*]+:\*\*", cell):
                    out.append(
                        Finding(
                            "R209",
                            t.row_lines[ridx],
                            "do not open this fact cell with a bold label ('**Label:** ...'); "
                            "the '#' column already identifies the row.",
                            SOURCES["R209"],
                        )
                    )
    return out


def check_r210(page, ctx):
    out = []
    subjects, _comparisons, _purposes = _classify_lettered_sections(page)
    for (_h, _letter, _rest, s) in subjects:
        for t in _tables_in_section(page, s):
            if not _looks_like_fact_table(t):
                continue
            col = _fact_col_index(t.header)
            if col is None:
                continue
            for ridx, row in enumerate(t.rows):
                if col >= len(row):
                    continue
                cell = row[col].strip()
                glyph, rest_txt = split_leading_glyph(cell)
                if glyph is None or _norm(glyph) != _norm(ARROW):
                    continue
                if not re.match(r"^\*\*[^*]+:\*\*", rest_txt):
                    out.append(
                        Finding(
                            "R210",
                            t.row_lines[ridx],
                            "start this ➡️ conclusion row's fact cell with a bold label ending ':'.",
                            SOURCES["R210"],
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# R211 -- no Sources section on a register
# ---------------------------------------------------------------------------


def check_r211(page, ctx):
    out = []
    for h in page.headings:
        text = h.text.strip()
        m = re.match(r"^(?:\d+|[A-Z])\.\s*(.*)$", text)
        subject = m.group(1).strip() if m else text
        if subject in ("Sources", "Források"):
            out.append(
                Finding(
                    "R211",
                    h.line,
                    "remove this Sources section; a register carries each fact's source in its own row instead.",
                    SOURCES["R211"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R213, R214 -- Confirmation column
# ---------------------------------------------------------------------------


def check_r213(page, ctx):
    out = []
    subjects, _comparisons, _purposes = _classify_lettered_sections(page)
    for (_h, _letter, _rest, s) in subjects:
        for t in _tables_in_section(page, s):
            if not _looks_like_fact_table(t):
                continue
            conf_col = _conf_col_index(t.header)
            if conf_col is None:
                continue
            state_col = len(t.header) - 1
            for ridx, row in enumerate(t.rows):
                if conf_col >= len(row) or state_col >= len(row):
                    continue
                conf = row[conf_col].strip()
                if conf in ("", "–", "-"):
                    m = STATUS_BADGE_RE.search(row[state_col])
                    label = m.group(2).strip() if m else None
                    if label in ("VERIFIED", "IGAZOLT"):
                        out.append(
                            Finding(
                                "R213",
                                t.row_lines[ridx],
                                "a fact with only its primary source (Confirmation '–') must be "
                                "PARTLY, not VERIFIED.",
                                SOURCES["R213"],
                            )
                        )
    return out


def check_r214(page, ctx):
    out = []
    subjects, _comparisons, _purposes = _classify_lettered_sections(page)
    for (_h, _letter, _rest, s) in subjects:
        for t in _tables_in_section(page, s):
            if not _looks_like_fact_table(t):
                continue
            if _conf_col_index(t.header) is None:
                out.append(
                    Finding(
                        "R214",
                        t.header_line,
                        "keep the Confirmation column in this fact table even where every cell would be '–'.",
                        SOURCES["R214"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R215 -- an own measurement is a source too
# ---------------------------------------------------------------------------

_FLASK = "\U0001F9EA"  # 🧪


def check_r215(page, ctx):
    out = []
    subjects, _comparisons, _purposes = _classify_lettered_sections(page)
    for (_h, _letter, _rest, s) in subjects:
        for t in _tables_in_section(page, s):
            if not _looks_like_fact_table(t):
                continue
            cols = [
                c
                for c in (_primary_col_index(t.header), _conf_col_index(t.header))
                if c is not None
            ]
            for ridx, row in enumerate(t.rows):
                for col in cols:
                    if col >= len(row):
                        continue
                    cell = row[col].strip()
                    if _FLASK not in cell:
                        continue
                    if not cell.startswith(_FLASK):
                        out.append(
                            Finding(
                                "R215",
                                t.row_lines[ridx],
                                "start this own-measurement citation with '🧪' instead of burying "
                                "the glyph mid-cell.",
                                SOURCES["R215"],
                            )
                        )
                        continue
                    rest_txt = cell[len(_FLASK):].strip()
                    if len(rest_txt) < 3:
                        out.append(
                            Finding(
                                "R215",
                                t.row_lines[ridx],
                                "state what ran and its version after the '🧪' in this cell.",
                                SOURCES["R215"],
                            )
                        )
    return out


# ---------------------------------------------------------------------------
# R218 -- subject heading glyph: colour glyph vs topic icon
# ---------------------------------------------------------------------------


def check_r218(page, ctx):
    out = []
    subjects, comparisons, _purposes = _classify_lettered_sections(page)
    has_comparison = bool(comparisons)
    for (h, _letter, _rest, _s) in subjects:
        g = _norm(h.glyph) if h.glyph else None
        if has_comparison:
            if g not in COLOUR_GLYPHS_NORM:
                out.append(
                    Finding(
                        "R218",
                        h.line,
                        "use one of the colour glyphs 🟠 🟢 🔵 🟣 for this subject heading; "
                        "the page has a Comparison section.",
                        SOURCES["R218"],
                    )
                )
        else:
            if g in COLOUR_GLYPHS_NORM:
                out.append(
                    Finding(
                        "R218",
                        h.line,
                        "use a topic icon for this subject heading, not a colour glyph; "
                        "the page has no Comparison section.",
                        SOURCES["R218"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R205 -- D1/D2 subsections use their named table/collapsible forms (M part
# only; the Q part -- whether section D or a part of it exists at all --
# needs the request text and is out of this unit's scope).
# ---------------------------------------------------------------------------


def check_r205(page, ctx):
    out = []
    _subjects, _comparisons, purposes = _classify_lettered_sections(page)
    for (_h, letter, _rest, s) in purposes:
        h3s = [
            hh
            for hh in page.headings
            if hh.level == 3 and s.start_line <= hh.line <= s.end_line
        ]
        for h3 in h3s:
            m = re.match(r"^%s(\d+)\." % re.escape(letter), h3.text.strip())
            if not m:
                continue
            num = m.group(1)
            next_lines = [
                hh.line for hh in page.headings if hh.line > h3.line and hh.line <= s.end_line
            ]
            end = (min(next_lines) - 1) if next_lines else s.end_line
            if num == "1":
                tables = [t for t in page.tables if h3.line <= t.header_line <= end]
                if not tables:
                    out.append(
                        Finding(
                            "R205",
                            h3.line,
                            "add a table under this principles subsection ('# | ... | Sources | ...').",
                            SOURCES["R205"],
                        )
                    )
                    continue
                lowered = [c.strip().lower() for c in tables[0].header]
                if "sources" not in lowered and "források" not in lowered:
                    out.append(
                        Finding(
                            "R205",
                            tables[0].header_line,
                            "name one of this table's columns 'Sources' (or hu 'Források').",
                            SOURCES["R205"],
                        )
                    )
            elif num == "2":
                details = [d for d in page.details_blocks if h3.line <= d.start_line <= end]
                if not details:
                    out.append(
                        Finding(
                            "R205",
                            h3.line,
                            "wrap this reading-list subsection's content in a collapsible ('<details>').",
                            SOURCES["R205"],
                        )
                    )
                    continue
                summary = details[0].summary_text or ""
                if "(expandable)" not in summary and "(kinyitható)" not in summary:
                    out.append(
                        Finding(
                            "R205",
                            details[0].summary_line or h3.line,
                            "end this reading-list collapsible's summary with '(expandable)' "
                            "(or hu '(kinyitható)').",
                            SOURCES["R205"],
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# RULES / NOT_CHECKED
# ---------------------------------------------------------------------------

RULES = [
    Rule("R031", SOURCES["R031"], check_r031, kinds=REGISTER_KIND),
    Rule("R106", SOURCES["R106"], check_r106, kinds=REGISTER_KIND),
    Rule("R201", SOURCES["R201"], check_r201, kinds=REGISTER_KIND),
    Rule("R202", SOURCES["R202"], check_r202, kinds=REGISTER_KIND),
    Rule("R203", SOURCES["R203"], check_r203, kinds=REGISTER_KIND),
    Rule("R204", SOURCES["R204"], check_r204, kinds=REGISTER_KIND),
    Rule("R205", SOURCES["R205"], check_r205, kinds=REGISTER_KIND),
    Rule("R206", SOURCES["R206"], check_r206, kinds=REGISTER_KIND),
    Rule("R207", SOURCES["R207"], check_r207, kinds=REGISTER_KIND),
    Rule("R208", SOURCES["R208"], check_r208, kinds=REGISTER_KIND),
    Rule("R209", SOURCES["R209"], check_r209, kinds=REGISTER_KIND),
    Rule("R210", SOURCES["R210"], check_r210, kinds=REGISTER_KIND),
    Rule("R211", SOURCES["R211"], check_r211, kinds=REGISTER_KIND),
    Rule("R213", SOURCES["R213"], check_r213, kinds=REGISTER_KIND),
    Rule("R214", SOURCES["R214"], check_r214, kinds=REGISTER_KIND),
    Rule("R215", SOURCES["R215"], check_r215, kinds=REGISTER_KIND),
    Rule("R217", SOURCES["R217"], check_r217, kinds=REGISTER_KIND),
    Rule("R218", SOURCES["R218"], check_r218, kinds=REGISTER_KIND),
]

NOT_CHECKED = []
