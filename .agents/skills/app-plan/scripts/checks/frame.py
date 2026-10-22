"""R014, R017, R019-R022, R027, R028, R030, R034-R036, R038-R040, R042, R043,
R053, R061: the frame of SKILL.md (lines 18-34, 41 and 54).

The frame is the shape every plan and recap has: the title and the `brief`
in the frontmatter, the opening callout, `## 0. In short`, the numbered
sections with a rule between them, the open questions last, and the one-line
paragraphs. Each check reads the view `check_page.build_view` builds
(headings, callouts, list items, `line_kind`, components) on the page's own
line numbers; the frontmatter comes from `page.doc`.

Labels and heading texts come from `checks/labels.py` only. R035, R036 and
R043 test that a section or heading is there (its glyph and its place); the
text of the In-short heading and of the open-questions heading is R184's and
R191's, so one defect is not reported twice.

Pointer rows R051, R054 and R055 have no check of their own: the rows they
name carry them.
"""

import re

import mdx_page
from check_page import (
    EMOJI_RE,
    LEADING_EMOJI_RE,
    LINK_RE,
    Finding,
    Rule,
    split_leading_glyph,
)
from checks import labels

SOURCES = {
    "R014": "SKILL.md:18",
    "R017": "SKILL.md:25",
    "R019": "SKILL.md:25",
    "R020": "SKILL.md:25",
    "R021": "SKILL.md:26",
    "R022": "SKILL.md:26",
    "R027": "SKILL.md:28",
    "R028": "SKILL.md:28",
    "R030": "SKILL.md:28",
    "R034": "SKILL.md:34",
    "R035": "SKILL.md:30",
    "R036": "SKILL.md:30",
    "R038": "SKILL.md:30",
    "R039": "SKILL.md:30",
    "R040": "SKILL.md:31",
    "R042": "SKILL.md:32",
    "R043": "SKILL.md:33",
    "R053": "SKILL.md:41",
    "R061": "SKILL.md:54",
}

NOT_CHECKED = [
    (
        "R019",
        "only the English kind words are checked (OQ-12): the skill names "
        "plan, work plan, recap, register, fact register and runbook "
        "(SKILL.md:9 and :38) and no other-language list, so none is invented; "
        "a plan word directly followed by ' app' is not a kind word, because "
        "the product is named Plan",
    ),
    (
        "R021",
        "whether the brief is one sentence is not checked (OQ-10): the "
        "sentence-splitting rule is an open question, so only a brief that "
        "is missing or empty is flagged",
    ),
    (
        "R027",
        "the order of the callout's lines is not checked (OQ-01), and "
        "whether a request names an issue, a goal or a status is left, "
        "because the checker takes no request text",
    ),
    (
        "R030",
        "the Method callout (design.md:200) directly after the opening "
        "callout is exempt from this rule (G-2): it stands before the first "
        "heading and carries none of the three lines, so the inventory's "
        "spec would flag it; whether the request names an issue, a goal or "
        "a status is left, because the checker takes no request text",
    ),
    (
        "R035",
        "checked only with two or more numbered sections besides 0. "
        "(OQ-02); the Method callout directly after the opening callout may "
        "stand before the In-short heading (G-2, K-10)",
    ),
    (
        "R036",
        "whether a bullet's glyph may be a fixed marker is not checked "
        "(OQ-07), so a bullet led by a fixed marker glyph is not flagged",
    ),
]

_FOUR = ["plan", "runbook", "recap", "other"]

_STATUS = "\U0001F4CC"  # the pin glyph of the status line
_LINK = "\U0001F517"  # the link glyph of the fact-base line
_GOAL = "\U0001F3AF"  # the target glyph of the goal line
_METHOD = "\U0001F4AC"  # the speech glyph of the Method callout
_BOLT = "⚡"  # the In-short glyph
_QUESTION = "❓"  # the question mark glyph
_OPENING_GLYPHS = (_LINK, _GOAL, _STATUS)

_LANGS = ("en", "hu")

