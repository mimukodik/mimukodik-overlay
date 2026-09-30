"""R178-R184, R186, R187, R190, R191: the fixed labels of the frame.

A page prints the fixed labels of its own language verbatim (design.md:192-193,
the "Labels" table at design.md:195-209, `frame.hu.md` and the label lines of
the skeletons), and the frame's own lines carry the labels the table gives
them: the opening callout's status, fact base and goal lines, the method
callout, the first section, the left-out callout, the check line after a
command, the sources heading and the open-questions heading.

Every label is read from the skill's own templates when this module is
imported, so the module holds no label text and no Hungarian character. Each
entry is `(key, lang, file, anchor, value)`: `anchor` is a regular expression
that matches exactly one line of `file` (in the skill's `references/`), and
`value` is a regular expression whose first group is the label, looked for on
that line and, when it is not there, on the first following line that
matches. An anchor that matches no line or more than one raises at import,
which the checker turns into exit 3.

The check is one-directional: R178 and R179 flag only the other language's
exact fixed text, never a custom label that matches neither language.

Public functions for the other rule modules: `label(key, lang)` (a bold
lead-in label, without the asterisks), `heading(key, lang)` (the text after
`<glyph> <n>. `), `columns(table_key, lang)` (the column names of a template
table), `state_labels(lang)`, `template_column_sets()` (the columns of every
template table in both languages) and `other_lang_labels(lang)` (what R178 and
R179 flag on a page in `lang`).
"""

import os
import re

import mdx_page
from check_page import LINK_RE, Finding, Rule, split_leading_glyph

SOURCES = {
    "R178": "design.md:192",
    "R179": "design.md:193",
    "R180": "design.md:197",
    "R181": "design.md:198",
    "R182": "design.md:199",
    "R183": "design.md:200",
    "R184": "design.md:201",
    "R186": "design.md:203",
    "R187": "design.md:204",
    "R190": "design.md:207",
    "R191": "design.md:208",
}

NOT_CHECKED = [
    (
        "R179",
        "only --lang en is checked (the checker takes hu and en); a document in "
        "another language prints the labels translated into its language, and "
        "whether a translation is right is judgement",
    ),
    (
        "R181",
        "the label of a link line that does not rest on a fact register is not "
        "checked (OQ-19): the skill names no label for it, so only a line that "
        "carries the fact base label is read",
    ),
    (
        "R185",
        "which decision callout carries a recommendation is judgement; the other "
        "language's label is caught by R178/R179",
    ),
    (
        "R188",
        "which warning callout is on a part whose content is not settled is "
        "judgement (a trap callout is led by the same glyph); the other "
        "language's label is caught by R178/R179",
    ),
    (
        "R189",
        "which warning callout is on a result that may still change is "
        "judgement; the other language's label is caught by R178/R179",
    ),
]

# ---------------------------------------------------------------------------
# Where the labels are read from
# ---------------------------------------------------------------------------

_REFERENCES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "references",
)

_DESIGN = "design.md"
_FRAME_HU = "frame.hu.md"

# The label inside a bold span, on the anchored line.
_BOLD = r"\*\*([^*]+)\*\*"
# The label of a hu template line: `<glyph> **<label>** ...` at the line start.
_HU_LEAD = r"^\S+ \*\*([^*]+)\*\*"
# The text of a heading after its glyph and number: `## <glyph> <n>. <text>`.
_H2_NUMBERED = r"^## \S+ \d+\. (.+?)\s*$"
# The same, up to the colon that a template's own placeholder follows.
_H2_NUMBERED_COLON = r"^## \S+ \d+\. ([^:]+):"


def _twin(stem, lang):
    """The template file of a page kind: `skeleton-<stem>.md` or its hu twin."""
    return "skeleton-%s%s.md" % (stem, ".hu" if lang == "hu" else "")


