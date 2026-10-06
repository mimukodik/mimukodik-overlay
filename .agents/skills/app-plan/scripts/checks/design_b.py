"""R135-R137, R140, R143-R146, R148-R150, R153, R154, R156, R160-R166,
R168, R170, R173-R175 and R177: the second half of the design rules
(design.md:139-195): tables, state labels, diagrams and code, steps, and the
HTML that Plan prints as text.

The tables the rules recognise are the skill's own templates, read through
`checks/labels.py` (the column names of every template table, the state
labels of each language): a table is one of a kind when its `columns` match
that template's, a template column written as `<placeholder>` matching any
text there (a page fills the placeholder in), and a template that fixes no
column name at all (the runbook constraint table) identifies no table.

Findings sit on the line the construct starts on: a table row on its row, a
`<Table>` whose columns are unnamed on its `columns=` line, a `<Screen>`
problem on the attribute that holds it, a code block or a diagram problem on
the block's own first line.

Every label, glyph, letter, surface and class name below is quoted from the
skill line named beside it; a number or word the skill does not give is not
checked and is listed in NOT_CHECKED.
"""

import re

import mdx_page
from check_page import LINK_RE, Finding, Rule, split_leading_glyph
from checks import labels

SOURCES = {
    "R135": "design.md:139",
    "R136": "design.md:140",
    "R137": "design.md:140",
    "R140": "design.md:140",
    "R143": "design.md:140",
    "R144": "design.md:140",
    "R145": "design.md:141",
    "R146": "design.md:142",
    "R148": "design.md:147",
    "R149": "design.md:148",
    "R150": "design.md:148",
    "R153": "design.md:149",
    "R154": "design.md:150",
    "R156": "design.md:152",
    "R160": "design.md:162",
    "R161": "design.md:163",
    "R162": "design.md:164",
    "R163": "design.md:165",
    "R164": "design.md:166",
    "R165": "design.md:167",
    "R166": "design.md:168",
    "R168": "design.md:173",
    "R170": "design.md:175",
    "R173": "design.md:187",
    "R174": "design.md:191",
    "R175": "design.md:192",
    "R177": "design.md:194-195",
}

NOT_CHECKED = [
    (
        "R135",
        "whether a column that holds a verdict or a state is named for it is "
        "judgement (design.md:139 gives no word list for such a name); only an "
        "empty column name is checked",
    ),
    (
        "R136",
        "OQ-03: the first column of a table that a template fixes is not "
        "checked (the scope table's first column holds free text, and so do "
        "the ways, inputs, reading-list and comparison tables); only a table "
        "no template fixes is read. Whether the first cell is an ID when other "
        "text cites the row is not checked either",
    ),
    (
        "R141",
        "calibration round 1: the checker cannot tell a kind of row the list "
        "does not name from a listed kind whose table has other columns "
        "(judged FALSE on a risks table with renamed columns)",
    ),
    (
        "R143",
        "OQ-13: the full stop may follow the parenthesis or precede it; the "
        "position of the full stop is not checked, only that the one pair of "
        "parentheses is the last element of the bullet",
    ),
    (
        "R145",
        "OQ-11: design.md:141 gives no number for 'a few words', so the length "
        "of a verdict cell is not gated",
    ),
    (
        "R145",
        "a comparison table is recognised only by the colour squares of its "
        "header cells; a comparison without them is not read",
    ),
    (
        "R146",
        "OQ-10: how many sentences a cell holds is not checked",
    ),
    (
        "R146",
        "n/a and N/A are not read as stand-ins for an empty value: the skill "
        "names only the en dash as the empty value, and only an empty cell and "
        "a cell that is just a hyphen or an em dash are flagged (contract item 4)",
    ),
    (
        "R149",
        "OQ-14: the State column of the runbook ways table opens with verdict "
        "glyphs, not state labels, and is not read; only the decision log's "
        "'Who decided', the measurements' 'State' and a register facts table's "
        "'State' are",
    ),
    (
        "R150",
        "OQ-16: a proposal row's 'Who decided' cell is read as its label plus "
        "at least one ID; the format of the ID list (commas, parentheses, "
        "'and') is not checked",
    ),
    (
        "R153",
        "whether a custom label's colour fits its meaning is judgement; only "
        "the purple label that needs a legend is read",
    ),
    (
        "R159",
        "OQ-11: the skill gives no length for 'long' output, so a code block "
        "without maxLines is not flagged; unit 18 measures it",
    ),
    (
        "R162",
        "OQ-17: the class names of a diagram are not checked, only its colours "
        "and fonts",
    ),
    (
        "R166",
        "OQ-10: the expected result is read as the next non-blank line being "
        "prose; that it is one sentence is not checked",
    ),
    (
        "R171",
        "OQ-10: the sentence count of a paragraph is not checked; unit 18 "
        "measures it",
    ),
    (
        "R175",
        "only the details and summary tags are read; '(expandable)' is not "
        "apd skill text, so a heading or sentence that says it is not flagged",
    ),
    (
        "R177",
        "only the Columns tag is read; a heading 'Subpages' or a list of "
        "child pages is not apd skill text and is not flagged",
    ),
]

# ---------------------------------------------------------------------------
# Skill constants, each quoted from the line named beside it
# ---------------------------------------------------------------------------

_GLYPH_STATUS = "\U0001F4CC"  # the status line's marker (design.md:101)
_GLYPH_CHECK = "\u2705"  # the check glyph of a step (design.md:172, :114)
_PURPLE = "\U0001F7E3"  # the circle with no fixed meaning (design.md:149)

