"""R075, R079, R081, R082, R087, R095, R101, R104, R106, R107, R108, R110,
R111, R114, R115, R117, R118, R119, R120, R121, R122, R123, R124, R125,
R127, R128, R130, R132, R133: the first design rules (design.md:13-125).

They read what the design asks of the shape of a page: which block a piece
of content takes ("From content to block"), the blocks that sit side by side
as consecutive blocks under their own headings ("Side by side"), the tone and
lead glyph of a callout ("Callouts"), the glyph and bold lead-in of a line
("Glyphs and lead-ins") and the numbering of headings and the rules between
sections ("Headings and rules").

The labels, headings and state labels a rule compares against come from
`checks/labels.py`, which reads them from the skill's own templates; this
module holds no label text and no Hungarian character. Every glyph and every
list below is quoted from the skill line named beside it.

Rows that are only partly checked, and rows that are not checked, are
listed in NOT_CHECKED with the reason. The rows design.md points at from
other rows (R070-R072, R078, R080, R085, R090, R092-R094, R096-R098, R100,
R113) carry no check of their own: the rows they name carry them.
"""

import re

import mdx_page
from check_page import BOLD_RE, EMOJI_RE, LEADING_EMOJI_RE, LINK_RE, Finding, Rule, split_leading_glyph
from checks import labels

SOURCES = {
    "R075": "design.md:18",
    "R079": "design.md:22",
    "R081": "design.md:24",
    "R082": "design.md:25",
    "R087": "design.md:30",
    "R095": "design.md:38",
    "R101": "design.md:44",
    "R104": "design.md:47",
    "R106": "design.md:53",
    "R107": "design.md:54",
    "R108": "design.md:55",
    "R110": "design.md:60, design.md:62-72",
    "R111": "design.md:74",
    "R114": "design.md:77",
    "R115": "design.md:78",
    "R117": "design.md:80",
    "R118": "design.md:84",
    "R119": "design.md:84",
    "R120": "design.md:85",
    "R121": "design.md:86",
    "R122": "design.md:87",
    "R123": "design.md:88-112",
    "R124": "design.md:114",
    "R125": "design.md:114",
    "R127": "design.md:116",
    "R128": "design.md:120",
    "R130": "design.md:122",
    "R132": "design.md:124",
    "R133": "design.md:125",
}

NOT_CHECKED = [
    (
        "R074",
        "the M part applies only once judgement recognizes a set of items that each carry a "
        "block of their own (design.md:17)",
    ),
    (
        "R075",
        "a comparison is recognized only by colour-square header cells, at least two of them "
        "(design.md:132 puts the subjects in the header cells, each with its square); a comparison "
        "written without them is judgement, and a register is not read because its template "
        "puts the comparison with no decision callout after it (skeleton-register.md:88)",
    ),
    (
        "R103",
        "the name-or-role alternative is judgement (design.md:46): a name or a role is not "
        "told from other words by the page alone",
    ),
    (
        "R104",
        "the sources section is not required to be last when a Known gaps section is present "
        "(OQ-24: the runbook template puts Known gaps last); whether the request asks for "
        "sources at all is left, because it needs the request",
    ),
    (
        "R106",
        "Before and After text inside a diagram's html is not checked (OQ-15: the recap "
        "template's diagram cards carry it); recognizing other parallel artefacts is judgement",
    ),
    (
        "R107",
        "no <Diff> holds two files is not checked, because a <Diff> carries one filename and "
        "nothing marks a second file in its code (K-15)",
    ),
    (
        "R114",
        "the opening callout, the In-short callout and the left-out callout are not held to "
        "one message (OQ-05: their templates set their own shape); 'short' has no number in "
        "the skill; whether a callout holds one message is judgement",
    ),
    (
        "R115",
        "a success callout led by the goal glyph, the register's request callout included, may "
        "open its section (OQ-06); which block a callout comments on is judgement",
    ),
    (
        "R118",
        "whether a ### subject has its own icon, and so whether its heading takes a glyph, is "
        "judgement (design.md:84)",
    ),
    (
        "R120",
        "a glyph in link text is not a second glyph (OQ-04: the link form of blocks/rich-text.md:53 puts "
        "one there), and table cells are left to the table rules",
    ),
    (
        "R124",
        "a mechanical proxy only: an In-short bullet ending (<n>.) is read against section n's "
        "heading glyph; whether a subject keeps one icon is judgement, and calibration decides "
        "whether the proxy stays",
    ),
    (
        "R127",
        "only text with no sentence break after the lead-in is read (OQ-10: the skill does not "
        "define a sentence)",
    ),
    (
        "R130",
        "the unnumbered ### open-questions heading is exempt (OQ-09)",
    ),
    (
        "R131",
        "which heading names a component is judgement (design.md:123); the title= part is R042",
    ),
]

# ---------------------------------------------------------------------------
# Glyphs, each quoted from the skill line named beside it
# ---------------------------------------------------------------------------

LIGHTNING = "\u26a1"  # design.md:96, the In-short marker
BOOKS = "\U0001F4DA"  # design.md:112, sources
QUESTION = "\u2753"  # design.md:107, unknown; the open questions
PIN = "\U0001F4CC"  # design.md:92, what an item is for; the status line
LINK = "\U0001F517"  # design.md:94, the issue, pull request, branch or plan
GOAL = "\U0001F3AF"  # design.md:93, a goal or the request
LEFT_OUT = "\u270b"  # design.md:97, deliberately left out
ASIDE = "\U0001F4AC"  # design.md:98, an aside, a comment, a quoted concern
RECOMMEND = "\U0001F9ED"  # design.md:96, a recommendation, a decision
TRAP = "\u2757"  # design.md:110, must be read before acting
CAVEAT = "\u26a0"  # design.md:109, a caveat, a risk, a limit
ARROW = "\u27a1"  # design.md:101, a consequence
FILE = "\U0001F4C4"  # design.md:104, a file or a document
CODE = "\U0001F527"  # design.md:103, a mechanism, a code location
DOCS = "\U0001F4D8"  # design.md:105, official documentation

