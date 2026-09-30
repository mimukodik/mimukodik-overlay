#!/usr/bin/env python3
"""check_page.py -- deterministic checker for an app-plan-design page.

Entry point of the app-plan-design quality checker. Reads a page (the MDX
folder form described in references/round-trip.md, "The MDX folder": a
``plan.mdx`` with frontmatter, components and markdown runs) through the
MDX front-end in ``mdx_page.py``, builds the view the rule modules read (a
``Page`` with ``headings``, ``callouts``, ``tables``, ``code_blocks``,
``line_kind``, ``sections()`` ...) on the file's own line numbers, and runs
every applicable rule module found under ``checks/``.

CLI:
    python3 check_page.py <folder | file.mdx> --kind {plan,register,runbook,recap,other} \
        --lang {hu,en} [--base FILE] [--change FILE] [--json]

Exit codes: 0 no findings, 1 findings, 2 usage/read error, 3 checker failure
(an exception during rule discovery or a rule's own check -- a bug in the
checker itself, never a finding about the page).
Python 3.9 compatible, standard library only.
"""

import argparse
import importlib
import json
import os
import pkgutil
import re
import sys

# Keep this run from writing __pycache__ into scripts/ and checks/: the
# script runs from inside the installed skill directory, which is inside the
# user's own repository. Must precede the first import of anything beside
# this file (the MDX front-end here, the rule modules under checks/ in
# _discover_and_register() below).
sys.dont_write_bytecode = True

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import mdx_page  # noqa: E402

# ---------------------------------------------------------------------------
# Emoji handling: match a single "glyph" as a person reads it, including a
# base emoji codepoint, an optional variation selector (U+FE0F, so a glyph
# such as U+26A0 U+FE0F counts as one glyph), an optional ZWJ sequence
# (so U+1F9D1 U+200D U+1F4BB counts as one glyph) and flag pairs of
# regional indicators.
# ---------------------------------------------------------------------------


def _u_range(a, b):
    return "\\U%08x-\\U%08x" % (a, b)


_EMOJI_CORE = (
    _u_range(0x1F300, 0x1FAFF)
    + _u_range(0x1F100, 0x1F2FF)  # enclosed alphanumeric/ideographic supplement: \U0001F198 etc.
    + _u_range(0x2600, 0x27BF)
    + _u_range(0x2B00, 0x2BFF)
    + _u_range(0x2300, 0x23FF)
    + _u_range(0x25A0, 0x25FF)
    + _u_range(0x2190, 0x21FF)
    + "\\u2B50"
)

_EMOJI_CHAR = "[" + _EMOJI_CORE + "]"
_VS16 = "\\uFE0F"
_ZWJ = "\\u200D"
_REGIONAL = "[\\U0001F1E6-\\U0001F1FF]"

_EMOJI_CLUSTER = (
    "(?:"
    + _REGIONAL
    + _REGIONAL
    + ")"
    + "|(?:"
    + _EMOJI_CHAR
    + _VS16
    + "?"
    + "(?:"
    + _ZWJ
    + _EMOJI_CHAR
    + _VS16
    + "?"
    + ")*)"
)

EMOJI_RE = re.compile(_EMOJI_CLUSTER)
LEADING_EMOJI_RE = re.compile("^(?:" + _EMOJI_CLUSTER + ")")

# The fixed markers: the glyph column of the table in references/design.md,
# "Glyphs and lead-ins" (lines 90-112).
FIXED_GLYPHS = {
    "\U0001F4CC",  # 📌
    "\U0001F3AF",  # 🎯
    "\U0001F517",  # 🔗
    "⚡",  # ⚡
    "\U0001F9ED",  # 🧭
    "✋",  # ✋
    "\U0001F4AC",  # 💬
    "\U0001F464",  # 👤
    "➡️",  # ➡️
    "\U0001F9EA",  # 🧪
    "\U0001F527",  # 🔧
    "\U0001F4C4",  # 📄
    "\U0001F4D8",  # 📘
    "✅",  # ✅
    "❌",  # ❌
    "⛔",  # ⛔
    "❓",  # ❓
    "⚠️",  # ⚠️
    "❗",  # ❗
    "\U0001F9F7",  # 🧷
    "\U0001F4DA",  # 📚
}