# The colour circles of the state labels (design.md:147, :149).
_CIRCLE_RE = re.compile("[\U0001F7E2\U0001F7E1\U0001F534\U0001F535\u26aa\U0001F7E3]\ufe0f?")

# The colour squares of a compared subject (design.md:123, :141).
_SQUARES = ("\U0001F7E7", "\U0001F7E9", "\U0001F7E6", "\U0001F7EA")

# The verdict glyphs of a comparison cell (design.md:141), without U+FE0F.
_VERDICTS = ("\u2705", "\u274c", "\u26a0", "\u26d4", "\u2753")

# One to three words in capitals (design.md:147).
_MAX_LABEL_WORDS = 3

# The letter of each row kind, and the letters that list uses (design.md:140).
_ROW_LETTERS = (
    ("decisions", ("D", "G", "P")),
    ("facts", ("F",)),
    ("stories", ("US",)),
    ("measurements", ("S",)),
    ("risks", ("K",)),
    ("gaps", ("H",)),
    ("principles", ("P",)),
)
_LISTED_LETTERS = ("D", "G", "P", "F", "US", "S", "K", "H")

# The surfaces of a wireframe screen (design.md:165).
_SURFACES = ("desktop", "mobile", "popover", "panel", "browser")

# The classes and the token prefix of a diagram (design.md:164).
_CLASS_NODE = "diagram-node"
_CLASS_MUTED = "diagram-muted"
_TOKEN_PREFIX = "--wf-"

_SKIPPED_KINDS = ("code", "frontmatter", "component", "table")

_ROW_ID_RE = re.compile(r"^([A-Za-z]+)(\d+)$")
_ID_CELL_RE = re.compile(r"^[A-Z]{1,2}\d+$")
_ID_ANYWHERE_RE = re.compile(r"(?<![A-Za-z0-9])[A-Z]{1,2}\d+(?![A-Za-z0-9])")
_BOLD_RE = re.compile(r"^\*\*[^*]+\*\*$")
_CODE_RE = re.compile(r"^`[^`]+`$")
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_IN_SHORT_RE = re.compile(r"^0\.(?:\s|$)")
_MASK = "\x00"


def _norm(glyph):
    """A glyph without its variation selector."""
    return (glyph or "").replace("\ufe0f", "")


def _find(out, seen, rule_id, line, message):
    if (line, message) in seen:
        return
    seen.add((line, message))
    out.append(Finding(rule_id, line, message, SOURCES[rule_id]))


# ---------------------------------------------------------------------------
# The template tables
# ---------------------------------------------------------------------------

_PLACEHOLDER_RE = re.compile(r"<[^<>]*>")


class _Template(object):
    """The columns of a template table: a column matches a page's column
    when the text around the template's `<placeholder>` is the same (a
    placeholder matches any text). `fixed` counts the columns that fix some
    text."""

    def __init__(self, columns):
        self.columns = list(columns)
        self.patterns = []
        self.fixed = 0
        for column in self.columns:
            parts = _PLACEHOLDER_RE.split(column)
            if any(part.strip() for part in parts):
                self.fixed += 1
            self.patterns.append(re.compile("^" + ".*".join(re.escape(p) for p in parts) + "$", re.S))

    def matches(self, header):
        if len(header) != len(self.patterns):
            return False
        return all(pattern.match(cell.strip()) for pattern, cell in zip(self.patterns, header))


_NAMING = [t for t in (_Template(cols) for cols in labels.template_column_sets()) if t.fixed]

_KIND_KEYS = (
    "decisions",
    "facts",
    "stories",
    "measurements",
    "risks",
    "gaps",
    "principles",
    "register-facts",
    "legend",
)
_KIND_TEMPLATES = dict(
    (key, [_Template(labels.columns(key, lang)) for lang in ("en", "hu")]) for key in _KIND_KEYS
)


def _table_key(table, keys=_KIND_KEYS):
    """The first of `keys` whose template the table's columns match, else None."""
    if not table.header:
        return None
    for key in keys:
        for template in _KIND_TEMPLATES[key]:
            if template.matches(table.header):
                return key
    return None


def _is_template_fixed(table):
    return any(template.matches(table.header) for template in _NAMING)


def _rows(table):
    return list(zip(table.rows, table.row_lines))


def _id_cell(row):
    return row[0].strip().strip("`").strip() if row else ""


def _plain(text):
    """`text` with every inline code span hidden: what sits in code is a
    mention (design.md:124), not a state label or a badge in use."""
    return _INLINE_CODE_RE.sub(lambda m: _MASK * len(m.group(0)), text)


def _texts(page):
    """Every piece of text the state-label rules read, in document order:
    `(line, sequence, text, cell)`, `cell` being None for a prose line and
    `(table, column)` for a table cell; inline code is hidden."""
    items = []
    for index, raw in enumerate(page.lines):
        if page.line_kind[index] not in _SKIPPED_KINDS:
            items.append((index + 1, 0, _plain(raw), None))
    for table in page.tables:
        for row, line in _rows(table):
            for column, cell in enumerate(row):
                items.append((line, column + 1, _plain(cell), (table, column)))
    items.sort(key=lambda item: (item[0], item[1]))
    return items


def _mask(text):
    """`text` with every inline code span and every link hidden."""
    return LINK_RE.sub(lambda m: _MASK * len(m.group(0)), _plain(text))


