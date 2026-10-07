"""R011, R211, R212, R292, R293, R296-R303, R305-R312: the rules of a recap.

A recap shows a reviewer what a change did before they read its diff
(skeleton-recap.md:5). The rules here read the page against the skeleton's
own shape: the sections and their order, the opening link line, the
In-short bullets, the before and after screens, the structure diagram, the
schema and contract blocks, the file tree and the key changes, and against
the change the recap covers when the checker is given one (`--change`, read
by `change_diff.py`).

Every rule applies to `--kind recap` only. The M parts read the page alone.
The Q parts return nothing when there is no change or when the change holds
no diff: they read the changed files, and a text with no `diff --git` line
has none. In "in the diff" a text is part of a hunk line (added, removed or
context) of any file, never of a file header or of the commit message.

Section glyphs, the colour squares, the verdict markers and the label
words come from the skeleton and from `checks/labels.py`; this module holds
no label text and no Hungarian character.

Readings the skill leaves open, as this module takes them:

* A `##` section is found by the glyph of its heading; a Before or After
  screen or endpoint by the nearest `###` heading's colour square or its
  language's Before or After label.
* A renamed file's path is its new path (a FileTree entry names it so); a
  deleted file is `removed` in a FileTree; a `<Diff>` or an inline code span
  may also name the old path of a renamed file.
* A text "in the diff" is a substring of a hunk line of any file; the visible
  text of a screen is its html text nodes between tags, one per line of text,
  read with its entities decoded as well as written.
* A rule the skeleton gives two rows (R299 and R306 both name the one
  diagram; R302 and R309 both name `mode` and the annotations; R301 and R308
  both name the note's emoji) flags the fault under each id.
* R311 accepts any hexadecimal token of the link line that the sha starts
  with (no length); R292 reads the order of the sections, not their numbers.
"""

import html as _html
import re
from html.parser import HTMLParser

import change_diff
import mdx_page
from check_page import LINK_RE, Finding, Rule, split_leading_glyph
from checks import labels

SOURCES = {
    "R011": "SKILL.md:17",
    "R211": "round-trip.md:55",
    "R212": "round-trip.md:56",
    "R292": "skeleton-recap.md:5",
    "R293": "skeleton-recap.md:5",
    "R296": "skeleton-recap.md:19-23",
    "R297": "skeleton-recap.md:27-29",
    "R298": "skeleton-recap.md:35-47",
    "R299": "skeleton-recap.md:51-63",
    "R300": "skeleton-recap.md:67-94",
    "R301": "skeleton-recap.md:98-103",
    "R302": "skeleton-recap.md:107-119",
    "R303": "skeleton-recap.md:124",
    "R305": "skeleton-recap.md:125",
    "R306": "skeleton-recap.md:126",
    "R307": "skeleton-recap.md:127",
    "R308": "skeleton-recap.md:128",
    "R309": "skeleton-recap.md:129",
    "R310": "skeleton-recap.md:130",
    "R311": "skeleton-recap.md:131",
    "R312": "skeleton-recap.md:132",
}

NOT_CHECKED = [
    (
        "R011",
        "the block-attribute parts (a FileTree path, the file name and the strings of a Diff or "
        "an AnnotatedCode) are R308's and R303's, and the S part (a symbol, a schema or a "
        "contract fact stated in prose) is read through inline code only; old and new file "
        "text is read as hunk lines",
    ),
    (
        "R296",
        "the wording of the label is not checked (OQ-19): skeleton-recap.md:21 gives "
        "`<Pull request, commit or branch>` as a placeholder, not as a fixed label",
    ),
    (
        "R303",
        "an endpoint's method and path and a data-model field's name and type are not read "
        "against the diff: skeleton-recap.md:127 shows the entities as they are after the "
        "change, untouched fields included, while a diff holds only the changed hunks and "
        "their context, and lines 124 and 127 name no spelling in which a route appears in "
        "a diff, so a verbatim match would be a reading the skill does not give",
    ),
    (
        "R303",
        "the `change` flag of a FileTree entry against the status of its file is R308's, and "
        "an AnnotatedCode `lines` range is R388's",
    ),
    (
        "R311",
        "the N part (the call's source fields) is not read; no length of the sha is checked "
        "because the skill gives none; a pull request number or a branch is not known to the "
        "checker, which takes no request text",
    ),
]

# ---------------------------------------------------------------------------
# What the skeleton gives (glyphs and squares are written as code points so the
# module reads the same in any editor; each names the skeleton line it is from)
# ---------------------------------------------------------------------------

_IN_SHORT = "\u26a1"  # ⚡ skeleton-recap.md:25
_USER = "\U0001F440"  # 👀 skeleton-recap.md:35
_STRUCTURE = "\U0001F9E9"  # 🧩 skeleton-recap.md:51
_SCHEMA = "\U0001F4D0"  # 📐 skeleton-recap.md:67
_FILES = "\U0001F5C2"  # 🗂 (🗂️) skeleton-recap.md:98
_CHANGES = "\U0001F50D"  # 🔍 skeleton-recap.md:107
_BEFORE_SQUARE = "\U0001F7E7"  # 🟧 skeleton-recap.md:37
_AFTER_SQUARE = "\U0001F7E9"  # 🟩 skeleton-recap.md:43
_LINK = "\U0001F517"  # 🔗 skeleton-recap.md:21
_WARNING = "\u26a0"  # ⚠ (with the variation selector, ⚠️) skeleton-recap.md:94
# the verdict markers of skeleton-recap.md:5 ("no verdict line"): ✅ ❌ ⛔
_VERDICT_MARKERS = ("\u2705", "\u274c", "\u26d4")

# The order of the sections of skeleton-recap.md:5 ("in this order"): the
# sections of lines 35, 51, 67, 98 and 107.
_ORDER = [_USER, _STRUCTURE, _SCHEMA, _FILES, _CHANGES]

_UNKNOWN_BLOCK = "__unknown_block__:"  # round-trip.md:55

