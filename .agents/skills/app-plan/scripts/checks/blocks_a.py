"""R366, R369, R371, R372, R374, R377, R378, R380, R383, R384, R386, R387,
R388, R389, R390, R392, R394, R395, R396: the first half of the block
catalogue (references/blocks/rich-text.md:43 to references/blocks/diagram.md:12).

Bulleted lists and links (R366, R369), the table (R371, R372), the callout
(R374), the checklist (R377, R378), code (R380), code tabs (R383, R384,
R386), annotated code (R387, R388, R389), the diff (R390, R392) and the
diagram (R394, R395, R396).

Every limit is the one the cited line of the block's file quotes; the constants
below name the line each comes from. A rule reads the components of the
page (`page.components_named`) and their attributes as `mdx_page` read them;
an attribute that is not a literal (`attr.ok` false) is left alone, since
the parse problem already says so, and a value of the wrong shape is
reported, never raised on.

Where a finding sits: a missing required attribute and a fault of the whole
block on the tag's first line; a bad attribute value on the attribute's
line; a bad array element, and the first element past a limit on the
number of items, on the line that element starts on; a callout body over its
limit on its first non-blank line; a fenced block of a diagram on the
fence's opening line.
"""

import re

from checks import labels
from check_page import LEADING_EMOJI_RE, Finding, Rule

SOURCES = {
    "R366": "blocks/rich-text.md:43",
    "R369": "blocks/rich-text.md:53",
    "R371": "blocks/table.md:3",
    "R372": "blocks/table.md:4",
    "R374": "blocks/callout.md:4",
    "R377": "blocks/checklist.md:4",
    "R378": "blocks/checklist.md:31",
    "R380": "blocks/code.md:4",
    "R383": "blocks/code-tabs.md:3",
    "R384": "blocks/code-tabs.md:4",
    "R386": "blocks/code-tabs.md:18",
    "R387": "blocks/annotated-code.md:3",
    "R388": "blocks/annotated-code.md:4",
    "R389": "blocks/annotated-code.md:36",
    "R390": "blocks/diff.md:4",
    "R392": "blocks/diff.md:36",
    "R394": "blocks/diagram.md:4",
    "R395": "blocks/diagram.md:5",
    "R396": "blocks/diagram.md:12",
}

NOT_CHECKED = [
    (
        "R369",
        "the link text's opening glyph is not required (OQ-04): the row asks for "
        "one, the glyph rule for links (R120) does not; only a link text that is a "
        "URL or a bare domain is flagged",
    ),
    (
        "R371",
        "a one-row table is flagged only when its columns are not those of a "
        "template table (OQ-03b): the templates print single-row tables of their "
        "own, the scope table among them; whether a table holds one item's "
        "properties is judgement",
    ),
]

# ---------------------------------------------------------------------------
# Limits, each as the cited line of the block's file quotes it
# ---------------------------------------------------------------------------

# blocks/table.md:4
TABLE_COLUMNS = 12
TABLE_HEADER_CHARS = 120
TABLE_ROWS = 100
TABLE_ROW_CELLS = 12
TABLE_CELL_CHARS = 2000
# blocks/callout.md:4
CALLOUT_TONES = ("info", "decision", "risk", "warning", "success")
CALLOUT_BODY_CHARS = 10000
# blocks/checklist.md:4
CHECKLIST_ITEMS = 200
CHECKLIST_ID_CHARS = 120
CHECKLIST_LABEL_CHARS = 400
CHECKLIST_NOTE_CHARS = 800
# blocks/code.md:4
CODE_CHARS = 100000
LANGUAGE_CHARS = 40
FILENAME_CHARS = 400
CAPTION_CHARS = 400
MAX_LINES_TOP = 2000
# blocks/code-tabs.md:4
TABS_TOP = 12
TAB_ID_CHARS = 120
TAB_LABEL_CHARS = 120
# blocks/annotated-code.md:4 and blocks/diff.md:4
ANNOTATIONS_TOP = 80
ANNOTATION_LABEL_CHARS = 160
ANNOTATION_NOTE_CHARS = 4000
DIFF_MODES = ("unified", "split")
DIFF_SIDES = ("before", "after")
# blocks/diagram.md:4
DIAGRAM_HTML_CHARS = 100000
DIAGRAM_CSS_CHARS = 50000
DIAGRAM_CAPTION_CHARS = 600
DIAGRAM_OLDER_ATTRS = ("nodes", "edges", "notes")

