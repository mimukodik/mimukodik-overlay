"""R334-R336, R338-R347, R350, R351: the runbook skeleton's rules.

The rules read the page the way `references/skeleton-runbook.md` writes it.
A `##` section is told apart by its fixed marker, then by its first block:

* a fixed glyph or label: `0. In short` (the lightning glyph), the sources
  (the books glyph), the steps (the tools glyph, or the label
  `heading("steps")`), the escalation (the SOS glyph, or
  `heading("escalation")`) and Known gaps (the warning glyph, or
  `heading("known-gaps")`), the labels in either language;
* otherwise the first block: a `<Diagram>` is "how it works", a table whose
  first column is the ways table's first column is "the ways compared", one
  whose first column is the inputs table's first column is "what to collect";
* any other section is the constraint section (R343).

Every label, heading text and column name is read through `checks/labels.py`;
the module holds none of them, and no Hungarian character.

Where a finding sits: a wrong tone on the callout's tag line, a wrong lead-in
on the callout's first content line, a table defect on the table's tag line,
a row defect on the row's own line, a list defect on the item's own line, and
a part missing from a section on the section's heading line.
"""

import re

from check_page import Finding, Rule, split_leading_glyph
from checks.labels import columns, heading, label

SOURCES = {
    "R334": "skeleton-runbook.md:5",
    "R335": "skeleton-runbook.md:9",
    "R336": "skeleton-runbook.md:19-21",
    "R338": "skeleton-runbook.md:35-50",
    "R339": "skeleton-runbook.md:54-65",
    "R340": "skeleton-runbook.md:69-79",
    "R341": "skeleton-runbook.md:83-104",
    "R342": "skeleton-runbook.md:108-111",
    "R343": "skeleton-runbook.md:115-127",
    "R344": "skeleton-runbook.md:131-136",
    "R345": "skeleton-runbook.md:141",
    "R346": "skeleton-runbook.md:142",
    "R347": "skeleton-runbook.md:143",
    "R350": "skeleton-runbook.md:146",
    "R351": "skeleton-runbook.md:147",
}

NOT_CHECKED = [
    (
        "R335",
        "the issue-key prefix is optional (OQ-22): the skeleton's frontmatter "
        "template still writes it unconditionally, so only the glyph, the "
        "subject, the colon and the question after it are read; whether the "
        "part after the colon is the question the document answers is judgement",
    ),
    (
        "R339",
        "the ways table's State cells are not read (OQ-14): the skeleton fills "
        "them with verdict glyphs while design.md asks for a state label there, "
        "and the skill does not settle which one holds",
    ),
    (
        "R343",
        "the two-sentence cap on the constraint section's paragraph is not "
        "checked (OQ-10): the skill defines no sentence splitter",
    ),
    (
        "R344",
        "the issue key in a What-to-do cell is not checked (OQ-23): the key is "
        "written only where the request names an issue",
    ),
    (
        "R351",
        "the issue key in a What-to-do cell is not checked (OQ-23): the key is "
        "written only where the request names an issue",
    ),
    (
        "R351",
        "Known gaps may be followed by the sources section (OQ-24): design.md "
        "makes the sources the last numbered section, so only the sources are "
        "let through after the gaps; the open questions are a `###` heading "
        "inside the section before them",
    ),
]

# ---------------------------------------------------------------------------
# Glyphs and patterns
# ---------------------------------------------------------------------------

_VS16 = "️"
_IN_SHORT = "⚡"
_SOURCES_GLYPH = "\U0001F4DA"
_STEPS_GLYPH = "\U0001F6E0" + _VS16
_ESCALATION_GLYPH = "\U0001F198"
_GAPS_GLYPH = "⚠" + _VS16
_LINK_GLYPH = "\U0001F517"
_TOOL_GLYPH = "\U0001F527"
_WARNING_GLYPH = "⚠" + _VS16
_COMPASS_GLYPH = "\U0001F9ED"
_TRAP_GLYPH = "❗"
_CHECK_GLYPH = "✅"
_BROKEN_GLYPH = "❌"
_OWNED_GLYPH = "\U0001F9F7"
_CLOCK_GLYPH = "⏱" + _VS16
_PERSON_GLYPH = "\U0001F464"