# design.md:114: the colour squares, one per compared subject
SQUARES = ("\U0001F7E7", "\U0001F7E9", "\U0001F7E6", "\U0001F7EA")
# design.md:139: the colour circles, which are state labels
CIRCLES = ("\U0001F7E2", "\U0001F7E1", "\U0001F534", "\U0001F535", "\u26aa", "\U0001F7E3")

# design.md:62-72: the glyphs that lead a callout of each tone
TONE_GLYPHS = {
    "info": (LINK, GOAL, LEFT_OUT, ASIDE),
    "decision": (RECOMMEND,),
    "success": (GOAL,),
    "warning": (TRAP, CAVEAT),
    "risk": (TRAP,),
}

# design.md:47: one glyph per kind of source
SOURCE_GLYPHS = (FILE, CODE, DOCS)

# ---------------------------------------------------------------------------
# Patterns and small helpers
# ---------------------------------------------------------------------------

INLINE_CODE_RE = re.compile(r"`[^`]*`")
_MARKER_RE = re.compile(r"^\s*(?:(?:-|\d+\.)\s+|>\s+)?")
_LIST_ITEM_RE = re.compile(r"^(?:-|\d+\.)\s")
_NUMBER_RE = re.compile(r"^(?P<number>\d+(?:\.\d+)*\.?|[A-Z]\d*\.)(?:\s+|$)")
_NUMBER_ONLY_RE = re.compile(r"^(?:\d+(?:\.\d+)*\.?|[A-Z]\d*\.)$")
_PLAIN_ARROW_RE = re.compile("[\u2190-\u21ff](?!\ufe0f)")
_LEAD_IN_RE = re.compile(r"^\*\*([^*]+)\*\*\s*(.*)$")
_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\([^)]*\)")
_SHORTCODE_RE = re.compile(r"(?<!\w):[a-z][a-z0-9_+-]*:(?!\w)")
_URL_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:/{2}\S+")
_LINK_TARGET_RE = re.compile(r"\]\([^)]*\)")
_ROW_ID_RE = re.compile(r"\b[A-Z]{1,2}\d+\b")
_SECTION_REF_RE = re.compile(r"\b\d+\.")
_IN_SHORT_CITE_RE = re.compile(r"\((\d+)\.\)\.?\s*$")
_QUOTE_RE = re.compile(r'^\U0001F4AC \*\*[^*]+:\*\*\s+".*"?\s*$')
_SENTENCE_BREAK_RE = re.compile(r"(?<!\d)[.!?](?=\s+\S)")
_START_TAG_RE = re.compile(r"<(\w+)\b[^>]*?\bclass=([\"'])([^\"']*)\2[^>]*>")
_TAG_RE = re.compile(r"<[^>]*>")

_PROSE_KINDS = ("paragraph", "list", "blockquote")
_SKIPPED_KINDS = ("code", "frontmatter", "component", "blank")

_FOUR = ["plan", "runbook", "recap", "other"]


def _norm(glyph):
    return (glyph or "").replace("\ufe0f", "")


def _same(glyph, wanted):
    return glyph is not None and _norm(glyph) == wanted


def _in(glyph, wanted):
    return glyph is not None and _norm(glyph) in wanted


def _strip_marker(text):
    """The text of a markdown line without its list or quote marker."""
    return _MARKER_RE.sub("", text, count=1)


def _lead(text):
    """(glyph or None, bold lead-in or None, rest) of a line."""
    glyph, rest = split_leading_glyph(_strip_marker(text).strip())
    match = _LEAD_IN_RE.match(rest)
    if match:
        return glyph, match.group(1), match.group(2)
    return glyph, None, rest


def _blank(match):
    return " " * len(match.group(0))


def _mask_code_and_links(text):
    return LINK_RE.sub(_blank, INLINE_CODE_RE.sub(_blank, text))


def _finding(rule_id, line, message):
    return Finding(rule_id, line, message, SOURCES[rule_id])


def _done(found):
    """The findings without two of the same line and message."""
    seen = set()
    kept = []
    for f in found:
        key = (f.line, f.message)
        if key not in seen:
            seen.add(key)
            kept.append(f)
    return kept


def _items(attr):
    """[(item, line)] of a list attribute that read as a literal: the line is
    the one the item starts on."""
    if attr is None or not attr.ok or not isinstance(attr.value, list):
        return []
    found = []
    for index, item in enumerate(attr.value):
        line = attr.item_lines[index] if index < len(attr.item_lines) else attr.line
        found.append((item, line))
    return found


def _prose_lines(page):
    """(line number, text) of every line of markdown prose: a paragraph, a
    list item or a quote line, in a callout or outside one."""
    for index, raw in enumerate(page.lines):
        if page.line_kind[index] in _PROSE_KINDS:
            yield index + 1, raw


def _callouts(page):
    """[(component, Callout)] of every callout, in document order."""
    by_line = dict((c.start_line, c) for c in page.callouts)
    pairs = []
    for comp in page.components_named("Callout"):
        callout = by_line.get(comp.line)
        if callout is not None:
            pairs.append((comp, callout))
    return pairs


def _is_opening(opening, callout):
    return opening is not None and opening.start_line == callout.start_line


def _previous_line(page, lineno):
    """The nearest non-blank line above `lineno`, or None."""
    i = lineno - 1
    while i >= 1 and page.lines[i - 1].strip() == "":
        i -= 1
    return i if i >= 1 else None


def _heading_at(page, lineno):
    for h in page.headings:
        if h.line == lineno:
            return h
    return None


def _under_heading(page, lineno, level):
    """True when the nearest non-blank line above `lineno` is a heading of
    that level."""
    previous = _previous_line(page, lineno)
    if previous is None:
        return False
    h = _heading_at(page, previous)
    return h is not None and h.level == level


def _siblings(page, comp):
    return comp.parent.children if comp.parent is not None else page.doc.nodes


def _is_blank_run(node):
    return isinstance(node, mdx_page.MarkdownRun) and all(t.strip() == "" for (_, t) in node.lines)