# (key, lang, file, anchor, value): the bold lead-in labels.
_LABEL_ENTRIES = [
    ("status", "en", _DESIGN, r"^\| The opening callout's 📌 line", _BOLD),
    ("status", "hu", _FRAME_HU, r"^📌 \*\*", _HU_LEAD),
    ("fact-base", "en", _DESIGN, r"^\| The opening callout's 🔗 line", _BOLD),
    ("fact-base", "hu", _FRAME_HU, r"^🔗 \*\*", _HU_LEAD),
    ("goal", "en", _DESIGN, r"^\| The opening callout's 🎯 line", _BOLD),
    ("goal", "hu", _FRAME_HU, r"^🎯 \*\*", _HU_LEAD),
    ("method", "en", _DESIGN, r"^\| A 💬 ", _BOLD),
    ("method", "hu", _FRAME_HU, r"^💬 \*\*", _HU_LEAD),
    ("recommendation", "en", _DESIGN, r"^\| A 🧭 ", _BOLD),
    ("recommendation", "hu", _FRAME_HU, r"^🧭 \*\*", _HU_LEAD),
    ("left-out", "en", _DESIGN, r"^\| A ✋ ", _BOLD),
    ("left-out", "hu", _FRAME_HU, r"^✋ \*\*", _HU_LEAD),
    ("check", "en", _DESIGN, r"^\| The ✅ line", _BOLD),
    ("check", "hu", _FRAME_HU, r"^✅ \*\*", _HU_LEAD),
    ("draft", "en", _DESIGN, r"^\| A ❗ .*not settled", _BOLD),
    ("draft", "hu", _FRAME_HU, r'<Callout id="<n>-draft"', _HU_LEAD),
    ("preliminary", "en", _DESIGN, r"^\| A ❗ .*may still change", _BOLD),
    ("preliminary", "hu", _FRAME_HU, r'<Callout id="<n>-preliminary"', _HU_LEAD),
    ("when", "en", _twin("runbook", "en"), r"^- ⏱", _BOLD),
    ("when", "hu", _twin("runbook", "hu"), r"^- ⏱", _BOLD),
    ("to-whom", "en", _twin("runbook", "en"), r"^- 👤 ", _BOLD),
    ("to-whom", "hu", _twin("runbook", "hu"), r"^- 👤 ", _BOLD),
]

# (key, lang, file, anchor, value): the heading texts.
_HEADING_ENTRIES = [
    ("in-short", "en", _DESIGN, r"^\| The first section \|", r"`⚡ 0\. ([^`]+)`"),
    ("in-short", "hu", _FRAME_HU, r"^## ⚡ 0\. ", r"^## ⚡ 0\. (.+?)\s*$"),
    ("sources", "en", _DESIGN, r"^\| The last numbered section", r"`📚 <n>\. ([^`]+)`"),
    ("sources", "hu", _FRAME_HU, r"^## 📚 <n>\. ", r"^## 📚 <n>\. (.+?)\s*$"),
    ("open-questions", "en", _DESIGN, r"^\| The heading above the", r"`❓ ([^`]+)`"),
    ("open-questions", "hu", _FRAME_HU, r"^### ❓ ", r"^### ❓ (.+?)\s*$"),
    ("scope", "en", _twin("plan", "en"), r"^## 🗺", _H2_NUMBERED),
    ("scope", "hu", _twin("plan", "hu"), r"^## 🗺", _H2_NUMBERED),
    ("decision-log", "en", _twin("plan", "en"), r"^## 🧭 ", _H2_NUMBERED),
    ("decision-log", "hu", _twin("plan", "hu"), r"^## 🧭 ", _H2_NUMBERED),
    ("risks", "en", _twin("plan", "en"), r"^## ⚠", _H2_NUMBERED),
    ("risks", "hu", _twin("plan", "hu"), r"^## ⚠", _H2_NUMBERED),
    ("user-stories", "en", _twin("plan", "en"), r"^### 4\.1 ", r"^### 4\.1 ([^:]+):"),
    ("user-stories", "hu", _twin("plan", "hu"), r"^### 4\.1 ", r"^### 4\.1 ([^:]+):"),
    ("before", "en", _twin("recap", "en"), r"^### 1\.1 ", r"^### 1\.1 \S+ (.+?)\s*$"),
    ("before", "hu", _twin("recap", "hu"), r"^### 1\.1 ", r"^### 1\.1 \S+ (.+?)\s*$"),
    ("after", "en", _twin("recap", "en"), r"^### 1\.2 ", r"^### 1\.2 \S+ (.+?)\s*$"),
    ("after", "hu", _twin("recap", "hu"), r"^### 1\.2 ", r"^### 1\.2 \S+ (.+?)\s*$"),
    ("files", "en", _twin("recap", "en"), r"^## 🗂", _H2_NUMBERED),
    ("files", "hu", _twin("recap", "hu"), r"^## 🗂", _H2_NUMBERED),
    ("key-changes", "en", _twin("recap", "en"), r"^## 🔍", _H2_NUMBERED),
    ("key-changes", "hu", _twin("recap", "hu"), r"^## 🔍", _H2_NUMBERED),
    ("legend", "en", _twin("register", "en"), r"^## 🏷", r"^## \S+ (.+?)\s*$"),
    ("legend", "hu", _twin("register", "hu"), r"^## 🏷", r"^## \S+ (.+?)\s*$"),
    ("comparison", "en", _twin("register", "en"), r"^## ⚖", r"^## \S+ [A-Z]\. (.+?)\s*$"),
    ("comparison", "hu", _twin("register", "hu"), r"^## ⚖", r"^## \S+ [A-Z]\. (.+?)\s*$"),
    ("steps", "en", _twin("runbook", "en"), r"^## 🛠", _H2_NUMBERED_COLON),
    ("steps", "hu", _twin("runbook", "hu"), r"^## 🛠", _H2_NUMBERED_COLON),
    ("escalation", "en", _twin("runbook", "en"), r"^## 🆘", _H2_NUMBERED_COLON),
    ("escalation", "hu", _twin("runbook", "hu"), r"^## 🆘", _H2_NUMBERED_COLON),
    ("known-gaps", "en", _twin("runbook", "en"), r"^## ⚠", _H2_NUMBERED),
    ("known-gaps", "hu", _twin("runbook", "hu"), r"^## ⚠", _H2_NUMBERED),
]