_SUB_NUMBER_RE = re.compile(r"^\d+(?:\.\d+)*\.?\s+")
_SECTION_NUMBER_RE = re.compile(r"^(\d+)\.\s+\S")
_LIST_MARKER_RE = re.compile(r"^\s*(?:-|\d+\.)\s+")
_OPENING_LABEL_RE = re.compile(r"^\*\*[^*]+:\*\*\s*")
_BOLD_LEAD_RE = re.compile(r"^\*\*[^*]+\*\*")
_BREAK_LEAD_RE = re.compile(r"^\*\*[^*]+:\*\*")
_SECTION_REF_RE = re.compile(r"\((\d+)\.\)\.?\s*$")
_ENDPOINT_NAME_RE = re.compile(r"^\S+\s+\S+")
_HEX_TOKEN_RE = re.compile(r"(?<![0-9A-Za-z])[0-9A-Fa-f]+(?![0-9A-Za-z])")
_LINES_RE = re.compile(r"^\s*(\d+)(?:\s*-\s*(\d+))?\s*$")
_MARKUP_RE = re.compile(r"<!--.*?-->|</?[A-Za-z][^>]*>", re.S)
_TEXT_KINDS_SKIPPED = ("code", "component", "frontmatter")

_STATE_LABEL_RES = {}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _f(rule_id, line, message):
    return Finding(rule_id, line, message, SOURCES[rule_id])


_VS16 = "\ufe0f"  # the variation selector some glyphs end in

def _norm(glyph):
    return glyph.replace(_VS16, "") if glyph else glyph


def _is(glyph, wanted):
    return glyph is not None and _norm(glyph) == wanted


def _lang(ctx):
    return ctx.get("lang") if ctx.get("lang") in ("en", "hu") else "en"


def _sections(page, glyph):
    """The `##` sections whose heading is led by `glyph`."""
    return [s for s in page.sections() if _is(s.heading.glyph, glyph)]


def _numbered(heading):
    return _SECTION_NUMBER_RE.match(heading.text.strip()) is not None


def _title_of(heading):
    """A heading's text without its number."""
    return _SUB_NUMBER_RE.sub("", heading.text.strip(), count=1).strip()


def _in(section, line):
    return section.start_line < line <= section.end_line


def _heading_above(page, line):
    best = None
    for h in page.headings:
        if h.line < line and (best is None or h.line > best.line):
            best = h
    return best


def _next_heading_line(page, line, default):
    later = [h.line for h in page.headings if h.line > line]
    return min(later) if later else default


def _attr(comp, name):
    """The attribute `name` when it exists and could be read, else None."""
    attr = comp.attrs.get(name)
    if attr is None or not attr.ok:
        return None
    return attr


def _attr_line(comp, name):
    attr = comp.attrs.get(name)
    return attr.line if attr is not None else comp.line


def _text_attr(comp, name):
    """The stripped string value of attribute `name`, or None."""
    attr = _attr(comp, name)
    if attr is None or not isinstance(attr.value, str):
        return None
    return attr.value


def _items(comp, name):
    """`(item, line)` for each element of the array attribute `name`; empty
    when the attribute is missing or is not a readable array."""
    attr = _attr(comp, name)
    if attr is None or not isinstance(attr.value, list):
        return []
    found = []
    for index, item in enumerate(attr.value):
        line = attr.item_lines[index] if index < len(attr.item_lines) else attr.line
        found.append((item, line))
    return found


def _code_lines(value):
    """The lines of a code string, as check_page's view splits them."""
    parts = value.split("\n")
    if parts and parts[-1] == "":
        parts = parts[:-1]
    return parts


def _text_lines(page):
    """`(line, text)` of every line the markdown pass reads as text: not a
    fence line, a component tag line or a frontmatter line."""
    return [
        (number, page.lines[number - 1])
        for number in range(1, page.n + 1)
        if page.line_kind[number - 1] not in _TEXT_KINDS_SKIPPED
    ]


def _first(found):
    return found[0] if found else None


def _code_spans(text):
    """The contents of the inline code spans of one line."""
    spans = []
    n = len(text)
    i = 0
    while i < n:
        if text[i] != "`":
            i += 1
            continue
        j = i
        while j < n and text[j] == "`":
            j += 1
        width = j - i
        k = j
        end = None
        close = None
        while k < n:
            if text[k] == "`":
                m = k
                while m < n and text[m] == "`":
                    m += 1
                if m - k == width:
                    close = k
                    end = m
                    break
                k = m
            else:
                k += 1
        if close is None:
            i = j
            continue
        content = text[j:close]
        if len(content) > 1 and content[0] == " " and content[-1] == " " and content.strip():
            content = content[1:-1]
        spans.append(content)
        i = end
    return spans


# ---------------------------------------------------------------------------
# The change (the Q parts)
# ---------------------------------------------------------------------------


def _change(ctx):
    """The parsed change when `--change` gave one that holds a diff, else
    None: every Q part returns nothing then."""
    text = ctx.get("change")
    if not isinstance(text, str):
        return None
    change = change_diff.parse_change(text)
    return change if change.files else None


def _hunk_blob(change):
    """Every hunk line of every file, one per line: `text in blob` is "the
    text is part of a hunk line" (a text holds no newline)."""
    lines = []
    for changed in change.files:
        lines.extend(changed.hunk_lines())
    return "\n".join(lines)


def _paths(change):
    found = set()
    for changed in change.files:
        for path in (changed.old_path, changed.new_path):
            if path is not None:
                found.add(path)
    return found


def _file_named(change, path):
    for changed in change.files:
        if path in (changed.new_path, changed.old_path):
            return changed
    return None


# ---------------------------------------------------------------------------
# R011: the inline code of Files touched and Key changes against the diff
# ---------------------------------------------------------------------------