_MISSING = object()
_UNREADABLE = object()


def _flag(out, rule_id, line, message):
    out.append(Finding(rule_id, line, message, SOURCES[rule_id]))


# ---------------------------------------------------------------------------
# Reading attributes and array elements
# ---------------------------------------------------------------------------


def _attr_reader(comp):
    """`get(name)` -> (value, line) of an attribute of `comp`: the value is
    `_MISSING` (line: the tag line) or `_UNREADABLE` (not a literal)."""

    def get(name):
        attr = comp.attrs.get(name)
        if attr is None:
            return _MISSING, comp.line
        if not attr.ok:
            return _UNREADABLE, attr.line
        return attr.value, attr.line

    return get


def _item_reader(item, line):
    """`get(name)` -> (value, line) of a field of an array element that is an
    object; every message about it sits on the element's line."""

    def get(name):
        if name not in item:
            return _MISSING, line
        return item[name], line

    return get


def _array_items(comp, name):
    """The elements of the array attribute `name` as (element, line) pairs;
    empty when it is missing, not a literal or not an array."""
    attr = comp.attrs.get(name)
    if attr is None or not attr.ok or not isinstance(attr.value, list):
        return []
    lines = attr.item_lines
    return [
        (element, lines[i] if i < len(lines) else attr.line)
        for i, element in enumerate(attr.value)
    ]