def _in_short_ranges(page):
    """(heading line, last line) of every `0.` section."""
    h2 = [h for h in page.headings if h.level == 2]
    ranges = []
    for index, heading in enumerate(h2):
        if _IN_SHORT_RE.match(heading.text.strip()):
            end = h2[index + 1].line - 1 if index + 1 < len(h2) else page.n
            ranges.append((heading.line, end))
    return ranges


def _in_short_bullets(page):
    ranges = _in_short_ranges(page)
    return [
        item
        for item in page.list_items
        if item.marker == "-" and item.indent == 0 and any(a < item.line <= b for a, b in ranges)
    ]


# ---------------------------------------------------------------------------
# R135, R136, R137, R140: the table's columns and the first column
# ---------------------------------------------------------------------------


def check_r135(page, ctx):
    out = []
    by_line = dict((c.line, c) for c in page.components_named("Table"))
    for table in page.tables:
        if not any(cell.strip() == "" for cell in table.header):
            continue
        line = table.header_line
        if table.sep_line is None:
            component = by_line.get(table.header_line)
            attr = component.attrs.get("columns") if component is not None else None
            if attr is not None:
                line = attr.line
        out.append(Finding("R135", line, "name every column of this table; one of its column names is empty.", SOURCES["R135"]))
    return out


def check_r136(page, ctx):
    out = []
    for table in page.tables:
        if not table.header or _is_template_fixed(table):
            continue
        for row, line in _rows(table):
            if not row:
                continue
            first = row[0].strip()
            if _ID_CELL_RE.match(first) or _CODE_RE.match(first) or _BOLD_RE.match(first):
                continue
            out.append(
                Finding(
                    "R136",
                    line,
                    "make the first cell an ID, an identifier in inline code or a label in bold, not %r." % first,
                    SOURCES["R136"],
                )
            )
    return out


def _later_kind(page):
    """When the page holds a decision table (proposals) and a principle table,
    the kind whose table comes second; else None."""
    first = {}
    for table in page.tables:
        key = _table_key(table, ("decisions", "principles"))
        if key is not None and key not in first:
            first[key] = table.header_line
    if len(first) < 2:
        return None
    return "principles" if first["decisions"] < first["principles"] else "decisions"


def check_r137(page, ctx):
    out = []
    letters_of = dict(_ROW_LETTERS)
    later = _later_kind(page)
    for table in page.tables:
        key = _table_key(table, tuple(k for k, _ in _ROW_LETTERS))
        if key is None:
            continue
        letters = letters_of[key]
        for row, line in _rows(table):
            if not row:
                continue
            cell = _id_cell(row)
            match = _ROW_ID_RE.match(cell)
            if match is None:
                out.append(
                    Finding(
                        "R137",
                        line,
                        "start this row with an ID: a letter from {%s} and a number, not %r." % (", ".join(letters), cell),
                        SOURCES["R137"],
                    )
                )
            elif key != later and match.group(1) not in letters:
                out.append(
                    Finding(
                        "R137",
                        line,
                        "use a row ID from {%s} for this kind of table, not %r." % (", ".join(letters), cell),
                        SOURCES["R137"],
                    )
                )
    return out