# A page's glyphs are sometimes written without the variation selector
# (⚠ instead of ⚠️); normalise before membership checks.


def _norm_glyph(g):
    if g is None:
        return g
    return g.replace("️", "")


FIXED_GLYPHS_NOVS = {_norm_glyph(g) for g in FIXED_GLYPHS}


def is_fixed_glyph(g):
    return _norm_glyph(g) in FIXED_GLYPHS_NOVS


def split_leading_glyph(text):
    """Split a leading emoji cluster (and the single space after it) off
    ``text``. Returns (glyph_or_None, rest_of_text)."""
    m = LEADING_EMOJI_RE.match(text)
    if not m:
        return None, text
    glyph = m.group(0)
    rest = text[m.end() :]
    if rest.startswith(" "):
        rest = rest[1:]
    return glyph, rest


LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)]*)\)")
IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]*)\)")
BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
STATUS_BADGE_RE = re.compile(
    r'<span data-type="status"(?:\s+data-color="([a-zA-Z]*)")?\s*>([^<]*)</span>'
)


def strip_link_spans(text):
    """Replace every ``[label](url)`` with just its label text, so a
    stray-glyph scan does not double count the link's own glyph."""
    return LINK_RE.sub(lambda m: m.group(1), text)


def iter_emoji_spans(text):
    return list(EMOJI_RE.finditer(text))


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


class Heading(object):
    def __init__(self, level, glyph, text, line, raw):
        self.level = level
        self.glyph = glyph
        self.text = text
        self.line = line
        self.raw = raw
        self.end_line = None  # filled in after all headings are known


class Callout(object):
    def __init__(self, form, ctype, start_line, end_line, body):
        self.form = form  # 'component' for a <Callout> of an MDX page
        self.ctype = ctype
        self.start_line = start_line
        self.end_line = end_line
        self.body = body  # list of (lineno, text)

    def body_text_lines(self):
        return [t for (_, t) in self.body]

    def first_content_line(self):
        for (ln, t) in self.body:
            if t.strip() != "":
                return ln, t
        return None, None


class Table(object):
    def __init__(self, header, header_line, sep_line, rows, row_lines, end_line):
        self.header = header
        self.header_line = header_line
        self.sep_line = sep_line
        self.rows = rows
        self.row_lines = row_lines
        self.end_line = end_line

    def data_row_count(self):
        return len(self.rows)


class CodeBlock(object):
    def __init__(self, lang, fence_len, start_line, end_line, content):
        self.lang = lang
        self.fence_len = fence_len
        self.start_line = start_line
        self.end_line = end_line
        self.content = content  # list of (lineno, text)

    def content_text(self):
        return "\n".join(t for (_, t) in self.content)


class ListItem(object):
    def __init__(self, indent, marker, rest, line, glyph, raw, num=None):
        self.indent = indent
        self.marker = marker  # '-' or 'num'
        self.rest = rest  # text after the leading glyph
        self.line = line
        self.glyph = glyph
        self.raw = raw  # full text after the bullet/number marker
        self.num = num  # the literal number written on a 'num' item, else None


class Link(object):
    def __init__(self, text, url, line):
        self.text = text
        self.url = url
        self.line = line


class Image(object):
    def __init__(self, alt, url, line):
        self.alt = alt
        self.url = url
        self.line = line


class Section(object):
    def __init__(self, heading, start_line, end_line):
        self.heading = heading
        self.start_line = start_line
        self.end_line = end_line


class Folder(object):
    """The folder a page belongs to: its ``name``, its sorted relative file
    list ``files`` and whether it counts (``active``: the argument was a
    folder or a file named ``plan.mdx``; rules on the folder return nothing
    when it is not)."""

    def __init__(self, name, files, active=True):
        self.name = name
        self.files = files
        self.active = active