# SKILL.md:9 and :38 name these kind words; a word list of another language
# is OQ-12. A phrase is a tuple of lower-case words.
_KIND_PHRASES = sorted(
    [
        ("plan",),
        ("work", "plan"),
        ("recap",),
        ("register",),
        ("fact", "register"),
        ("runbook",),
    ],
    key=len,
    reverse=True,
)

# SKILL.md:25: an issue key stays in a title, so it is never a kind word.
_ISSUE_KEY_RE = re.compile(r"^[A-Z][A-Z0-9]*-\d+$")

# the separators of a title's word groups ("Notes for this unit" of the plan)
_TITLE_SPLIT_RE = re.compile(r" · |:| — | - ")
_WORD_STRIP = ".,;:!?()[]{}\"'"

_BOLD_LEAD_RE = re.compile(r"^\*\*([^*]+)\*\*")
_LIST_MARKER_RE = re.compile(r"^\s*(?:-|\d+\.)\s+")
_BULLET_RE = re.compile(r"^\s*-\s+(.*)$")
_IN_SHORT_RE = re.compile(r"^0\.(?:\s|$)")
_NUMBERED_RE = re.compile(r"^\d+\.(?:\s|$)")
_HEADING_FORM_RE = re.compile(r"^(?:\d+|[A-Z])\. \S")
_UNDERSCORE_EMPHASIS_RE = re.compile(r"(?<!\w)_[^_\s](?:[^_]*[^_\s])?_(?!\w)")
_JSON_TYPE_RE = re.compile(r'"type"\s*:\s*"(?:columns|tabs)"')
_LAYOUT_TAGS = ("Columns", "Column", "Tabs", "Tab")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _f(rule_id, line, message):
    return Finding(rule_id, line, message, SOURCES[rule_id])


def _norm(glyph):
    return (glyph or "").replace("️", "")


def _entry(page, key):
    """The frontmatter entry called `key`, or None."""
    for entry in getattr(page.doc, "frontmatter", None) or []:
        if entry.key == key:
            return entry
    return None


def _entry_text(entry):
    return entry.value if isinstance(entry.value, str) else entry.raw


def _lead(text):
    """(glyph or None, bold label or None) of `<glyph> **<label>** ...`."""
    glyph, rest = split_leading_glyph(text.strip())
    match = _BOLD_LEAD_RE.match(rest)
    return glyph, (match.group(1) if match else None)


def _glyph_bold(text):
    """The text opens with one glyph, a space and a bold lead-in."""
    glyph, rest = split_leading_glyph(text.strip())
    return glyph is not None and _BOLD_LEAD_RE.match(rest) is not None


def _first_h2(page):
    for h in page.headings:
        if h.level == 2:
            return h
    return None


def _in_short(page):
    """(heading, last line of its section) of the In-short section, or None."""
    h2 = [h for h in page.headings if h.level == 2]
    for i, h in enumerate(h2):
        if _IN_SHORT_RE.match(h.text.strip()):
            end = (h2[i + 1].line - 1) if i + 1 < len(h2) else page.n
            return h, end
    return None


def _in_short_callouts(page):
    found = _in_short(page)
    if found is None:
        return []
    heading, end = found
    return [c for c in page.callouts if heading.line < c.start_line <= end]


def _body_lines(comp):
    """(line, text) of a component's markdown children."""
    lines = []
    for child in comp.children:
        if isinstance(child, mdx_page.MarkdownRun):
            lines.extend(child.lines)
    return lines


def _first_content(lines):
    for ln, text in lines:
        if text.strip():
            return ln, text
    return None, None


def _previous_node(page, comp):
    """The top-level node before `comp` that is not a blank run, or None."""
    nodes = page.doc.nodes
    for i, node in enumerate(nodes):
        if node is comp:
            j = i - 1
            while j >= 0:
                prev = nodes[j]
                blank = isinstance(prev, mdx_page.MarkdownRun) and all(
                    not t.strip() for (_, t) in prev.lines
                )
                if not blank:
                    return prev
                j -= 1
            return None
    return None


