"""R139, R314-R322, R324-R326, R328-R331 and R333: the fact register.

A register (`--kind register`) follows `skeleton-register.md`: a legend, one
lettered section per subject with one fact table each, an optional
comparison, and an optional section on what the facts are for (its request
callout, the D1 principles, the D2 reading list). Every rule here applies to
a register only.

The words, columns and state labels of a language come from `checks/labels.py`
(the register templates and `design.md`), never from this file; the glyphs,
the tone names and the ID shapes below are the ones the cited skill lines
print, each named with its line. Only the page language's legend, comparison,
fact, principles and reading-list words are accepted by R316, R317, R318, R320
and R321; the rules that look for a column by name (R325, R326, R328, R329,
R330) find it under either language's name, because the language of a heading
or a column is R178's and R179's to police.

The unchecked parts (`NOT_CHECKED`): which labels the legend lists (R316,
OQ-21) and the version of an own measurement (R329, the skill gives no
format). The rows R323 and R332 have no rule, and the Q parts of R314, R319
and R333 stay with the request (`reuse-map.md`, "Q parts").
"""

import re

import mdx_page
from check_page import BOLD_RE, LINK_RE, Finding, Rule, split_leading_glyph
from checks.labels import columns, heading, state_labels

SOURCES = {
    "R139": "design.md:140",
    "R314": "skeleton-register.md:5",
    "R315": "skeleton-register.md:9",
    "R316": "skeleton-register.md:19-25",
    "R317": "skeleton-register.md:29-35",
    "R318": "skeleton-register.md:43-47",
    "R319": "skeleton-register.md:51-57",
    "R320": "skeleton-register.md:59-63",
    "R321": "skeleton-register.md:65-75",
    "R322": "skeleton-register.md:80",
    "R324": "skeleton-register.md:82",
    "R325": "skeleton-register.md:83",
    "R326": "skeleton-register.md:84",
    "R328": "skeleton-register.md:84",
    "R329": "skeleton-register.md:85",
    "R330": "skeleton-register.md:86",
    "R331": "skeleton-register.md:87",
    "R333": "skeleton-register.md:89",
}

NOT_CHECKED = [
    (
        "R316",
        "which state labels the legend lists is not checked (OQ-21): "
        "skeleton-register.md:22-24 lists three, :82 says it defines each label a "
        "fact uses (R324 reads that); only the heading, the columns and that every "
        "Mark cell is a state label are checked",
    ),
    (
        "R329",
        "the version of an own measurement is not checked: the skill gives no "
        "format for it (skeleton-register.md:32 says only 'which version'); only "
        "the leading flask and the text after it are checked",
    ),
]

# ---------------------------------------------------------------------------
# What the skill lines print
# ---------------------------------------------------------------------------

_VS16 = "️"
_TITLE = "\U0001F4D2"  # skeleton-register.md:9, :15
_LEGEND = "\U0001F3F7"  # skeleton-register.md:19
_COMPARE = "⚖"  # skeleton-register.md:43
_SQUARES = ("\U0001F7E7", "\U0001F7E9", "\U0001F7E6", "\U0001F7EA")  # :87 orange green blue purple
_GOAL = "\U0001F3AF"  # skeleton-register.md:55
_WARN = "⚠"  # skeleton-register.md:46, :73
_ARROW = "➡"  # skeleton-register.md:34
_FLASK = "\U0001F9EA"  # skeleton-register.md:32
_METHOD = "\U0001F4AC"  # skeleton-register.md:89
_GREEN = "\U0001F7E2"  # the 🟢 states of design.md:218
_YELLOW = "\U0001F7E1"  # the 🟡 state of design.md:218
_DASH = "–"  # the empty Confirmation cell, skeleton-register.md:33
_OPEN_QUOTE = "„"  # the Hungarian quote pair, skeleton-register.hu.md:22
_CLOSE_QUOTE = "”"