def _table_entries(stem, pairs):
    entries = []
    for key, table_id in pairs:
        for lang in ("en", "hu"):
            entries.append((key, lang, _twin(stem, lang), '<Table id="%s"' % table_id, None))
    return entries


# (key, lang, file, anchor, None): the columns of a named template table,
# read from the `columns={...}` of the anchored `<Table` line.
_COLUMN_ENTRIES = (
    _table_entries(
        "plan",
        [
            ("scope", "s1-scope"),
            ("decisions", "s2-decisions"),
            ("facts", "s3-facts"),
            ("stories", "s4-stories"),
            ("measurements", "s5-measurements"),
            ("risks", "s6-risks"),
        ],
    )
    + _table_entries(
        "register",
        [
            ("legend", "legend"),
            ("register-facts", "a-facts"),
            ("principles", "d1-principles"),
            ("reading", "d2-reading"),
        ],
    )
    + _table_entries(
        "runbook",
        [("ways", "s2-ways"), ("inputs", "s3-inputs"), ("gaps", "s7-gaps")],
    )
)

# (lang, file, anchor): the line that carries the state labels.
_STATE_ENTRIES = [
    ("en", _DESIGN, r"^\| State labels \|"),
    ("hu", _FRAME_HU, r"^\S+: 🔵 "),
]

_COLUMNS_ATTR_RE = re.compile(r"columns=(\{\[.*?\]\})")

_file_cache = {}


def _file_lines(name):
    if name not in _file_cache:
        with open(os.path.join(_REFERENCES, name), "r", encoding="utf-8") as handle:
            _file_cache[name] = handle.read().split("\n")
    return _file_cache[name]


def _anchor_index(name, anchor):
    hits = [i for i, line in enumerate(_file_lines(name)) if re.search(anchor, line)]
    if len(hits) != 1:
        raise RuntimeError(
            "label anchor %r matches %d lines of %s, expected exactly one"
            % (anchor, len(hits), name)
        )
    return hits[0]


def _read_value(name, anchor, value):
    """The label: group 1 of `value` on the anchored line, else on the first
    following line that matches."""
    pattern = re.compile(value)
    for line in _file_lines(name)[_anchor_index(name, anchor) :]:
        match = pattern.search(line)
        if match:
            return match.group(1).strip()
    raise RuntimeError("no label matching %r at or after the anchor %r in %s" % (value, anchor, name))


def _read_columns(name, anchor):
    line = _file_lines(name)[_anchor_index(name, anchor)]
    match = _COLUMNS_ATTR_RE.search(line)
    if not match:
        raise RuntimeError("no columns={...} on the line of the anchor %r in %s" % (anchor, name))
    doc = mdx_page.parse_mdx("<Table columns=%s />" % match.group(1))
    attr = doc.components[0].attrs["columns"] if doc.components else None
    if attr is None or not attr.ok or not isinstance(attr.value, list):
        raise RuntimeError("the columns of the anchor %r in %s are not a literal list" % (anchor, name))
    return [str(item) for item in attr.value]