def _is_int(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and value.is_integer()


def _check_fields(out, rule_id, get, fields, what):
    """Check the fields of one block or one array element. `fields` are
    `(name, kind, limit, minimum, required)`: kind `str` (at most `limit`
    characters, at least `minimum`), `int` (from 0 to `limit`), `bool` or
    `enum` (`limit` is the tuple of values)."""
    for name, kind, limit, minimum, required in fields:
        value, line = get(name)
        if value is _UNREADABLE:
            continue
        if value is _MISSING:
            if required:
                _flag(out, rule_id, line, "add the required `%s` to this %s." % (name, what))
            continue
        if kind == "str":
            if not isinstance(value, str):
                _flag(out, rule_id, line, "write `%s` as a string." % name)
            elif len(value) > limit:
                _flag(
                    out,
                    rule_id,
                    line,
                    "shorten `%s` to at most %d characters; it has %d." % (name, limit, len(value)),
                )
            elif len(value) < minimum:
                _flag(out, rule_id, line, "give `%s` at least %d character." % (name, minimum))
        elif kind == "int":
            if not _is_int(value) or value < 0 or value > limit:
                _flag(out, rule_id, line, "set `%s` to an integer from 0 to %d." % (name, limit))
        elif kind == "bool":
            if not isinstance(value, bool):
                _flag(out, rule_id, line, "write `%s` as true or false." % name)
        elif kind == "enum":
            if value not in limit:
                _flag(
                    out,
                    rule_id,
                    line,
                    "set `%s` to one of %s." % (name, ", ".join(limit)),
                )


def _check_items(out, rule_id, comp, name, limit, fields, what):
    """The array attribute `name`: required, at most `limit` items (the first
    one past the limit is flagged), each an object checked against `fields`.
    Returns the (element, line) pairs, empty when there are none."""
    attr = comp.attrs.get(name)
    if attr is None:
        _flag(out, rule_id, comp.line, "add the required `%s` to this <%s>." % (name, comp.name))
        return []
    if not attr.ok:
        return []
    if not isinstance(attr.value, list):
        _flag(out, rule_id, attr.line, "write `%s` as an array." % name)
        return []
    items = _array_items(comp, name)
    if len(items) > limit:
        _flag(
            out,
            rule_id,
            items[limit][1],
            "keep `%s` to at most %d items; this one is past the limit." % (name, limit),
        )
    for element, line in items:
        if not isinstance(element, dict):
            _flag(out, rule_id, line, "write each element of `%s` as an object." % name)
            continue
        _check_fields(out, rule_id, _item_reader(element, line), fields, what)
    return items


def _code_line_count(code):
    parts = code.split("\n")
    if parts and parts[-1] == "":
        parts = parts[:-1]
    return len(parts)


def _opens_with_glyph(text):
    match = LEADING_EMOJI_RE.match(text)
    return bool(match) and text[match.end() : match.end() + 1] == " "


_LEAD_IN_RE = re.compile(r" \*\*[^*]+\*\*")


def _opens_with_glyph_and_lead_in(text):
    match = LEADING_EMOJI_RE.match(text)
    return bool(match) and bool(_LEAD_IN_RE.match(text, match.end()))


# ---------------------------------------------------------------------------
# R366: bullets use `- `, a nested item is two spaces in
# ---------------------------------------------------------------------------

_OTHER_MARKER_RE = re.compile(r"^\s*[*+]\s+")
_THEMATIC_BREAK_RE = re.compile(r"^\s*(?:\*\s*){3,}$")


def _list_broken_between(page, first, last):
    """True when a line between the two list items ends the list: text that
    is not a list item and not indented."""
    for number in range(first + 1, last):
        text = page.lines[number - 1]
        if text.strip() == "" or page.line_kind[number - 1] == "list":
            continue
        if not text[0].isspace():
            return True
    return False


def check_r366(page, ctx):
    out = []
    for number, text in enumerate(page.lines, 1):
        if page.line_kind[number - 1] != "paragraph":
            continue
        if _OTHER_MARKER_RE.match(text) and not _THEMATIC_BREAK_RE.match(text):
            _flag(out, "R366", number, "start this list item with `- `, not `%s`." % text.strip()[0])
    stack = []
    previous = None
    for item in page.list_items:
        if previous is not None and _list_broken_between(page, previous, item.line):
            stack = []
        previous = item.line
        if item.marker not in ("-", "todo"):
            continue
        while stack and stack[-1] >= item.indent:
            stack.pop()
        if stack and item.indent - stack[-1] != 2:
            _flag(
                out,
                "R366",
                item.line,
                "indent this nested item exactly two spaces from its parent, not %d."
                % (item.indent - stack[-1]),
            )
        stack.append(item.indent)
    return out


# ---------------------------------------------------------------------------
# R369: link text is a title, never the bare address
# ---------------------------------------------------------------------------

_DOMAIN_RE = re.compile(r"^[\w.-]+\.[a-z]{2,}(/\S*)?$")


def check_r369(page, ctx):
    out = []
    for link in page.links:
        text = link.text.strip()
        rest = text
        match = LEADING_EMOJI_RE.match(text)
        if match:
            rest = text[match.end() :].strip()
        bare = (
            "://" in text
            or _DOMAIN_RE.match(rest) is not None
            or (link.url.strip() != "" and text == link.url.strip())
        )
        if bare:
            _flag(
                out,
                "R369",
                link.line,
                "give this link a title as its text, not the address `%s`." % text,
            )
    return out


# ---------------------------------------------------------------------------
# R371: a one-row table, unless a template fixes its columns
# ---------------------------------------------------------------------------


def check_r371(page, ctx):
    out = []
    templates = [[cell.strip() for cell in cols] for cols in labels.template_column_sets()]
    for comp in page.components_named("Table"):
        rows = comp.attrs.get("rows")
        if rows is None or not rows.ok or not isinstance(rows.value, list) or len(rows.value) != 1:
            continue
        columns = comp.value("columns")
        if isinstance(columns, list):
            header = [cell.strip() if isinstance(cell, str) else cell for cell in columns]
            if header in templates:
                continue
        _flag(
            out,
            "R371",
            comp.line,
            "write this one-row table as glyph-led bullets; a table needs several rows.",
        )
    return out


# ---------------------------------------------------------------------------
# R372: table limits
# ---------------------------------------------------------------------------


def check_r372(page, ctx):
    out = []
    for comp in page.components_named("Table"):
        columns = _array_items(comp, "columns")
        if len(columns) > TABLE_COLUMNS:
            _flag(
                out,
                "R372",
                columns[TABLE_COLUMNS][1],
                "keep a table to at most %d columns; this column is past the limit." % TABLE_COLUMNS,
            )
        for cell, line in columns:
            if isinstance(cell, str) and len(cell) > TABLE_HEADER_CHARS:
                _flag(
                    out,
                    "R372",
                    line,
                    "shorten this column header to at most %d characters; it has %d."
                    % (TABLE_HEADER_CHARS, len(cell)),
                )
        rows = _array_items(comp, "rows")
        if len(rows) > TABLE_ROWS:
            _flag(
                out,
                "R372",
                rows[TABLE_ROWS][1],
                "keep a table to at most %d rows; this row is past the limit." % TABLE_ROWS,
            )
        for row, line in rows:
            if not isinstance(row, list):
                continue
            if len(row) > TABLE_ROW_CELLS:
                _flag(
                    out,
                    "R372",
                    line,
                    "keep a row to at most %d cells; this one has %d." % (TABLE_ROW_CELLS, len(row)),
                )
            for cell in row:
                if isinstance(cell, str) and len(cell) > TABLE_CELL_CHARS:
                    _flag(
                        out,
                        "R372",
                        line,
                        "shorten this cell to at most %d characters; it has %d."
                        % (TABLE_CELL_CHARS, len(cell)),
                    )
    return out


# ---------------------------------------------------------------------------
# R374: callout tone and body
# ---------------------------------------------------------------------------


def _body_lines(comp):
    body = []
    for child in comp.children:
        if hasattr(child, "lines"):
            body.extend(child.lines)
    return body


def check_r374(page, ctx):
    out = []
    for comp in page.components_named("Callout"):
        tone, line = _attr_reader(comp)("tone")
        if tone is _MISSING or (tone is not _UNREADABLE and tone not in CALLOUT_TONES):
            _flag(
                out,
                "R374",
                line,
                "set `tone` to one of %s." % ", ".join(CALLOUT_TONES),
            )
        filled = [(number, text) for number, text in _body_lines(comp) if text.strip() != ""]
        if not filled:
            _flag(out, "R374", comp.line, "give this callout a body.")
            continue
        first = filled[0][0]
        last = filled[-1][0]
        text = "\n".join(t for number, t in _body_lines(comp) if first <= number <= last)
        if len(text) > CALLOUT_BODY_CHARS:
            _flag(
                out,
                "R374",
                first,
                "shorten this callout body to at most %d characters; it has %d."
                % (CALLOUT_BODY_CHARS, len(text)),
            )
    return out


# ---------------------------------------------------------------------------
# R377, R378: checklist
# ---------------------------------------------------------------------------

_CHECKLIST_FIELDS = [
    ("id", "str", CHECKLIST_ID_CHARS, 1, True),
    ("label", "str", CHECKLIST_LABEL_CHARS, 1, True),
    ("checked", "bool", None, 0, False),
    ("note", "str", CHECKLIST_NOTE_CHARS, 0, False),
]


def check_r377(page, ctx):
    out = []
    for comp in page.components_named("Checklist"):
        _check_items(out, "R377", comp, "items", CHECKLIST_ITEMS, _CHECKLIST_FIELDS, "checklist item")
    return out


def check_r378(page, ctx):
    out = []
    for comp in page.components_named("Checklist"):
        for item, line in _array_items(comp, "items"):
            if not isinstance(item, dict):
                continue
            label = item.get("label")
            if isinstance(label, str) and label != "" and not _opens_with_glyph(label):
                _flag(
                    out,
                    "R378",
                    line,
                    "open this label with its glyph and a space; the label is plain text.",
                )
            for name in ("label", "note"):
                value = item.get(name)
                if isinstance(value, str) and ("`" in value or "**" in value):
                    _flag(
                        out,
                        "R378",
                        line,
                        "write the %s as plain text, without backticks or `**`." % name,
                    )
    return out


# ---------------------------------------------------------------------------
# R380: code
# ---------------------------------------------------------------------------

_CODE_FIELDS = [
    ("code", "str", CODE_CHARS, 0, True),
    ("language", "str", LANGUAGE_CHARS, 0, False),
    ("filename", "str", FILENAME_CHARS, 0, False),
    ("caption", "str", CAPTION_CHARS, 0, False),
    ("maxLines", "int", MAX_LINES_TOP, 0, False),
]


def check_r380(page, ctx):
    out = []
    for comp in page.components_named("Code"):
        _check_fields(out, "R380", _attr_reader(comp), _CODE_FIELDS, "<Code>")
    return out


# ---------------------------------------------------------------------------
# R383, R384, R386: code tabs
# ---------------------------------------------------------------------------

_TAG_RE = re.compile(r"(?<!\w)<[A-Z]\w*(?=[\s/>])")

_TAB_FIELDS = [
    ("id", "str", TAB_ID_CHARS, 1, True),
    ("label", "str", TAB_LABEL_CHARS, 1, True),
    ("code", "str", CODE_CHARS, 0, True),
    ("language", "str", LANGUAGE_CHARS, 0, False),
    ("caption", "str", CAPTION_CHARS, 0, False),
    ("maxLines", "int", MAX_LINES_TOP, 0, False),
]


def check_r383(page, ctx):
    out = []
    for comp in page.components_named("CodeTabs"):
        attr = comp.attrs.get("tabs")
        if attr is None:
            continue
        if not attr.ok:
            if _TAG_RE.search(attr.raw or ""):
                _flag(
                    out,
                    "R383",
                    attr.line,
                    "keep a component out of `tabs`; a tab holds a code string only.",
                )
            continue
        for tab, line in _array_items(comp, "tabs"):
            if isinstance(tab, dict) and isinstance(tab.get("code"), str):
                if _TAG_RE.search(tab["code"]):
                    _flag(
                        out,
                        "R383",
                        line,
                        "keep a component out of a tab's `code`; a tab holds a code string only.",
                    )
    return out


def check_r384(page, ctx):
    out = []
    for comp in page.components_named("CodeTabs"):
        attr = comp.attrs.get("tabs")
        if attr is not None and attr.ok and isinstance(attr.value, list) and not attr.value:
            _flag(out, "R384", comp.line, "give this <CodeTabs> at least one tab.")
            continue
        _check_items(out, "R384", comp, "tabs", TABS_TOP, _TAB_FIELDS, "tab")
    return out


_EXTENSION_RE = re.compile(r"\.[A-Za-z0-9]+$")


def check_r386(page, ctx):
    out = []
    for comp in page.components_named("CodeTabs"):
        for tab, line in _array_items(comp, "tabs"):
            if not isinstance(tab, dict):
                continue
            label = tab.get("label")
            if not isinstance(label, str) or label == "":
                continue
            is_path = re.search(r"\s", label) is None and (
                "/" in label or _EXTENSION_RE.search(label) is not None
            )
            if not is_path:
                _flag(
                    out,
                    "R386",
                    line,
                    "write this tab's `label` as the file's path, without spaces.",
                )
    return out


# ---------------------------------------------------------------------------
# R387, R388, R389: annotated code
# ---------------------------------------------------------------------------

_LINES_RE = re.compile(r"^(\d+)(?:-(\d+))?$")


def _lines_problem(value, count):
    """Why an annotation's `lines` is wrong, or None. `count` is the number
    of lines of the code it points into, or None when that is not checked."""
    match = _LINES_RE.match(value) if isinstance(value, str) else None
    if match is None:
        return 'write `lines` as one line, "3", or a range, "3-5", counted from 1.'
    try:
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) is not None else start
    except ValueError:
        return "write `lines` with numbers that fit the code."
    if start < 1:
        return "count `lines` from 1."
    if count is not None and end > count:
        return "point `lines` inside the code, which has %d lines." % count
    return None