class Page(object):
    def __init__(self, lines):
        self.lines = lines
        self.n = len(lines)
        self.path = "<page>"
        # the title comes from the frontmatter's title entry (build_view)
        self.title_line_no = None
        self.title_raw = ""
        self.title_glyph = None
        self.title_text = ""
        self.doc = None  # the MdxDoc (build_view)
        self.components = []  # every component, depth first (build_view)
        self.problems = []  # the MdxDoc's parse problems (build_view)
        self.folder = Folder("", [], False)
        self.headings = []
        self.dividers = []
        self.callouts = []
        self.tables = []
        self.code_blocks = []
        self.details_blocks = []
        self.list_items = []
        self.links = []
        self.images = []
        self.blockquote_groups = []
        self.paragraph_lines = []
        self.line_kind = ["blank"] * self.n

    def line(self, lineno):
        if lineno is None or lineno < 1 or lineno > self.n:
            return ""
        return self.lines[lineno - 1]

    def components_named(self, name):
        """Every component called ``name``, in document order."""
        return [c for c in self.components if c.name == name]

    def sections(self):
        """## sections in document order, each spanning up to (but not
        including) the next ## heading, or the end of the file."""
        h2 = [h for h in self.headings if h.level == 2]
        secs = []
        for i, h in enumerate(h2):
            end = (h2[i + 1].line - 1) if i + 1 < len(h2) else self.n
            secs.append(Section(h, h.line, end))
        return secs

    def opening_callout(self):
        if not self.callouts:
            return None
        first_heading_line = self.headings[0].line if self.headings else self.n + 1
        candidates = [c for c in self.callouts if c.start_line < first_heading_line]
        if not candidates:
            return None
        return min(candidates, key=lambda c: c.start_line)

    def in_section(self, lineno, section):
        return section.start_line <= lineno <= section.end_line

    def section_for_line(self, lineno):
        for s in self.sections():
            if self.in_section(lineno, s):
                return s
        return None


TABLE_SEP_RE = re.compile(r"^:?-+:?$")


def _split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    parts = re.split(r"(?<!\\)\|", s)
    return [p.strip() for p in parts]


def _is_table_sep_line(line):
    s = line.strip()
    if "-" not in s:
        return False
    cells = _split_row(line)
    if not cells:
        return False
    return all(TABLE_SEP_RE.match(c.strip()) != None for c in cells)


def _looks_like_table_line(line):
    s = line.strip()
    return "|" in s and s != ""


def find_tables_in_lines(lines, start_line, end_line):
    """Parse every markdown table (header line followed by a separator
    line, then data rows) within ``[start_line, end_line]`` (1-indexed,
    inclusive) of ``lines``.

    This is a plain, additive helper a rule module can call against raw
    lines when it needs the markdown tables of a span; it does not touch
    ``Page.tables``.
    """
    n = len(lines)
    end = min(end_line, n)
    tables = []
    i = start_line - 1
    while i < end:
        raw = lines[i]
        lineno = i + 1
        if (
            _looks_like_table_line(raw)
            and i + 1 < end
            and _is_table_sep_line(lines[i + 1])
        ):
            header = _split_row(raw)
            header_line = lineno
            sep_line = i + 2
            j = i + 2
            rows = []
            row_lines = []
            while j < end and _looks_like_table_line(lines[j]) and lines[j].strip() != "":
                rows.append(_split_row(lines[j]))
                row_lines.append(j + 1)
                j += 1
            tables.append(Table(header, header_line, sep_line, rows, row_lines, j))
            i = j
            continue
        i += 1
    return tables