def check_r011(page, ctx):
    change = _change(ctx)
    if change is None:
        return []
    blob = _hunk_blob(change)
    paths = _paths(change)
    sections = _sections(page, _FILES) + _sections(page, _CHANGES)
    out = []
    seen = set()
    for number, text in _text_lines(page):
        if not any(s.start_line <= number <= s.end_line for s in sections):
            continue
        for span in _code_spans(text):
            token = span.strip()
            if not token or (number, token) in seen:
                continue
            seen.add((number, token))
            if token in paths or token in blob:
                continue
            out.append(
                _f(
                    "R011",
                    number,
                    "`%s` is not the path of a changed file and is on no hunk line of the "
                    "change: name only the paths and symbols the diff holds." % token,
                )
            )
    return out


# ---------------------------------------------------------------------------
# R211: the marker of a block the schema rejected
# ---------------------------------------------------------------------------


def check_r211(page, ctx):
    out = []
    for number, text in _text_lines(page):
        if _UNKNOWN_BLOCK in text:
            out.append(
                _f(
                    "R211",
                    number,
                    "a block was replaced by an unknown-block callout: rebuild the block the "
                    "schema rejected instead of publishing the marker.",
                )
            )
    return out


# ---------------------------------------------------------------------------
# R212 and R305: the text of a Screen
# ---------------------------------------------------------------------------


def _visible_texts(markup):
    """The text nodes of an html fragment between its tags, trimmed, one per
    line of text."""
    plain = _MARKUP_RE.sub("\n", markup)
    found = []
    for line in plain.split("\n"):
        text = line.strip()
        if text:
            found.append(text)
    return found


def _is_blank_text(text):
    return not _html.unescape(text).strip()


def _in_diff(text, blob):
    return text in blob or _html.unescape(text) in blob


def _screen_html(screen):
    """`(attr, text)`: the html attribute and its string, `(None, "")` when
    the screen has none, `(attr, None)` when it cannot be read."""
    attr = screen.attrs.get("html")
    if attr is None:
        return None, ""
    if not attr.ok or not isinstance(attr.value, str):
        return attr, None
    return attr, attr.value


def _unseen_screen_texts(screens, blob, rule_id):
    out = []
    for screen in screens:
        attr, markup = _screen_html(screen)
        if markup is None:
            continue
        line = attr.line if attr is not None else screen.line
        seen = set()
        for text in _visible_texts(markup):
            if text in seen or _is_blank_text(text) or _in_diff(text, blob):
                continue
            seen.add(text)
            out.append(
                _f(
                    rule_id,
                    line,
                    "the screen text %r is not in the diff: show the product's own words "
                    "as the change has them." % text,
                )
            )
    return out


def check_r212(page, ctx):
    out = []
    screens = page.components_named("Screen")
    for screen in screens:
        attr, markup = _screen_html(screen)
        if markup is None:
            continue
        if not any(not _is_blank_text(t) for t in _visible_texts(markup)):
            out.append(
                _f(
                    "R212",
                    attr.line if attr is not None else screen.line,
                    "the screen shows no text: a wireframe shows real product content, and a "
                    "recap with an empty one is rejected whole.",
                )
            )
    change = _change(ctx)
    if change is not None:
        out.extend(_unseen_screen_texts(screens, _hunk_blob(change), "R212"))
    return out


def _state_heading(heading, lang):
    """`(state, glyph, word, tail)` of a heading that names a before or an
    after side: `state` is `before`, `after` or None; `word` is the text
    after the glyph up to a colon, `tail` what follows the colon."""
    text = _SUB_NUMBER_RE.sub("", heading.text.strip(), count=1)
    glyph, rest = split_leading_glyph(text)
    word, _colon, tail = rest.partition(":")
    word = word.strip()
    tail = tail.strip()
    state = None
    if _is(glyph, _BEFORE_SQUARE) or word == labels.heading("before", lang):
        state = "before"
    elif _is(glyph, _AFTER_SQUARE) or word == labels.heading("after", lang):
        state = "after"
    return state, glyph, word, tail


def _is_before_or_after_screen(page, screen, lang):
    """A screen under the nearest heading that is a `###` one led by a colour
    square or worded with the Before or After label."""
    heading = _heading_above(page, screen.line)
    if heading is None or heading.level != 3:
        return False
    return _state_heading(heading, lang)[0] is not None


def check_r305(page, ctx):
    change = _change(ctx)
    if change is None:
        return []
    lang = _lang(ctx)
    screens = [
        s for s in page.components_named("Screen") if _is_before_or_after_screen(page, s, lang)
    ]
    return _unseen_screen_texts(screens, _hunk_blob(change), "R305")


# ---------------------------------------------------------------------------
# R292 and R293: the sections and the recap's own verdicts
# ---------------------------------------------------------------------------


def check_r292(page, ctx):
    out = []
    highest = None
    for section in page.sections():
        glyph = _norm(section.heading.glyph)
        if glyph not in _ORDER:
            continue
        rank = _ORDER.index(glyph)
        if highest is not None and rank < highest[0]:
            out.append(
                _f(
                    "R292",
                    section.heading.line,
                    "the sections come in the skeleton's order: put the `%s` section before "
                    "the `%s` section." % (glyph, highest[1]),
                )
            )
        if highest is None or rank > highest[0]:
            highest = (rank, glyph)
    return out


def _state_label_re():
    if "re" not in _STATE_LABEL_RES:
        words = set(labels.state_labels("en")) | set(labels.state_labels("hu"))
        _STATE_LABEL_RES["re"] = re.compile(
            "(?:%s)(?!\\w)" % "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
        )
    return _STATE_LABEL_RES["re"]


def check_r293(page, ctx):
    out = []
    flagged = set()

    def verdict(line, message):
        if line not in flagged:
            flagged.add(line)
            out.append(_f("R293", line, message))

    for section in _sections(page, _IN_SHORT):
        for item in page.list_items:
            if item.marker == "-" and _in(section, item.line) and _norm(item.glyph) in _VERDICT_MARKERS:
                verdict(item.line, "an In-short bullet opens with a verdict marker: state what changed, not a verdict.")
    for callout in page.callouts:
        for number, text in callout.body:
            glyph = split_leading_glyph(_LIST_MARKER_RE.sub("", text, count=1).strip())[0]
            if _norm(glyph) in _VERDICT_MARKERS:
                verdict(number, "a callout line opens with a verdict marker: a recap adds no verdict of its own.")
    label_re = _state_label_re()
    for number, text in _text_lines(page):
        if label_re.search(text):
            verdict(
                number,
                "remove the state label: a check its writer ran is not part of the change, and "
                "a recap gives no verdict of its own.",
            )
    return out