def _check_annotations(out, rule_id, comp, count, with_side):
    fields = [
        ("label", "str", ANNOTATION_LABEL_CHARS, 0, False),
        ("note", "str", ANNOTATION_NOTE_CHARS, 1, True),
    ]
    if with_side:
        fields.insert(0, ("side", "enum", DIFF_SIDES, 0, False))
    items = _check_items(out, rule_id, comp, "annotations", ANNOTATIONS_TOP, fields, "annotation")
    for annotation, line in items:
        if not isinstance(annotation, dict):
            continue
        if "lines" not in annotation:
            _flag(out, rule_id, line, "add the required `lines` to this annotation.")
            continue
        problem = _lines_problem(annotation["lines"], count)
        if problem:
            _flag(out, rule_id, line, problem)


def check_r387(page, ctx):
    out = []
    seen = set()
    for comp in page.components_named("AnnotatedCode"):
        attr = comp.attrs.get("annotations")
        if attr is None or (attr.ok and isinstance(attr.value, list) and not attr.value):
            _flag(out, "R387", comp.line, "add at least one annotation, or show this file as a code tab.")
        filename = comp.attrs.get("filename")
        if filename is not None and filename.ok and isinstance(filename.value, str) and filename.value != "":
            if filename.value in seen:
                _flag(
                    out,
                    "R387",
                    filename.line,
                    "show each file in one annotated block; `%s` is already shown." % filename.value,
                )
            seen.add(filename.value)
    return out