def _read_states(lang, name, anchor):
    line = _file_lines(name)[_anchor_index(name, anchor)]
    if lang == "en":
        found = re.findall(r"`([^`]+)`", line)
    else:
        found = [item.strip() for item in line.split(": ", 1)[1].split(" · ")]
    if not found:
        raise RuntimeError("no state labels on the line of the anchor %r in %s" % (anchor, name))
    return found


def _mdx_fences(name):
    """The text of every mdx fence of a reference file."""
    lines = _file_lines(name)
    found = []
    i = 0
    while i < len(lines):
        opening = re.match(r"^(`{3,})mdx\s*$", lines[i])
        if not opening:
            i += 1
            continue
        width = len(opening.group(1))
        body = []
        i += 1
        while i < len(lines):
            closing = re.match(r"^(`{3,})\s*$", lines[i])
            if closing and len(closing.group(1)) >= width:
                break
            body.append(lines[i])
            i += 1
        found.append("\n".join(body) + "\n")
        i += 1
    return found


def _template_tables(name):
    tables = []
    for fence in _mdx_fences(name):
        for component in mdx_page.parse_mdx(fence).components:
            attr = component.attrs.get("columns")
            if component.name == "Table" and attr is not None and attr.ok:
                tables.append([str(item) for item in attr.value])
    return tables


def _template_names():
    return sorted(
        n
        for n in os.listdir(_REFERENCES)
        if n.startswith("skeleton-") or n == _FRAME_HU
    )


def _is_hu_file(name):
    return name.endswith(".hu.md")


_LABELS = {}
_HEADINGS = {}
_COLUMNS = {}
_STATES = {}

for _key, _lang, _file, _anchor, _value in _LABEL_ENTRIES:
    _LABELS[(_key, _lang)] = _read_value(_file, _anchor, _value)
for _key, _lang, _file, _anchor, _value in _HEADING_ENTRIES:
    _HEADINGS[(_key, _lang)] = _read_value(_file, _anchor, _value)
for _key, _lang, _file, _anchor, _value in _COLUMN_ENTRIES:
    _COLUMNS[(_key, _lang)] = _read_columns(_file, _anchor)
for _lang, _file, _anchor in _STATE_ENTRIES:
    _STATES[_lang] = _read_states(_lang, _file, _anchor)

# Every template table's columns, per language, in template order.
_TEMPLATE_TABLES = {"en": {}, "hu": {}}
for _name in _template_names():
    _TEMPLATE_TABLES["hu" if _is_hu_file(_name) else "en"][_name] = _template_tables(_name)


def label(key, lang):
    """The bold lead-in label of `key` in `lang`, without the asterisks."""
    return _LABELS[(key, lang)]


def heading(key, lang):
    """The heading text of `key` in `lang`, after `<glyph> <n>. `."""
    return _HEADINGS[(key, lang)]


def columns(table_key, lang):
    """The column names of the template table `table_key` in `lang`."""
    return list(_COLUMNS[(table_key, lang)])


def state_labels(lang):
    """The state labels of `lang`, glyph included."""
    return list(_STATES[lang])


def template_column_sets():
    """The columns of every template table, both languages, placeholders
    included, as the templates write them."""
    found = []
    for lang in ("en", "hu"):
        for name in sorted(_TEMPLATE_TABLES[lang]):
            found.extend(list(cols) for cols in _TEMPLATE_TABLES[lang][name])
    return found


# ---------------------------------------------------------------------------
# What R178 and R179 flag: the other language's fixed text
# ---------------------------------------------------------------------------


def _fixed_columns(lang):
    """Every column name the templates of `lang` print, placeholders left out."""
    found = set()
    for tables in _TEMPLATE_TABLES[lang].values():
        for cols in tables:
            found.update(c for c in cols if "<" not in c)
    return found


def _column_pairs(page_lang):
    """{other-language column name: this language's name}, where a template
    and its twin hold the same tables in the same order."""
    pairs = {}
    other = "hu" if page_lang == "en" else "en"
    for name, other_tables in _TEMPLATE_TABLES[other].items():
        twin = name[: -len(".hu.md")] + ".md" if other == "hu" else name[: -len(".md")] + ".hu.md"
        own_tables = _TEMPLATE_TABLES[page_lang].get(twin)
        if own_tables is None or len(own_tables) != len(other_tables):
            continue
        for other_cols, own_cols in zip(other_tables, own_tables):
            if len(other_cols) != len(own_cols):
                continue
            for theirs, ours in zip(other_cols, own_cols):
                if "<" not in theirs and "<" not in ours:
                    pairs.setdefault(theirs, ours)
    return pairs