# ---------------------------------------------------------------------------
# R296, R311: the opening link line
# ---------------------------------------------------------------------------


def _opening_link_lines(page):
    """`(line, rest)` of every link line (led by the glyph of skeleton-recap.md:21) of the opening callout, `rest` being
    the text after the glyph."""
    opening = page.opening_callout()
    if opening is None:
        return []
    found = []
    for number, text in opening.body:
        glyph, rest = split_leading_glyph(text.strip())
        if _is(glyph, _LINK):
            found.append((number, rest))
    return found


def check_r296(page, ctx):
    out = []
    for number, rest in _opening_link_lines(page):
        match = _OPENING_LABEL_RE.match(rest)
        if match is None:
            out.append(
                _f(
                    "R296",
                    number,
                    "write the link line as `%s **<label>:** [<text>](<url>)`: a bold label "
                    "that ends in a colon inside the bold." % _LINK,
                )
            )
            continue
        tail = rest[match.end() :]
        link = LINK_RE.match(tail)
        if link is None or tail[link.end() :].strip():
            out.append(
                _f(
                    "R296",
                    number,
                    "follow the label with one link and nothing after it: `[<text>](<url>)`.",
                )
            )
    return out


def check_r311(page, ctx):
    change = _change(ctx)
    if change is None or not change.sha:
        return []
    sha = change.sha.lower()
    out = []
    for number, rest in _opening_link_lines(page):
        tokens = [t.lower() for t in _HEX_TOKEN_RE.findall(rest)]
        if not any(sha.startswith(t) for t in tokens):
            out.append(
                _f(
                    "R311",
                    number,
                    "the link line does not name the change: it holds no hexadecimal token "
                    "that the sha %s starts with." % change.sha,
                )
            )
    return out


# ---------------------------------------------------------------------------
# R297: the section number closing an In-short bullet
# ---------------------------------------------------------------------------