def _next_node(page, comp):
    """The node after `comp` among its siblings that is not a run of blank
    lines, or None."""
    siblings = _siblings(page, comp)
    for index, node in enumerate(siblings):
        if node is comp:
            for later in siblings[index + 1 :]:
                if not _is_blank_run(later):
                    return later
            return None
    return None


def _split_heading(h):
    """(glyph or None, number or None, title) of a heading: the glyph before
    or after the number, the number as written (`1.`, `2.1`, `A.`, `D1.`)
    and the text after both."""
    glyph = h.glyph
    text = h.text.strip()
    number = None
    match = _NUMBER_RE.match(text)
    if match:
        number = match.group("number")
        text = text[match.end() :]
        if glyph is None:
            glyph, text = split_leading_glyph(text)
    return glyph, number, text.strip()


def _section_number(number):
    match = re.match(r"^(\d+)\.$", number or "")
    return int(match.group(1)) if match else None


def _titles(key):
    """The heading text of `key` in both languages."""
    return set(labels.heading(key, lang) for lang in ("en", "hu"))


def _is_in_short(h):
    return h.level == 2 and _split_heading(h)[2] in _titles("in-short")


def _first_line_glyph(text):
    return split_leading_glyph(_strip_marker(text).strip())[0]


# ---------------------------------------------------------------------------
# R075: a comparison table is followed by a decision callout led by the
# recommendation glyph
# ---------------------------------------------------------------------------


def check_r075(page, ctx):
    out = []
    by_line = dict((c.start_line, c) for c in page.callouts)
    for comp in page.components_named("Table"):
        columns = comp.value("columns")
        if not isinstance(columns, list):
            continue
        squares = [c for c in columns if isinstance(c, str) and _in(split_leading_glyph(c.strip())[0], SQUARES)]
        if len(squares) < 2:
            continue
        follower = _next_node(page, comp)
        callout = None
        if isinstance(follower, mdx_page.Component) and follower.name == "Callout":
            callout = by_line.get(follower.line)
        if callout is not None and callout.ctype == "decision":
            _line, text = callout.first_content_line()
            if text is not None and _same(_first_line_glyph(text), RECOMMEND):
                continue
        out.append(
            _finding(
                "R075",
                comp.line,
                "follow this comparison table directly with a decision callout led by the "
                "recommendation glyph that draws the choice.",
            )
        )
    return _done(out)


# ---------------------------------------------------------------------------
# R079: every code block has a language
# ---------------------------------------------------------------------------


def check_r079(page, ctx):
    out = []
    for comp in page.components_named("Code"):
        attr = comp.attrs.get("language")
        missing = attr is None
        empty = attr is not None and attr.ok and isinstance(attr.value, str) and attr.value.strip() == ""
        if missing or empty:
            out.append(_finding("R079", comp.line, "give this code block a non-empty language."))
    for block in page.code_blocks:
        if block.fence_len > 0 and not block.lang:
            out.append(_finding("R079", block.start_line, "give this fenced block a language tag."))
    return _done(out)


# ---------------------------------------------------------------------------
# R081: consecutive annotated-code blocks of one map share one ### heading
# ---------------------------------------------------------------------------


def check_r081(page, ctx):
    out = []
    previous = None
    for comp in page.components_named("AnnotatedCode"):
        attr = comp.attrs.get("annotations")
        if attr is None or (attr.ok and not (isinstance(attr.value, list) and attr.value)):
            out.append(_finding("R081", comp.line, "give this annotated-code block at least one annotation."))
        continues_map = previous is not None and _next_node(page, previous) is comp
        if not continues_map and not _under_heading(page, comp.line, 3):
            out.append(
                _finding(
                    "R081",
                    comp.line,
                    "put a ### heading that names the map directly above the first annotated-code block of the map.",
                )
            )
        previous = comp
    return _done(out)


# ---------------------------------------------------------------------------
# R082: a diff has filename, before and after
# ---------------------------------------------------------------------------


def check_r082(page, ctx):
    out = []
    for comp in page.components_named("Diff"):
        missing = [name for name in ("filename", "before", "after") if name not in comp.attrs]
        if missing:
            out.append(
                _finding("R082", comp.line, "give this diff its %s attribute." % ", ".join(missing))
            )
    return _done(out)


# ---------------------------------------------------------------------------
# R087: two endpoints with one path and method are each under their own ###
# ---------------------------------------------------------------------------


def check_r087(page, ctx):
    groups = {}
    for comp in page.components_named("Endpoint"):
        method = comp.value("method")
        path = comp.value("path")
        if isinstance(method, str) and isinstance(path, str):
            groups.setdefault((method, path), []).append(comp)
    out = []
    for (method, path), comps in groups.items():
        if len(comps) < 2:
            continue
        for comp in comps:
            if not _under_heading(page, comp.line, 3):
                out.append(
                    _finding(
                        "R087",
                        comp.line,
                        "put this endpoint directly under its own ### heading; %s %s is written twice, "
                        "so each block names its state." % (method, path),
                    )
                )
    return _done(out)


# ---------------------------------------------------------------------------
# R095: a Draft or Preliminary callout has tone warning
# ---------------------------------------------------------------------------


def check_r095(page, ctx):
    names = set(labels.label(key, lang) for key in ("draft", "preliminary") for lang in ("en", "hu"))
    out = []
    for comp, callout in _callouts(page):
        _line, text = callout.first_content_line()
        if text is None:
            continue
        glyph, name, _rest = _lead(text)
        if not (_same(glyph, TRAP) and name in names):
            continue
        attr = comp.attrs.get("tone")
        if attr is not None and not attr.ok:
            continue
        if callout.ctype != "warning":
            out.append(_finding("R095", comp.line, 'give this %s callout tone="warning".' % name.rstrip(":")))
    return _done(out)


# ---------------------------------------------------------------------------
# R101: a line or cell led by the consequence glyph cites what it rests on
# ---------------------------------------------------------------------------


def _cites(text):
    return bool(_ROW_ID_RE.search(text) or _SECTION_REF_RE.search(text))