def _pairs_by_key(store, page_lang):
    other = "hu" if page_lang == "en" else "en"
    own_values = set(v for (k, l), v in store.items() if l == page_lang)
    pairs = {}
    for (key, lang), value in store.items():
        if lang == other and value not in own_values:
            pairs.setdefault(value, store[(key, page_lang)])
    return pairs


def _build_other(page_lang):
    other = "hu" if page_lang == "en" else "en"
    own_states = set(_STATES[page_lang])
    states = {}
    for i, theirs in enumerate(_STATES[other]):
        if theirs in own_states:
            continue
        ours = _STATES[page_lang][i] if len(_STATES[other]) == len(_STATES[page_lang]) else None
        states[theirs] = ours
    own_columns = _fixed_columns(page_lang)
    column_pairs = _column_pairs(page_lang)
    columns_map = {}
    for theirs in sorted(_fixed_columns(other) - own_columns):
        columns_map[theirs] = column_pairs.get(theirs)
    return {
        "bold": _pairs_by_key(_LABELS, page_lang),
        "states": states,
        "headings": _pairs_by_key(_HEADINGS, page_lang),
        "columns": columns_map,
    }


_OTHER = {"en": _build_other("en"), "hu": _build_other("hu")}


def other_lang_labels(lang):
    """What R178 and R179 flag on a page in `lang`: the other language's
    fixed labels, per category (`bold`, `states`, `headings`, `columns`),
    minus any text the two languages write alike."""
    return dict((category, sorted(mapping)) for category, mapping in _OTHER[lang].items())


# ---------------------------------------------------------------------------
# Helpers for the checks
# ---------------------------------------------------------------------------

_STATUS = "\U0001F4CC"
_LINK = "\U0001F517"
_GOAL = "\U0001F3AF"
_METHOD = "\U0001F4AC"
_LEFT_OUT = "✋"
_CHECK = "✅"
_SOURCES_GLYPH = "\U0001F4DA"
_QUESTION = "❓"

_STATE_RE = re.compile(
    "(?:%s)(?!\\w)"
    % "|".join(
        re.escape(s)
        for s in sorted(set(_STATES["en"]) | set(_STATES["hu"]), key=len, reverse=True)
    )
)
_LIST_MARKER_RE = re.compile(r"^\s*(?:-|\d+\.)\s+")
_NUMBER_PREFIX_RE = re.compile(r"^(?:\d+(?:\.\d+)*\.?|[A-Z]\d*\.)\s+")
_BOLD_LEAD_RE = re.compile(r"^\*\*([^*]+)\*\*\s*(.*)$")


def _same_glyph(glyph, wanted):
    return glyph is not None and glyph.replace("️", "") == wanted


def _lead(text):
    """(glyph or None, bold label or None, rest) of a line: `<glyph> **<label>** <rest>`."""
    glyph, rest = split_leading_glyph(text.strip())
    match = _BOLD_LEAD_RE.match(rest)
    if match:
        return glyph, match.group(1), match.group(2)
    return glyph, None, rest


def _heading_text(h):
    """A heading's text without its glyph and its number."""
    return _NUMBER_PREFIX_RE.sub("", h.text.strip(), count=1).strip()


def _heading_is(text, wanted):
    return text == wanted or text.startswith(wanted + ":")


def _find(seen, out, rule_id, line, message):
    if (line, message) in seen:
        return
    seen.add((line, message))
    out.append(Finding(rule_id, line, message, SOURCES[rule_id]))


def _use(what, ours, theirs, lang):
    if ours:
        return "use the %s %r for a %s page, not %r." % (what, ours, lang, theirs)
    return "%r is a label of the other language: use the %s page's own %s." % (theirs, lang, what)