# skeleton-runbook.md:21, the opening callout's bold label (the Hungarian
# twin writes it the same way).
_ISSUE_LABEL = "Issue:"
_MIDDLE_DOT = "·"

_LANGS = ("en", "hu")

_BOLD_LEAD_RE = re.compile(r"^\*\*([^*]+)\*\*\s*(.*)$")
_HEADING_NUMBER_RE = re.compile(r"^\d+\.\s+")
_HEADING_ONLY_NUMBER_RE = re.compile(r"^(\d+)\.(?:\s|$)")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_LINK_ONLY_RE = re.compile(r"^\[([^\]]*)\]\(([^)]*)\)\s*$")
# The issue key of the inventory's R351 row (OQ-23).
_ISSUE_KEY = r"[A-Z][A-Z0-9]+-\d+"
_ISSUE_LINK_TEXT_RE = re.compile(r"^%s %s .+$" % (_ISSUE_KEY, _MIDDLE_DOT))
# The inventory's R335 pattern, after the glyph: `(<prefix> · )?[^:]+: .+`.
_TITLE_RE = re.compile(r"^[^:]+: .*\S")
_WAY_CELL_RE = re.compile(r"^[A-Z]\) \S")
_GAP_ID_RE = re.compile(r"^H\d+$")

# The order of the sections that hold a fixed place (the constraint section
# is left out: R350 places it).
_ORDER = ["how", "ways", "inputs", "steps", "escalation", "gaps"]

_GLYPH_KINDS = (
    (_IN_SHORT, "in-short"),
    (_SOURCES_GLYPH, "sources"),
    (_STEPS_GLYPH, "steps"),
    (_ESCALATION_GLYPH, "escalation"),
    (_GAPS_GLYPH, "gaps"),
)
_LABEL_KINDS = (
    ("in-short", "in-short"),
    ("sources", "sources"),
    ("steps", "steps"),
    ("escalation", "escalation"),
    ("known-gaps", "gaps"),
)

_WAYS_FIRST = set(columns("ways", lang)[0] for lang in _LANGS)
_INPUTS_FIRST = set(columns("inputs", lang)[0] for lang in _LANGS)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _bare(glyph):
    return glyph.replace(_VS16, "")


def _glyph_is(glyph, wanted):
    return glyph is not None and _bare(glyph) == _bare(wanted)


def _lead(text):
    """(glyph or None, bold label or None, rest) of `<glyph> **<label>** <rest>`."""
    glyph, rest = split_leading_glyph(text.strip())
    match = _BOLD_LEAD_RE.match(rest)
    if match:
        return glyph, match.group(1), match.group(2)
    return glyph, None, rest


def _has_path(text):
    """Whether `text` holds an inline code span that is a path: no space, and a
    slash or a dot between two characters."""
    for span in _INLINE_CODE_RE.findall(text):
        if re.search(r"\s", span):
            continue
        if "/" in span or re.search(r"\w\.\w", span):
            return True
    return False


def _heading_rest(h):
    """A heading's text without its glyph and its number."""
    return _HEADING_NUMBER_RE.sub("", h.text.strip(), count=1).strip()


def _is_label(text, wanted):
    return text == wanted or text.startswith(wanted + ":")


def _next_nonblank(page, line):
    for number in range(line + 1, page.n + 1):
        if page.line(number).strip() != "":
            return number
    return None


def _table_at(page, line):
    for table in page.tables:
        if table.header_line == line:
            return table
    return None


def _row_line(table, index):
    if index < len(table.row_lines):
        return table.row_lines[index]
    return table.header_line


def _callout_after(page, table):
    """The callout that starts on the first non-blank line after `table`."""
    end = table.end_line if table.end_line is not None else table.header_line
    line = _next_nonblank(page, end)
    if line is None:
        return None
    for callout in page.callouts:
        if callout.start_line == line:
            return callout
    return None


def _code_block_at(page, line):
    if line is None:
        return None
    for block in page.code_blocks:
        if block.start_line == line:
            return block
    return None