def check_r101(page, ctx):
    out = []
    message = "cite the row ID or the section number this consequence rests on."
    for line, raw in _prose_lines(page):
        glyph, rest = split_leading_glyph(_strip_marker(raw).strip())
        if _same(glyph, ARROW) and not _cites(rest):
            out.append(_finding("R101", line, message))
    for table in page.tables:
        for cells, row_line in zip(table.rows, table.row_lines):
            led = any(_same(split_leading_glyph(c.strip())[0], ARROW) for c in cells)
            if led and not _cites(" ".join(cells)):
                out.append(_finding("R101", row_line, message))
    return _done(out)


# ---------------------------------------------------------------------------
# R104: the sources section is the last numbered section; each item has a
# kind glyph
# ---------------------------------------------------------------------------


def _is_sources(h):
    glyph, _number, title = _split_heading(h)
    return h.level == 2 and (_same(glyph, BOOKS) or title in _titles("sources"))


def check_r104(page, ctx):
    out = []
    sections = page.sections()
    gaps_titles = _titles("known-gaps")
    has_gaps = any(_split_heading(s.heading)[2] in gaps_titles for s in sections)
    for index, section in enumerate(sections):
        if not _is_sources(section.heading):
            continue
        if not has_gaps and index + 1 < len(sections):
            out.append(
                _finding(
                    "R104",
                    section.heading.line,
                    "move the sources section to the end: it is the last numbered section.",
                )
            )
        for item in page.list_items:
            if not (section.start_line < item.line <= section.end_line) or item.indent != 0:
                continue
            if any(c.start_line < item.line < (c.end_line or c.start_line) for c in page.callouts):
                continue
            if not _in(item.glyph, SOURCE_GLYPHS):
                out.append(
                    _finding(
                        "R104",
                        item.line,
                        "open this source with the glyph of its kind: a file, code or documentation glyph.",
                    )
                )
    return _done(out)


# ---------------------------------------------------------------------------
# R106: no side-by-side container; a before/after pair is two blocks under
# their own ### headings
# ---------------------------------------------------------------------------


def _before_after_titles():
    return _titles("before") | _titles("after")


def _is_before_after(h, titles):
    if h.level != 3:
        return False
    title = _split_heading(h)[2]
    return any(title == word or title.startswith(word + ":") for word in titles)


def _block_below_other_content(page, h):
    """The line of the first block under heading `h` when other content
    stands between the heading and it, else None."""
    later = [x.line for x in page.headings if x.line > h.line]
    end = (min(later) - 1) if later else page.n
    first = None
    for line in range(h.line + 1, end + 1):
        if page.lines[line - 1].strip() != "":
            first = line
            break
    if first is None or page.line_kind[first - 1] in ("component", "code"):
        return None
    for line in range(first, end + 1):
        if page.line_kind[line - 1] in ("component", "code"):
            return line
    return None


def check_r106(page, ctx):
    out = []
    for comp in page.components:
        if comp.name in ("Columns", "Tabs"):
            out.append(
                _finding(
                    "R106",
                    comp.line,
                    "write two parallel artefacts as consecutive blocks, each under its own ### heading; "
                    "Plan has no side-by-side container.",
                )
            )
    titles = _before_after_titles()
    for h in page.headings:
        if _is_before_after(h, titles):
            block = _block_below_other_content(page, h)
            if block is not None:
                out.append(
                    _finding(
                        "R106",
                        block,
                        "put this block directly under its heading; the heading is the label of the block.",
                    )
                )
    return _done(out)


# ---------------------------------------------------------------------------
# R107: a change to a file's code is one diff, under its own ### heading
# ---------------------------------------------------------------------------


def check_r107(page, ctx):
    out = []
    seen = set()
    for comp in page.components_named("Code"):
        filename = comp.value("filename")
        if not isinstance(filename, str) or filename.strip() == "":
            continue
        if filename in seen:
            out.append(
                _finding(
                    "R107",
                    comp.line,
                    "show a change to %s as one diff block, which holds both sides; this file's code "
                    "is already shown above." % filename,
                )
            )
        seen.add(filename)
    for comp in page.components_named("Diff"):
        problems = []
        filename = comp.value("filename")
        if "filename" not in comp.attrs or (isinstance(filename, str) and filename.strip() == ""):
            problems.append("give this diff its filename")
        if not _under_heading(page, comp.line, 3):
            problems.append("put it directly under its own ### heading")
        if problems:
            out.append(_finding("R107", comp.line, "; ".join(problems) + "."))
    return _done(out)


# ---------------------------------------------------------------------------
# R108: a wireframe holds one screen and is directly under its own ### heading
# ---------------------------------------------------------------------------


def check_r108(page, ctx):
    out = []
    for comp in page.components_named("WireframeBlock"):
        problems = []
        screens = [c for c in comp.children if isinstance(c, mdx_page.Component) and c.name == "Screen"]
        if len(screens) != 1:
            problems.append("hold exactly one screen in this wireframe block")
        if not _under_heading(page, comp.line, 3):
            problems.append("put it directly under its own ### heading")
        if problems:
            out.append(_finding("R108", comp.line, "; ".join(problems) + "."))
    return _done(out)


# ---------------------------------------------------------------------------
# R110: the first glyph of a callout pairs with its tone
# ---------------------------------------------------------------------------


def check_r110(page, ctx):
    out = []
    opening = page.opening_callout()
    for comp, callout in _callouts(page):
        tone = callout.ctype
        if tone not in TONE_GLYPHS:
            continue
        _line, text = callout.first_content_line()
        if text is None:
            continue
        content = text.strip()
        glyph = _first_line_glyph(content)
        allowed = TONE_GLYPHS[tone]
        if tone == "info" and _is_opening(opening, callout):
            allowed = allowed + (PIN,)
        if tone == "success" and _LIST_ITEM_RE.match(content):
            continue
        if _in(glyph, allowed):
            continue
        wanted = " ".join(allowed)
        if glyph is None:
            message = "open this %s callout with one of its lead glyphs: %s." % (tone, wanted)
        else:
            message = (
                "this %s callout opens with %s, which does not pair with its tone: open it with %s, "
                "or give it the tone that glyph has." % (tone, glyph, wanted)
            )
        out.append(_finding("R110", comp.line, message))
    return _done(out)