def _is_method_callout(comp):
    """A `tone="info"` callout led by the Method glyph and the Method label."""
    if comp.name != "Callout" or comp.value("tone") != "info":
        return False
    _ln, text = _first_content(_body_lines(comp))
    if text is None:
        return False
    glyph, name = _lead(text)
    methods = [labels.label("method", lang) for lang in _LANGS]
    return _norm(glyph) == _METHOD and name in methods


def _is_method_exempt(page, comp):
    """G-2: the Method callout directly after the opening callout."""
    if not _is_method_callout(comp):
        return False
    opening = page.opening_callout()
    if opening is None:
        return False
    prev = _previous_node(page, comp)
    return (
        isinstance(prev, mdx_page.Component)
        and prev.name == "Callout"
        and prev.line == opening.start_line
    )


def _question_texts(page):
    """Every question title and option label of every question-form."""
    texts = []

    def add(value):
        if isinstance(value, str) and value.strip() and value.strip() not in texts:
            texts.append(value.strip())

    for form in page.components_named("QuestionForm"):
        questions = form.value("questions")
        if not isinstance(questions, list):
            continue
        for question in questions:
            if not isinstance(question, dict):
                continue
            add(question.get("title"))
            options = question.get("options")
            if isinstance(options, list):
                for option in options:
                    if isinstance(option, dict):
                        add(option.get("label"))
    return texts


def _verbatim(text):
    return re.compile(r"(?<!\w)" + re.escape(text) + r"(?!\w)")


# ---------------------------------------------------------------------------
# R014: a body of plain paragraphs and bare bullets
# ---------------------------------------------------------------------------


def check_r014(page, ctx):
    frame_starts = set(c.start_line for c in _in_short_callouts(page))
    opening = page.opening_callout()
    if opening is not None:
        frame_starts.add(opening.start_line)
    for comp in page.components:
        if comp.name == "Callout" and comp.line in frame_starts:
            continue
        return []
    first_plain = None
    for index, kind in enumerate(page.line_kind):
        if kind not in ("paragraph", "list"):
            continue
        if _glyph_bold(_LIST_MARKER_RE.sub("", page.lines[index], count=1)):
            return []
        if first_plain is None:
            first_plain = index + 1
    if first_plain is None:
        return []
    return [
        _f(
            "R014",
            first_plain,
            "shape the content: use a callout, a glyph-led bold lead-in, a table, "
            "a state label or a code block instead of plain paragraphs and bare bullets.",
        )
    ]


# ---------------------------------------------------------------------------
# R017, R019, R020: the title
# ---------------------------------------------------------------------------


def check_r017(page, ctx):
    entry = _entry(page, "title")
    if entry is None:
        return [_f("R017", 1, "add a frontmatter 'title: \"<glyph> <subject>\"'.")]
    title = _entry_text(entry)
    match = LEADING_EMOJI_RE.match(title)
    if match is None or re.match(r"^ \S", title[match.end():]) is None:
        return [
            _f(
                "R017",
                entry.line,
                "write the title as one glyph, a space and the subject: '<glyph> <subject>'.",
            )
        ]
    return []


def _kind_hits(words, at_start, at_end):
    """The kind phrases a segment opens with (`at_start`) or closes with
    (`at_end`); the longest phrase wins where two overlap."""
    hits = []
    for phrase in _KIND_PHRASES:
        size = len(phrase)
        if at_start and tuple(words[:size]) == phrase:
            # the product is named Plan: a plan word followed by ' app' is not a kind word
            follows_app = phrase[-1] == "plan" and len(words) > size and words[size] == "app"
            if not follows_app:
                hits.append(" ".join(phrase))
                break
    for phrase in _KIND_PHRASES:
        size = len(phrase)
        if at_end and len(words) >= size and tuple(words[-size:]) == phrase:
            hits.append(" ".join(phrase))
            break
    return hits