_TONE_SUCCESS = "success"  # skeleton-register.md:53
_TONE_WARNING = "warning"  # skeleton-register.md:71

# Column positions in the fact table (skeleton-register.md:31).
_COL_FACT, _COL_PRIMARY, _COL_CONFIRM, _COL_STATE = 1, 2, 3, 4

_LETTERED_RE = re.compile(r"^([A-Z])\.\s+(.*)$")
_ID_RE = re.compile(r"\b[A-Z]\d+\b")
_PRINCIPLE_ID_RE = re.compile(r"^P\d+$")  # skeleton-register.md:62
_BOLD_LEAD_RE = re.compile(r"^\*\*[^*]+\*\*")
_QUOTE_RE = re.compile(
    r'^\s*\(\s*(?:"[^"]*"|%s[^%s]*%s)\s*\)' % (_OPEN_QUOTE, _CLOSE_QUOTE, _CLOSE_QUOTE)
)
_IN_SHORT_RE = re.compile(r"^0\.(?:\s|$)")  # design.md:129, "0. In short"


def _same(glyph, wanted):
    return glyph is not None and glyph.replace(_VS16, "") == wanted


def _is_square(glyph):
    return glyph is not None and glyph.replace(_VS16, "") in _SQUARES


def _finding(rule_id, line, message):
    return Finding(rule_id, line, message, SOURCES[rule_id])


def _lead_glyph(cell):
    return split_leading_glyph(cell.strip())[0]


def _cell(cells, index):
    if index is None or index < 0 or index >= len(cells):
        return None
    return cells[index]


def _column(table, index):
    """The position of the fact-table column `index` in `table`, under either
    language's name for it, or None."""
    names = (columns("register-facts", "en")[index], columns("register-facts", "hu")[index])
    for position, name in enumerate(table.header):
        if name.strip() in names:
            return position
    return None


def _rows(table):
    """(cells, line) of every non-empty data row."""
    out = []
    for i, cells in enumerate(table.rows):
        if not cells:
            continue
        line = table.row_lines[i] if i < len(table.row_lines) else table.header_line
        out.append((cells, line))
    return out


def _is_link(cell):
    return LINK_RE.match(cell.strip()) is not None


def _is_dash(cell):
    return cell.strip() == _DASH


# ---------------------------------------------------------------------------
# The register's sections
# ---------------------------------------------------------------------------


class _Sec(object):
    def __init__(self, section, letter, rest):
        self.heading = section.heading
        self.start = section.start_line
        self.end = section.end_line
        self.letter = letter
        self.rest = rest
        self.kind = "other"  # legend, comparison, purpose, subject, other
        self.tables = []
        self.callouts = []
        self.h3s = []


def _model(page, lang):
    cached = getattr(page, "_register_model", None)
    if cached is not None and cached[0] == lang:
        return cached[1]
    legend_word = heading("legend", lang)
    compare_words = (heading("comparison", "en"), heading("comparison", "hu"))
    secs = []
    for section in page.sections():
        text = section.heading.text.strip()
        match = _LETTERED_RE.match(text)
        letter = match.group(1) if match else None
        rest = match.group(2).strip() if match else text
        sec = _Sec(section, letter, rest)
        sec.tables = [t for t in page.tables if sec.start <= t.header_line <= sec.end]
        sec.callouts = [c for c in page.callouts if sec.start <= c.start_line <= sec.end]
        sec.h3s = [h for h in page.headings if h.level == 3 and sec.start <= h.line <= sec.end]
        glyph = section.heading.glyph
        if letter is None and (_same(glyph, _LEGEND) or text == legend_word):
            sec.kind = "legend"
        elif _same(glyph, _COMPARE) or rest in compare_words:
            sec.kind = "comparison"
        elif letter is not None and _is_purpose(sec):
            sec.kind = "purpose"
        elif letter is not None:
            sec.kind = "subject"
        secs.append(sec)
    page._register_model = (lang, secs)
    return secs