class _Out(object):
    """The findings of one rule, one per line, the messages of a line joined."""

    def __init__(self, rule_id):
        self.rule_id = rule_id
        self.lines = []
        self.notes = {}

    def add(self, line, message):
        if line not in self.notes:
            self.lines.append(line)
            self.notes[line] = []
        if message not in self.notes[line]:
            self.notes[line].append(message)

    def findings(self):
        return [
            Finding(self.rule_id, line, "; ".join(self.notes[line]) + ".", SOURCES[self.rule_id])
            for line in sorted(self.lines)
        ]


# ---------------------------------------------------------------------------
# The sections
# ---------------------------------------------------------------------------


class _Sec(object):
    def __init__(self, section, kind):
        self.heading = section.heading
        self.start = section.start_line
        self.end = section.end_line
        self.kind = kind


def _top_components(page):
    return [c for c in page.components if c.parent is None]


def _spans(page):
    spans = []
    for comp in _top_components(page):
        end = comp.end_line if comp.end_line is not None else comp.tag_end_line
        spans.append((comp.line, end))
    return spans


def _inside(spans, line):
    for start, end in spans:
        if start <= line <= end:
            return True
    return False


def _first_block(page, section, tops, spans):
    """The first block of a section after its heading: a `("table", Table)`,
    a `("diagram", None)` or a `("text", None)`; None for an empty section."""
    inside = [c for c in tops if section.start_line < c.line <= section.end_line]
    first_comp = min(inside, key=lambda c: c.line) if inside else None
    text_line = None
    for line in range(section.start_line + 1, section.end_line + 1):
        if _inside(spans, line):
            continue
        if page.line_kind[line - 1] in ("blank", "divider"):
            continue
        text_line = line
        break
    if first_comp is not None and (text_line is None or first_comp.line < text_line):
        if first_comp.name == "Diagram":
            return ("diagram", None)
        if first_comp.name == "Table":
            return ("table", _table_at(page, first_comp.line))
        return ("text", None)
    if text_line is not None:
        if page.line_kind[text_line - 1] == "table":
            return ("table", _table_at(page, text_line))
        return ("text", None)
    return None


def _kind_of(page, section, tops, spans):
    h = section.heading
    for glyph, kind in _GLYPH_KINDS:
        if _glyph_is(h.glyph, glyph):
            return kind
    text = _heading_rest(h)
    for key, kind in _LABEL_KINDS:
        for lang in _LANGS:
            if _is_label(text, heading(key, lang)):
                return kind
    block = _first_block(page, section, tops, spans)
    if block is not None:
        if block[0] == "diagram":
            return "how"
        if block[0] == "table" and block[1] is not None and block[1].header:
            first = block[1].header[0].strip()
            if first in _WAYS_FIRST:
                return "ways"
            if first in _INPUTS_FIRST:
                return "inputs"
    # the template marks it by its ids only: the s6-constraint table, the s6-limit callout
    for comp in tops:
        if not (section.start_line < comp.line <= section.end_line):
            continue
        cid = comp.value("id")
        if not isinstance(cid, str):
            continue
        if comp.name == "Table" and cid.endswith("-constraint"):
            return "constraint"
        if comp.name == "Callout" and cid.endswith("-limit"):
            return "constraint"
    return "other"


def _sections(page):
    tops = _top_components(page)
    spans = _spans(page)
    return [_Sec(s, _kind_of(page, s, tops, spans)) for s in page.sections()]


def _of_kind(secs, kind):
    return [s for s in secs if s.kind == kind]


def _items(page, sec, marker, spans):
    """The list items of one marker (`-` or `num`) at the left margin of a
    section, outside every component."""
    return [
        item
        for item in page.list_items
        if sec.start <= item.line <= sec.end
        and item.marker == marker
        and item.indent == 0
        and not _inside(spans, item.line)
    ]


def _tables_in(page, sec):
    return [t for t in page.tables if sec.start <= t.header_line <= sec.end]


def _table_with_first(page, firsts):
    return [t for t in page.tables if t.header and t.header[0].strip() in firsts]