def _words(segment):
    words = []
    for token in segment.split():
        stripped = token.strip(_WORD_STRIP)
        if _ISSUE_KEY_RE.match(stripped):
            words.append("")  # an issue key is never a kind word
        else:
            words.append(stripped.lower())
    return words


def check_r019(page, ctx):
    entry = _entry(page, "title")
    if entry is None:
        return []
    _glyph, text = split_leading_glyph(_entry_text(entry))
    segments = [s.strip() for s in _TITLE_SPLIT_RE.split(text) if s.strip()]
    if not segments:
        return []
    hits = []
    for word in _kind_hits(_words(segments[0]), True, len(segments) == 1):
        if word not in hits:
            hits.append(word)
    if len(segments) > 1:
        for word in _kind_hits(_words(segments[-1]), False, True):
            if word not in hits:
                hits.append(word)
    return [
        _f(
            "R019",
            entry.line,
            "drop %r from the title; it names the document kind, which the document already tells the reader."
            % word,
        )
        for word in hits
    ]


def check_r020(page, ctx):
    return [
        _f(
            "R020",
            h.line,
            "drop this '#' heading; Plan prints the title above the body, and the body starts at '##'.",
        )
        for h in page.headings
        if h.level == 1
    ]


# ---------------------------------------------------------------------------
# R021, R022: the brief
# ---------------------------------------------------------------------------


def check_r021(page, ctx):
    entry = _entry(page, "brief")
    if entry is None:
        return [_f("R021", 1, "add a frontmatter 'brief' with one plain sentence on what the document is for.")]
    if not _entry_text(entry).strip():
        return [_f("R021", entry.line, "fill the 'brief' with one plain sentence on what the document is for.")]
    return []


def check_r022(page, ctx):
    entry = _entry(page, "brief")
    if entry is None:
        return []
    text = _entry_text(entry)
    found = []
    if EMOJI_RE.search(text):
        found.append("the glyph")
    if "**" in text:
        found.append("the bold markers")
    if "`" in text:
        found.append("the backticks")
    if LINK_RE.search(text):
        found.append("the link")
    if _UNDERSCORE_EMPHASIS_RE.search(text):
        found.append("the underscore emphasis")
    if "#" in text:
        found.append("the '#'")
    if not found:
        return []
    return [
        _f(
            "R022",
            entry.line,
            "drop %s from the brief; it is one plain sentence, with no glyph and no markdown, "
            "which Plan would print as typed." % ", ".join(found),
        )
    ]


# ---------------------------------------------------------------------------
# R027, R028, R030: the opening callout
# ---------------------------------------------------------------------------


def check_r027(page, ctx):
    opening = page.opening_callout()
    if opening is None:
        return []
    out = []
    if opening.ctype != "info":
        out.append(
            _f("R027", opening.start_line, "give the opening callout the tone \"info\".")
        )
    seen = set()
    for ln, text in opening.body:
        if not text.strip():
            continue
        glyph = _norm(split_leading_glyph(text.strip())[0])
        if glyph not in _OPENING_GLYPHS:
            out.append(
                _f(
                    "R027",
                    ln,
                    "start every line of the opening callout with %s, %s or %s."
                    % (_LINK, _GOAL, _STATUS),
                )
            )
        elif glyph in seen:
            out.append(_f("R027", ln, "use %s in the opening callout once." % glyph))
        else:
            seen.add(glyph)
    return out


def check_r028(page, ctx):
    opening = page.opening_callout()
    if opening is None:
        return []
    want = labels.label("status", ctx["lang"])
    out = []
    for ln, text in opening.body:
        if not text.strip():
            continue
        glyph, name = _lead(text)
        if _norm(glyph) == _STATUS and name != want:
            out.append(
                _f(
                    "R028",
                    ln,
                    "the %s line is only the status line: open it with **%s**; what the document "
                    "is for is the brief's." % (_STATUS, want),
                )
            )
    return out