def _parse_markdown_lines(page, numbers, texts):
    """The markdown pass over the lines of one run: ``texts`` are the run's
    lines, ``numbers`` their line numbers in the file. Headings, dividers,
    tables written as markdown, blockquotes, list items, fences and
    freestanding paragraph lines are recorded on ``page`` with the file's own
    line numbers; every line gets its ``line_kind``."""
    lines = texts
    n = len(lines)
    i = 0
    run_code_blocks = []
    while i < n:
        raw = lines[i]
        stripped = raw.strip()
        lineno = numbers[i]

        if stripped == "":
            i += 1
            continue

        # fenced code block
        m = re.match(r"^(`{3,})\s*([A-Za-z0-9_+\-]*)\s*$", raw)
        if m:
            fence = m.group(1)
            lang = m.group(2)
            content = []
            j = i + 1
            closed = False
            while j < n:
                mm = re.match(r"^(`{3,})\s*$", lines[j])
                if mm and len(mm.group(1)) >= len(fence):
                    closed = True
                    break
                content.append((numbers[j], lines[j]))
                j += 1
            end_line = numbers[j] if closed else None
            for k in range(i, (j + 1) if closed else n):
                page.line_kind[numbers[k] - 1] = "code"
            block = CodeBlock(lang, len(fence), lineno, end_line, content)
            page.code_blocks.append(block)
            run_code_blocks.append(block)
            i = (j + 1) if closed else n
            continue

        # divider
        if stripped == "---":
            page.dividers.append(lineno)
            page.line_kind[lineno - 1] = "divider"
            i += 1
            continue

        # heading
        m = re.match(r"^(#{1,6})\s+(.*)$", raw)
        if m:
            level = len(m.group(1))
            text = m.group(2)
            glyph, rest = split_leading_glyph(text)
            page.headings.append(Heading(level, glyph, rest, lineno, text))
            page.line_kind[lineno - 1] = "heading"
            i += 1
            continue

        # table (header line followed by a separator line)
        if (
            _looks_like_table_line(raw)
            and i + 1 < n
            and _is_table_sep_line(lines[i + 1])
        ):
            header = _split_row(raw)
            header_line = lineno
            sep_line = numbers[i + 1]
            j = i + 2
            rows = []
            row_lines = []
            while j < n and _looks_like_table_line(lines[j]) and lines[j].strip() != "":
                rows.append(_split_row(lines[j]))
                row_lines.append(numbers[j])
                j += 1
            for k in range(i, j):
                page.line_kind[numbers[k] - 1] = "table"
            page.tables.append(
                Table(header, header_line, sep_line, rows, row_lines, numbers[j - 1])
            )
            i = j
            continue

        # blockquote
        if raw.startswith("> "):
            qlines = []
            j = i
            while j < n and lines[j].startswith("> "):
                qlines.append((numbers[j], lines[j][2:]))
                page.line_kind[numbers[j] - 1] = "blockquote"
                j += 1
            page.blockquote_groups.append((lineno, qlines))
            i = j
            continue

        # bulleted list item
        m = re.match(r"^(\s*)-\s+(.*)$", raw)
        if m:
            indent = len(m.group(1))
            text = m.group(2)
            glyph, rest = split_leading_glyph(text)
            page.list_items.append(ListItem(indent, "-", rest, lineno, glyph, text))
            page.line_kind[lineno - 1] = "list"
            i += 1
            continue

        # numbered list item / step
        m = re.match(r"^(\s*)(\d+)\.\s+(.*)$", raw)
        if m:
            indent = len(m.group(1))
            text = m.group(3)
            glyph, rest = split_leading_glyph(text)
            page.list_items.append(
                ListItem(indent, "num", rest, lineno, glyph, text, num=int(m.group(2)))
            )
            page.line_kind[lineno - 1] = "list"
            i += 1
            continue

        # to-do list item, treated like a bullet for glyph purposes
        m = re.match(r"^(\s*)-\s+\[[ xX]\]\s+(.*)$", raw)
        if m:
            indent = len(m.group(1))
            text = m.group(2)
            glyph, rest = split_leading_glyph(text)
            page.list_items.append(ListItem(indent, "todo", rest, lineno, glyph, text))
            page.line_kind[lineno - 1] = "list"
            i += 1
            continue

        # anything else is a freestanding paragraph line
        page.line_kind[lineno - 1] = "paragraph"
        page.paragraph_lines.append(lineno)
        i += 1

    # links and images, scanned across every line of the run that is not
    # inside one of its fenced blocks (a code block's content is text a
    # reader copies, not prose).
    code_line_set = set()
    for cb in run_code_blocks:
        end = cb.end_line if cb.end_line else numbers[-1]
        for k in range(cb.start_line, end + 1):
            code_line_set.add(k)
    for idx, raw in enumerate(lines):
        lineno = numbers[idx]
        if lineno in code_line_set:
            continue
        for mm in IMAGE_RE.finditer(raw):
            page.images.append(Image(mm.group(1), mm.group(2), lineno))
        for mm in LINK_RE.finditer(raw):
            page.links.append(Link(mm.group(1), mm.group(2), lineno))