# ---------------------------------------------------------------------------
# R111: every callout sets tone
# ---------------------------------------------------------------------------


def check_r111(page, ctx):
    out = []
    for comp in page.components_named("Callout"):
        if "tone" not in comp.attrs:
            out.append(_finding("R111", comp.line, "give this callout a tone: the tone is its kind."))
    return _done(out)


# ---------------------------------------------------------------------------
# R114: one message per callout, one or two paragraphs or one list
# ---------------------------------------------------------------------------


def check_r114(page, ctx):
    out = []
    opening = page.opening_callout()
    for _comp, callout in _callouts(page):
        if _is_opening(opening, callout):
            continue
        openers = []
        has_list = False
        paragraphs = 0
        in_paragraph = False
        first_line = None
        for line, text in callout.body:
            stripped = text.strip()
            if stripped == "" or page.line_kind[line - 1] == "code":
                in_paragraph = False
                continue
            if first_line is None:
                first_line = line
            if _LIST_ITEM_RE.match(stripped):
                has_list = True
                in_paragraph = False
                continue
            glyph, rest = split_leading_glyph(stripped)
            if glyph is not None and rest.startswith("**"):
                openers.append((line, _norm(glyph)))
            if not in_paragraph:
                paragraphs += 1
            in_paragraph = True
        second = [line for (line, glyph) in openers if glyph != openers[0][1]] if openers else []
        if second:
            out.append(
                _finding(
                    "R114",
                    second[0],
                    "keep one message per callout; this box opens a second message under another glyph.",
                )
            )
        if not has_list and paragraphs > 2:
            out.append(
                _finding("R114", first_line, "shorten this callout to one or two paragraphs, or one list.")
            )
    return _done(out)


# ---------------------------------------------------------------------------
# R115: a callout follows the block it comments on
# ---------------------------------------------------------------------------


def check_r115(page, ctx):
    out = []
    opening = page.opening_callout()
    in_short = [s for s in page.sections() if _is_in_short(s.heading)]
    for comp, callout in _callouts(page):
        if _is_opening(opening, callout):
            continue
        if any(s.start_line <= callout.start_line <= s.end_line for s in in_short):
            continue
        _line, text = callout.first_content_line()
        if callout.ctype == "success" and text is not None and _same(_first_line_glyph(text), GOAL):
            continue
        if _under_heading(page, comp.line, 2):
            out.append(
                _finding(
                    "R115",
                    comp.line,
                    "move this callout after the block it comments on; only the opening callout and "
                    "0. In short stand before what they cover.",
                )
            )
    return _done(out)


# ---------------------------------------------------------------------------
# R117: a quote block is only the one form > <glyph> **<name>:** "<words>"
# ---------------------------------------------------------------------------


def check_r117(page, ctx):
    out = []
    for _start, qlines in page.blockquote_groups:
        for line, text in qlines:
            if not _QUOTE_RE.match(text.strip()):
                out.append(
                    _finding(
                        "R117",
                        line,
                        "replace this quote with a callout; a quote block is only the form "
                        '> <glyph> **<name>:** "<words>".',
                    )
                )
    return _done(out)


# ---------------------------------------------------------------------------
# Diagram nodes, read from the html of a <Diagram> (R118, R125)
# ---------------------------------------------------------------------------


def _diagram_nodes(page):
    """[(line, inner html)] of every element of class diagram-node in the html
    fence of a <Diagram>."""
    found = []
    for comp in page.components_named("Diagram"):
        for child in comp.children:
            if not isinstance(child, mdx_page.MarkdownRun) or not child.lines:
                continue
            texts = dict(child.lines)
            last = child.lines[-1][0]
            for fence in child.fences:
                if fence.lang != "html":
                    continue
                end = fence.end_line if fence.end_line is not None else last + 1
                text = "\n".join(texts.get(n, "") for n in range(fence.start_line + 1, end))
                for match in _START_TAG_RE.finditer(text):
                    if "diagram-node" not in match.group(3).split():
                        continue
                    close = text.find("</%s>" % match.group(1), match.end())
                    inner = text[match.end() : close if close >= 0 else len(text)]
                    line = fence.start_line + 1 + text.count("\n", 0, match.start())
                    found.append((line, inner))
    return found


def _node_label(inner):
    """The first line of a node's text: what stands before the first line break."""
    return _TAG_RE.sub("", inner.split("<br")[0]).strip()


# ---------------------------------------------------------------------------
# R118: a ## heading, a diagram node and a file-tree note open with a glyph
# ---------------------------------------------------------------------------


def check_r118(page, ctx):
    out = []
    for h in page.headings:
        if h.level == 2 and h.glyph is None:
            out.append(_finding("R118", h.line, "open this ## heading with a glyph."))
    for line, inner in _diagram_nodes(page):
        if split_leading_glyph(_TAG_RE.sub("", inner).strip())[0] is None:
            out.append(_finding("R118", line, "open this diagram node's label with a glyph."))
    for comp in page.components_named("FileTree"):
        for item, line in _items(comp.attrs.get("entries")):
            note = item.get("note") if isinstance(item, dict) else None
            if isinstance(note, str) and split_leading_glyph(note.strip())[0] is None:
                out.append(_finding("R118", line, "open this file-tree note with a glyph."))
    return _done(out)


# ---------------------------------------------------------------------------
# R119: the bold lead-in of a glyph-led line ends in : ? or .
# ---------------------------------------------------------------------------


def check_r119(page, ctx):
    out = []
    for line, raw in _prose_lines(page):
        glyph, rest = split_leading_glyph(_strip_marker(raw).strip())
        if glyph is None:
            continue
        match = BOLD_RE.search(INLINE_CODE_RE.sub(_blank, rest))
        if match and not re.search(r"[:?.]$", match.group(1).rstrip()):
            out.append(
                _finding(
                    "R119",
                    line,
                    "end this bold lead-in in a colon or a question mark, or make it a whole claim ending "
                    "in a full stop.",
                )
            )
    return _done(out)