_ANNOTATED_FIELDS = [
    ("code", "str", CODE_CHARS, 0, True),
    ("filename", "str", FILENAME_CHARS, 0, False),
    ("language", "str", LANGUAGE_CHARS, 0, False),
]


def check_r388(page, ctx):
    out = []
    for comp in page.components_named("AnnotatedCode"):
        _check_fields(out, "R388", _attr_reader(comp), _ANNOTATED_FIELDS, "<AnnotatedCode>")
        code = comp.value("code")
        count = _code_line_count(code) if isinstance(code, str) else None
        if "annotations" in comp.attrs:
            _check_annotations(out, "R388", comp, count, False)
    return out


def _check_notes(out, rule_id, comp):
    for annotation, line in _array_items(comp, "annotations"):
        if not isinstance(annotation, dict):
            continue
        note = annotation.get("note")
        if isinstance(note, str) and note != "" and not _opens_with_glyph_and_lead_in(note):
            _flag(
                out,
                rule_id,
                line,
                "open this note with its glyph, a space and a bold lead-in.",
            )


def check_r389(page, ctx):
    out = []
    for comp in page.components_named("AnnotatedCode"):
        _check_notes(out, "R389", comp)
    return out


def check_r392(page, ctx):
    out = []
    for comp in page.components_named("Diff"):
        _check_notes(out, "R392", comp)
    return out