def _cell_text(cell):
    if isinstance(cell, str):
        return cell
    return json.dumps(cell, ensure_ascii=False)


def _string_list(value):
    if not isinstance(value, list):
        return []
    return [_cell_text(item) for item in value]


def _rows_of(value):
    if not isinstance(value, list):
        return []
    rows = []
    for row in value:
        if isinstance(row, list):
            rows.append([_cell_text(cell) for cell in row])
        else:
            rows.append([_cell_text(row)])
    return rows


def _callout_body(comp):
    body = []
    for child in comp.children:
        if isinstance(child, mdx_page.MarkdownRun):
            body.extend(child.lines)
    return body


def _code_lines(attr, line):
    """The lines of a code string attribute, each paired with the line the
    attribute starts on; empty when the attribute is missing or not ok."""
    if attr is None or not attr.ok or not isinstance(attr.value, str):
        return []
    parts = attr.value.split("\n")
    if parts and parts[-1] == "":
        parts = parts[:-1]
    return [(line, part) for part in parts]


def build_view(doc, lines):
    """The view the rule modules read, built from the MDX front-end's
    ``MdxDoc`` and its ``lines``, on the file's own line numbers."""
    page = Page(lines)
    page.doc = doc
    page.components = doc.components
    page.problems = doc.problems

    # title: the frontmatter's title entry
    for entry in doc.frontmatter or []:
        if entry.key == "title":
            title = entry.value if isinstance(entry.value, str) else entry.raw
            page.title_line_no = entry.line
            page.title_raw = title
            page.title_glyph, page.title_text = split_leading_glyph(title)
            break

    # markdown runs: the markdown pass on each run's lines
    for run in doc.runs:
        if run.lines:
            _parse_markdown_lines(
                page, [ln for (ln, _) in run.lines], [t for (_, t) in run.lines]
            )

    # components
    for comp in doc.components:
        end_line = comp.end_line
        if comp.name == "Callout":
            tone = comp.value("tone")
            ctype = tone if isinstance(tone, str) else None
            page.callouts.append(
                Callout("component", ctype, comp.line, end_line, _callout_body(comp))
            )
        elif comp.name == "Table":
            columns = comp.attrs.get("columns")
            rows = comp.attrs.get("rows")
            page.tables.append(
                Table(
                    _string_list(columns.value if columns is not None and columns.ok else None),
                    comp.line,
                    None,
                    _rows_of(rows.value if rows is not None and rows.ok else None),
                    list(rows.item_lines) if rows is not None and rows.ok else [],
                    end_line,
                )
            )
        elif comp.name == "Code":
            language = comp.value("language")
            code = comp.attrs.get("code")
            page.code_blocks.append(
                CodeBlock(
                    language if isinstance(language, str) else "",
                    0,
                    comp.line,
                    end_line,
                    _code_lines(code, code.line if code is not None else comp.line),
                )
            )
        elif comp.name == "Mermaid":
            source = comp.attrs.get("source")
            page.code_blocks.append(
                CodeBlock(
                    "mermaid",
                    0,
                    comp.line,
                    end_line,
                    _code_lines(source, source.line if source is not None else comp.line),
                )
            )
    page.callouts.sort(key=lambda c: c.start_line)
    page.tables.sort(key=lambda t: t.header_line)
    page.code_blocks.sort(key=lambda c: c.start_line)

    # line kinds of the lines the markdown pass does not read
    last = doc.frontmatter_end
    for number in range(1, min(last, page.n) + 1):
        page.line_kind[number - 1] = "frontmatter"
    for comp in doc.components:
        for number in range(comp.line, min(comp.tag_end_line, page.n) + 1):
            page.line_kind[number - 1] = "component"
        if comp.close_line is not None and comp.close_line <= page.n:
            page.line_kind[comp.close_line - 1] = "component"

    return page