def check_r297(page, ctx):
    numbers = set()
    for section in page.sections():
        match = _SECTION_NUMBER_RE.match(section.heading.text.strip())
        if match:
            numbers.add(int(match.group(1)))
    out = []
    for section in _sections(page, _IN_SHORT):
        for item in page.list_items:
            if item.marker != "-" or not _in(section, item.line):
                continue
            match = _SECTION_REF_RE.search(item.raw.rstrip())
            if match is None:
                out.append(
                    _f(
                        "R297",
                        item.line,
                        "end the bullet with the number of the section it points at, as `(<n>.)`.",
                    )
                )
            elif int(match.group(1)) not in numbers:
                out.append(
                    _f(
                        "R297",
                        item.line,
                        "the bullet points at section %s, which the page does not have."
                        % match.group(1),
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R298: what a user sees
# ---------------------------------------------------------------------------


def _section_heading_findings(rule_id, section, glyph, want=None):
    """The findings on a `##` heading: its number, and its words when the
    skeleton fixes them."""
    heading = section.heading
    out = []
    if not _numbered(heading):
        out.append(
            _f(
                rule_id,
                heading.line,
                "number the heading: `## %s <n>. %s`." % (glyph, want if want else "<title>"),
            )
        )
    if want is not None and _title_of(heading) != want:
        out.append(
            _f(
                rule_id,
                heading.line,
                "the heading reads %r, not %r." % (_title_of(heading), want),
            )
        )
    return out


def _square_of(state):
    return _BEFORE_SQUARE if state == "before" else _AFTER_SQUARE


def _state_heading_findings(rule_id, heading, lang):
    """The findings on a Before or After heading: its colour square and its
    label word."""
    state, glyph, word, _tail = _state_heading(heading, lang)
    square = _square_of(state)
    want = labels.heading(state, lang)
    if _is(glyph, square) and word == want:
        return []
    return [
        _f(
            rule_id,
            heading.line,
            "write the heading as `### <n>.<m> %s %s`." % (square, want),
        )
    ]


def check_r298(page, ctx):
    lang = _lang(ctx)
    out = []
    for section in _sections(page, _USER):
        out.extend(_section_heading_findings("R298", section, _USER))
        found = {}
        for heading in page.headings:
            if heading.level != 3 or not _in(section, heading.line):
                continue
            state = _state_heading(heading, lang)[0]
            if state is None:
                continue
            found.setdefault(state, heading)
            out.extend(_state_heading_findings("R298", heading, lang))
            end = _next_heading_line(page, heading.line, section.end_line + 1)
            blocks = [
                c
                for c in page.components_named("WireframeBlock")
                if heading.line < c.line < end
            ]
            if not blocks:
                out.append(
                    _f(
                        "R298",
                        heading.line,
                        "put a <WireframeBlock> with the %s screen under the heading." % state,
                    )
                )
        if "before" in found and "after" not in found:
            out.append(
                _f(
                    "R298",
                    found["before"].line,
                    "add the after screen under its own heading: the before screen comes "
                    "with an after one.",
                )
            )
    return out


# ---------------------------------------------------------------------------
# R299 and R306: the structure diagram
# ---------------------------------------------------------------------------

class _Element(object):
    def __init__(self, tag, classes, line):
        self.tag = tag
        self.classes = classes
        self.line = line
        self.children = []

    def descendants(self):
        for child in self.children:
            if isinstance(child, _Element):
                yield child
                for inner in child.descendants():
                    yield inner

    def text_without(self, skipped=None):
        """The text of the element, leaving out the descendants that carry
        the class `skipped`, stripped."""
        parts = []
        for child in self.children:
            if isinstance(child, _Element):
                if skipped is None or skipped not in child.classes:
                    parts.append(child.text_without(skipped))
            else:
                parts.append(child)
        return "".join(parts).strip()


class _TreeBuilder(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.root = _Element("", [], 1)
        self.stack = [self.root]

    def _element(self, tag, attrs):
        classes = []
        for name, value in attrs:
            if name == "class" and value:
                classes = value.split()
        element = _Element(tag, classes, self.getpos()[0])
        self.stack[-1].children.append(element)
        return element

    def handle_starttag(self, tag, attrs):
        self.stack.append(self._element(tag, attrs))

    def handle_startendtag(self, tag, attrs):
        self._element(tag, attrs)

    def handle_endtag(self, tag):
        for k in range(len(self.stack) - 1, 0, -1):
            if self.stack[k].tag == tag:
                del self.stack[k:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def _tree(markup):
    builder = _TreeBuilder()
    builder.feed(markup)
    builder.close()
    return builder.root


def _diagram_fence(diagram):
    """The html fence inside a `<Diagram>`, or None."""
    for child in diagram.children:
        if isinstance(child, mdx_page.MarkdownRun):
            for fence in child.fences:
                if fence.lang == "html":
                    return fence
    return None


def _diagrams(page, section):
    return [c for c in page.components_named("Diagram") if _in(section, c.line)]


def _panels(root):
    """`(panel or None, [cards])` of an html tree."""
    everything = list(root.descendants())
    panel = _first([e for e in everything if "diagram-panel" in e.classes])
    cards = [e for e in everything if "diagram-card" in e.classes]
    return panel, cards


def _nodes_of(card):
    return [e for e in card.descendants() if "diagram-node" in e.classes]


def _has_path_line(node):
    return any(e.text_without() for e in node.descendants() if "diagram-muted" in e.classes)


_SQUARES = [_BEFORE_SQUARE, _AFTER_SQUARE]


def _diagram_findings(diagrams, rule_id):
    """The findings on the diagrams of one section: `rule_id` is R299 (the
    cards and their nodes have the skeleton's shape) or R306 (the two panels
    and their nodes carry their own colour square)."""
    out = []
    for diagram in diagrams:
        fence = _diagram_fence(diagram)
        if fence is None:
            out.append(
                _f(rule_id, diagram.line, "put the diagram's html in an html fence inside the <Diagram>.")
            )
            continue
        root = _tree(fence.text)
        panel, cards = _panels(root)

        def line_of(element):
            return fence.start_line + (element.line if element is not None else 1)

        if rule_id == "R299" and len(cards) != 2:
            out.append(
                _f(
                    rule_id,
                    line_of(panel),
                    "the diagram needs two `diagram-card` elements: the before panel and the "
                    "after panel.",
                )
            )
        for index, card in enumerate(cards[:2]):
            square = _SQUARES[index]
            glyph = split_leading_glyph(card.text_without("diagram-node"))[0]
            if not _is(glyph, square):
                out.append(
                    _f(
                        rule_id,
                        line_of(card),
                        "open the %s card's text with %s."
                        % ("before" if index == 0 else "after", square),
                    )
                )
            for node in _nodes_of(card):
                node_glyph = split_leading_glyph(node.text_without("diagram-muted"))[0]
                if rule_id == "R299":
                    if node_glyph is None:
                        out.append(
                            _f(rule_id, line_of(node), "open the node's text with a glyph.")
                        )
                    if not _has_path_line(node):
                        out.append(
                            _f(
                                rule_id,
                                line_of(node),
                                "give the node a path line: "
                                "`<br><span class=\"diagram-muted\"><path></span>`.",
                            )
                        )
                elif not _is(node_glyph, square):
                    out.append(
                        _f(
                            rule_id,
                            line_of(node),
                            "open the node's text with %s, the square of its panel." % square,
                        )
                    )
    return out


def check_r299(page, ctx):
    out = []
    for section in _sections(page, _STRUCTURE):
        out.extend(_section_heading_findings("R299", section, _STRUCTURE))
        diagrams = _diagrams(page, section)
        if not diagrams:
            out.append(
                _f("R299", section.heading.line, "add the section's <Diagram> with a before and an after panel.")
            )
        elif len(diagrams) > 1:
            out.append(_f("R299", diagrams[1].line, "keep one <Diagram> in the section, with a before and an after panel."))
        out.extend(_diagram_findings(diagrams, "R299"))
    return out


def check_r306(page, ctx):
    out = []
    for section in _sections(page, _STRUCTURE):
        diagrams = _diagrams(page, section)
        if not diagrams:
            out.append(
                _f("R306", section.heading.line, "add the section's one <Diagram> with a before and an after panel.")
            )
        elif len(diagrams) > 1:
            out.append(_f("R306", diagrams[1].line, "a structure that moved is one <Diagram>: merge these into one."))
        out.extend(_diagram_findings(diagrams, "R306"))
    return out


# ---------------------------------------------------------------------------
# R300 and R307: schema and contracts
# ---------------------------------------------------------------------------


def check_r300(page, ctx):
    lang = _lang(ctx)
    out = []
    for section in _sections(page, _SCHEMA):
        out.extend(_section_heading_findings("R300", section, _SCHEMA))
        for model in page.components_named("DataModel"):
            if not _in(section, model.line):
                continue
            above = _heading_above(page, model.line)
            if above is None or above.level != 3:
                out.append(
                    _f("R300", model.line, "put the <DataModel> under a `###` heading of its own.")
                )
        found = {}
        for heading in page.headings:
            if heading.level != 3 or not _in(section, heading.line):
                continue
            state, glyph, word, tail = _state_heading(heading, lang)
            if state is None:
                continue
            found.setdefault(state, heading)
            square = _square_of(state)
            want = labels.heading(state, lang)
            spans = _code_spans(tail)
            named = len(spans) == 1 and tail == "`%s`" % spans[0] and _ENDPOINT_NAME_RE.match(spans[0])
            if not (_is(glyph, square) and word == want and named):
                out.append(
                    _f(
                        "R300",
                        heading.line,
                        "write the heading as `### <n>.<m> %s %s:` followed by the method and "
                        "the path in a code span." % (square, want),
                    )
                )
            end = _next_heading_line(page, heading.line, section.end_line + 1)
            endpoints = [
                c for c in page.components_named("Endpoint") if heading.line < c.line < end
            ]
            if not endpoints:
                out.append(
                    _f("R300", heading.line, "put the %s <Endpoint> under the heading." % state)
                )
            elif state == "after":
                for endpoint in endpoints:
                    if "change" not in endpoint.attrs:
                        out.append(
                            _f(
                                "R300",
                                endpoint.line,
                                "give the after <Endpoint> a `change` (`change=\"modified\"`).",
                            )
                        )
        if "before" in found and "after" not in found:
            out.append(
                _f(
                    "R300",
                    found["before"].line,
                    "a changed endpoint is a before and an after <Endpoint>: add the after one "
                    "under its own heading.",
                )
            )
        for item in page.list_items:
            if item.marker == "-" and _in(section, item.line) and _is(item.glyph, _WARNING):
                if _BREAK_LEAD_RE.match(item.rest) is None:
                    out.append(
                        _f(
                            "R300",
                            item.line,
                            "open the break bullet with a bold lead-in that ends in a colon: "
                            "`- %s **<What breaks for existing callers>:** ...`." % _WARNING,
                        )
                    )
    return out


def _locate(text, position, key, value):
    """`(line offset, end position)` of the first `"key": "value"` at or after
    `position` in `text`, or None."""
    pattern = re.compile(
        r"""(?:"%s"|'%s'|\b%s)\s*:\s*(?:"%s"|'%s')"""
        % ((re.escape(key),) * 3 + (re.escape(value),) * 2)
    )
    match = pattern.search(text, position)
    if match is None:
        return None
    return text.count("\n", 0, match.start()), match.end()


def _data_model_findings(page, model):
    entities = _attr(model, "entities")
    if entities is None or not isinstance(entities.value, list):
        return []
    segment = page.lines[model.line - 1 : model.end_line or model.line]
    text = "\n".join(segment)
    position = 0
    out = []
    for entity in entities.value:
        if not isinstance(entity, dict):
            continue
        name = entity.get("name")
        if isinstance(name, str):
            found = _locate(text, position, "name", name)
            if found is not None:
                position = found[1]
        fields = entity.get("fields")
        for field in fields if isinstance(fields, list) else []:
            if not isinstance(field, dict):
                continue
            line = model.line
            field_name = field.get("name")
            if isinstance(field_name, str):
                found = _locate(text, position, "name", field_name)
                if found is not None:
                    line = model.line + found[0]
                    position = found[1]
            if field.get("change") == "modified" and "was" not in field:
                out.append(
                    _f(
                        "R307",
                        line,
                        "add `was` (the type before) to the modified field %r." % field_name,
                    )
                )
    return out


def check_r307(page, ctx):
    lang = _lang(ctx)
    out = []
    for model in page.components_named("DataModel"):
        out.extend(_data_model_findings(page, model))
    for endpoint in page.components_named("Endpoint"):
        above = _heading_above(page, endpoint.line)
        state = _state_heading(above, lang)[0] if above is not None and above.level == 3 else None
        if state is None and "change" not in endpoint.attrs:
            out.append(
                _f(
                    "R307",
                    endpoint.line,
                    "a new or removed endpoint is one <Endpoint> with `change` set: add "
                    "`change=\"added\"` or `change=\"removed\"`.",
                )
            )
    return out


# ---------------------------------------------------------------------------
# R301 and R308: Files touched
# ---------------------------------------------------------------------------

_STATUS_CHANGE = {
    change_diff.ADDED: "added",
    change_diff.MODIFIED: "modified",
    change_diff.DELETED: "removed",
    change_diff.RENAMED: "renamed",
}


def _trees_in(page, section):
    return [c for c in page.components_named("FileTree") if _in(section, c.line)]


def _note_opens_with_emoji(note):
    return isinstance(note, str) and split_leading_glyph(note)[0] is not None


def check_r301(page, ctx):
    lang = _lang(ctx)
    out = []
    for section in _sections(page, _FILES):
        out.extend(_section_heading_findings("R301", section, _FILES, labels.heading("files", lang)))
        trees = _trees_in(page, section)
        if not trees:
            out.append(_f("R301", section.heading.line, "add the section's <FileTree>."))
        elif len(trees) > 1:
            out.append(_f("R301", trees[1].line, "keep one <FileTree> in the section."))
        for tree in trees:
            for entry, line in _items(tree, "entries"):
                entry = entry if isinstance(entry, dict) else {}
                for key in ("path", "change"):
                    value = entry.get(key)
                    if not isinstance(value, str) or not value.strip():
                        out.append(_f("R301", line, "give the entry a `%s`." % key))
                note = entry.get("note")
                if not isinstance(note, str) or not note.strip():
                    out.append(_f("R301", line, "give the entry a `note` that opens with an emoji."))
                elif not _note_opens_with_emoji(note):
                    out.append(_f("R301", line, "open the note with an emoji."))
    return out


def _tree_anchor(page):
    """The line a finding on the whole tree sits on."""
    for section in _sections(page, _FILES):
        trees = _trees_in(page, section)
        if trees:
            return trees[0].line
        return section.heading.line
    trees = page.components_named("FileTree")
    if trees:
        return trees[0].line
    return page.title_line_no or 1


def check_r308(page, ctx):
    out = []
    trees = page.components_named("FileTree")
    entries = []
    for tree in trees:
        entries.extend(_items(tree, "entries"))
    for entry, line in entries:
        if isinstance(entry, dict):
            note = entry.get("note")
            if isinstance(note, str) and note.strip() and not _note_opens_with_emoji(note):
                out.append(_f("R308", line, "open the note with an emoji."))
    change = _change(ctx)
    if change is None:
        return out
    wanted = {}
    for changed in change.files:
        wanted[changed.path] = changed
    listed = set()
    for entry, line in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            continue
        path = entry["path"]
        listed.add(path)
        changed = wanted.get(path)
        if changed is None:
            out.append(
                _f(
                    "R308",
                    line,
                    "`%s` is not a file of the change (a renamed file is listed by its new "
                    "path): remove the entry." % path,
                )
            )
            continue
        flag = entry.get("change")
        expected = _STATUS_CHANGE[changed.status]
        if isinstance(flag, str) and flag != expected:
            out.append(
                _f(
                    "R308",
                    line,
                    "the diff gives `%s` the status %s: set `change` to %r, not %r."
                    % (path, changed.status, expected, flag),
                )
            )
    anchor = _tree_anchor(page)
    for path in wanted:
        if path not in listed:
            out.append(
                _f(
                    "R308",
                    anchor,
                    "`%s` is a file of the change and is not in the tree: list every file of "
                    "the diff." % path,
                )
            )
    return out


# ---------------------------------------------------------------------------
# R302 and R309: Key changes
# ---------------------------------------------------------------------------


def _blocks_in(page, section):
    return sorted(
        [c for c in page.components if c.name in ("Diff", "AnnotatedCode") and _in(section, c.line)],
        key=lambda c: c.line,
    )


def _note_shape_ok(note):
    if not isinstance(note, str):
        return False
    glyph, rest = split_leading_glyph(note)
    return glyph is not None and _BOLD_LEAD_RE.match(rest) is not None


def _blank(comp, key):
    """True when attribute `key` is absent or a blank string (an attribute
    that could not be read is another rule's finding)."""
    attr = comp.attrs.get(key)
    if attr is not None and not attr.ok:
        return False
    value = _text_attr(comp, key)
    return value is None or not value.strip()


def _mode_finding(rule_id, diff):
    if _attr(diff, "mode") is not None and diff.value("mode") == "split":
        return []
    return [
        _f(rule_id, _attr_line(diff, "mode"), "give the <Diff> `mode=\"split\"`."),
    ]


def _annotation_count_finding(rule_id, diff):
    if _items(diff, "annotations"):
        return []
    return [
        _f(
            rule_id,
            _attr_line(diff, "annotations"),
            "annotate the lines that carry the change: give the <Diff> at least one annotation.",
        )
    ]


def check_r302(page, ctx):
    lang = _lang(ctx)
    out = []
    for section in _sections(page, _CHANGES):
        out.extend(_section_heading_findings("R302", section, _CHANGES, labels.heading("key-changes", lang)))
        owners = {}
        for block in _blocks_in(page, section):
            above = _heading_above(page, block.line)
            if above is None or above.level != 3:
                out.append(
                    _f(
                        "R302",
                        block.line,
                        "put the <%s> under a `### <n>.<m>` heading of its own that says what "
                        "the change in the file does." % block.name,
                    )
                )
            elif above.line in owners:
                out.append(
                    _f(
                        "R302",
                        block.line,
                        "give the <%s> a `### <n>.<m>` heading of its own: the heading above "
                        "already holds the block on line %d." % (block.name, owners[above.line]),
                    )
                )
            else:
                owners[above.line] = block.line
            if block.name == "Diff":
                for key in ("filename", "language"):
                    if _blank(block, key):
                        out.append(_f("R302", _attr_line(block, key), "give the <Diff> a `%s`." % key))
                out.extend(_mode_finding("R302", block))
                out.extend(_annotation_count_finding("R302", block))
            for annotation, line in _items(block, "annotations"):
                note = annotation.get("note") if isinstance(annotation, dict) else None
                if not _note_shape_ok(note):
                    out.append(
                        _f(
                            "R302",
                            line,
                            "open the annotation's note with an emoji and a bold span: "
                            "`<emoji> **<What these lines do.>** ...`.",
                        )
                    )
    return out


def check_r309(page, ctx):
    out = []
    for diff in page.components_named("Diff"):
        out.extend(_mode_finding("R309", diff))
        out.extend(_annotation_count_finding("R309", diff))
        before = _text_attr(diff, "before")
        after = _text_attr(diff, "after")
        if before is not None and not before.strip():
            out.append(
                _f(
                    "R309",
                    _attr_line(diff, "before"),
                    "a <Diff> with no before lines is an <AnnotatedCode> block: use one for a "
                    "new file or an added block.",
                )
            )
        kept = set(_code_lines(after)) if after is not None else None
        before_lines = _code_lines(before) if before is not None else None
        for annotation, line in _items(diff, "annotations"):
            if not isinstance(annotation, dict):
                continue
            side = annotation.get("side")
            if not isinstance(side, str) or not side.strip():
                out.append(_f("R309", line, "give the annotation a `side` (`before` or `after`)."))
                continue
            if side != "before" or kept is None or before_lines is None:
                continue
            first, last = _line_range(annotation.get("lines"))
            if first is None:
                continue
            for number in range(max(first, 1), min(last, len(before_lines)) + 1):
                if before_lines[number - 1] in kept:
                    out.append(
                        _f(
                            "R309",
                            line,
                            "the `before` annotation points at line %d, which the `after` side "
                            "keeps: annotate the after side unless the lines were removed."
                            % number,
                        )
                    )
                    break
    return out


def _line_range(value):
    """`(first, last)` of an annotation's `lines` (`n` or `n-m`), or
    `(None, None)` when it is neither: its shape is R390's."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None, None
    match = _LINES_RE.match(str(value))
    if match is None:
        return None, None
    first = int(match.group(1))
    last = int(match.group(2)) if match.group(2) is not None else first
    return first, last


# ---------------------------------------------------------------------------
# R310: consecutive blocks, never tabs or columns
# ---------------------------------------------------------------------------


def check_r310(page, ctx):
    out = []
    for comp in page.components:
        if comp.name in ("Tabs", "Columns"):
            out.append(
                _f(
                    "R310",
                    comp.line,
                    "remove the <%s>: Plan has none, so put the blocks one after another." % comp.name,
                )
            )
        elif comp.name == "CodeTabs":
            held = [d.name for d in _descendants(comp) if d.name in ("Diff", "AnnotatedCode")]
            if held:
                out.append(
                    _f(
                        "R310",
                        comp.line,
                        "remove the <CodeTabs> around the %s: several diffs or annotated files "
                        "are consecutive blocks." % held[0],
                    )
                )
    return out


def _descendants(comp):
    for child in comp.children:
        if isinstance(child, mdx_page.Component):
            yield child
            for inner in _descendants(child):
                yield inner


# ---------------------------------------------------------------------------
# R312: the folder's frontmatter
# ---------------------------------------------------------------------------


def check_r312(page, ctx):
    if not page.folder.active:
        return []
    entries = dict((e.key, e) for e in (page.doc.frontmatter or []))
    anchor = entries["brief"].line if "brief" in entries else max(1, page.doc.frontmatter_end)
    out = []
    kind = entries.get("kind")
    if kind is None:
        out.append(_f("R312", anchor, "add `kind: \"recap\"` under `brief`."))
    elif kind.value != "recap":
        out.append(_f("R312", kind.line, "set `kind: \"recap\"`."))
    local = entries.get("localOnly")
    if local is None:
        out.append(_f("R312", anchor, "add `localOnly: true` under `kind`."))
    elif local.value is not True:
        out.append(_f("R312", local.line, "set `localOnly: true`."))
    return out


# ---------------------------------------------------------------------------
# R303: the blocks against the change
# ---------------------------------------------------------------------------


def _unsupported(lines, in_diff, on_other_side):
    """The lines of `lines`, once each, that the diff does not give: a line
    the other side of the block also has is not read against the diff."""
    bad = []
    for line in lines:
        if line not in on_other_side and line not in in_diff and line not in bad:
            bad.append(line)
    return bad


def _explain(bad):
    return "%r%s" % (bad[0], " and %d more" % (len(bad) - 1) if len(bad) > 1 else "")


def check_r303(page, ctx):
    change = _change(ctx)
    if change is None:
        return []
    out = []
    for diff in page.components_named("Diff"):
        filename = _text_attr(diff, "filename")
        before = _text_attr(diff, "before")
        after = _text_attr(diff, "after")
        before_lines = _code_lines(before) if before is not None else None
        after_lines = _code_lines(after) if after is not None else None
        if filename is not None:
            changed = _file_named(change, filename)
            if changed is None:
                out.append(
                    _f(
                        "R303",
                        _attr_line(diff, "filename"),
                        "`%s` is not a file of the change: use the path the diff has." % filename,
                    )
                )
            elif before_lines is not None and after_lines is not None:
                # skeleton-recap.md:124 is about provenance: indentation is not wording.
                before_read = [l.strip() for l in before_lines]
                after_read = [l.strip() for l in after_lines]
                removed = set(l.strip() for h in changed.hunks for l in h.removed)
                added = set(l.strip() for h in changed.hunks for l in h.added)
                bad = _unsupported(before_read, removed, set(after_read))
                if bad:
                    out.append(
                        _f(
                            "R303",
                            _attr_line(diff, "before"),
                            "the `before` line %s is not a line the change removes from %s: "
                            "copy the lines as the diff has them." % (_explain(bad), filename),
                        )
                    )
                bad = _unsupported(after_read, added, set(before_read))
                if bad:
                    out.append(
                        _f(
                            "R303",
                            _attr_line(diff, "after"),
                            "the `after` line %s is not a line the change adds to %s: copy "
                            "the lines as the diff has them." % (_explain(bad), filename),
                        )
                    )
        for annotation, line in _items(diff, "annotations"):
            if not isinstance(annotation, dict):
                continue
            side = annotation.get("side")
            side_lines = {"before": before_lines, "after": after_lines}.get(side) if isinstance(side, str) else None
            if side_lines is None:
                continue
            first, last = _line_range(annotation.get("lines"))
            if first is None:
                continue
            if first < 1 or last > len(side_lines):
                out.append(
                    _f(
                        "R303",
                        line,
                        "the annotation's lines %s lie outside the %d lines of the `%s` side."
                        % (annotation.get("lines"), len(side_lines), side),
                    )
                )
    for block in page.components_named("AnnotatedCode"):
        filename = _text_attr(block, "filename")
        if filename is None:
            continue
        changed = _file_named(change, filename)
        if changed is None:
            out.append(
                _f(
                    "R303",
                    _attr_line(block, "filename"),
                    "`%s` is not a file of the change: use the path the diff has." % filename,
                )
            )
            continue
        code = _text_attr(block, "code")
        if code is None:
            continue
        # skeleton-recap.md:117 ("as the diff has them") and :124 (provenance): indentation is not wording.
        held = set(l.strip() for l in changed.hunk_lines())
        bad = _unsupported([l.strip() for l in _code_lines(code)], held, set())
        if bad:
            out.append(
                _f(
                    "R303",
                    _attr_line(block, "code"),
                    "the `code` line %s is on no hunk line of %s: copy the lines as the diff "
                    "has them." % (_explain(bad), filename),
                )
            )
    return out


_CHECKS = [
    ("R011", check_r011),
    ("R211", check_r211),
    ("R212", check_r212),
    ("R292", check_r292),
    ("R293", check_r293),
    ("R296", check_r296),
    ("R297", check_r297),
    ("R298", check_r298),
    ("R299", check_r299),
    ("R300", check_r300),
    ("R301", check_r301),
    ("R302", check_r302),
    ("R303", check_r303),
    ("R305", check_r305),
    ("R306", check_r306),
    ("R307", check_r307),
    ("R308", check_r308),
    ("R309", check_r309),
    ("R310", check_r310),
    ("R311", check_r311),
    ("R312", check_r312),
]

RULES = [
    Rule(rule_id, SOURCES[rule_id], check, kinds=["recap"], langs=None)
    for rule_id, check in _CHECKS
]
