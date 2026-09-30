#!/usr/bin/env python3
"""check_page.py -- deterministic checker for a docmost-design page.

Entry point and markdown parser for the docmost-design quality checker.
Reads a page (the import-file form described in references/round-trip.md,
"The import file": first line ``# <glyph> <title>``, then the body) and
runs every applicable rule module found under ``checks/``.

CLI:
    python3 check_page.py <page.md> --kind {how-to,runbook,plan,register,rework,other} \
        --lang {hu,en} [--json]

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

# Keep this run from writing __pycache__ into checks/: in Codex this script
# runs from inside the installed skill directory, which is inside the
# user's own repository. Must precede the first import of anything under
# checks/, which happens in _discover_and_register() below.
sys.dont_write_bytecode = True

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
    "\U0001F4CE",  # 📎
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
        self.form = form  # 'fence' or 'html'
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


class Details(object):
    def __init__(self, start_line, end_line, summary_line, summary_text):
        self.start_line = start_line
        self.end_line = end_line
        self.summary_line = summary_line
        self.summary_text = summary_text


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


class Page(object):
    def __init__(self, lines):
        self.lines = lines
        self.n = len(lines)
        self.path = "<page>"
        self.title_line_no = 1 if lines else None
        self.title_raw = lines[0] if lines else ""
        self.title_glyph = None
        self.title_text = ""
        if self.title_raw.startswith("# "):
            after_hash = self.title_raw[2:]
            self.title_glyph, self.title_text = split_leading_glyph(after_hash)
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

    ``parse_page``'s top-level loop treats a whole ``<details>...</details>``
    or callout block as one opaque span (its own ``line_kind``), so a table
    nested inside one -- the plan skeleton's facts and user-story tables --
    never reaches ``Page.tables``. This is a plain, additive helper a rule
    module can call against the raw lines of such a span when it needs the
    table that lives inside it; it does not touch ``parse_page`` or
    ``Page.tables`` themselves.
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


def parse_page(lines):
    n = len(lines)
    page = Page(lines)
    i = 0
    if n and lines[0].startswith("# "):
        # Line 1 is the page title (round-trip.md, "The import file"), not a
        # heading in the body: the import turns it into `title` and removes
        # it from the body, so it must never be parsed as a level-1 heading.
        page.line_kind[0] = "title"
        i = 1
    while i < n:
        raw = lines[i]
        stripped = raw.strip()
        lineno = i + 1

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
                content.append((j + 1, lines[j]))
                j += 1
            end_line = (j + 1) if closed else None
            for k in range(i, (j + 1) if closed else n):
                page.line_kind[k] = "code"
            page.code_blocks.append(
                CodeBlock(lang, len(fence), lineno, end_line, content)
            )
            i = (j + 1) if closed else n
            continue

        # markdown callout fence
        m = re.match(r"^:::([A-Za-z]+)\s*$", raw)
        if m:
            ctype = m.group(1)
            body = []
            j = i + 1
            closed = False
            while j < n:
                if re.match(r"^:::\s*$", lines[j]):
                    closed = True
                    break
                body.append((j + 1, lines[j]))
                j += 1
            end_line = (j + 1) if closed else None
            page.line_kind[i] = "callout-open"
            for (ln, t) in body:
                page.line_kind[ln - 1] = "callout-body" if t.strip() else "blank"
            if closed:
                page.line_kind[j] = "callout-close"
            page.callouts.append(Callout("fence", ctype, lineno, end_line, body))
            i = (j + 1) if closed else n
            continue

        # HTML callout div (note and any other explicit callout type)
        m = re.match(r'^<div data-type="callout" data-callout-type="([A-Za-z]+)"', raw)
        if m:
            ctype = m.group(1)
            body = []
            j = i + 1
            closed = False
            while j < n:
                if re.match(r"^</div>\s*$", lines[j]):
                    closed = True
                    break
                body.append((j + 1, lines[j]))
                j += 1
            end_line = (j + 1) if closed else None
            page.line_kind[i] = "callout-open"
            for (ln, t) in body:
                page.line_kind[ln - 1] = "callout-body" if t.strip() else "blank"
            if closed:
                page.line_kind[j] = "callout-close"
            page.callouts.append(Callout("html", ctype, lineno, end_line, body))
            i = (j + 1) if closed else n
            continue

        # details block
        if re.match(r"^<details>\s*$", raw):
            summary_line = None
            summary_text = None
            j = i + 1
            while j < n and not re.match(r"^</details>\s*$", lines[j]):
                sm = re.match(r"^<summary>(.*)</summary>\s*$", lines[j])
                if sm:
                    summary_line = j + 1
                    summary_text = sm.group(1)
                j += 1
            closed = j < n
            end_line = (j + 1) if closed else None
            for k in range(i, (j + 1) if closed else n):
                page.line_kind[k] = "details"
            page.details_blocks.append(
                Details(lineno, end_line, summary_line, summary_text)
            )
            i = (j + 1) if closed else n
            continue

        # divider
        if stripped == "---":
            page.dividers.append(lineno)
            page.line_kind[i] = "divider"
            i += 1
            continue

        # heading
        m = re.match(r"^(#{1,6})\s+(.*)$", raw)
        if m:
            level = len(m.group(1))
            text = m.group(2)
            glyph, rest = split_leading_glyph(text)
            page.headings.append(Heading(level, glyph, rest, lineno, text))
            page.line_kind[i] = "heading"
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
            sep_line = i + 2
            j = i + 2
            rows = []
            row_lines = []
            while j < n and _looks_like_table_line(lines[j]) and lines[j].strip() != "":
                rows.append(_split_row(lines[j]))
                row_lines.append(j + 1)
                j += 1
            for k in range(i, j):
                page.line_kind[k] = "table"
            page.tables.append(Table(header, header_line, sep_line, rows, row_lines, j))
            i = j
            continue

        # blockquote
        if raw.startswith("> "):
            qlines = []
            j = i
            while j < n and lines[j].startswith("> "):
                qlines.append((j + 1, lines[j][2:]))
                page.line_kind[j] = "blockquote"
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
            page.line_kind[i] = "list"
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
            page.line_kind[i] = "list"
            i += 1
            continue

        # to-do list item, treated like a bullet for glyph purposes
        m = re.match(r"^(\s*)-\s+\[[ xX]\]\s+(.*)$", raw)
        if m:
            indent = len(m.group(1))
            text = m.group(2)
            glyph, rest = split_leading_glyph(text)
            page.list_items.append(ListItem(indent, "todo", rest, lineno, glyph, text))
            page.line_kind[i] = "list"
            i += 1
            continue

        # anything else at top level is a freestanding paragraph/HTML line
        page.line_kind[i] = "paragraph"
        page.paragraph_lines.append(lineno)
        i += 1

    # links and images, scanned across every raw line (cheap and safe: a
    # code block's content is fenced text a reader copies, not prose, but
    # a stray "[x](y)" inside one is exceedingly rare in these pages and
    # excluding it would need per-block masking; findings from inside a
    # code block are filtered out by callers that care).
    code_line_set = set()
    for cb in page.code_blocks:
        end = cb.end_line if cb.end_line else page.n
        for k in range(cb.start_line, end + 1):
            code_line_set.add(k)
    for idx, raw in enumerate(lines):
        lineno = idx + 1
        if lineno in code_line_set:
            continue
        for mm in IMAGE_RE.finditer(raw):
            page.images.append(Image(mm.group(1), mm.group(2), lineno))
        for mm in LINK_RE.finditer(raw):
            page.links.append(Link(mm.group(1), mm.group(2), lineno))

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

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)
sys.modules.setdefault("check_page", sys.modules[__name__])


def _discover_and_register():
    import checks as _checks_pkg

    for _finder, name, _ispkg in sorted(
        pkgutil.iter_modules(_checks_pkg.__path__), key=lambda x: x[1]
    ):
        mod = importlib.import_module("checks." + name)
        rules = getattr(mod, "RULES", [])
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


def analyze_text(text, kind, lang, path="<page>"):
    if _DISCOVERY_ERROR is not None:
        raise _DISCOVERY_ERROR
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    page = parse_page(lines)
    page.path = path
    findings = []
    for rule in ALL_RULES:
        if not rule.applies(kind, lang):
            continue
        result = rule.check(page, {"kind": kind, "lang": lang})
        if result:
            findings.extend(result)
    findings.sort(key=lambda f: (f.line if f.line is not None else 0, f.rule))
    return page, findings


def analyze(path, kind, lang):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    return analyze_text(text, kind, lang, path=path)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="check_page.py")
    parser.add_argument("page")
    parser.add_argument(
        "--kind",
        required=True,
        choices=["how-to", "runbook", "plan", "register", "rework", "other"],
    )
    parser.add_argument("--lang", required=True, choices=["hu", "en"])
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return e.code if e.code is not None else 2

    try:
        page, findings = analyze(args.page, args.kind, args.lang)
    except (OSError, UnicodeDecodeError) as e:
        sys.stderr.write("error: cannot read %s: %s\n" % (args.page, e))
        return 2
    except Exception as e:
        sys.stderr.write("error: checker failed: %s: %s\n" % (type(e).__name__, e))
        return 3

    if args.json:
        print(json.dumps([f.as_dict() for f in findings], ensure_ascii=False, indent=2))
    else:
        for f in findings:
            print(f.as_text(args.page))

    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