# ---------------------------------------------------------------------------
# R120: one glyph per line, at its start
# ---------------------------------------------------------------------------


def _lead_in_end(masked, first_end):
    """The offset just after the bold lead-in that follows the leading glyph,
    or None."""
    match = re.match(r"\s+\*\*[^*]+\*\*\s*", masked[first_end:])
    return first_end + match.end() if match else None


def _prose_has_extra_glyph(text):
    content = _strip_marker(text).strip()
    masked = _PLAIN_ARROW_RE.sub(" ", _mask_code_and_links(content))
    spans = list(EMOJI_RE.finditer(masked))
    if not spans:
        return False
    if spans[0].start() != 0:
        return True
    allowed = _lead_in_end(masked, spans[0].end())
    for span in spans[1:]:
        if allowed is not None and span.start() == allowed and _in(span.group(0), CIRCLES):
            allowed = None
            continue
        return True
    return False


def _heading_has_extra_glyph(raw):
    masked = _PLAIN_ARROW_RE.sub(" ", _mask_code_and_links(raw.strip()))
    spans = list(EMOJI_RE.finditer(masked))
    if not spans:
        return False
    if len(spans) > 1:
        return True
    prefix = masked[: spans[0].start()].strip()
    return prefix != "" and not _NUMBER_ONLY_RE.match(prefix)


def check_r120(page, ctx):
    out = []
    message = "keep one glyph on this line, at its start; a state label may follow the bold lead-in."
    for line, raw in _prose_lines(page):
        if _prose_has_extra_glyph(raw):
            out.append(_finding("R120", line, message))
    for h in page.headings:
        if _heading_has_extra_glyph(h.raw):
            out.append(_finding("R120", h.line, message))
    return _done(out)


# ---------------------------------------------------------------------------
# R121: no :shortcode: outside code, inline code, URLs and attribute values
# ---------------------------------------------------------------------------


def check_r121(page, ctx):
    out = []
    for index, raw in enumerate(page.lines):
        if page.line_kind[index] in _SKIPPED_KINDS:
            continue
        masked = INLINE_CODE_RE.sub(_blank, raw)
        masked = _LINK_TARGET_RE.sub(_blank, masked)
        masked = _URL_RE.sub(_blank, masked)
        if _SHORTCODE_RE.search(masked):
            out.append(
                _finding("R121", index + 1, "write the glyph itself; Plan prints a :shortcode: as typed.")
            )
    return _done(out)


# ---------------------------------------------------------------------------
# R122: a field Plan prints as plain text takes no markdown
# ---------------------------------------------------------------------------

# blocks/<block>.md and blocks-more.md, "Fields": (component, list attribute, plain
# fields of each item, (nested list, its plain fields) or None)
_PLAIN_ITEM_FIELDS = (
    ("Checklist", "items", ("label", "note"), None),
    ("CodeTabs", "tabs", ("label", "caption"), None),
    ("AnnotatedCode", "annotations", ("label",), None),
    ("Diff", "annotations", ("label",), None),
    ("FileTree", "entries", ("note",), None),
    ("DataModel", "entities", ("note",), ("fields", ("note",))),
    ("DataModel", "relations", ("label",), None),
    ("Endpoint", "params", ("description",), None),
    ("Endpoint", "responses", ("description",), None),
    ("QuestionForm", "questions", ("title", "subtitle", "placeholder"), ("options", ("label", "detail"))),
)
# blocks/<block>.md and blocks-more.md: string attributes; every component's `caption`
_PLAIN_STRING_ATTRS = (("Endpoint", "dataSummary"), ("QuestionForm", "submitLabel"))


def _plain_problem(value):
    if "**" in value or "`" in value or _MD_LINK_RE.search(value):
        return "it prints as typed, so leave out bold, backticks and links"
    match = LEADING_EMOJI_RE.match(value)
    if match:
        following = value[match.end() : match.end() + 1]
        if following != "" and following != " ":
            return "put a space after the leading glyph"
    return None


def _plain_fields(out, item, fields, line, where):
    for name in fields:
        value = item.get(name)
        if isinstance(value, str):
            problem = _plain_problem(value)
            if problem:
                out.append(_finding("R122", line, "the %s of %s is plain text: %s." % (name, where, problem)))


def check_r122(page, ctx):
    out = []
    for entry in page.doc.frontmatter or []:
        if entry.key in ("title", "brief") and isinstance(entry.value, str):
            problem = _plain_problem(entry.value)
            if problem:
                out.append(_finding("R122", entry.line, "the %s is plain text: %s." % (entry.key, problem)))
    for comp in page.components:
        where = "this %s" % comp.name
        attr = comp.attrs.get("caption")
        if attr is not None and attr.ok and isinstance(attr.value, str):
            problem = _plain_problem(attr.value)
            if problem:
                out.append(_finding("R122", attr.line, "the caption of %s is plain text: %s." % (where, problem)))
        for name, attr_name in _PLAIN_STRING_ATTRS:
            attr = comp.attrs.get(attr_name)
            if comp.name == name and attr is not None and attr.ok and isinstance(attr.value, str):
                problem = _plain_problem(attr.value)
                if problem:
                    out.append(
                        _finding("R122", attr.line, "the %s of %s is plain text: %s." % (attr_name, where, problem))
                    )
        for name, attr_name, fields, nested in _PLAIN_ITEM_FIELDS:
            if comp.name != name:
                continue
            for item, line in _items(comp.attrs.get(attr_name)):
                if not isinstance(item, dict):
                    continue
                _plain_fields(out, item, fields, line, where)
                if nested is not None and isinstance(item.get(nested[0]), list):
                    for sub in item[nested[0]]:
                        if isinstance(sub, dict):
                            _plain_fields(out, sub, nested[1], line, where)
    return _done(out)


# ---------------------------------------------------------------------------
# R123: a fixed marker keeps its meaning
# ---------------------------------------------------------------------------

_RESTRICTED = (LIGHTNING, BOOKS, QUESTION, PIN, LINK)