def _column_defect(table, want, fixed):
    """A message when the table's columns are not `want` (the positions in
    `fixed` are compared, the others are free), else None."""
    have = [c.strip() for c in table.header]
    if len(have) == len(want) and all(have[i] == want[i] for i in fixed):
        return None
    shown = ", ".join(want[i] if i in fixed else "(free)" for i in range(len(want)))
    return "give the table the columns %s" % shown


# ---------------------------------------------------------------------------
# R334, R335, R336
# ---------------------------------------------------------------------------


def check_r334(page, ctx):
    out = _Out("R334")
    secs = _sections(page)
    furthest = -1
    for sec in secs:
        if sec.kind not in _ORDER:
            continue
        rank = _ORDER.index(sec.kind)
        if rank < furthest:
            out.add(
                sec.heading.line,
                "move this section to its place: how it works, the ways compared, "
                "what to collect, the steps, the escalation, the known gaps",
            )
        furthest = max(furthest, rank)
    previous = None
    for sec in secs:
        match = _HEADING_ONLY_NUMBER_RE.match(sec.heading.text.strip())
        if not match:
            continue
        number = int(match.group(1))
        if previous is not None and number != previous + 1:
            out.add(
                sec.heading.line,
                "number the sections consecutively: this one follows %d, so it is %d"
                % (previous, previous + 1),
            )
            break
        previous = number
    return out.findings()


def check_r335(page, ctx):
    if page.title_line_no is None:
        return []
    problems = []
    if page.title_glyph is None:
        problems.append("start the title with the topic glyph")
    if not _TITLE_RE.match(page.title_text.strip()):
        problems.append(
            "write the title as `<topic glyph> <subject>: <the question the "
            "document answers>`, with an optional `<prefix> %s ` before the subject"
            % _MIDDLE_DOT
        )
    if not problems:
        return []
    return [
        Finding("R335", page.title_line_no, "; ".join(problems) + ".", SOURCES["R335"])
    ]


def check_r336(page, ctx):
    opening = page.opening_callout()
    if opening is None:
        return []
    out = _Out("R336")
    for line, text in opening.body:
        glyph, name, rest = _lead(text)
        if not (_glyph_is(glyph, _LINK_GLYPH) and name == _ISSUE_LABEL):
            continue
        match = _LINK_ONLY_RE.match(rest.strip())
        link_text = None
        if match and match.group(2).strip():
            link_text = split_leading_glyph(match.group(1).strip())[1]
        if link_text is None or not _ISSUE_LINK_TEXT_RE.match(link_text):
            out.add(
                line,
                "write the issue line as `%s **%s** [<ISSUE-KEY> %s <issue title>](<issue link>)`"
                % (_LINK_GLYPH, _ISSUE_LABEL, _MIDDLE_DOT),
            )
    return out.findings()


# ---------------------------------------------------------------------------
# R338, R345: how it works
# ---------------------------------------------------------------------------


def check_r338(page, ctx):
    out = _Out("R338")
    spans = _spans(page)
    for sec in _of_kind(_sections(page), "how"):
        items = _items(page, sec, "-", spans)
        mechanism = [i for i in items if _glyph_is(i.glyph, _TOOL_GLYPH)]
        edges = [i for i in items if _glyph_is(i.glyph, _WARNING_GLYPH)]
        if not mechanism:
            out.add(sec.heading.line, "add the %s bullets that say what each part does" % _TOOL_GLYPH)
        if not edges:
            out.add(sec.heading.line, "add a %s bullet for the edge" % _WARNING_GLYPH)
        for item in mechanism:
            if not _has_path(item.raw):
                out.add(item.line, "name the file that implements it, as a path in inline code")
            if edges and item.line > min(e.line for e in edges):
                out.add(item.line, "put the %s bullets before the %s bullets" % (_TOOL_GLYPH, _WARNING_GLYPH))
    return out.findings()


def check_r345(page, ctx):
    out = _Out("R345")
    spans = _spans(page)
    tops = _top_components(page)
    secs = _sections(page)
    steps = _of_kind(secs, "steps")
    for sec in _of_kind(secs, "how"):
        diagrams = [c for c in tops if c.name == "Diagram" and sec.start < c.line <= sec.end]
        for extra in diagrams[1:]:
            out.add(extra.line, "keep one diagram in this section")
        for item in _items(page, sec, "-", spans):
            if _glyph_is(item.glyph, _TOOL_GLYPH) and not _has_path(item.raw):
                out.add(item.line, "name the file behind the claim, as a path in inline code")
        if steps and sec.start > steps[0].start:
            out.add(sec.heading.line, "put how it works before the steps")
    return out.findings()