# ---------------------------------------------------------------------------
# R390: diff
# ---------------------------------------------------------------------------

_DIFF_FIELDS = [
    ("before", "str", CODE_CHARS, 0, True),
    ("after", "str", CODE_CHARS, 0, True),
    ("filename", "str", FILENAME_CHARS, 0, False),
    ("language", "str", LANGUAGE_CHARS, 0, False),
    ("mode", "enum", DIFF_MODES, 0, False),
]


def check_r390(page, ctx):
    out = []
    for comp in page.components_named("Diff"):
        _check_fields(out, "R390", _attr_reader(comp), _DIFF_FIELDS, "<Diff>")
        if "annotations" in comp.attrs:
            _check_annotations(out, "R390", comp, None, True)
    return out


# ---------------------------------------------------------------------------
# R394, R395, R396: diagram
# ---------------------------------------------------------------------------


def _fences(comp):
    found = []
    for child in comp.children:
        if hasattr(child, "fences"):
            found.extend(child.fences)
    return found


def _fence_body(fence):
    text = fence.text
    return text[:-1] if text.endswith("\n") else text


def check_r394(page, ctx):
    out = []
    for comp in page.components_named("Diagram"):
        for fence in _fences(comp):
            if fence.lang == "html":
                limit, name = DIAGRAM_HTML_CHARS, "html"
            elif fence.lang == "css":
                limit, name = DIAGRAM_CSS_CHARS, "css"
            else:
                continue
            length = len(_fence_body(fence))
            if length > limit:
                _flag(
                    out,
                    "R394",
                    fence.start_line,
                    "shorten this %s to at most %d characters; it has %d." % (name, limit, length),
                )
        _check_fields(
            out,
            "R394",
            _attr_reader(comp),
            [("caption", "str", DIAGRAM_CAPTION_CHARS, 0, False)],
            "<Diagram>",
        )
        for name in DIAGRAM_OLDER_ATTRS:
            attr = comp.attrs.get(name)
            if attr is not None:
                _flag(
                    out,
                    "R394",
                    attr.line,
                    "drop `%s`; the design does not use it, write the diagram as html and css." % name,
                )
    return out