def _language_findings(page, lang, rule_id):
    other = _OTHER[lang]
    out = []
    seen = set()
    skipped = ("code", "frontmatter", "component")
    bold = other["bold"]
    state_re = None
    if other["states"]:
        state_re = re.compile(
            "(?:%s)(?!\\w)"
            % "|".join(re.escape(s) for s in sorted(other["states"], key=len, reverse=True))
        )

    for index, raw in enumerate(page.lines):
        lineno = index + 1
        kind = page.line_kind[index]
        if kind in skipped:
            continue
        lead = _LIST_MARKER_RE.sub("", raw, count=1)
        _glyph, name, _rest = _lead(lead)
        if name is not None and name in bold:
            _find(seen, out, rule_id, lineno, _use("label", bold[name], name, lang))
        if state_re is not None:
            for match in state_re.finditer(raw):
                theirs = match.group(0)
                _find(seen, out, rule_id, lineno, _use("state label", other["states"][theirs], theirs, lang))

    if state_re is not None:
        for table in page.tables:
            for cells, row_line in zip(table.rows, table.row_lines):
                for cell in cells:
                    for match in state_re.finditer(cell):
                        theirs = match.group(0)
                        _find(
                            seen, out, rule_id, row_line,
                            _use("state label", other["states"][theirs], theirs, lang),
                        )

    for h in page.headings:
        text = _heading_text(h)
        for theirs, ours in other["headings"].items():
            if _heading_is(text, theirs):
                _find(seen, out, rule_id, h.line, _use("heading", ours, theirs, lang))
                break

    for table in page.tables:
        for column in table.header:
            theirs = column.strip()
            if theirs in other["columns"]:
                _find(
                    seen, out, rule_id, table.header_line,
                    _use("column name", other["columns"][theirs], theirs, lang),
                )
    return out


def check_r178(page, ctx):
    return _language_findings(page, "hu", "R178")


def check_r179(page, ctx):
    return _language_findings(page, "en", "R179")


def _opening_lines(page, glyph):
    """(line number, text) of every line of the opening callout led by `glyph`."""
    opening = page.opening_callout()
    if opening is None:
        return []
    return [
        (ln, text)
        for (ln, text) in opening.body
        if _same_glyph(split_leading_glyph(text.strip())[0], glyph)
    ]


def check_r180(page, ctx):
    lang = ctx["lang"]
    out = []
    want = label("status", lang)
    for ln, text in _opening_lines(page, _STATUS):
        _glyph, name, rest = _lead(text)
        if name != want:
            out.append(Finding("R180", ln, "open the status line with **%s**, then a state label." % want, SOURCES["R180"]))
        elif not _STATE_RE.match(rest):
            out.append(
                Finding("R180", ln, "follow **%s** with a state label (design.md:209)." % want, SOURCES["R180"])
            )
    return out


def check_r181(page, ctx):
    out = []
    fact_base = (label("fact-base", "en"), label("fact-base", "hu"))
    for ln, text in _opening_lines(page, _LINK):
        _glyph, name, rest = _lead(text)
        if name in fact_base and not LINK_RE.search(rest):
            out.append(
                Finding("R181", ln, "follow **%s** with a link to the register." % name, SOURCES["R181"])
            )
    return out


def check_r182(page, ctx):
    lang = ctx["lang"]
    out = []
    want = label("goal", lang)
    for ln, text in _opening_lines(page, _GOAL):
        _glyph, name, _rest = _lead(text)
        if name != want:
            out.append(Finding("R182", ln, "open the goal line with **%s**." % want, SOURCES["R182"]))
    return out


def _is_blank_run(node):
    return isinstance(node, mdx_page.MarkdownRun) and all(t.strip() == "" for (_, t) in node.lines)


def _previous_node(doc, component):
    """The top-level node before `component` that is not a run of blank lines,
    or None when the component is nested or first."""
    nodes = doc.nodes
    for i, node in enumerate(nodes):
        if node is component:
            j = i - 1
            while j >= 0 and _is_blank_run(nodes[j]):
                j -= 1
            return nodes[j] if j >= 0 else None
    return None


def _is_legend(node):
    if not (isinstance(node, mdx_page.Component) and node.name == "Table"):
        return False
    found = node.value("columns")
    return isinstance(found, list) and [str(c) for c in found] in (
        columns("legend", "en"),
        columns("legend", "hu"),
    )