# ---------------------------------------------------------------------------
# R339, R346: the ways
# ---------------------------------------------------------------------------


def _recommendation_defects(page, table, lang, with_label):
    """[(line, message)] for the callout that must follow a ways table."""
    callout = _callout_after(page, table)
    if callout is None:
        return [
            (
                table.header_line,
                "put a decision callout led by %s directly after the ways table" % _COMPASS_GLYPH,
            )
        ]
    found = []
    if callout.ctype != "decision":
        found.append((callout.start_line, 'give the recommendation callout tone="decision"'))
    line, text = callout.first_content_line()
    if line is None:
        found.append((callout.start_line, "write the recommendation in the callout"))
        return found
    glyph, name, _rest = _lead(text)
    if not _glyph_is(glyph, _COMPASS_GLYPH):
        found.append((line, "open the recommendation with %s" % _COMPASS_GLYPH))
    if with_label and name != label("recommendation", lang):
        found.append((line, "open the recommendation with **%s**" % label("recommendation", lang)))
    return found


def check_r339(page, ctx):
    lang = ctx["lang"]
    out = _Out("R339")
    for table in _table_with_first(page, _WAYS_FIRST):
        message = _column_defect(table, columns("ways", lang), (0, 2, 3))
        if message:
            out.add(table.header_line, message)
        for index, cells in enumerate(table.rows):
            glyph, rest = split_leading_glyph(cells[0].strip()) if cells else (None, "")
            if glyph is None or not _WAY_CELL_RE.match(rest):
                out.add(
                    _row_line(table, index),
                    "open the first cell with a glyph, a letter and a bracket: `<glyph> A) <way>`",
                )
        for line, note in _recommendation_defects(page, table, lang, True):
            out.add(line, note)
    return out.findings()


def check_r346(page, ctx):
    lang = ctx["lang"]
    out = _Out("R346")
    tables = _table_with_first(page, _WAYS_FIRST)
    for extra in tables[1:]:
        out.add(extra.header_line, "compare the ways in one table: merge this table into the first")
    for table in tables:
        for line, note in _recommendation_defects(page, table, lang, False):
            out.add(line, note)
    return out.findings()


# ---------------------------------------------------------------------------
# R340, R347: the inputs
# ---------------------------------------------------------------------------


def check_r340(page, ctx):
    lang = ctx["lang"]
    out = _Out("R340")
    for table in _table_with_first(page, _INPUTS_FIRST):
        message = _column_defect(table, columns("inputs", lang), (0, 1, 2))
        if message:
            out.add(table.header_line, message)
        for index, cells in enumerate(table.rows):
            if len(cells) > 3 and not _INLINE_CODE_RE.search(cells[3]):
                out.add(_row_line(table, index), "write this case's value in inline code")
        trap = _callout_after(page, table)
        if trap is None:
            continue
        if trap.ctype != "warning":
            out.add(trap.start_line, 'give the trap callout tone="warning"')
        line, text = trap.first_content_line()
        if line is not None and not _glyph_is(_lead(text)[0], _TRAP_GLYPH):
            out.add(line, "open the trap with %s" % _TRAP_GLYPH)
    return out.findings()


def check_r347(page, ctx):
    out = _Out("R347")
    steps = _of_kind(_sections(page), "steps")
    for table in _table_with_first(page, _INPUTS_FIRST):
        if steps and table.header_line > steps[0].start:
            out.add(table.header_line, "collect the inputs before the steps")
        for index, cells in enumerate(table.rows):
            if any(cell.strip() == "" for cell in cells):
                out.add(_row_line(table, index), "fill every cell of the inputs table")
    return out.findings()


# ---------------------------------------------------------------------------
# R341: the steps
# ---------------------------------------------------------------------------