# ---------------------------------------------------------------------------
# Findings, rules
# ---------------------------------------------------------------------------


class Finding(object):
    def __init__(self, rule, line, message, source):
        self.rule = rule
        self.line = line
        self.message = message
        self.source = source

    def as_text(self, path):
        return "%s:%s: %s %s [%s]" % (
            path,
            self.line if self.line is not None else "?",
            self.rule,
            self.message,
            self.source,
        )

    def as_dict(self):
        return {
            "rule": self.rule,
            "line": self.line,
            "message": self.message,
            "source": self.source,
        }


class Rule(object):
    def __init__(self, id, source, check, kinds=None, langs=None):
        self.id = id
        self.source = source
        self.check = check
        self.kinds = kinds  # None means every kind
        self.langs = langs  # None means every language
        self.module = None  # the checks/ module that registered it (discovery)

    def applies(self, kind, lang):
        if self.kinds is not None and kind not in self.kinds:
            return False
        if self.langs is not None and lang not in self.langs:
            return False
        return True


def finding(rule_source_map, rule_id, line, message):
    return Finding(rule_id, line, message, rule_source_map[rule_id])


ALL_RULES = []
RULE_SOURCES = {}


def register_rules(rules):
    for r in rules:
        ALL_RULES.append(r)
        RULE_SOURCES[r.id] = r.source


# ---------------------------------------------------------------------------
# Auto-discovery of checks/*.py, avoiding double-execution of this module
# whichever way it was loaded (as __main__ or as an imported module).
# ---------------------------------------------------------------------------

sys.modules.setdefault("check_page", sys.modules[__name__])


def _discover_and_register():
    import checks as _checks_pkg

    for _finder, name, _ispkg in sorted(
        pkgutil.iter_modules(_checks_pkg.__path__), key=lambda x: x[1]
    ):
        mod = importlib.import_module("checks." + name)
        rules = getattr(mod, "RULES", [])
        for r in rules:
            r.module = name
        register_rules(rules)


# A broken checks/*.py module (a syntax error, an import-time exception)
# must not crash the interpreter while it is still loading this file --
# that would print a raw traceback and exit 1, indistinguishable from "the
# page has findings" to whatever reads the exit code. Discovery runs here,
# at import time, same as before, but the exception is kept rather than
# raised immediately: analyze_text() re-raises it on first use, so main()
# can turn it into the checker-failure contract (exit 3) below.
_DISCOVERY_ERROR = None
try:
    _discover_and_register()
    ALL_RULES.sort(key=lambda r: r.id)
except Exception as e:
    _DISCOVERY_ERROR = e


# ---------------------------------------------------------------------------
# Analysis and CLI
# ---------------------------------------------------------------------------


KINDS = ["plan", "register", "runbook", "recap", "other"]
LANGS = ["hu", "en"]


def make_page(text, path="<page>", folder=None):
    """The view of a page's text; ``folder`` (a ``Folder``) makes the folder
    rules active, without it they are off."""
    doc = mdx_page.parse_mdx(text)
    page = build_view(doc, doc.lines)
    page.path = path
    if folder is not None:
        page.folder = folder
    return page