def _is_purpose(sec):
    """A lettered section that holds `<L>1.` / `<L>2.` subsections, or a
    request callout (`success` or led by the goal glyph)."""
    own = re.compile(r"^%s\d+\." % re.escape(sec.letter))
    if any(own.match(h.text.strip()) for h in sec.h3s):
        return True
    for callout in sec.callouts:
        _ln, text = callout.first_content_line()
        if callout.ctype == _TONE_SUCCESS or (text is not None and _same(_lead_glyph(text), _GOAL)):
            return True
    return False


def _of_kind(model, kind):
    return [s for s in model if s.kind == kind]


def _legend(model):
    found = _of_kind(model, "legend")
    return found[0] if found else None


def _legend_table(model):
    sec = _legend(model)
    return sec.tables[0] if sec is not None and sec.tables else None


def _subsection(page, sec, h3):
    """(start, end) lines of the `###` subsection `h3` of `sec`."""
    later = [h.line for h in page.headings if h.line > h3.line and h.line <= sec.end]
    return h3.line, (min(later) - 1 if later else sec.end)


def _subsection_of(page, sec, number):
    """(start, end) of the subsection `<L><number>.` of the purpose section
    `sec`, or None."""
    own = re.compile(r"^%s%d\." % (re.escape(sec.letter), number))
    for h3 in sec.h3s:
        if own.match(h3.text.strip()):
            return _subsection(page, sec, h3), h3
    return None


def _tables_between(page, start, end):
    return [t for t in page.tables if start <= t.header_line <= end]


# ---------------------------------------------------------------------------
# R139, R325: the subject tables' row IDs and shape
# ---------------------------------------------------------------------------


def check_r139(page, ctx):
    out = []
    for sec in _of_kind(_model(page, ctx["lang"]), "subject"):
        if not sec.tables:
            continue
        for i, (cells, line) in enumerate(_rows(sec.tables[0])):
            expected = "%s%d" % (sec.letter, i + 1)
            if cells[0].strip().strip("`").strip() != expected:
                out.append(
                    _finding(
                        "R139",
                        line,
                        "number this row %s, the subject's letter and the row's place (found %r)."
                        % (expected, cells[0].strip()),
                    )
                )
    return out