def check_r030(page, ctx):
    first = _first_h2(page)
    limit = first.line if first is not None else page.n + 1
    out = []
    for comp in page.components_named("Callout"):
        if comp.line >= limit or comp.value("tone") != "info":
            continue
        has_line = False
        for _ln, text in _body_lines(comp):
            if text.strip() and _norm(split_leading_glyph(text.strip())[0]) in _OPENING_GLYPHS:
                has_line = True
                break
        if has_line or _is_method_exempt(page, comp):
            continue
        out.append(
            _f(
                "R030",
                comp.line,
                "drop this info callout or give it a %s, %s or %s line; with none of the three "
                "there is no opening callout, because the brief already says what the document is for."
                % (_LINK, _GOAL, _STATUS),
            )
        )
    return out


# ---------------------------------------------------------------------------
# R034: glyph and bold lead-in on every bullet, callout line and step
# ---------------------------------------------------------------------------


def check_r034(page, ctx):
    message = "start this line with one glyph and a bold lead-in ('<glyph> **...**')."
    lines = set()
    for item in page.list_items:
        if not _glyph_bold(item.raw):
            lines.add(item.line)
    for callout in page.callouts:
        for ln, text in callout.body:
            if not text.strip() or page.line_kind[ln - 1] != "paragraph":
                continue
            if not _glyph_bold(text):
                lines.add(ln)
    return [_f("R034", ln, message) for ln in sorted(lines)]


# ---------------------------------------------------------------------------
# R035, R036, R038, R039: `0. In short`
# ---------------------------------------------------------------------------


def _before_first_section(page, heading):
    """The line of the first thing before `heading` that is neither the
    opening callout nor the Method callout directly after it, or None."""
    opening = page.opening_callout()
    for node in page.doc.nodes:
        if isinstance(node, mdx_page.MarkdownRun):
            for ln, text in node.lines:
                if ln >= heading.line:
                    return None
                if text.strip():
                    return ln
            continue
        if node.line > heading.line or node.end_line is None or node.end_line >= heading.line:
            return None
        if opening is not None and node.name == "Callout" and node.line == opening.start_line:
            continue
        if _is_method_exempt(page, node):
            continue
        return node.line
    return None


def check_r035(page, ctx):
    h2 = [h for h in page.headings if h.level == 2]
    numbered = [h for h in h2 if _NUMBERED_RE.match(h.text.strip()) and not _IN_SHORT_RE.match(h.text.strip())]
    if len(numbered) < 2:
        return []
    first = h2[0]
    out = []
    if not (_IN_SHORT_RE.match(first.text.strip()) and _norm(first.glyph) == _BOLT):
        out.append(
            _f(
                "R035",
                first.line,
                "open the sections with '## %s 0. %s': it comes first, after the opening callout."
                % (_BOLT, labels.heading("in-short", ctx["lang"])),
            )
        )
    before = _before_first_section(page, first)
    if before is not None:
        out.append(
            _f(
                "R035",
                before,
                "move this below '0. In short': only the opening callout comes before it.",
            )
        )
    return out


def check_r036(page, ctx):
    found = _in_short(page)
    if found is None:
        return []
    heading, _end = found
    callouts = _in_short_callouts(page)
    if not callouts:
        return [
            _f(
                "R036",
                heading.line,
                "put one \"success\" callout right under '0. In short', with one bullet per takeaway.",
            )
        ]
    callout = callouts[0]
    out = []
    if callout.ctype != "success":
        out.append(_f("R036", callout.start_line, "give the '0. In short' callout the tone \"success\"."))
    content = [(ln, t) for (ln, t) in callout.body if t.strip()]
    if not content:
        out.append(
            _f("R036", callout.start_line, "add '- <glyph> **claim.**' bullets to the '0. In short' callout.")
        )
    for ln, text in content:
        match = _BULLET_RE.match(text)
        if match is None:
            out.append(_f("R036", ln, "write this line as a '- <glyph> **claim.**' bullet; the callout holds only bullets."))
            continue
        glyph, rest = split_leading_glyph(match.group(1).strip())
        if glyph is None:
            out.append(_f("R036", ln, "start this '0. In short' bullet with a glyph before its bold claim."))
            continue
        bold = _BOLD_LEAD_RE.match(rest)
        if bold is None:
            out.append(_f("R036", ln, "start this '0. In short' bullet's text with a bold claim right after its glyph."))
            continue
        claim = bold.group(1)
        if claim.endswith(":"):
            out.append(_f("R036", ln, "end this '0. In short' bullet's bold claim with a full stop, not a colon."))
        elif not claim.endswith("."):
            out.append(_f("R036", ln, "end this '0. In short' bullet's bold claim with a full stop."))
    return out