def run_rules(page, ctx):
    findings = []
    for rule in ALL_RULES:
        if not rule.applies(ctx["kind"], ctx["lang"]):
            continue
        result = rule.check(page, ctx)
        if result:
            findings.extend(result)
    return findings


def _line_key(page, line):
    if line is None:
        return None
    return page.line(line).strip()


def analyze_text(
    text,
    kind,
    lang,
    path="<page>",
    folder=None,
    base_text=None,
    base_path="<base>",
    change=None,
):
    """Check a page. With ``base_text`` every rule that applies also runs on
    the base page, and a draft finding whose rule id and whose stripped page
    line equal a base finding's is dropped. Returns ``(page, findings,
    left_out)``, ``left_out`` being how many findings were dropped."""
    if _DISCOVERY_ERROR is not None:
        raise _DISCOVERY_ERROR
    page = make_page(text, path, folder)
    base = None
    if base_text is not None:
        base = make_page(base_text, base_path)
    findings = run_rules(
        page, {"kind": kind, "lang": lang, "base": base, "change": change}
    )
    left_out = 0
    if base is not None:
        base_findings = run_rules(
            base, {"kind": kind, "lang": lang, "base": None, "change": None}
        )
        inherited = set((f.rule, _line_key(base, f.line)) for f in base_findings)
        kept = [f for f in findings if (f.rule, _line_key(page, f.line)) not in inherited]
        left_out = len(findings) - len(kept)
        findings = kept
    findings.sort(key=lambda f: (f.line if f.line is not None else 0, f.rule))
    return page, findings, left_out


class _ReadError(Exception):
    def __init__(self, path, reason):
        Exception.__init__(self, reason)
        self.path = path
        self.reason = reason


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise _ReadError(path, e)


def _folder_of(root):
    files = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            rel = os.path.relpath(os.path.join(dirpath, name), root)
            files.append(rel.replace(os.sep, "/"))
    files.sort()
    return Folder(os.path.basename(os.path.abspath(root)), files, True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="check_page.py")
    parser.add_argument("page", help="a folder holding plan.mdx, or an .mdx file")
    parser.add_argument("--kind", required=True, choices=KINDS)
    parser.add_argument("--lang", required=True, choices=LANGS)
    parser.add_argument("--base", help="the page as it was, for an update")
    parser.add_argument("--change", help="the diff of a recap's change")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.change is not None and args.kind != "recap":
            parser.error("--change is only accepted with --kind recap")
    except SystemExit as e:
        return e.code if e.code is not None else 2

    if os.path.isdir(args.page):
        page_path = os.path.join(args.page, "plan.mdx")
        root = args.page
    else:
        page_path = args.page
        root = os.path.dirname(os.path.abspath(page_path))
        if os.path.basename(page_path) != "plan.mdx":
            root = None
    try:
        text = _read_text(page_path)
        base_text = _read_text(args.base) if args.base is not None else None
        change = _read_text(args.change) if args.change is not None else None
    except _ReadError as e:
        sys.stderr.write("error: cannot read %s: %s\n" % (e.path, e.reason))
        return 2

    try:
        page, findings, left_out = analyze_text(
            text,
            args.kind,
            args.lang,
            path=page_path,
            folder=_folder_of(root) if root is not None else Folder("", [], False),
            base_text=base_text,
            base_path=args.base,
            change=change,
        )
    except Exception as e:
        sys.stderr.write("error: checker failed: %s: %s\n" % (type(e).__name__, e))
        return 3

    if args.json:
        print(json.dumps([f.as_dict() for f in findings], ensure_ascii=False, indent=2))
    else:
        for f in findings:
            print(f.as_text(page_path))

    if change is not None and not any(
        line.startswith("diff --git ") for line in change.split("\n")
    ):
        sys.stderr.write("note: --change holds no diff\n")
    if left_out:
        sys.stderr.write(
            "note: %d findings also in --base were left out\n" % left_out
        )

    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