def check_r325(page, ctx):
    out = []
    for sec in _of_kind(_model(page, ctx["lang"]), "subject"):
        if not sec.tables:
            out.append(
                _finding("R325", sec.heading.line, "put one table under this subject heading (the fact table).")
            )
            continue
        for extra in sec.tables[1:]:
            out.append(
                _finding(
                    "R325",
                    extra.header_line,
                    "keep one table per subject section: move these facts into the section's first table.",
                )
            )
        table = sec.tables[0]
        if _column(table, _COL_PRIMARY) is None or _column(table, _COL_CONFIRM) is None:
            out.append(
                _finding(
                    "R325",
                    table.header_line,
                    "give the primary source and the confirmation their own columns.",
                )
            )
        pattern = re.compile(r"^%s\d+$" % re.escape(sec.letter))
        for cells, line in _rows(table):
            if not pattern.match(cells[0].strip().strip("`").strip()):
                out.append(
                    _finding(
                        "R325",
                        line,
                        "start this row's ID with the subject's letter %s (found %r)."
                        % (sec.letter, cells[0].strip()),
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R314, R322: the order and the lettering of the sections
# ---------------------------------------------------------------------------

_RANK = {"subject": 1, "comparison": 2, "purpose": 3}


def check_r314(page, ctx):
    out = []
    model = _model(page, ctx["lang"])
    legend = _legend(model)
    lettered = [s for s in model if s.letter is not None]
    if legend is not None and any(s.start < legend.start for s in lettered):
        out.append(
            _finding("R314", legend.heading.line, "put the legend section before every lettered section.")
        )
    for i, sec in enumerate(lettered):
        if i < 26:
            expected = chr(ord("A") + i)
            if sec.letter != expected:
                out.append(
                    _finding(
                        "R314",
                        sec.heading.line,
                        "letter the sections in order from A: this one is %s, not %s." % (expected, sec.letter),
                    )
                )
    highest = 0
    for sec in model:
        rank = _RANK.get(sec.kind)
        if rank is None or sec.letter is None:
            continue
        if rank < highest:
            out.append(
                _finding(
                    "R314",
                    sec.heading.line,
                    "order the sections: subjects, then the comparison, then what the facts are for.",
                )
            )
        highest = max(highest, rank)
    return out


def _is_in_short(sec):
    text = sec.heading.text.strip()
    if _IN_SHORT_RE.match(text):
        return True
    bare = re.sub(r"^0\.\s*", "", text)
    return bare in (heading("in-short", "en"), heading("in-short", "hu"))


def check_r322(page, ctx):
    out = []
    model = _model(page, ctx["lang"])
    first_legend = _legend(model)
    for sec in model:
        if _is_in_short(sec):
            out.append(
                _finding(
                    "R322",
                    sec.heading.line,
                    "drop this in-short section: a register's legend takes its place.",
                )
            )
        elif sec.letter is None and sec is not first_legend:
            out.append(
                _finding(
                    "R322",
                    sec.heading.line,
                    "letter this section (A., B., ...): only the legend stays unlettered.",
                )
            )
    return out


# ---------------------------------------------------------------------------
# R315: the title
# ---------------------------------------------------------------------------


def check_r315(page, ctx):
    if page.n == 0:
        return []
    if _same(page.title_glyph, _TITLE):
        return []
    return [
        _finding(
            "R315",
            page.title_line_no or 1,
            "open the title with the register's glyph, with nothing before it (%s <subject>)." % _TITLE,
        )
    ]


# ---------------------------------------------------------------------------
# R316, R324: the legend
# ---------------------------------------------------------------------------


def check_r316(page, ctx):
    lang = ctx["lang"]
    model = _model(page, lang)
    if not model:
        if page.n == 0:
            return []
        return [_finding("R316", page.title_line_no or 1, "add the legend as the first '##' section.")]
    first = model[0]
    word = heading("legend", lang)
    if first.kind != "legend":
        return [
            _finding(
                "R316",
                first.heading.line,
                "make the first '##' heading the legend: '%s %s'." % (_LEGEND, word),
            )
        ]
    out = []
    if not _same(first.heading.glyph, _LEGEND) or first.heading.text.strip() != word:
        out.append(
            _finding(
                "R316",
                first.heading.line,
                "head the legend '%s %s'." % (_LEGEND, word),
            )
        )
    if not first.tables:
        out.append(
            _finding("R316", first.heading.line, "add the legend table under this heading.")
        )
        return out
    table = first.tables[0]
    expected = columns("legend", lang)
    if [c.strip() for c in table.header] != expected:
        out.append(
            _finding(
                "R316",
                table.header_line,
                "give the legend table the columns %s." % " | ".join(expected),
            )
        )
    labels = state_labels(lang)
    for cells, line in _rows(table):
        if cells[0].strip() not in labels:
            out.append(
                _finding(
                    "R316",
                    line,
                    "use a state label from the label set in the Mark cell (found %r)." % cells[0].strip(),
                )
            )
    return out


def _state_label(cell, lang):
    """The longest state label of `lang` the cell opens with, or None."""
    text = cell.strip()
    found = [s for s in state_labels(lang) if text.startswith(s)]
    return max(found, key=len) if found else None


def check_r324(page, ctx):
    lang = ctx["lang"]
    out = []
    model = _model(page, lang)
    legend = _legend(model)
    subjects = _of_kind(model, "subject")
    if legend is not None and subjects and legend.start > min(s.start for s in subjects):
        out.append(
            _finding(
                "R324",
                legend.heading.line,
                "put the legend before the first subject section, so it comes before the first fact.",
            )
        )
    table = _legend_table(model)
    if table is None:
        return out
    defined = set(cells[0].strip().strip("`").strip() for cells, _line in _rows(table))
    for sec in subjects:
        for fact_table in sec.tables:
            state = _column(fact_table, _COL_STATE)
            if state is None:
                continue
            for cells, line in _rows(fact_table):
                cell = _cell(cells, state)
                label = _state_label(cell, lang) if cell is not None else None
                if label is not None and label not in defined:
                    out.append(
                        _finding(
                            "R324",
                            line,
                            "define the state label %r in the legend: this fact uses it." % label,
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# R317, R326, R328, R329, R330: the fact tables
# ---------------------------------------------------------------------------


def _has_confirmation_quote(cell):
    match = LINK_RE.search(cell)
    return match is not None and _QUOTE_RE.match(cell[match.end() :]) is not None


def check_r317(page, ctx):
    lang = ctx["lang"]
    out = []
    for sec in _of_kind(_model(page, lang), "subject"):
        if sec.heading.glyph is None:
            out.append(
                _finding(
                    "R317",
                    sec.heading.line,
                    "open this subject heading with its glyph: '## <glyph> %s. <subject>'." % sec.letter,
                )
            )
        if not sec.tables:
            continue
        table = sec.tables[0]
        expected = columns("register-facts", lang)
        if [c.strip() for c in table.header] != expected:
            out.append(
                _finding(
                    "R317",
                    table.header_line,
                    "give the fact table the columns %s." % " | ".join(expected),
                )
            )
        fact = _column(table, _COL_FACT)
        primary = _column(table, _COL_PRIMARY)
        confirm = _column(table, _COL_CONFIRM)
        for cells, line in _rows(table):
            fact_cell = _cell(cells, fact)
            if fact_cell is not None and len(BOLD_RE.findall(fact_cell)) != 1:
                out.append(
                    _finding("R317", line, "bold exactly one span in the Fact cell: its key term.")
                )
            if fact_cell is not None and _same(_lead_glyph(fact_cell), _ARROW):
                continue
            source = _cell(cells, primary)
            if source is not None and not (_is_link(source) or source.strip().startswith(_FLASK)):
                out.append(
                    _finding(
                        "R317",
                        line,
                        "make the Primary source cell a link, or open it with %s and the own measurement." % _FLASK,
                    )
                )
            confirmation = _cell(cells, confirm)
            if (
                confirmation is not None
                and not _is_dash(confirmation)
                and not _has_confirmation_quote(confirmation)
            ):
                out.append(
                    _finding(
                        "R317",
                        line,
                        "make the Confirmation cell a link followed by the quoted line in parentheses, or %s."
                        % _DASH,
                    )
                )
    return out


def _verified_label(lang):
    return [s for s in state_labels(lang) if s.startswith(_GREEN)][-1]


def _partly_label(lang):
    return [s for s in state_labels(lang) if s.startswith(_YELLOW)][0]


def check_r326(page, ctx):
    lang = ctx["lang"]
    out = []
    verified = _verified_label(lang)
    partly = _partly_label(lang)
    for sec in _of_kind(_model(page, lang), "subject"):
        for table in sec.tables:
            confirm = _column(table, _COL_CONFIRM)
            state = _column(table, _COL_STATE)
            if confirm is None or state is None:
                continue
            for cells, line in _rows(table):
                confirmation = _cell(cells, confirm)
                state_cell = _cell(cells, state)
                if confirmation is None or state_cell is None:
                    continue
                if not state_cell.strip().startswith(verified):
                    continue
                if _is_dash(confirmation):
                    out.append(
                        _finding(
                            "R326",
                            line,
                            "a fact with only its primary source is %s, not %s." % (partly, verified),
                        )
                    )
                elif LINK_RE.search(confirmation) is None:
                    out.append(
                        _finding(
                            "R326",
                            line,
                            "a %s fact needs a link in its Confirmation cell; else mark it %s."
                            % (verified, partly),
                        )
                    )
    return out


def check_r328(page, ctx):
    out = []
    for sec in _of_kind(_model(page, ctx["lang"]), "subject"):
        for table in sec.tables:
            if _column(table, _COL_CONFIRM) is None:
                out.append(
                    _finding(
                        "R328",
                        table.header_line,
                        "keep the Confirmation column, even where every cell in it is %s." % _DASH,
                    )
                )
    return out


def check_r329(page, ctx):
    out = []
    for sec in _of_kind(_model(page, ctx["lang"]), "subject"):
        for table in sec.tables:
            positions = [
                p
                for p in (_column(table, _COL_PRIMARY), _column(table, _COL_CONFIRM))
                if p is not None
            ]
            for cells, line in _rows(table):
                for position in positions:
                    cell = _cell(cells, position)
                    if cell is None or _FLASK not in cell:
                        continue
                    text = cell.strip()
                    if not text.startswith(_FLASK):
                        out.append(
                            _finding(
                                "R329",
                                line,
                                "open the own-measurement source with %s instead of putting it mid-cell." % _FLASK,
                            )
                        )
                    elif not text[len(_FLASK) :].strip():
                        out.append(
                            _finding(
                                "R329",
                                line,
                                "say what ran after the %s in this cell." % _FLASK,
                            )
                        )
    return out


def check_r330(page, ctx):
    out = []
    subjects = _of_kind(_model(page, ctx["lang"]), "subject")
    ids = set()
    for sec in subjects:
        for table in sec.tables:
            for cells, _line in _rows(table):
                ids.add(cells[0].strip().strip("`").strip())
    for sec in subjects:
        for table in sec.tables:
            fact = _column(table, _COL_FACT)
            primary = _column(table, _COL_PRIMARY)
            for cells, line in _rows(table):
                fact_cell = _cell(cells, fact)
                if fact_cell is None or not _same(_lead_glyph(fact_cell), _ARROW):
                    continue
                source = _cell(cells, primary)
                cited = _ID_RE.findall(source) if source is not None else []
                if not any(i in ids for i in cited):
                    out.append(
                        _finding(
                            "R330",
                            line,
                            "cite in the Primary source cell the IDs of the rows this conclusion rests on (A1 + A2).",
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# R318, R331: the comparison
# ---------------------------------------------------------------------------


def check_r318(page, ctx):
    lang = ctx["lang"]
    out = []
    word = heading("comparison", lang)
    for sec in _of_kind(_model(page, lang), "comparison"):
        if not _same(sec.heading.glyph, _COMPARE) or sec.rest != word:
            out.append(
                _finding(
                    "R318",
                    sec.heading.line,
                    "head the comparison '%s <letter>. %s'." % (_COMPARE, word),
                )
            )
        if not sec.tables:
            continue
        for cells, line in _rows(sec.tables[0]):
            for cell in cells[1:]:
                if _same(_lead_glyph(cell), _WARN) and not _ID_RE.search(cell):
                    out.append(
                        _finding(
                            "R318",
                            line,
                            "cite the fact ID of the limit in this warning cell (for example B1).",
                        )
                    )
    return out


def check_r331(page, ctx):
    out = []
    model = _model(page, ctx["lang"])
    subjects = _of_kind(model, "subject")
    comparisons = _of_kind(model, "comparison")
    if not comparisons:
        for sec in subjects:
            if _is_square(sec.heading.glyph):
                out.append(
                    _finding(
                        "R331",
                        sec.heading.line,
                        "give this subject a topic glyph: the register has no comparison, so no colour square.",
                    )
                )
        return out
    for sec in subjects:
        if not _is_square(sec.heading.glyph):
            out.append(
                _finding(
                    "R331",
                    sec.heading.line,
                    "open this subject heading with its colour square (%s): the register has a comparison."
                    % " ".join(_SQUARES),
                )
            )
    if subjects:
        last_subject = max(s.start for s in subjects)
        for sec in comparisons:
            if sec.start < last_subject:
                out.append(
                    _finding(
                        "R331",
                        sec.heading.line,
                        "move the comparison after every subject section.",
                    )
                )
    for sec in comparisons:
        if not sec.tables:
            continue
        table = sec.tables[0]
        for i, cell in enumerate(table.header[1:]):
            glyph = _lead_glyph(cell)
            if not _is_square(glyph):
                out.append(
                    _finding(
                        "R331",
                        table.header_line,
                        "open this subject header cell with its colour square (%s)." % " ".join(_SQUARES),
                    )
                )
            elif i < len(subjects) and _is_square(subjects[i].heading.glyph):
                if glyph.replace(_VS16, "") != subjects[i].heading.glyph.replace(_VS16, ""):
                    out.append(
                        _finding(
                            "R331",
                            table.header_line,
                            "use the colour square of subject %s's heading in its header cell."
                            % subjects[i].letter,
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# R319, R320, R321: what the facts are for
# ---------------------------------------------------------------------------


def _callout_findings(rule_id, callout, tone, glyph, what):
    out = []
    if callout.ctype != tone:
        out.append(
            _finding(rule_id, callout.start_line, 'give %s the tone="%s".' % (what, tone))
        )
    line, text = callout.first_content_line()
    if text is None or not _same(_lead_glyph(text), glyph):
        out.append(
            _finding(rule_id, line if line is not None else callout.start_line, "open %s with %s." % (what, glyph))
        )
    return out


def check_r319(page, ctx):
    out = []
    for sec in _of_kind(_model(page, ctx["lang"]), "purpose"):
        first_h3 = min([h.line for h in sec.h3s]) if sec.h3s else sec.end + 1
        for callout in sec.callouts:
            if callout.start_line < first_h3:
                out.extend(
                    _callout_findings("R319", callout, _TONE_SUCCESS, _GOAL, "the request callout")
                )
    return out


def check_r320(page, ctx):
    lang = ctx["lang"]
    out = []
    sources_column = columns("principles", lang)
    for sec in _of_kind(_model(page, lang), "purpose"):
        found = _subsection_of(page, sec, 1)
        if found is None:
            continue
        (start, end), h3 = found
        tables = _tables_between(page, start, end)
        if not tables:
            out.append(
                _finding("R320", h3.line, "add the principles table under this heading.")
            )
            continue
        table = tables[0]
        header = [c.strip() for c in table.header]
        if len(header) != len(sources_column):
            out.append(
                _finding(
                    "R320",
                    table.header_line,
                    "give the principles table %d columns." % len(sources_column),
                )
            )
        elif header[2] != sources_column[2]:
            out.append(
                _finding(
                    "R320",
                    table.header_line,
                    "name the third column %r." % sources_column[2],
                )
            )
        for cells, line in _rows(table):
            if not _PRINCIPLE_ID_RE.match(cells[0].strip().strip("`").strip()):
                out.append(
                    _finding("R320", line, "give this row a principle ID (P1, P2, ...), not %r." % cells[0].strip())
                )
            principle = _cell(cells, 1)
            if principle is None:
                continue
            glyph, rest = split_leading_glyph(principle.strip())
            if glyph is None or not _BOLD_LEAD_RE.match(rest):
                out.append(
                    _finding(
                        "R320",
                        line,
                        "open the principle with a glyph and its one line in bold.",
                    )
                )
    return out


def check_r321(page, ctx):
    lang = ctx["lang"]
    out = []
    reading = columns("reading", lang)
    for sec in _of_kind(_model(page, lang), "purpose"):
        found = _subsection_of(page, sec, 2)
        if found is None:
            continue
        (start, end), h3 = found
        tables = _tables_between(page, start, end)
        if not tables:
            out.append(_finding("R321", h3.line, "add the reading-list table under this heading."))
        else:
            table = tables[0]
            header = [c.strip() for c in table.header]
            if len(header) != len(reading):
                out.append(
                    _finding(
                        "R321",
                        table.header_line,
                        "give the reading-list table %d columns." % len(reading),
                    )
                )
            elif header[:2] != reading[:2]:
                out.append(
                    _finding(
                        "R321",
                        table.header_line,
                        "name the first two columns %r and %r." % (reading[0], reading[1]),
                    )
                )
            for cells, line in _rows(table):
                if not _is_link(cells[0]):
                    out.append(_finding("R321", line, "make the Source cell a link."))
        for callout in sec.callouts:
            if start <= callout.start_line <= end:
                out.extend(
                    _callout_findings("R321", callout, _TONE_WARNING, _WARN, "the caveat callout")
                )
    return out


# ---------------------------------------------------------------------------
# R333: the method callout
# ---------------------------------------------------------------------------


def _is_blank_run(node):
    return isinstance(node, mdx_page.MarkdownRun) and all(t.strip() == "" for (_, t) in node.lines)


def check_r333(page, ctx):
    out = []
    if page.doc is None:
        return out
    table = _legend_table(_model(page, ctx["lang"]))
    nodes = page.doc.nodes
    for callout in page.callouts:
        _ln, text = callout.first_content_line()
        if text is None or not _same(_lead_glyph(text), _METHOD):
            continue
        follows = False
        for i, node in enumerate(nodes):
            if isinstance(node, mdx_page.Component) and node.name == "Callout" and node.line == callout.start_line:
                j = i - 1
                while j >= 0 and _is_blank_run(nodes[j]):
                    j -= 1
                previous = nodes[j] if j >= 0 else None
                follows = (
                    table is not None
                    and isinstance(previous, mdx_page.Component)
                    and previous.name == "Table"
                    and previous.line == table.header_line
                )
                break
        if not follows:
            out.append(
                _finding("R333", callout.start_line, "put the method callout directly after the legend table.")
            )
    return out


_KIND = ["register"]

RULES = [
    Rule("R139", SOURCES["R139"], check_r139, kinds=list(_KIND)),
    Rule("R314", SOURCES["R314"], check_r314, kinds=list(_KIND)),
    Rule("R315", SOURCES["R315"], check_r315, kinds=list(_KIND)),
    Rule("R316", SOURCES["R316"], check_r316, kinds=list(_KIND)),
    Rule("R317", SOURCES["R317"], check_r317, kinds=list(_KIND)),
    Rule("R318", SOURCES["R318"], check_r318, kinds=list(_KIND)),
    Rule("R319", SOURCES["R319"], check_r319, kinds=list(_KIND)),
    Rule("R320", SOURCES["R320"], check_r320, kinds=list(_KIND)),
    Rule("R321", SOURCES["R321"], check_r321, kinds=list(_KIND)),
    Rule("R322", SOURCES["R322"], check_r322, kinds=list(_KIND)),
    Rule("R324", SOURCES["R324"], check_r324, kinds=list(_KIND)),
    Rule("R325", SOURCES["R325"], check_r325, kinds=list(_KIND)),
    Rule("R326", SOURCES["R326"], check_r326, kinds=list(_KIND)),
    Rule("R328", SOURCES["R328"], check_r328, kinds=list(_KIND)),
    Rule("R329", SOURCES["R329"], check_r329, kinds=list(_KIND)),
    Rule("R330", SOURCES["R330"], check_r330, kinds=list(_KIND)),
    Rule("R331", SOURCES["R331"], check_r331, kinds=list(_KIND)),
    Rule("R333", SOURCES["R333"], check_r333, kinds=list(_KIND)),
]