def check_r038(page, ctx):
    words = [labels.heading("open-questions", lang).lower() for lang in _LANGS]
    texts = [(t, _verbatim(t)) for t in _question_texts(page)]
    out = []
    for callout in _in_short_callouts(page):
        for ln, text in callout.body:
            if not text.strip():
                continue
            lowered = text.lower()
            if _QUESTION in text:
                what = "the question mark glyph"
            elif any(w in lowered for w in words):
                what = "a pointer to the open questions"
            else:
                what = None
                for verbatim, pattern in texts:
                    if pattern.search(text):
                        what = "the question-form's %r" % verbatim
                        break
            if what is not None:
                out.append(
                    _f(
                        "R038",
                        ln,
                        "drop %s from '0. In short'; an open question or decision has one place, "
                        "the question-form." % what,
                    )
                )
    return out


def check_r039(page, ctx):
    words = ["0. " + labels.heading("in-short", lang) for lang in _LANGS]
    return [
        _f(
            "R039",
            h.line,
            "drop this '0. In short' heading; a register's legend takes its place.",
        )
        for h in page.headings
        if any(w in h.raw for w in words)
    ]


# ---------------------------------------------------------------------------
# R040: numbered sections, one glyph, a rule between them
# ---------------------------------------------------------------------------


def _rule_before(page, heading, previous):
    """A `---` line is the last non-blank line before `heading`, after `previous`."""
    ln = heading.line - 1
    while ln > previous.line and page.line_kind[ln - 1] == "blank":
        ln -= 1
    return ln > previous.line and page.line_kind[ln - 1] == "divider"


def check_r040(page, ctx):
    h2 = [h for h in page.headings if h.level == 2]
    legends = [labels.heading("legend", lang) for lang in _LANGS]
    out = []
    for h in h2:
        if h.glyph is None:
            out.append(_f("R040", h.line, "give this '##' heading exactly one leading glyph."))
        elif ctx["kind"] == "register" and h.text.strip() in legends:
            continue
        elif _HEADING_FORM_RE.match(h.text) is None:
            out.append(
                _f(
                    "R040",
                    h.line,
                    "number this section: '## <glyph> <n>. <title>' (a letter in a register).",
                )
            )
    for previous, current in zip(h2, h2[1:]):
        if not _rule_before(page, current, previous):
            out.append(
                _f("R040", current.line, "put a '---' rule between this section and the previous one.")
            )
    return out


# ---------------------------------------------------------------------------
# R042: no `title` on a component
# ---------------------------------------------------------------------------


def check_r042(page, ctx):
    return [
        _f(
            "R042",
            attr.line,
            "drop the 'title' from this %s; a block that needs a heading gets a '###' heading "
            "directly above it." % comp.name,
        )
        for comp in page.components
        for attr in comp.attr_list
        if attr.name == "title"
    ]


# ---------------------------------------------------------------------------
# R043: open questions last, in one question-form
# ---------------------------------------------------------------------------