def _marker_problem(glyph, where, level=None, number=None, has_link=False, in_opening=False):
    """Why a fixed marker leading a heading, a line, a cell or the title is
    misplaced, or None. `where` is `heading`, `line`, `cell` or `title`."""
    g = _norm(glyph)
    if g == LIGHTNING:
        if where == "heading" and level == 2 and _section_number(number) == 0:
            return None
        return "the lightning marker is only for the 0. In short heading"
    if g == BOOKS:
        if where == "heading" and level == 2:
            return None
        return "the books marker is only for the sources heading"
    if g == QUESTION:
        if where == "cell" or (where == "heading" and level == 3 and number is None):
            return None
        return "the question marker is only for the open-questions heading and the first glyph of a verdict cell"
    if g == PIN:
        if where in ("heading", "title"):
            return "the pin marker is only for a status line and a what-it-is-for line"
        return None
    if g == LINK:
        if where in ("heading", "title"):
            return "the link marker is only for the opening callout and a line that links"
        if has_link or in_opening:
            return None
        return "the link marker is only for the opening callout and a line that links"
    return None


def check_r123(page, ctx):
    out = []
    opening = page.opening_callout()
    if page.title_glyph is not None and _in(page.title_glyph, _RESTRICTED):
        problem = _marker_problem(page.title_glyph, "title")
        if problem:
            out.append(_finding("R123", page.title_line_no, problem + ": choose a topic glyph for the title."))
    for h in page.headings:
        glyph, number, _title = _split_heading(h)
        if glyph is None:
            continue
        problem = _marker_problem(glyph, "heading", level=h.level, number=number)
        if problem:
            out.append(_finding("R123", h.line, problem + "."))
    for line, raw in _prose_lines(page):
        glyph, rest = split_leading_glyph(_strip_marker(raw).strip())
        if glyph is None:
            continue
        in_opening = opening is not None and opening.start_line < line <= (opening.end_line or opening.start_line)
        problem = _marker_problem(
            glyph, "line", has_link=bool(LINK_RE.search(rest)), in_opening=in_opening
        )
        if problem:
            out.append(_finding("R123", line, problem + "."))
    for table in page.tables:
        for cells, row_line in zip(table.rows, table.row_lines):
            for cell in cells:
                glyph, rest = split_leading_glyph(cell.strip())
                if glyph is None or not _in(glyph, _RESTRICTED) or _same(glyph, PIN):
                    continue
                problem = _marker_problem(glyph, "cell", has_link=bool(LINK_RE.search(rest)))
                if problem:
                    out.append(_finding("R123", row_line, problem + "."))
    return _done(out)


# ---------------------------------------------------------------------------
# R124: an In-short bullet ending (<n>.) uses section n's heading glyph
# ---------------------------------------------------------------------------


def check_r124(page, ctx):
    out = []
    by_number = {}
    for section in page.sections():
        glyph, number, _title = _split_heading(section.heading)
        n = _section_number(number)
        if n is not None and n not in by_number:
            by_number[n] = glyph
    for section in page.sections():
        if not _is_in_short(section.heading):
            continue
        for item in page.list_items:
            if not (section.start_line < item.line <= section.end_line) or item.glyph is None:
                continue
            match = _IN_SHORT_CITE_RE.search(item.raw.rstrip())
            if not match:
                continue
            wanted = by_number.get(int(match.group(1)))
            if wanted is not None and _norm(wanted) != _norm(item.glyph):
                out.append(
                    _finding(
                        "R124",
                        item.line,
                        "open this bullet with the glyph of section %s, %s, which it cites." % (match.group(1), wanted),
                    )
                )
    return _done(out)


# ---------------------------------------------------------------------------
# R125: colour squares mark subjects, colour circles never a heading or a
# header cell
# ---------------------------------------------------------------------------


def _has_circle(text):
    return any(_in(span.group(0), CIRCLES) for span in EMOJI_RE.finditer(text))


def _subject_name(text):
    return text.split(":")[0].strip()


def check_r125(page, ctx):
    out = []
    for h in page.headings:
        if _has_circle(h.raw):
            out.append(_finding("R125", h.line, "mark a subject with a colour square, never a colour circle."))
    for table in page.tables:
        if any(_has_circle(column) for column in table.header):
            out.append(
                _finding("R125", table.header_line, "mark a subject with a colour square, never a colour circle.")
            )
    subjects = {}
    for h in page.headings:
        glyph, _number, title = _split_heading(h)
        name = _subject_name(title)
        if _in(glyph, SQUARES) and name:
            subjects.setdefault(name, _norm(glyph))
    for table in page.tables:
        for column in table.header:
            glyph, rest = split_leading_glyph(column.strip())
            name = _subject_name(rest)
            if _in(glyph, SQUARES) and name:
                subjects.setdefault(name, _norm(glyph))
    for table in page.tables:
        for column in table.header:
            glyph, rest = split_leading_glyph(column.strip())
            name = _subject_name(rest)
            if name in subjects and _norm(glyph) != subjects[name]:
                out.append(
                    _finding(
                        "R125",
                        table.header_line,
                        "open the header cell of %s with its colour square %s." % (name, subjects[name]),
                    )
                )
    for line, inner in _diagram_nodes(page):
        glyph, rest = split_leading_glyph(_node_label(inner))
        name = _subject_name(rest)
        if name in subjects and _norm(glyph) != subjects[name]:
            out.append(
                _finding("R125", line, "open the node of %s with its colour square %s." % (name, subjects[name]))
            )
    return _done(out)


# ---------------------------------------------------------------------------
# R127: at most one bold key term in a sentence
# ---------------------------------------------------------------------------


def check_r127(page, ctx):
    out = []
    for line, raw in _prose_lines(page):
        masked = INLINE_CODE_RE.sub(_blank, _strip_marker(raw).strip())
        _glyph, rest = split_leading_glyph(masked)
        lead = re.match(r"^\*\*[^*]+\*\*", rest)
        text = rest[lead.end() :] if lead else rest
        if len(BOLD_RE.findall(text)) < 2 or _SENTENCE_BREAK_RE.search(text):
            continue
        out.append(_finding("R127", line, "use at most one bold key term in a sentence, besides the lead-in."))
    return _done(out)