def check_r341(page, ctx):
    lang = ctx["lang"]
    out = _Out("R341")
    spans = _spans(page)
    want = heading("steps", lang)
    for sec in _of_kind(_sections(page), "steps"):
        h = sec.heading
        if not _glyph_is(h.glyph, _STEPS_GLYPH):
            out.add(h.line, "open the heading with %s" % _STEPS_GLYPH)
        if not _heading_rest(h).startswith(want + ":"):
            out.add(h.line, "head the section `%s: <what is done>`" % want)
        steps = _items(page, sec, "num", spans)
        if not steps:
            out.add(h.line, "write the steps as a numbered list")
            continue
        for step in steps:
            _glyph, name, _rest = _lead(step.raw)
            if name is None or not name.endswith(":"):
                out.add(step.line, "open the step with a bold lead-in that ends in a colon")
        last = steps[-1]
        if not _glyph_is(last.glyph, _CHECK_GLYPH):
            out.add(last.line, "open the last step with %s: it is the final check" % _CHECK_GLYPH)
        fence = _code_block_at(page, _next_nonblank(page, last.line))
        if fence is None:
            out.add(last.line, "put the check's command in a fenced block right after the last step")
        elif fence.end_line is not None:
            after = _next_nonblank(page, fence.end_line)
            if after is None or page.line_kind[after - 1] != "paragraph":
                out.add(
                    last.line,
                    "follow the command with a line that gives the expected output "
                    "and what the reader sees once it holds",
                )
    return out.findings()


# ---------------------------------------------------------------------------
# R342: the escalation
# ---------------------------------------------------------------------------


def check_r342(page, ctx):
    lang = ctx["lang"]
    out = _Out("R342")
    spans = _spans(page)
    want = heading("escalation", lang)
    expected = (("when", _CLOCK_GLYPH), ("to-whom", _PERSON_GLYPH))
    for sec in _of_kind(_sections(page), "escalation"):
        h = sec.heading
        if not _glyph_is(h.glyph, _ESCALATION_GLYPH):
            out.add(h.line, "open the heading with %s" % _ESCALATION_GLYPH)
        if not _heading_rest(h).startswith(want + ":"):
            out.add(h.line, "head the section `%s: <who takes over, and when>`" % want)
        seen = set()
        for item in _items(page, sec, "-", spans):
            _glyph, name, _rest = _lead(item.raw)
            key = None
            for candidate, glyph in expected:
                if _glyph_is(item.glyph, glyph) or name in [label(candidate, other) for other in _LANGS]:
                    key = candidate
                    break
            if key is None:
                out.add(item.line, "keep only the two bullets: %s and %s" % (_bullet(expected[0], lang), _bullet(expected[1], lang)))
                continue
            if key in seen:
                out.add(item.line, "keep one %s bullet" % label(key, lang))
                continue
            seen.add(key)
            glyph = dict(expected)[key]
            if not _glyph_is(item.glyph, glyph):
                out.add(item.line, "open the bullet with %s" % glyph)
            if name != label(key, lang):
                out.add(item.line, "label the bullet **%s**" % label(key, lang))
        for key, glyph in expected:
            if key not in seen:
                out.add(h.line, "add the bullet %s" % _bullet((key, glyph), lang))
    return out.findings()


def _bullet(pair, lang):
    key, glyph = pair
    return "%s **%s**" % (glyph, label(key, lang))


# ---------------------------------------------------------------------------
# R343: the constraint section
# ---------------------------------------------------------------------------


def check_r343(page, ctx):
    out = _Out("R343")
    spans = _spans(page)
    for sec in _of_kind(_sections(page), "constraint"):
        h = sec.heading
        paragraphs = [
            line
            for line in page.paragraph_lines
            if sec.start < line <= sec.end and not _inside(spans, line)
        ]
        if not paragraphs:
            out.add(h.line, "add a paragraph on who hits the constraint and why")
        if not _tables_in(page, sec):
            out.add(h.line, "add a table")
        callouts = [c for c in page.callouts if sec.start <= c.start_line <= sec.end]
        if not callouts:
            out.add(h.line, "add a warning callout for the limit")
            continue
        callout = callouts[0]
        if callout.ctype != "warning":
            out.add(callout.start_line, 'give the limit callout tone="warning"')
        line, text = callout.first_content_line()
        if line is not None and not _glyph_is(_lead(text)[0], _WARNING_GLYPH):
            out.add(line, "open the limit with %s" % _WARNING_GLYPH)
    return out.findings()