def check_r183(page, ctx):
    out = []
    methods = (label("method", "en"), label("method", "hu"))
    opening = page.opening_callout()
    for callout in page.callouts:
        ln, text = callout.first_content_line()
        if ln is None:
            continue
        glyph, name, _rest = _lead(text)
        if not (_same_glyph(glyph, _METHOD) and name in methods):
            continue
        problems = []
        if callout.ctype != "info":
            problems.append('give the method callout tone="info"')
        component = None
        for comp in page.components:
            if comp.name == "Callout" and comp.line == callout.start_line:
                component = comp
                break
        previous = _previous_node(page.doc, component) if component is not None else None
        if ctx["kind"] == "register":
            follows = _is_legend(previous)
            where = "the legend table"
        else:
            follows = (
                opening is not None
                and isinstance(previous, mdx_page.Component)
                and previous.name == "Callout"
                and previous.line == opening.start_line
            )
            where = "the opening callout"
        if not follows:
            problems.append("put it directly after %s" % where)
        if problems:
            out.append(Finding("R183", callout.start_line, "; ".join(problems) + ".", SOURCES["R183"]))
    return out


def check_r184(page, ctx):
    lang = ctx["lang"]
    out = []
    want = heading("in-short", lang)
    for h in page.headings:
        if h.level != 2:
            continue
        match = re.match(r"^0\.(?:\s+|$)(.*)$", h.text.strip())
        if match and match.group(1).strip() != want:
            out.append(
                Finding("R184", h.line, "the first section is headed %r, not %r." % (want, match.group(1).strip()), SOURCES["R184"])
            )
    return out


def check_r186(page, ctx):
    lang = ctx["lang"]
    out = []
    want = label("left-out", lang)
    for callout in page.callouts:
        ln, text = callout.first_content_line()
        if ln is None:
            continue
        glyph, name, _rest = _lead(text)
        if _same_glyph(glyph, _LEFT_OUT) and name != want:
            out.append(Finding("R186", ln, "open the left-out callout with **%s**." % want, SOURCES["R186"]))
    return out


def check_r187(page, ctx):
    lang = ctx["lang"]
    out = []
    want = label("check", lang)
    for block in page.code_blocks:
        if block.lang == "mermaid" or block.end_line is None:
            continue
        j = block.end_line
        while j < page.n and page.lines[j].strip() == "":
            j += 1
        if j >= page.n:
            continue
        raw = page.lines[j]
        if raw[:1].isspace():
            continue
        glyph, name, _rest = _lead(raw)
        if _same_glyph(glyph, _CHECK) and name != want:
            out.append(
                Finding("R187", j + 1, "open the check line after the command with **%s**." % want, SOURCES["R187"])
            )
    return out


def check_r190(page, ctx):
    lang = ctx["lang"]
    out = []
    want = heading("sources", lang)
    for h in page.headings:
        if h.level == 2 and _same_glyph(h.glyph, _SOURCES_GLYPH) and _heading_text(h) != want:
            out.append(
                Finding("R190", h.line, "the sources heading reads %r, not %r." % (want, _heading_text(h)), SOURCES["R190"])
            )
    return out


def check_r191(page, ctx):
    lang = ctx["lang"]
    out = []
    want = heading("open-questions", lang)
    for h in page.headings:
        if h.level == 3 and _same_glyph(h.glyph, _QUESTION) and h.text.strip() != want:
            out.append(
                Finding("R191", h.line, "the open-questions heading reads %r, not %r." % (want, h.text.strip()), SOURCES["R191"])
            )
    return out


_FOUR = ["plan", "runbook", "recap", "other"]

RULES = [
    Rule("R178", SOURCES["R178"], check_r178, kinds=None, langs=["hu"]),
    Rule("R179", SOURCES["R179"], check_r179, kinds=None, langs=["en"]),
    Rule("R180", SOURCES["R180"], check_r180, kinds=None, langs=None),
    Rule("R181", SOURCES["R181"], check_r181, kinds=None, langs=None),
    Rule("R182", SOURCES["R182"], check_r182, kinds=None, langs=None),
    Rule("R183", SOURCES["R183"], check_r183, kinds=None, langs=None),
    Rule("R184", SOURCES["R184"], check_r184, kinds=list(_FOUR), langs=None),
    Rule("R186", SOURCES["R186"], check_r186, kinds=None, langs=None),
    Rule("R187", SOURCES["R187"], check_r187, kinds=None, langs=None),
    Rule("R190", SOURCES["R190"], check_r190, kinds=list(_FOUR), langs=None),
    Rule("R191", SOURCES["R191"], check_r191, kinds=None, langs=None),
]