# ---------------------------------------------------------------------------
# R128: sections are numbered 0,1,2,... (1,2,... without In short); a register
# letters them
# ---------------------------------------------------------------------------


def check_r128(page, ctx):
    out = []
    h2 = [h for h in page.headings if h.level == 2]
    if ctx["kind"] == "register":
        legend = _titles("legend")
        lettered = 0
        for h in h2:
            _glyph, number, title = _split_heading(h)
            letter = number[0] if number and re.match(r"^[A-Z]\.$", number) else None
            if letter is None:
                if title not in legend:
                    out.append(
                        _finding("R128", h.line, "letter this section A, B, C in order; only the legend has no letter.")
                    )
                continue
            expected = chr(ord("A") + lettered)
            if letter != expected:
                out.append(_finding("R128", h.line, "letter the sections in order: expected %s. here." % expected))
            lettered += 1
        return _done(out)
    numbers = [_section_number(_split_heading(h)[1]) for h in h2]
    start = 0 if 0 in numbers else 1
    for index, (h, n) in enumerate(zip(h2, numbers)):
        if n != start + index:
            out.append(
                _finding("R128", h.line, "number the sections in reading order: expected %d. here." % (start + index))
            )
    return _done(out)


# ---------------------------------------------------------------------------
# R130: a subsection is ### <n>.<m> <title>; nothing goes deeper
# ---------------------------------------------------------------------------


def check_r130(page, ctx):
    out = []
    register = ctx["kind"] == "register"
    open_titles = _titles("open-questions")
    section = None
    position = 0
    for h in page.headings:
        if h.level >= 4:
            out.append(_finding("R130", h.line, "split the section instead of going a fourth level deep."))
            continue
        _glyph, number, title = _split_heading(h)
        if h.level == 2:
            section = number
            position = 0
            continue
        if h.level != 3 or (number is None and title in open_titles):
            continue
        position += 1
        if register:
            letter = section[0] if section and re.match(r"^[A-Z]\.$", section) else None
            match = re.match(r"^([A-Z])(\d+)\.$", number or "")
            wanted = "%s%d." % (letter or "<letter>", position)
            fits = match is not None and (letter is None or match.group(1) == letter)
            found = int(match.group(2)) if match else None
        else:
            n = _section_number(section)
            match = re.match(r"^(\d+)\.(\d+)$", number or "")
            wanted = "%s.%d" % (n if n is not None else "<n>", position)
            fits = match is not None and (n is None or int(match.group(1)) == n)
            found = int(match.group(2)) if match else None
        if not fits or found != position:
            out.append(
                _finding(
                    "R130",
                    h.line,
                    "write this subsection as ### %s <title>; subsections are numbered from 1 without gaps." % wanted,
                )
            )
    return _done(out)


# ---------------------------------------------------------------------------
# R132: a --- rule has a blank line or a component's closing line above it
# ---------------------------------------------------------------------------


def _closing_lines(page):
    lines = set()
    for comp in page.components:
        if comp.self_closing:
            lines.add(comp.tag_end_line)
        elif comp.close_line is not None:
            lines.add(comp.close_line)
    return lines


def check_r132(page, ctx):
    out = []
    closing = _closing_lines(page)
    for line in page.dividers:
        if line <= 1 or page.lines[line - 2].strip() == "":
            continue
        if (line - 1) in closing or page.line_kind[line - 2] == "frontmatter":
            continue
        out.append(
            _finding("R132", line, "put a blank line above this rule; directly under a line of text it makes a heading.")
        )
    return _done(out)


# ---------------------------------------------------------------------------
# R133: no rule between the opening callout and the first heading
# ---------------------------------------------------------------------------


def check_r133(page, ctx):
    out = []
    opening = page.opening_callout()
    if opening is None or not page.headings:
        return out
    boundary = opening.end_line or opening.start_line
    first = page.headings[0].line
    for line in page.dividers:
        if boundary < line < first:
            out.append(
                _finding("R133", line, "remove this rule; none sits between the opening callout and the first heading.")
            )
    return _done(out)


RULES = [
    Rule("R075", SOURCES["R075"], check_r075, kinds=list(_FOUR)),
    Rule("R079", SOURCES["R079"], check_r079),
    Rule("R081", SOURCES["R081"], check_r081),
    Rule("R082", SOURCES["R082"], check_r082),
    Rule("R087", SOURCES["R087"], check_r087),
    Rule("R095", SOURCES["R095"], check_r095),
    Rule("R101", SOURCES["R101"], check_r101),
    Rule("R104", SOURCES["R104"], check_r104, kinds=list(_FOUR)),
    Rule("R106", SOURCES["R106"], check_r106),
    Rule("R107", SOURCES["R107"], check_r107),
    Rule("R108", SOURCES["R108"], check_r108),
    Rule("R110", SOURCES["R110"], check_r110),
    Rule("R111", SOURCES["R111"], check_r111),
    Rule("R114", SOURCES["R114"], check_r114),
    Rule("R115", SOURCES["R115"], check_r115),
    Rule("R117", SOURCES["R117"], check_r117),
    Rule("R118", SOURCES["R118"], check_r118),
    Rule("R119", SOURCES["R119"], check_r119),
    Rule("R120", SOURCES["R120"], check_r120),
    Rule("R121", SOURCES["R121"], check_r121),
    Rule("R122", SOURCES["R122"], check_r122),
    Rule("R123", SOURCES["R123"], check_r123),
    Rule("R124", SOURCES["R124"], check_r124),
    Rule("R125", SOURCES["R125"], check_r125),
    Rule("R127", SOURCES["R127"], check_r127),
    Rule("R128", SOURCES["R128"], check_r128),
    Rule("R130", SOURCES["R130"], check_r130),
    Rule("R132", SOURCES["R132"], check_r132),
    Rule("R133", SOURCES["R133"], check_r133),
]