def check_r395(page, ctx):
    out = []
    for comp in page.components_named("Diagram"):
        attr = comp.attrs.get("frame")
        if attr is not None:
            _flag(out, "R395", attr.line, "leave `frame` unset on a diagram.")
    return out


def check_r396(page, ctx):
    out = []
    if not page.folder.active:
        return out
    for comp in page.components_named("Diagram"):
        counts = {"html": 0, "css": 0}
        for child in comp.children:
            if not hasattr(child, "lines"):
                _flag(
                    out,
                    "R396",
                    child.line,
                    "keep only a ```html fence and a ```css fence between the diagram's tags.",
                )
                continue
            inside = set()
            for fence in child.fences:
                end = fence.end_line if fence.end_line is not None else child.end_line
                inside.update(range(fence.start_line, end + 1))
                if fence.lang not in counts:
                    _flag(
                        out,
                        "R396",
                        fence.start_line,
                        "use a ```html or a ```css fence here, not another kind of block.",
                    )
                    continue
                counts[fence.lang] += 1
                if counts[fence.lang] > 1:
                    _flag(
                        out,
                        "R396",
                        fence.start_line,
                        "keep one ```%s fence in a diagram." % fence.lang,
                    )
            for number, text in child.lines:
                if number not in inside and text.strip() != "":
                    _flag(
                        out,
                        "R396",
                        number,
                        "move this text out of the diagram; only the html and css fences belong between its tags.",
                    )
        if counts["html"] == 0:
            _flag(out, "R396", comp.line, "add the diagram's ```html fence between its tags.")
    return out


RULES = [
    Rule("R366", SOURCES["R366"], check_r366, kinds=None, langs=None),
    Rule("R369", SOURCES["R369"], check_r369, kinds=None, langs=None),
    Rule("R371", SOURCES["R371"], check_r371, kinds=None, langs=None),
    Rule("R372", SOURCES["R372"], check_r372, kinds=None, langs=None),
    Rule("R374", SOURCES["R374"], check_r374, kinds=None, langs=None),
    Rule("R377", SOURCES["R377"], check_r377, kinds=None, langs=None),
    Rule("R378", SOURCES["R378"], check_r378, kinds=None, langs=None),
    Rule("R380", SOURCES["R380"], check_r380, kinds=None, langs=None),
    Rule("R383", SOURCES["R383"], check_r383, kinds=None, langs=None),
    Rule("R384", SOURCES["R384"], check_r384, kinds=None, langs=None),
    Rule("R386", SOURCES["R386"], check_r386, kinds=None, langs=None),
    Rule("R387", SOURCES["R387"], check_r387, kinds=None, langs=None),
    Rule("R388", SOURCES["R388"], check_r388, kinds=None, langs=None),
    Rule("R389", SOURCES["R389"], check_r389, kinds=None, langs=None),
    Rule("R390", SOURCES["R390"], check_r390, kinds=None, langs=None),
    Rule("R392", SOURCES["R392"], check_r392, kinds=None, langs=None),
    Rule("R394", SOURCES["R394"], check_r394, kinds=None, langs=None),
    Rule("R395", SOURCES["R395"], check_r395, kinds=None, langs=None),
    Rule("R396", SOURCES["R396"], check_r396, kinds=None, langs=None),
]