def check_r043(page, ctx):
    forms = page.components_named("QuestionForm")
    if not forms:
        return []
    heading_text = labels.heading("open-questions", ctx["lang"])
    headings = dict((h.line, h) for h in page.headings)
    out = []
    for index, form in enumerate(forms):
        if index > 0:
            out.append(_f("R043", form.line, "keep one question-form: put every open question in the first."))
        ln = form.line - 1
        while ln >= 1 and not page.line(ln).strip():
            ln -= 1
        above = headings.get(ln)
        if above is None or above.level != 3 or _norm(above.glyph) != _QUESTION:
            out.append(
                _f(
                    "R043",
                    form.line,
                    "put '### %s %s' directly above the question-form." % (_QUESTION, heading_text),
                )
            )
    last = forms[-1]
    if last.end_line is not None:
        for ln in range(last.end_line + 1, page.n + 1):
            if page.line(ln).strip():
                out.append(_f("R043", ln, "move this above the question-form: the open questions go last."))
                break
    texts = [(t, _verbatim(t)) for t in _question_texts(page)]
    if texts:
        form_lines = set()
        for form in forms:
            stop = form.end_line if form.end_line is not None else page.n
            form_lines.update(range(form.line, stop + 1))
        for ln in range(1, forms[0].line):
            if ln in form_lines or page.line_kind[ln - 1] == "frontmatter":
                continue
            for verbatim, pattern in texts:
                if pattern.search(page.line(ln)):
                    out.append(
                        _f(
                            "R043",
                            ln,
                            "drop %r here; a question or an option is listed once, in the question-form."
                            % verbatim,
                        )
                    )
                    break
    return out


# ---------------------------------------------------------------------------
# R053: one line per paragraph
# ---------------------------------------------------------------------------


def check_r053(page, ctx):
    out = []
    previous = None
    for ln in range(1, page.n + 1):
        kind = page.line_kind[ln - 1]
        if kind == "paragraph" and previous == "paragraph":
            out.append(
                _f(
                    "R053",
                    ln,
                    "put this on its own line, with a blank line before it, instead of "
                    "wrapping the previous line onto it: a single line break folds into a space.",
                )
            )
        previous = kind
    return out


# ---------------------------------------------------------------------------
# R061: no columns block, no tabs block
# ---------------------------------------------------------------------------


def check_r061(page, ctx):
    lines = {}
    for comp in page.components:
        if comp.name in _LAYOUT_TAGS:
            lines[comp.line] = "drop the <%s> tag; Plan has no columns block and no tabs block." % comp.name
    for ln in range(1, page.n + 1):
        if ln not in lines and _JSON_TYPE_RE.search(page.line(ln)):
            lines[ln] = "drop this columns or tabs block; Plan has neither."
    return [_f("R061", ln, lines[ln]) for ln in sorted(lines)]


RULES = [
    Rule("R014", SOURCES["R014"], check_r014, kinds=None, langs=None),
    Rule("R017", SOURCES["R017"], check_r017, kinds=None, langs=None),
    Rule("R019", SOURCES["R019"], check_r019, kinds=None, langs=None),
    Rule("R020", SOURCES["R020"], check_r020, kinds=None, langs=None),
    Rule("R021", SOURCES["R021"], check_r021, kinds=None, langs=None),
    Rule("R022", SOURCES["R022"], check_r022, kinds=None, langs=None),
    Rule("R027", SOURCES["R027"], check_r027, kinds=None, langs=None),
    Rule("R028", SOURCES["R028"], check_r028, kinds=None, langs=None),
    Rule("R030", SOURCES["R030"], check_r030, kinds=None, langs=None),
    Rule("R034", SOURCES["R034"], check_r034, kinds=None, langs=None),
    Rule("R035", SOURCES["R035"], check_r035, kinds=list(_FOUR), langs=None),
    Rule("R036", SOURCES["R036"], check_r036, kinds=list(_FOUR), langs=None),
    Rule("R038", SOURCES["R038"], check_r038, kinds=list(_FOUR), langs=None),
    Rule("R039", SOURCES["R039"], check_r039, kinds=["register"], langs=None),
    Rule("R040", SOURCES["R040"], check_r040, kinds=None, langs=None),
    Rule("R042", SOURCES["R042"], check_r042, kinds=None, langs=None),
    Rule("R043", SOURCES["R043"], check_r043, kinds=None, langs=None),
    Rule("R053", SOURCES["R053"], check_r053, kinds=None, langs=None),
    Rule("R061", SOURCES["R061"], check_r061, kinds=None, langs=None),
]