# ---------------------------------------------------------------------------
# R344: Known gaps
# ---------------------------------------------------------------------------


def check_r344(page, ctx):
    lang = ctx["lang"]
    out = _Out("R344")
    want = heading("known-gaps", lang)
    for sec in _of_kind(_sections(page), "gaps"):
        h = sec.heading
        if not _glyph_is(h.glyph, _GAPS_GLYPH):
            out.add(h.line, "open the heading with %s" % _GAPS_GLYPH)
        if _heading_rest(h) != want:
            out.add(h.line, "head the section `%s`" % want)
        tables = _tables_in(page, sec)
        if not tables:
            out.add(h.line, "add the gaps table")
            continue
        table = tables[0]
        message = _column_defect(table, columns("gaps", lang), (0, 1, 2))
        if message:
            out.add(table.header_line, message)
        for index, cells in enumerate(table.rows):
            line = _row_line(table, index)
            if not cells or not _GAP_ID_RE.match(cells[0].strip().strip("`").strip()):
                out.add(line, "give the row an H ID such as H1")
            gap = cells[1].strip() if len(cells) > 1 else ""
            glyph = split_leading_glyph(gap)[0]
            if not (_glyph_is(glyph, _BROKEN_GLYPH) or _glyph_is(glyph, _OWNED_GLYPH)):
                out.add(
                    line,
                    "open the gap with %s for what is broken now or %s for what another issue owns"
                    % (_BROKEN_GLYPH, _OWNED_GLYPH),
                )
    return out.findings()


# ---------------------------------------------------------------------------
# R350, R351: what follows Known gaps
# ---------------------------------------------------------------------------


def _after_gaps(secs):
    gaps = _of_kind(secs, "gaps")
    if not gaps:
        return None, []
    first = gaps[0]
    return first, [s for s in secs if s.start > first.start and s.kind != "sources"]


def check_r350(page, ctx):
    out = _Out("R350")
    _gaps, after = _after_gaps(_sections(page))
    for sec in after:
        out.add(sec.heading.line, "move this section before Known gaps")
    return out.findings()


def check_r351(page, ctx):
    out = _Out("R351")
    gaps, after = _after_gaps(_sections(page))
    if gaps is not None and after:
        out.add(gaps.heading.line, "put Known gaps last, before only the sources")
    return out.findings()


RULES = [
    Rule("R334", SOURCES["R334"], check_r334, kinds=["runbook"], langs=None),
    Rule("R335", SOURCES["R335"], check_r335, kinds=["runbook"], langs=None),
    Rule("R336", SOURCES["R336"], check_r336, kinds=["runbook"], langs=None),
    Rule("R338", SOURCES["R338"], check_r338, kinds=["runbook"], langs=None),
    Rule("R339", SOURCES["R339"], check_r339, kinds=["runbook"], langs=None),
    Rule("R340", SOURCES["R340"], check_r340, kinds=["runbook"], langs=None),
    Rule("R341", SOURCES["R341"], check_r341, kinds=["runbook"], langs=None),
    Rule("R342", SOURCES["R342"], check_r342, kinds=["runbook"], langs=None),
    Rule("R343", SOURCES["R343"], check_r343, kinds=["runbook"], langs=None),
    Rule("R344", SOURCES["R344"], check_r344, kinds=["runbook"], langs=None),
    Rule("R345", SOURCES["R345"], check_r345, kinds=["runbook"], langs=None),
    Rule("R346", SOURCES["R346"], check_r346, kinds=["runbook"], langs=None),
    Rule("R347", SOURCES["R347"], check_r347, kinds=["runbook"], langs=None),
    Rule("R350", SOURCES["R350"], check_r350, kinds=["runbook"], langs=None),
    Rule("R351", SOURCES["R351"], check_r351, kinds=["runbook"], langs=None),
]