def check_r140(page, ctx):
    out = []
    later = _later_kind(page)
    if later is None:
        return out
    for table in page.tables:
        if _table_key(table, (later,)) is None:
            continue
        for row, line in _rows(table):
            match = _ROW_ID_RE.match(_id_cell(row))
            if match is None:
                continue
            letter = match.group(1)
            if later == "decisions":
                bad = letter == "P"
            else:
                bad = letter in _LISTED_LETTERS
            if bad:
                out.append(
                    Finding(
                        "R140",
                        line,
                        "P stays with the kind whose table comes first; give this row a letter that none of %s uses."
                        % ", ".join(_LISTED_LETTERS),
                        SOURCES["R140"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R143, R144: the ID or the section number that ends an In-short bullet
# ---------------------------------------------------------------------------

_GROUP_RE = re.compile(r"\(([^()]*)\)")
_CITE_RE = re.compile(r"^(?:[A-Z]{1,2}\d+(?:, [A-Z]{1,2}\d+)*|\d+\.)$")
_SECTION_CITE_RE = re.compile(r"^(\d+)\.$")


def check_r143(page, ctx):
    out = []
    for item in _in_short_bullets(page):
        masked = _mask(item.raw)
        groups = list(_GROUP_RE.finditer(masked))
        message = None
        if len(groups) > 1:
            message = "end this bullet with one pair of parentheses; it has %d." % len(groups)
        elif len(groups) == 1:
            group = groups[0]
            if not re.match(r"^\s*\.?\s*$", masked[group.end() :]):
                message = "make the parenthesis the last element of this bullet (a full stop may follow it)."
            elif not _CITE_RE.match(group.group(1)):
                message = "put only the row IDs, comma-separated, or one section number such as (1.) in the parenthesis."
        if message:
            out.append(Finding("R143", item.line, message, SOURCES["R143"]))
    return out


def check_r144(page, ctx):
    out = []
    ids = set()
    for table in page.tables:
        for row, _line in _rows(table):
            cell = _id_cell(row)
            if _ID_CELL_RE.match(cell):
                ids.add(cell)
    numbers = set()
    for heading in page.headings:
        if heading.level == 2:
            match = re.match(r"^(\d+)\.", heading.text.strip())
            if match:
                numbers.add(int(match.group(1)))
    for item in _in_short_bullets(page):
        missing = []
        for group in _GROUP_RE.finditer(_mask(item.raw)):
            inner = group.group(1)
            if not _CITE_RE.match(inner):
                continue
            section = _SECTION_CITE_RE.match(inner)
            if section:
                if int(section.group(1)) not in numbers:
                    missing.append("section %s" % inner)
            else:
                missing.extend(cited for cited in inner.split(", ") if cited not in ids)
        if missing:
            out.append(
                Finding(
                    "R144",
                    item.line,
                    "cite only what exists: %s is in no table or heading of this page." % ", ".join(missing),
                    SOURCES["R144"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R145, R146: comparison tables and cells
# ---------------------------------------------------------------------------


def _is_comparison(table):
    # The subjects are in the header cells (design.md:141): two subjects at
    # least, beside the column of the points compared.
    if len(table.header) < 3:
        return False
    return all(cell.strip().startswith(_SQUARES) for cell in table.header[1:])


def check_r145(page, ctx):
    out = []
    seen = set()
    for table in page.tables:
        if not _is_comparison(table):
            continue
        for row, line in _rows(table):
            if not row:
                continue
            if not _BOLD_RE.match(row[0].strip()):
                _find(out, seen, "R145", line, "put the point compared, the first cell, in bold.")
            for cell in row[1:]:
                glyph = split_leading_glyph(cell.strip())[0]
                if _norm(glyph) not in _VERDICTS:
                    _find(out, seen, "R145", line, "open every cell of a comparison with a verdict glyph (\u2705 \u274c \u26a0\ufe0f \u26d4 \u2753).")
    return out


def check_r146(page, ctx):
    out = []
    seen = set()
    for table in page.tables:
        for row, line in _rows(table):
            for column, cell in enumerate(row, start=1):
                text = cell.strip()
                if text == "" or text in ("-", "\u2014"):
                    _find(
                        out,
                        seen,
                        "R146",
                        line,
                        "write an empty value as an en dash (\u2013): column %d holds %s." % (column, repr(text) if text else "nothing"),
                    )
    return out


# ---------------------------------------------------------------------------
# R148, R149, R150, R153, R154, R156: the state labels
# ---------------------------------------------------------------------------


def _label_words(after):
    """The words in capitals that open `after`, the text that follows a
    colour circle: the label, without the punctuation that ends it."""
    words = []
    for token in after.split():
        word = token.rstrip(".,;:!?")
        if not (word and word.isalpha() and word.isupper()):
            break
        words.append(word)
        if word != token:
            break
    return words


def _circle_problem(after):
    if not after.startswith(" "):
        return "follow the colour circle with a space and a label in capitals."
    words = _label_words(after)
    if not words:
        return "write the label after the colour circle in capitals, one to three words."
    if len(words) > _MAX_LABEL_WORDS:
        return "shorten the label after the colour circle to at most %d words in capitals." % _MAX_LABEL_WORDS
    return None


def _state_columns(page):
    """(kind, table, column) for the state cells the labels govern: the
    decision log's 'Who decided', the measurements' and a register facts
    table's 'State', each the last column of its template."""
    found = []
    for table in page.tables:
        key = _table_key(table, ("decisions", "measurements", "register-facts"))
        if key is not None:
            found.append((key, table, len(table.header) - 1))
    return found


def check_r148(page, ctx):
    out = []
    seen = set()
    for line, _sequence, text, _cell in _texts(page):
        for match in _CIRCLE_RE.finditer(text):
            problem = _circle_problem(text[match.end() :])
            if problem:
                _find(out, seen, "R148", line, problem)
    for _key, table, column in _state_columns(page):
        for row, line in _rows(table):
            if column < len(row) and not _CIRCLE_RE.match(row[column].strip()):
                _find(out, seen, "R148", line, "open this cell with a colour circle and its label, such as a state label.")
    return out


_OPENING = {}


def _opening_label(lang, cell):
    """The state label of `lang` that `cell` opens with, as a whole word, or None."""
    if lang not in _OPENING:
        ordered = sorted(labels.state_labels(lang), key=len, reverse=True)
        _OPENING[lang] = re.compile("^(?:%s)(?!\\w)" % "|".join(re.escape(s) for s in ordered))
    match = _OPENING[lang].match(cell.strip())
    return match.group(0) if match else None


def check_r149(page, ctx):
    out = []
    lang = ctx["lang"]
    for _key, table, column in _state_columns(page):
        for row, line in _rows(table):
            if column < len(row) and _opening_label(lang, row[column]) is None:
                out.append(
                    Finding(
                        "R149",
                        line,
                        "open this cell with one of the state labels, verbatim: %s." % ", ".join(labels.state_labels(lang)),
                        SOURCES["R149"],
                    )
                )
    return out


def check_r150(page, ctx):
    out = []
    lang = ctx["lang"]
    for key, table, column in _state_columns(page):
        for row, line in _rows(table):
            if column >= len(row):
                continue
            cell = row[column].strip()
            label = _opening_label(lang, cell)
            rest = cell[len(label) :].strip() if label is not None else ""
            if key == "decisions" and re.match(r"^P\d+$", _id_cell(row)):
                if label is None or not _ID_ANYWHERE_RE.search(rest):
                    out.append(
                        Finding(
                            "R150",
                            line,
                            "write a proposal's cell as its state label followed by the IDs it follows from.",
                            SOURCES["R150"],
                        )
                    )
            elif label is None or rest:
                out.append(
                    Finding(
                        "R150",
                        line,
                        "write this cell as one state label, verbatim, with nothing after it.",
                        SOURCES["R150"],
                    )
                )
    return out


def _legend_tables(page):
    return [t for t in page.tables if _table_key(t, ("legend",)) is not None]


def check_r153(page, ctx):
    out = []
    seen = set()
    legends = _legend_tables(page)
    listed = set()
    for table in legends:
        for row, _line in _rows(table):
            if not row:
                continue
            cell = row[0].strip()
            match = _CIRCLE_RE.match(cell)
            if match and _norm(match.group(0)) == _PURPLE:
                listed.add(" ".join(_label_words(cell[match.end() :])))
    for line, _sequence, text, cell in _texts(page):
        if cell is not None and cell[1] == 0 and any(cell[0] is t for t in legends):
            continue
        for match in _CIRCLE_RE.finditer(text):
            if _norm(match.group(0)) != _PURPLE:
                continue
            label = " ".join(_label_words(text[match.end() :]))
            if label in listed or (label == "" and listed):
                continue
            _find(
                out,
                seen,
                "R153",
                line,
                "purple has no fixed meaning: list this purple label in a legend table before using it.",
            )
    return out


def _allowed_before(prefix, line, ranges):
    """Whether a state label may follow `prefix` on a prose line: directly
    after the bold lead-in of a status line, or of a bullet of `0. In short`."""
    text = prefix.strip()
    marker = re.match(r"^(?:[-*]\s+|\d+\.\s+)", text)
    if marker:
        text = text[marker.end() :]
    glyph, rest = split_leading_glyph(text)
    if not _BOLD_RE.match(rest.strip()):
        return False
    if _norm(glyph) == _GLYPH_STATUS:
        return True
    return marker is not None and any(a < line <= b for a, b in ranges)


def check_r154(page, ctx):
    out = []
    seen = set()
    ranges = _in_short_ranges(page)
    for line, _sequence, text, cell in _texts(page):
        for match in _CIRCLE_RE.finditer(text):
            before = text[: match.start()]
            if cell is not None:
                allowed = before.strip() == ""
            else:
                allowed = _allowed_before(before, line, ranges)
            if not allowed:
                _find(
                    out,
                    seen,
                    "R154",
                    line,
                    "put a state label after the bold label of a status line or an In-short bullet, or first in a "
                    "table cell, never inside a sentence or a heading.",
                )
    return out


def check_r156(page, ctx):
    out = []
    seen = set()
    first = {}
    for line, _sequence, text, _cell in _texts(page):
        for match in _CIRCLE_RE.finditer(text):
            label = " ".join(_label_words(text[match.end() :]))
            if not label:
                continue
            circle = _norm(match.group(0))
            if label not in first:
                first[label] = (circle, line)
            elif first[label][0] != circle:
                _find(
                    out,
                    seen,
                    "R156",
                    line,
                    "keep %r in one colour: it has %s at line %d." % (label, first[label][0], first[label][1]),
                )
    return out


# ---------------------------------------------------------------------------
# R160-R165: diagrams, wireframes and code
# ---------------------------------------------------------------------------


def check_r160(page, ctx):
    out = []
    for component in page.components:
        if component.name not in ("Diagram", "Mermaid"):
            continue
        heading = None
        for candidate in page.headings:
            if candidate.line < component.line and (heading is None or candidate.line > heading.line):
                heading = candidate
        if heading is None:
            continue
        between = page.lines[heading.line : component.line - 1]
        if any(text.strip() for text in between):
            out.append(
                Finding(
                    "R160",
                    component.line,
                    "open the section with this diagram: nothing but its heading may come before it.",
                    SOURCES["R160"],
                )
            )
    return out


_QUOTED_RE = re.compile(r'"[^"]*"')
_SHAPE_RE = re.compile(r"\([^()]*\)|\[[^\[\]]*\]|\{[^{}]*\}")
_DIAMOND_RE = re.compile(r"(?<![\w{])([A-Za-z_]\w*)\s*\{(?!\{)")
_LABELLED_RE = re.compile(r"^\s*(?:<?(?:-{2,}|={2,}|-\.+-?)[ox>]?\s*\||(?:--|==|-\.)(?:\s+\S|\"))")
_OPEN_EDGE_RE = re.compile(r"^\s*<?(?:-{2,}|={2,}|-\.+-?)")


def _strip_shapes(text):
    previous = None
    while previous != text:
        previous = text
        text = _SHAPE_RE.sub("", text)
    return text


def _unlabelled_question_edge(lines):
    """Whether an edge leaves a question diamond of a flowchart with no label."""
    masked = [_QUOTED_RE.sub('""', line) for line in lines]
    diamonds = set()
    for line in masked:
        diamonds.update(m.group(1) for m in _DIAMOND_RE.finditer(line))
    for line in masked:
        flat = _strip_shapes(line)
        for name in diamonds:
            for match in re.finditer(r"(?<![\w-])%s(?![\w-])" % re.escape(name), flat):
                rest = flat[match.end() :]
                if _LABELLED_RE.match(rest):
                    continue
                if _OPEN_EDGE_RE.match(rest):
                    return True
    return False


def check_r161(page, ctx):
    out = []
    for block in page.code_blocks:
        if block.lang != "mermaid" or not block.content:
            continue
        lines = [text for _line, text in block.content]
        head = ""
        for text in lines:
            stripped = text.strip()
            if stripped and not stripped.startswith("%%"):
                head = stripped
                break
        problems = []
        if re.match(r"^flowchart\b", head):
            direction = re.match(r"^flowchart\s+([A-Za-z]+)", head)
            if direction and direction.group(1) != "TD":
                problems.append("write the flowchart top-down: flowchart TD.")
            if _unlabelled_question_edge(lines):
                problems.append("label every edge out of a question diamond, such as the yes and the no edge.")
        elif re.match(r"^sequenceDiagram\b", head):
            if not any(text.strip() == "autonumber" for text in lines):
                problems.append("give the sequenceDiagram an autonumber line.")
        for problem in problems:
            out.append(Finding("R161", block.start_line, problem, SOURCES["R161"]))
    return out


_HEX_COLOUR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
_FUNCTION_COLOUR_RE = re.compile(r"\b(rgba?|hsla?)\s*\(", re.I)
_FONT_RE = re.compile(r"font-family\b", re.I)
_VAR_RE = re.compile(r"var\(\s*(--[A-Za-z0-9_-]*)")
_TAG_RE = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9-]*)((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>")
_CLASS_RE = re.compile(r"""\bclass\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_STYLE_TAG_RE = re.compile(r"<style\b", re.I)


def _inside_braces(css):
    """`css` with everything outside its declaration blocks blanked, so a
    selector is never read as a value; newlines stay."""
    depth = 0
    out = []
    for char in css:
        if char == "{":
            depth += 1
            out.append(" ")
        elif char == "}":
            depth = max(0, depth - 1)
            out.append(" ")
        elif depth > 0 or char == "\n":
            out.append(char)
        else:
            out.append(" ")
    return "".join(out)


def _inside_tags(html):
    """`html` with everything outside its tags blanked, so the text of an
    element is never read as a value; newlines stay."""
    out = list(re.sub(r"[^\n]", " ", html))
    for match in _TAG_RE.finditer(html):
        out[match.start() : match.end()] = list(match.group(0))
    return "".join(out)


def _colour_problems(masked):
    """(line offset, what) for every colour value and font of `masked`."""
    found = []
    for match in _HEX_COLOUR_RE.finditer(masked):
        found.append((masked.count("\n", 0, match.start()), "the hex colour %s" % match.group(0)))
    for match in _FUNCTION_COLOUR_RE.finditer(masked):
        found.append((masked.count("\n", 0, match.start()), "the %s() colour" % match.group(1).lower()))
    for match in _FONT_RE.finditer(masked):
        found.append((masked.count("\n", 0, match.start()), "a custom font"))
    for match in _VAR_RE.finditer(masked):
        if not match.group(1).startswith(_TOKEN_PREFIX):
            found.append((masked.count("\n", 0, match.start()), "var(%s), which is no %s* token" % (match.group(1), _TOKEN_PREFIX)))
    return found


def _diagram_fences(component):
    fences = []
    for child in component.children:
        if isinstance(child, mdx_page.MarkdownRun):
            fences.extend(f for f in child.fences if f.lang in ("html", "css"))
    return fences


def check_r162(page, ctx):
    out = []
    seen = set()
    for component in page.components_named("Diagram"):
        for fence in _diagram_fences(component):
            masked = _inside_braces(fence.text) if fence.lang == "css" else _inside_tags(fence.text)
            for offset, what in _colour_problems(masked):
                _find(
                    out,
                    seen,
                    "R162",
                    fence.start_line + 1 + offset,
                    "colour and font a diagram only through the %s* tokens: remove %s." % (_TOKEN_PREFIX, what),
                )
    return out


def check_r163(page, ctx):
    out = []
    seen = set()
    for component in page.components_named("Screen"):
        surface = component.attrs.get("surface")
        if surface is None:
            _find(out, seen, "R163", component.line, "give the screen a surface: one of %s." % ", ".join(_SURFACES))
        elif not surface.ok or surface.value not in _SURFACES:
            _find(out, seen, "R163", surface.line, "give the screen a surface: one of %s." % ", ".join(_SURFACES))
        html = component.attrs.get("html")
        if html is not None and html.ok and isinstance(html.value, str):
            if _STYLE_TAG_RE.search(html.value):
                _find(out, seen, "R163", html.line, "put a screen's styles in its css, never in a style tag.")
            for _offset, what in _colour_problems(_inside_tags(html.value)):
                _find(
                    out,
                    seen,
                    "R163",
                    html.line,
                    "colour and font a screen only through the %s* tokens: remove %s." % (_TOKEN_PREFIX, what),
                )
        css = component.attrs.get("css")
        if css is not None and css.ok and isinstance(css.value, str):
            for _offset, what in _colour_problems(_inside_braces(css.value)):
                _find(
                    out,
                    seen,
                    "R163",
                    css.line,
                    "colour and font a screen only through the %s* tokens: remove %s." % (_TOKEN_PREFIX, what),
                )
    return out


def _class_tokens(attrs):
    match = _CLASS_RE.search(attrs)
    if not match:
        return []
    return (match.group(1) if match.group(1) is not None else match.group(2)).split()


def _diagram_nodes(html):
    """Every element of `html` whose classes hold the node class: its line
    offset in `html` and the events inside it, in order: ("text", s),
    ("br", None), ("tag", is the detail class)."""
    nodes = []
    active = []
    stack = []
    position = 0
    for match in _TAG_RE.finditer(html):
        text = html[position : match.start()]
        position = match.end()
        if text:
            for node in active:
                node["events"].append(("text", text))
        closing, name, attrs = match.group(1), match.group(2).lower(), match.group(3)
        if closing:
            for index in range(len(stack) - 1, -1, -1):
                if stack[index][0] == name:
                    closed = [node for _name, node in stack[index:] if node is not None]
                    active[:] = [node for node in active if not any(node is c for c in closed)]
                    del stack[index:]
                    break
            continue
        if name == "br":
            for node in active:
                node["events"].append(("br", None))
            continue
        tokens = _class_tokens(attrs)
        for node in active:
            node["events"].append(("tag", _CLASS_MUTED in tokens))
        node = None
        self_closing = attrs.rstrip().endswith("/")
        if _CLASS_NODE in tokens:
            node = {"line": html.count("\n", 0, match.start()), "events": []}
            nodes.append(node)
            if not self_closing:
                active.append(node)
        if not self_closing:
            stack.append((name, node))
    tail = html[position:]
    if tail:
        for node in active:
            node["events"].append(("text", tail))
    return nodes


def _node_problems(node):
    events = node["events"]
    head = []
    for kind, value in events:
        if kind == "br":
            break
        if kind == "text":
            head.append(value)
    glyph, name = split_leading_glyph("".join(head).strip())
    problems = []
    if glyph is None:
        problems.append("open this node label with its glyph.")
    elif not name.strip():
        problems.append("give this node a short name after its glyph.")
    previous = None
    for kind, value in events:
        if kind == "text" and not value.strip():
            continue
        if kind == "tag" and value and previous != "br":
            problems.append("put the detail of this node on a second line, after a <br>.")
            break
        previous = kind
    return problems


def check_r164(page, ctx):
    out = []
    seen = set()
    for component in page.components_named("Diagram"):
        for fence in _diagram_fences(component):
            if fence.lang != "html":
                continue
            for node in _diagram_nodes(fence.text):
                for problem in _node_problems(node):
                    _find(out, seen, "R164", fence.start_line + 1 + node["line"], problem)
    return out


def check_r165(page, ctx):
    out = []
    for block in page.code_blocks:
        if block.lang == "":
            out.append(Finding("R165", block.start_line, "give this code block its language.", SOURCES["R165"]))
    return out


# ---------------------------------------------------------------------------
# R166, R168, R170: check commands and steps
# ---------------------------------------------------------------------------


def _previous_nonblank(page, line):
    for number in range(line - 1, 0, -1):
        if page.lines[number - 1].strip():
            return number
    return None


def _next_nonblank(page, line):
    for number in range(line + 1, page.n + 1):
        if page.lines[number - 1].strip():
            return number
    return None


def _check_led(text):
    """Whether a line opens with the check glyph, after a list marker if any."""
    text = re.sub(r"^\s*(?:[-*]\s+|\d+\.\s+)", "", text)
    return _norm(split_leading_glyph(text.strip())[0]) == _GLYPH_CHECK


def check_r166(page, ctx):
    out = []
    for block in page.code_blocks:
        if block.lang == "mermaid" or block.end_line is None:
            continue
        before = _previous_nonblank(page, block.start_line)
        if before is None or not _check_led(page.line(before)):
            continue
        after = _next_nonblank(page, block.end_line)
        if after is None or page.line_kind[after - 1] in ("heading", "code", "component", "divider", "table"):
            out.append(
                Finding(
                    "R166",
                    block.start_line,
                    "follow this check command with its expected result as a sentence of prose.",
                    SOURCES["R166"],
                )
            )
    return out


def _procedures(page):
    """(steps, last line of the section) for every numbered list at the left
    margin: the steps of one section are one procedure."""
    numbered = [item for item in page.list_items if item.marker == "num" and item.indent == 0]
    h2 = sorted(h.line for h in page.headings if h.level == 2)
    groups = []
    for item in numbered:
        section = sum(1 for line in h2 if item.line > line)
        if groups and groups[-1][0] == section:
            groups[-1][1].append(item)
        else:
            groups.append((section, [item]))
    found = []
    for _section, items in groups:
        end = next((line - 1 for line in h2 if line > items[0].line), page.n)
        found.append((items, end))
    return found


_INDENTED_FENCE_RE = re.compile(r"^\s+`{3,}\s*[A-Za-z0-9_+\-]*\s*$")


def check_r168(page, ctx):
    out = []
    seen = set()
    headings = sorted(h.line for h in page.headings if h.level in (2, 3))
    for items, end in _procedures(page):
        start = items[0].num
        count = 0
        previous = None
        for item in items:
            # design.md:173 counts one procedure across a fence; a heading starts a new procedure.
            if previous is not None and any(previous < line < item.line for line in headings):
                start = item.num
                count = 0
            if start is not None and item.num != start + count:
                _find(
                    out,
                    seen,
                    "R168",
                    item.line,
                    "write each step with its own number: expected %d here." % (start + count),
                )
            previous = item.line
            count += 1
        first = items[0].line
        for block in page.code_blocks:
            if block.fence_len > 0 and block.lang == "" and first < block.start_line <= end:
                _find(out, seen, "R168", block.start_line, "give the step's code block its language.")
        is_open = False
        for number in range(first, end + 1):
            if page.line_kind[number - 1] in ("code", "frontmatter", "component"):
                continue
            if _INDENTED_FENCE_RE.match(page.lines[number - 1]):
                if not is_open:
                    _find(out, seen, "R168", number, "put the step's code block at the left margin, right under the step.")
                is_open = not is_open
    return out


def _opens_code(page, line):
    if re.match(r"^\s*`{3,}", page.line(line)):
        return True
    return any(b.start_line == line and b.lang != "mermaid" for b in page.code_blocks)


def check_r170(page, ctx):
    out = []
    for items, _end in _procedures(page):
        last = items[-1]
        if _norm(last.glyph) != _GLYPH_CHECK:
            out.append(Finding("R170", last.line, "make the last step a check, led by the check glyph.", SOURCES["R170"]))
            continue
        after = _next_nonblank(page, last.line)
        if after is None or not _opens_code(page, after):
            out.append(
                Finding("R170", last.line, "follow the last step with the fenced command that checks.", SOURCES["R170"])
            )
    return out


# ---------------------------------------------------------------------------
# R173-R175, R177: what Plan prints as text
# ---------------------------------------------------------------------------

_LOWERCASE_TAG_RE = re.compile(r"^<(?:[a-z][a-z0-9]*(?:[\s>/]|$)|/[a-z])")
_COLLAPSE_TAG_RE = re.compile(r"^</?(?:details|summary)\b", re.I)
_BADGE_RE = re.compile(r"""<span\b[^>]*\bdata-type\s*=\s*["']?status""", re.I)


def _stray_tags(page):
    """(line, the text from its `<`) of every `<` in markdown that starts no
    component tag (the MDX front-end's stray-angle problems)."""
    found = []
    for problem in page.problems:
        if problem.kind == "stray-angle":
            found.append((problem.line, problem.detail.partition(": ")[2]))
    return found


def check_r173(page, ctx):
    out = []
    seen = set()
    for line, quoted in _stray_tags(page):
        if _LOWERCASE_TAG_RE.match(quoted):
            _find(out, seen, "R173", line, "write no HTML in markdown: Plan prints it as text.")
    return out


def check_r174(page, ctx):
    out = []
    seen = set()
    for line, _sequence, text, _cell in _texts(page):
        if _BADGE_RE.search(text):
            _find(out, seen, "R174", line, "write a state label instead of a status badge.")
    for image in page.images:
        if "badge" in image.url.lower():
            _find(out, seen, "R174", image.line, "write a state label instead of a badge image.")
    return out


def check_r175(page, ctx):
    out = []
    seen = set()
    for line, quoted in _stray_tags(page):
        if _COLLAPSE_TAG_RE.match(quoted):
            _find(
                out,
                seen,
                "R175",
                line,
                "put this content last in its section, or in a code block with maxLines: Plan has no details or summary.",
            )
    return out


def check_r177(page, ctx):
    out = []
    for component in page.components_named("Columns"):
        out.append(
            Finding(
                "R177",
                component.line,
                "write the columns as consecutive blocks, each under its own ### heading.",
                SOURCES["R177"],
            )
        )
    return out


_FOUR = ["plan", "runbook", "recap", "other"]

RULES = [
    Rule("R135", SOURCES["R135"], check_r135, kinds=None, langs=None),
    Rule("R136", SOURCES["R136"], check_r136, kinds=None, langs=None),
    Rule("R137", SOURCES["R137"], check_r137, kinds=None, langs=None),
    Rule("R140", SOURCES["R140"], check_r140, kinds=None, langs=None),
    Rule("R143", SOURCES["R143"], check_r143, kinds=list(_FOUR), langs=None),
    Rule("R144", SOURCES["R144"], check_r144, kinds=list(_FOUR), langs=None),
    Rule("R145", SOURCES["R145"], check_r145, kinds=None, langs=None),
    Rule("R146", SOURCES["R146"], check_r146, kinds=None, langs=None),
    Rule("R148", SOURCES["R148"], check_r148, kinds=None, langs=None),
    Rule("R149", SOURCES["R149"], check_r149, kinds=None, langs=None),
    Rule("R150", SOURCES["R150"], check_r150, kinds=["plan", "register"], langs=None),
    Rule("R153", SOURCES["R153"], check_r153, kinds=None, langs=None),
    Rule("R154", SOURCES["R154"], check_r154, kinds=None, langs=None),
    Rule("R156", SOURCES["R156"], check_r156, kinds=None, langs=None),
    Rule("R160", SOURCES["R160"], check_r160, kinds=None, langs=None),
    Rule("R161", SOURCES["R161"], check_r161, kinds=None, langs=None),
    Rule("R162", SOURCES["R162"], check_r162, kinds=None, langs=None),
    Rule("R163", SOURCES["R163"], check_r163, kinds=None, langs=None),
    Rule("R164", SOURCES["R164"], check_r164, kinds=None, langs=None),
    Rule("R165", SOURCES["R165"], check_r165, kinds=None, langs=None),
    Rule("R166", SOURCES["R166"], check_r166, kinds=None, langs=None),
    Rule("R168", SOURCES["R168"], check_r168, kinds=None, langs=None),
    Rule("R170", SOURCES["R170"], check_r170, kinds=None, langs=None),
    Rule("R173", SOURCES["R173"], check_r173, kinds=None, langs=None),
    Rule("R174", SOURCES["R174"], check_r174, kinds=None, langs=None),
    Rule("R175", SOURCES["R175"], check_r175, kinds=None, langs=None),
    Rule("R177", SOURCES["R177"], check_r177, kinds=None, langs=None),
]
