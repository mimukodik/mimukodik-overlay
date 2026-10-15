"""R399-R403, R405, R406, R408, R409, R411-R413, R416, R418-R424, R426, R427,
R429-R431, R433, R434, R436, R437, R439-R443, R445-R449: the second half of
the block catalogue (references/blocks/diagram.md:28 to references/blocks/canvas.md:41 and references/blocks-more.md).

Mermaid (R399-R403), file tree (R405, R406), data model (R408, R409), API
endpoint (R411, R412), OpenAPI spec (R413), JSON explorer (R416), wireframe
(R418-R424), question form (R426, R427), canvas (R429-R434), custom HTML
(R436, R437), image (R439, R440), the blocks to write none of (R441-R443),
prototype (R445, R446) and the markdown that is not a block (R447-R449).

Every limit is the one the cited line quotes; the constants below name the
line each comes from. A rule reads the components of the page
(`page.components_named`) and their attributes as `mdx_page` read them; an
attribute that is not a literal (`attr.ok` false) is left alone, since the
parse problem already says so, and a value of the wrong shape is reported,
never raised on.

Where a finding sits: a missing required attribute and a fault of the whole
block on the tag's first line; a bad attribute value on the attribute's line;
a bad element of an array attribute, and the first element past a limit on
the number of items, on the line the element starts on; a field nested in
such an element on the line of that top-level element; the first child past
a limit on a count of child components, or a second screen in a wireframe
block, on that child's line; an endpoint description over its limit on its
first non-blank line. R429 flags a canvas component written inside plan.mdx
on its own line and reads no other file. R430, R431, R433, R434, R445 and
R446 read canvas.mdx and prototype.mdx of the page's folder (the file must
exist and the page must be a folder), and a finding of theirs carries the
line in that file and a message that opens with the file's name.

The change words of R406 and R412 are the four values of `change`, read as
whole words in any case, whatever the entry's own change; R409 reads the
entry's own `change` and `was`. The words of R422 are the Before and After
headings of the label table, in both languages. R397, R410, R414 and R425
point at other rows and have no check of their own.
"""

import json
import os
import re

import mdx_page
from check_page import Finding, Rule, split_leading_glyph
from checks import labels

SOURCES = {
    "R399": "blocks/mermaid.md:4, blocks/mermaid.md:11",
    "R400": "blocks/mermaid.md:18",
    "R401": "blocks/mermaid.md:19-21",
    "R402": "blocks/mermaid.md:22",
    "R403": "blocks/mermaid.md:23",
    "R405": "blocks/file-tree.md:4",
    "R406": "blocks/file-tree.md:32",
    "R408": "blocks/data-model.md:4",
    "R409": "blocks/data-model.md:72",
    "R411": "blocks/api-endpoint.md:4",
    "R412": "blocks/api-endpoint.md:59",
    "R413": "blocks/openapi-spec.md:3-4",
    "R416": "blocks/json-explorer.md:4",
    "R418": "blocks/wireframe.md:4",
    "R419": "blocks/wireframe.md:5",
    "R420": "blocks/wireframe.md:6",
    "R421": "blocks/wireframe.md:7",
    "R422": "blocks/wireframe.md:8",
    "R423": "blocks/wireframe.md:15",
    "R424": "blocks/wireframe.md:23",
    "R426": "blocks/question-form.md:4",
    "R427": "blocks/question-form.md:60",
    "R429": "blocks/canvas.md:4",
    "R430": "blocks/canvas.md:5",
    "R431": "blocks/canvas.md:6",
    "R433": "blocks/canvas.md:8",
    "R434": "blocks/canvas.md:41",
    "R436": "blocks-more.md:10",
    "R437": "blocks-more.md:23",
    "R439": "blocks-more.md:29-30",
    "R440": "blocks-more.md:43",
    "R441": "blocks-more.md:47",
    "R442": "blocks-more.md:52",
    "R443": "blocks-more.md:57",
    "R445": "blocks-more.md:63-64",
    "R446": "blocks-more.md:90",
    "R447": "blocks-more.md:96",
    "R448": "blocks-more.md:97",
    "R449": "blocks-more.md:98",
}

NOT_CHECKED = [
    (
        "R406",
        "a Hungarian change word in a note is not checked (OQ-12): the skill gives "
        "no Hungarian word for the four `change` values, so only the English words "
        "are read",
    ),
    (
        "R420",
        "the 720px of the wrapper is not required: blocks/wireframe.md:6 gives it as an "
        "example (`a wrapper such as`), so any centred max-width passes",
    ),
    (
        "R427",
        "a Hungarian word for `recommended` in a label is not checked: the skill "
        "names no Hungarian word, so only the English word is read",
    ),
]

# ---------------------------------------------------------------------------
# Limits and enums, each as the cited line quotes it
# ---------------------------------------------------------------------------

# blocks/file-tree.md:4, blocks/data-model.md:4, blocks/api-endpoint.md:4: the values of `change`
CHANGE_WORDS = ("added", "modified", "removed", "renamed")
# blocks/wireframe.md:4: the surfaces of a screen (blocks/canvas.md:5 and blocks-more.md:63 read them alike)
SURFACES = ("desktop", "mobile", "popover", "panel", "browser")
# blocks/wireframe.md:6: the page-like surfaces
PAGE_LIKE_SURFACES = ("browser", "desktop")
# blocks/wireframe.md:4
FRAMES = ("auto", "show", "hide")
RENDER_MODES = ("wireframe", "design")
SCREEN_KIT_ITEMS = 200
WIREFRAME_HTML_CHARS = 40000
WIREFRAME_CSS_CHARS = 20000
WIREFRAME_CAPTION_CHARS = 400
# blocks/mermaid.md:4
MERMAID_SOURCE_CHARS = 50000
MERMAID_CAPTION_CHARS = 400
# blocks/file-tree.md:4
FILE_ENTRIES = 200
FILE_PATH_CHARS = 500
FILE_NOTE_CHARS = 2000
FILE_SNIPPET_CHARS = 50000
FILE_LANGUAGE_CHARS = 40
FILE_TITLE_CHARS = 180
# blocks/data-model.md:4
MODEL_ENTITIES = 60
MODEL_ID_CHARS = 120
MODEL_NAME_CHARS = 160
MODEL_FIELDS = 80
MODEL_NOTE_CHARS = 600
MODEL_TYPE_CHARS = 120
MODEL_FK_CHARS = 200
MODEL_DEFAULT_CHARS = 400
MODEL_WAS_CHARS = 400
MODEL_RELATIONS = 200
MODEL_RELATION_KINDS = ("1-1", "1-n", "n-n")
MODEL_RELATION_LABEL_CHARS = 160
# blocks/api-endpoint.md:4
ENDPOINT_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
ENDPOINT_PATH_CHARS = 500
ENDPOINT_SUMMARY_CHARS = 400
ENDPOINT_DESCRIPTION_CHARS = 20000
ENDPOINT_AUTH_CHARS = 200
ENDPOINT_PARAMS = 60
ENDPOINT_RESPONSES = 40
PARAM_NAME_CHARS = 160
PARAM_LOCATIONS = ("path", "query", "header", "body")
PARAM_TYPE_CHARS = 120
PARAM_DESCRIPTION_CHARS = 1000
PARAM_WAS_CHARS = 400
REQUEST_TYPE_CHARS = 160
EXAMPLE_CHARS = 20000
RESPONSE_STATUS_CHARS = 40
RESPONSE_DESCRIPTION_CHARS = 1000
# blocks/openapi-spec.md:4
OPENAPI_SPEC_CHARS = 400000
OPENAPI_TITLE_CHARS = 200
# blocks/json-explorer.md:4
JSON_CHARS = 200000
JSON_DEPTH_MIN = 0
JSON_DEPTH_MAX = 20
JSON_TITLE_CHARS = 200
# blocks/question-form.md:4
QUESTIONS = 40
QUESTION_ID_CHARS = 120
QUESTION_TITLE_CHARS = 260
QUESTION_MODES = ("single", "multi", "freeform")
QUESTION_SUBTITLE_CHARS = 700
QUESTION_OPTIONS = 40
QUESTION_PLACEHOLDER_CHARS = 240
OPTION_ID_CHARS = 120
OPTION_LABEL_CHARS = 220
OPTION_DETAIL_CHARS = 800
SUBMIT_LABEL_CHARS = 80
# blocks/canvas.md:5
ARTBOARDS = 40
ARTBOARD_ID_CHARS = 120
ARTBOARD_LABEL_CHARS = 180
ARTBOARD_HEIGHT_MIN = 80
CONNECTORS = 80
CONNECTOR_LABEL_CHARS = 100
ANNOTATIONS = 80
ANNOTATION_TEXT_CHARS = 2000
ANNOTATION_TITLE_CHARS = 180
BOARD_TITLE_CHARS = 180
BOARD_SECTIONS = 40
# blocks-more.md:10
HTML_BLOCK_HTML_CHARS = 100000
HTML_BLOCK_CSS_CHARS = 50000
HTML_BLOCK_CAPTION_CHARS = 400
HTML_BLOCK_ATTRS = ("id", "html", "css", "caption")
# blocks-more.md:29
IMAGE_ALT_CHARS = 400
IMAGE_URL_CHARS = 2000
IMAGE_CAPTION_CHARS = 400
IMAGE_FITS = ("contain", "cover")
IMAGE_FOLDER = "assets/"
# blocks-more.md:63
PROTOTYPE_SCREENS = 16
PROTOTYPE_SCREEN_ID_CHARS = 120
PROTOTYPE_HTML_CHARS = 40000
PROTOTYPE_CSS_CHARS = 20000
PROTOTYPE_SCREEN_TITLE_CHARS = 180
PROTOTYPE_SUMMARY_CHARS = 500
PROTOTYPE_STATE_ITEMS = 24
PROTOTYPE_TRANSITIONS = 80
TRANSITION_LABEL_CHARS = 120
TRANSITION_TRIGGER_CHARS = 240
PROTOTYPE_TITLE_CHARS = 180
PROTOTYPE_BRIEF_CHARS = 800

# blocks/canvas.md:4, :26-37: the components of canvas.mdx
CANVAS_TAGS = ("DesignBoard", "Artboard", "Annotation", "Connector")


def _tag_of(block_type):
    """The component tag of a block type the skill names: `visual-questions`
    is `<VisualQuestions>` (blocks-more.md:57), so `implementation-map` is
    `<ImplementationMap>` and `legacy-wireframe` `<LegacyWireframe>`."""
    return "".join(word.capitalize() for word in block_type.split("-"))


# blocks-more.md:47, :52, :57: the blocks to write none of
IMPLEMENTATION_MAP_TAG = _tag_of("implementation-map")
LEGACY_WIREFRAME_TAG = _tag_of("legacy-wireframe")
VISUAL_QUESTIONS_TAG = _tag_of("visual-questions")

_CHANGE_RE = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(CHANGE_WORDS), re.I)
_RECOMMENDED_RE = re.compile(r"(?<!\w)recommended(?!\w)", re.I)

_MISSING = object()
_UNREADABLE = object()


# ---------------------------------------------------------------------------
# Findings
# ---------------------------------------------------------------------------


class _Findings(list):
    """The findings of one rule; `prefix` opens every message (the name of
    the folder file a finding is about, else nothing)."""

    def __init__(self, prefix=""):
        list.__init__(self)
        self.prefix = prefix
        self.seen = set()


def _flag(out, rule_id, line, message):
    message = out.prefix + message
    if (line, message) in out.seen:
        return
    out.seen.add((line, message))
    out.append(Finding(rule_id, line, message, SOURCES[rule_id]))


# ---------------------------------------------------------------------------
# Reading attributes, array elements and the parts of a page
# ---------------------------------------------------------------------------


class _Reader(object):
    """`reader(name)` -> `(value, line)` of a field of one component (its
    attribute) or of one object of an array. The value is `_MISSING` (line:
    the tag's or the element's line) or `_UNREADABLE` (not a literal)."""

    def __init__(self, comp=None, obj=None, line=None):
        self.comp = comp
        self.obj = obj
        self.line = line

    def __call__(self, name):
        if self.comp is not None:
            attr = self.comp.attrs.get(name)
            if attr is None:
                return _MISSING, self.comp.line
            if not attr.ok:
                return _UNREADABLE, attr.line
            return attr.value, attr.line
        if name not in self.obj:
            return _MISSING, self.line
        return self.obj[name], self.line

    def item_lines(self, name):
        """The line each element of an array attribute starts on."""
        if self.comp is not None:
            attr = self.comp.attrs.get(name)
            if attr is not None and attr.ok:
                return attr.item_lines
        return []


def _is_int(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and value.is_integer()


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_fields(out, rule_id, get, fields, what):
    """Check the fields of one block or one array element. `fields` are
    `(name, kind, limit, minimum, required)`: kind `str` (at most `limit`
    characters, none when `limit` is None; at least `minimum`), `bool`,
    `enum` (`limit` is the tuple of values), `int` (`limit` is `(low,
    high)`) or `num` (a number of at least `limit`)."""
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
            elif limit is not None and len(value) > limit:
                _flag(
                    out,
                    rule_id,
                    line,
                    "shorten `%s` to at most %d characters; it has %d." % (name, limit, len(value)),
                )
            elif len(value) < minimum:
                _flag(out, rule_id, line, "give `%s` at least %d character." % (name, minimum))
        elif kind == "bool":
            if not isinstance(value, bool):
                _flag(out, rule_id, line, "write `%s` as true or false." % name)
        elif kind == "enum":
            if not isinstance(value, str) or value not in limit:
                _flag(out, rule_id, line, "set `%s` to one of %s." % (name, ", ".join(limit)))
        elif kind == "int":
            low, high = limit
            if not _is_int(value) or value < low or value > high:
                _flag(out, rule_id, line, "set `%s` to an integer from %d to %d." % (name, low, high))
        elif kind == "num":
            if not _is_number(value) or value < limit:
                _flag(out, rule_id, line, "set `%s` to a number of at least %d." % (name, limit))


def _check_list(out, rule_id, get, name, maximum, what, minimum=0, required=True):
    """The list field `name`: required unless said otherwise, at least
    `minimum` and at most `maximum` items (the first one past the maximum is
    flagged). Returns the `(element, line)` pairs, empty when there are none."""
    value, line = get(name)
    if value is _UNREADABLE:
        return []
    if value is _MISSING:
        if required:
            _flag(out, rule_id, line, "add the required `%s` to this %s." % (name, what))
        return []
    if not isinstance(value, list):
        _flag(out, rule_id, line, "write `%s` as a list." % name)
        return []
    lines = get.item_lines(name)
    items = [(element, lines[i] if i < len(lines) else line) for i, element in enumerate(value)]
    if len(items) < minimum:
        _flag(out, rule_id, line, "give `%s` at least %d item." % (name, minimum))
    if len(items) > maximum:
        _flag(
            out,
            rule_id,
            items[maximum][1],
            "keep `%s` to at most %d items; this one is past the limit." % (name, maximum),
        )
    return items


def _objects(out, rule_id, items, name):
    """The `(object, line)` pairs of `items`; an element that is not an
    object is flagged."""
    for element, line in items:
        if isinstance(element, dict):
            yield element, line
        else:
            _flag(out, rule_id, line, "write each element of `%s` as an object." % name)


def _dict_items(comp, name):
    """The object elements of the list attribute `name` of `comp` as
    `(object, line)` pairs, nothing flagged; empty when it is not a list."""
    attr = comp.attrs.get(name)
    if attr is None or not attr.ok or not isinstance(attr.value, list):
        return []
    lines = attr.item_lines
    return [
        (element, lines[i] if i < len(lines) else attr.line)
        for i, element in enumerate(attr.value)
        if isinstance(element, dict)
    ]


def _nested_dicts(obj, name, line):
    """The object elements of the list `name` inside `obj`, all on `line`."""
    value = obj.get(name)
    if not isinstance(value, list):
        return []
    return [(element, line) for element in value if isinstance(element, dict)]


def _components(node):
    """Every component below `node`, depth first, in order."""
    found = []
    stack = [node]
    while stack:
        current = stack.pop()
        kids = [child for child in current.children if isinstance(child, mdx_page.Component)]
        found.extend(kids)
        stack.extend(reversed(kids))
    return found


def _children_named(comp, name):
    return [
        child
        for child in comp.children
        if isinstance(child, mdx_page.Component) and child.name == name
    ]


def _description(comp):
    """The markdown between the tags of `comp` as `(line, text)` pairs."""
    lines = []
    for child in comp.children:
        if isinstance(child, mdx_page.MarkdownRun):
            lines.extend(child.lines)
    return lines


def _filled(pairs):
    return [(number, text) for number, text in pairs if text.strip() != ""]


def _screens(page):
    return page.components_named("Screen")


def _folder_doc(page, name):
    """The parsed `name` of the page's folder, or None when the page is not
    a folder, the file is not there or it cannot be read."""
    cache = page.__dict__.setdefault("_blocks_b_docs", {})
    if name in cache:
        return cache[name]
    doc = None
    folder = page.folder
    if folder.active and name in folder.files:
        path = os.path.join(os.path.dirname(page.path), name)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                doc = mdx_page.parse_mdx(handle.read())
        except (OSError, UnicodeDecodeError):
            doc = None
    cache[name] = doc
    return doc


_NUMBER_PREFIX_RE = re.compile(r"^\d+(?:\.\d+)*\.?\s+")


def _heading_has_glyph(heading):
    """A heading opens with its glyph, before or after its number
    (`### 2.2 <glyph> After`, blocks/wireframe.md:23)."""
    if heading.glyph is not None:
        return True
    rest = _NUMBER_PREFIX_RE.sub("", heading.raw, count=1)
    return split_leading_glyph(rest)[0] is not None


def _line_above(page, line):
    """The number of the nearest non-blank line above `line`, or 0."""
    number = line - 1
    while number >= 1 and page.line(number).strip() == "":
        number -= 1
    return number


def _heading_directly_above(page, line):
    """The heading on the nearest non-blank line above `line`, or None."""
    above = _line_above(page, line)
    for heading in page.headings:
        if heading.line == above:
            return heading
    return None


def _opens_with_glyph_and_bold(text):
    glyph, rest = split_leading_glyph(text.strip())
    return glyph is not None and re.match(r"\*\*[^*]+\*\*", rest) is not None


def _word_re(word):
    return re.compile(r"(?<!\w)%s(?!\w)" % re.escape(word), re.I)


# ---------------------------------------------------------------------------
# R399-R403: mermaid
# ---------------------------------------------------------------------------


def _diagram_kind(source):
    for text in source.split("\n"):
        stripped = text.strip()
        if stripped == "" or stripped.startswith("%%"):
            continue
        if stripped.startswith("sequenceDiagram"):
            return "sequence"
        if stripped.startswith("flowchart") or stripped.startswith("graph"):
            return "flowchart"
        return "other"
    return "other"


def _mermaid_sources(page, kind=None):
    """`(source, line)` of every `<Mermaid>` whose `source` is a string,
    of the given diagram kind when one is asked for."""
    found = []
    for comp in page.components_named("Mermaid"):
        attr = comp.attrs.get("source")
        if attr is None or not attr.ok or not isinstance(attr.value, str):
            continue
        if kind is None or _diagram_kind(attr.value) == kind:
            found.append((attr.value, attr.line))
    return found


_ID_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _read_node_label(line, i, tokens):
    """The node label whose opening bracket is at `i`; returns the index to
    go on from."""
    n = len(line)
    j = i
    while j < n and j - i < 2 and line[j] in "[({":
        j += 1
    opener = line[i:j]
    k = j
    while k < n and line[k] == " ":
        k += 1
    if k < n and line[k] == '"':
        end = line.find('"', k + 1)
        if end < 0:
            tokens.append(("node", opener, line[k + 1 :], True))
            return n
        tokens.append(("node", opener, line[k + 1 : end], True))
        return end + 1
    end = k
    while end < n and line[end] not in "])}":
        end += 1
    tokens.append(("node", opener, line[k:end], False))
    return end


def _read_edge_label(line, k, tokens):
    """The edge label after the bar before `k`; returns the index to go on
    from."""
    n = len(line)
    while k < n and line[k] == " ":
        k += 1
    if k < n and line[k] == '"':
        end = line.find('"', k + 1)
        if end < 0:
            tokens.append(("edge", "", line[k + 1 :], True))
            return n
        bar = line.find("|", end + 1)
        tokens.append(("edge", "", line[k + 1 : end], True))
        return n if bar < 0 else bar + 1
    bar = line.find("|", k)
    tokens.append(("edge", "", line[k:] if bar < 0 else line[k:bar], False))
    return n if bar < 0 else bar + 1


def _flow_tokens(line):
    """The node and edge labels of one flowchart line, in order:
    `("node", opener, label, quoted)` and `("edge", "", label, quoted)`."""
    tokens = []
    n = len(line)
    i = 0
    while i < n:
        ch = line[i]
        if ch == '"':
            end = line.find('"', i + 1)
            i = n if end < 0 else end + 1
        elif ch == "|":
            i = _read_edge_label(line, i + 1, tokens)
        else:
            match = _ID_RE.match(line, i)
            if match is None:
                i += 1
                continue
            i = match.end()
            if i < n and line[i] in "[({":
                i = _read_node_label(line, i, tokens)
    return tokens


_SUBGRAPH_RE = re.compile(r"subgraph\b")
_SUBGRAPH_FORM_RE = re.compile(r'^subgraph\s+\S+\["(.+)"\]\s*$')


def _flow_lines(source):
    """The lines of a flowchart source worth reading: not blank, not a
    comment."""
    return [
        text
        for text in source.split("\n")
        if text.strip() != "" and not text.strip().startswith("%%")
    ]


def check_r399(page, ctx):
    out = _Findings()
    for comp in page.components_named("Mermaid"):
        if not comp.self_closing:
            _flag(out, "R399", comp.line, "write this <Mermaid> self-closing, `<Mermaid ... />`, with the diagram in `source`.")
        source = comp.attrs.get("source")
        if source is None:
            _flag(out, "R399", comp.line, "add the required `source` to this <Mermaid>.")
        elif source.ok:
            if source.kind != "expr" or not isinstance(source.value, str):
                _flag(out, "R399", source.line, "write `source` as a JSON string attribute, `source={\"...\"}`.")
            elif len(source.value) > MERMAID_SOURCE_CHARS:
                _flag(
                    out,
                    "R399",
                    source.line,
                    "shorten `source` to at most %d characters; it has %d."
                    % (MERMAID_SOURCE_CHARS, len(source.value)),
                )
        _check_fields(
            out,
            "R399",
            _Reader(comp=comp),
            [("caption", "str", MERMAID_CAPTION_CHARS, 0, False)],
            "<Mermaid>",
        )
    return out


def check_r400(page, ctx):
    out = _Findings()
    for source, line in _mermaid_sources(page, "flowchart"):
        for text in _flow_lines(source):
            if _SUBGRAPH_RE.match(text.strip()):
                continue
            for kind, opener, label, quoted in _flow_tokens(text):
                if kind != "node":
                    continue
                if not quoted:
                    _flag(
                        out,
                        "R400",
                        line,
                        "quote the node label `%s%s%s` and open it with a glyph, `A[\"<glyph> <name>\"]`."
                        % (opener, label.strip(), _closer(opener)),
                    )
                elif split_leading_glyph(label)[0] is None:
                    _flag(
                        out,
                        "R400",
                        line,
                        "open the node label \"%s\" with a glyph." % label.strip(),
                    )
    return out


def _closer(opener):
    return "".join({"[": "]", "(": ")", "{": "}"}[ch] for ch in reversed(opener))


def check_r401(page, ctx):
    out = _Findings()
    for source, line in _mermaid_sources(page, "flowchart"):
        for text in _flow_lines(source):
            stripped = text.strip()
            if _SUBGRAPH_RE.match(stripped):
                form = _SUBGRAPH_FORM_RE.match(stripped)
                if form is None:
                    _flag(
                        out,
                        "R401",
                        line,
                        "write the subgraph as `subgraph G[\"<glyph> <group>\"]`: `%s`." % stripped,
                    )
                elif split_leading_glyph(form.group(1))[0] is None:
                    _flag(out, "R401", line, "open the subgraph label \"%s\" with a glyph." % form.group(1))
                continue
            for kind, opener, label, quoted in _flow_tokens(text):
                if kind == "edge" and not quoted and label.strip() != "":
                    _flag(
                        out,
                        "R401",
                        line,
                        "quote the edge label `|%s|`: `-->|\"<label>\"|`." % label.strip(),
                    )
                elif kind == "node" and opener == "{" and quoted and not label.rstrip().endswith("?"):
                    _flag(
                        out,
                        "R401",
                        line,
                        "end the question in the diamond \"%s\" with a question mark." % label.strip(),
                    )
    return out


_QUOTED_RE = re.compile(r'"([^"\n]*)"')
_BREAK_RE = re.compile(r"<br\s*/?>", re.I)


def check_r402(page, ctx):
    out = _Findings()
    for source, line in _mermaid_sources(page):
        for text in source.split("\n"):
            for match in _QUOTED_RE.finditer(text):
                label = match.group(1)
                bare = _BREAK_RE.sub("", label)
                if "<" in bare or ">" in bare:
                    _flag(
                        out,
                        "R402",
                        line,
                        "write a literal `<` or `>` in the label \"%s\" as `&lt;` or `&gt;`." % label,
                    )
    return out


_PARTICIPANT_RE = re.compile(r"^\s*(?:actor|participant)\s+(\S+)(?:\s+as\s+(.*))?$")


def check_r403(page, ctx):
    out = _Findings()
    for source, line in _mermaid_sources(page, "sequence"):
        texts = source.split("\n")
        header = 0
        while header < len(texts) and (
            texts[header].strip() == "" or texts[header].strip().startswith("%%")
        ):
            header += 1
        following = texts[header + 1].split() if header + 1 < len(texts) else []
        if following[:1] != ["autonumber"]:
            _flag(out, "R403", line, "put `autonumber` on the line after `sequenceDiagram`.")
        for text in texts:
            match = _PARTICIPANT_RE.match(text)
            if match is None:
                continue
            alias = match.group(2)
            if alias is None or split_leading_glyph(alias.strip())[0] is None:
                _flag(
                    out,
                    "R403",
                    line,
                    "open the name of `%s` with a glyph: `%s as <glyph> <name>`."
                    % (text.strip(), text.strip().split()[0] + " " + match.group(1)),
                )
    return out


# ---------------------------------------------------------------------------
# R405, R406: file tree
# ---------------------------------------------------------------------------

_FILE_ENTRY_FIELDS = [
    ("path", "str", FILE_PATH_CHARS, 1, True),
    ("change", "enum", CHANGE_WORDS, 0, False),
    ("note", "str", FILE_NOTE_CHARS, 0, False),
    ("snippet", "str", FILE_SNIPPET_CHARS, 0, False),
    ("language", "str", FILE_LANGUAGE_CHARS, 0, False),
]


def check_r405(page, ctx):
    out = _Findings()
    for comp in page.components_named("FileTree"):
        get = _Reader(comp=comp)
        _check_fields(out, "R405", get, [("dataTitle", "str", FILE_TITLE_CHARS, 0, False)], "<FileTree>")
        items = _check_list(out, "R405", get, "entries", FILE_ENTRIES, "<FileTree>", minimum=1)
        for entry, line in _objects(out, "R405", items, "entries"):
            _check_fields(out, "R405", _Reader(obj=entry, line=line), _FILE_ENTRY_FIELDS, "entry")
            path = entry.get("path")
            if isinstance(path, str) and "\\" in path:
                _flag(out, "R405", line, "write the `path` with `/` between its parts, never a backslash.")
    return out


def check_r406(page, ctx):
    out = _Findings()
    for comp in page.components_named("FileTree"):
        title = comp.attrs.get("dataTitle")
        if title is not None:
            _flag(out, "R406", title.line, "leave `dataTitle` out; the heading above the block names it.")
        for entry, line in _dict_items(comp, "entries"):
            note = entry.get("note")
            if not isinstance(note, str):
                continue
            if split_leading_glyph(note)[0] is None:
                _flag(out, "R406", line, "open the note with its glyph: `<glyph> <note>`.")
            elif "**" in note:
                _flag(out, "R406", line, "write the note as plain text after its glyph, with no bold lead-in.")
            word = _CHANGE_RE.search(note)
            if word is not None:
                _flag(
                    out,
                    "R406",
                    line,
                    "take the word `%s` out of the note; the entry's `change` says it." % word.group(0),
                )
    return out


# ---------------------------------------------------------------------------
# R408, R409: data model
# ---------------------------------------------------------------------------

_ENTITY_FIELDS = [
    ("id", "str", MODEL_ID_CHARS, 1, True),
    ("name", "str", MODEL_NAME_CHARS, 1, True),
    ("note", "str", MODEL_NOTE_CHARS, 0, False),
    ("change", "enum", CHANGE_WORDS, 0, False),
]
_MODEL_FIELD_FIELDS = [
    ("name", "str", MODEL_NAME_CHARS, 1, True),
    ("type", "str", MODEL_TYPE_CHARS, 0, False),
    ("pk", "bool", None, 0, False),
    ("nullable", "bool", None, 0, False),
    ("fk", "str", MODEL_FK_CHARS, 0, False),
    ("default", "str", MODEL_DEFAULT_CHARS, 0, False),
    ("note", "str", MODEL_NOTE_CHARS, 0, False),
    ("change", "enum", CHANGE_WORDS, 0, False),
    ("was", "str", MODEL_WAS_CHARS, 0, False),
]
_RELATION_FIELDS = [
    ("kind", "enum", MODEL_RELATION_KINDS, 0, False),
    ("label", "str", MODEL_RELATION_LABEL_CHARS, 0, False),
]
_FK_RE = re.compile(r"[^.\s]+\.\S+")


def check_r408(page, ctx):
    out = _Findings()
    for comp in page.components_named("DataModel"):
        get = _Reader(comp=comp)
        entities = _check_list(
            out, "R408", get, "entities", MODEL_ENTITIES, "<DataModel>", minimum=1
        )
        ids = set()
        for entity, line in _objects(out, "R408", entities, "entities"):
            eget = _Reader(obj=entity, line=line)
            _check_fields(out, "R408", eget, _ENTITY_FIELDS, "entity")
            if isinstance(entity.get("id"), str):
                ids.add(entity["id"])
            fields = _check_list(out, "R408", eget, "fields", MODEL_FIELDS, "entity")
            for field, fline in _objects(out, "R408", fields, "fields"):
                _check_fields(out, "R408", _Reader(obj=field, line=fline), _MODEL_FIELD_FIELDS, "field")
                fk = field.get("fk")
                if isinstance(fk, str) and _FK_RE.fullmatch(fk) is None:
                    _flag(out, "R408", fline, "write `fk` as `<entity>.<field>`: `%s`." % fk)
        known = isinstance(get("entities")[0], list)
        relations = _check_list(out, "R408", get, "relations", MODEL_RELATIONS, "<DataModel>", required=False)
        for relation, line in _objects(out, "R408", relations, "relations"):
            rget = _Reader(obj=relation, line=line)
            _check_fields(out, "R408", rget, _RELATION_FIELDS, "relation")
            for end in ("from", "to"):
                value, _line = rget(end)
                if value is _MISSING:
                    _flag(out, "R408", line, "add the required `%s` to this relation." % end)
                elif not isinstance(value, str):
                    _flag(out, "R408", line, "write `%s` as the id of an entity." % end)
                elif known and value not in ids:
                    _flag(out, "R408", line, "point `%s` at the id of an entity of this model, not `%s`." % (end, value))
    return out


def _repeated_in_note(entry):
    """What the note of `entry` repeats of its own `change` and `was`, as
    a list of words."""
    note = entry.get("note")
    if not isinstance(note, str):
        return []
    found = []
    change = entry.get("change")
    if isinstance(change, str) and change != "" and _word_re(change).search(note):
        found.append(change)
    was = entry.get("was")
    if isinstance(was, str) and was.strip() != "" and _word_re(was.strip()).search(note):
        found.append(was.strip())
    return found


def check_r409(page, ctx):
    out = _Findings()
    for comp in page.components_named("DataModel"):
        pairs = []
        for entity, line in _dict_items(comp, "entities"):
            pairs.append((entity, line))
            pairs.extend(_nested_dicts(entity, "fields", line))
        for entry, line in pairs:
            for word in _repeated_in_note(entry):
                _flag(
                    out,
                    "R409",
                    line,
                    "take `%s` out of the note; the entry's `change` and `was` say it." % word,
                )
    return out


# ---------------------------------------------------------------------------
# R411, R412: API endpoint
# ---------------------------------------------------------------------------

_ENDPOINT_FIELDS = [
    ("method", "enum", ENDPOINT_METHODS, 0, True),
    ("path", "str", ENDPOINT_PATH_CHARS, 1, True),
    ("dataSummary", "str", ENDPOINT_SUMMARY_CHARS, 0, False),
    ("auth", "str", ENDPOINT_AUTH_CHARS, 0, False),
    ("deprecated", "bool", None, 0, False),
    ("change", "enum", CHANGE_WORDS, 0, False),
]
_PARAM_FIELDS = [
    ("name", "str", PARAM_NAME_CHARS, 1, True),
    ("in", "enum", PARAM_LOCATIONS, 0, True),
    ("type", "str", PARAM_TYPE_CHARS, 0, False),
    ("required", "bool", None, 0, False),
    ("description", "str", PARAM_DESCRIPTION_CHARS, 0, False),
    ("change", "enum", CHANGE_WORDS, 0, False),
    ("was", "str", PARAM_WAS_CHARS, 0, False),
]
_REQUEST_FIELDS = [
    ("contentType", "str", REQUEST_TYPE_CHARS, 0, False),
    ("example", "str", EXAMPLE_CHARS, 0, False),
]
_RESPONSE_FIELDS = [
    ("status", "str", RESPONSE_STATUS_CHARS, 1, True),
    ("description", "str", RESPONSE_DESCRIPTION_CHARS, 0, False),
    ("example", "str", EXAMPLE_CHARS, 0, False),
    ("change", "enum", CHANGE_WORDS, 0, False),
]


def check_r411(page, ctx):
    out = _Findings()
    for comp in page.components_named("Endpoint"):
        get = _Reader(comp=comp)
        _check_fields(out, "R411", get, _ENDPOINT_FIELDS, "<Endpoint>")
        params = _check_list(out, "R411", get, "params", ENDPOINT_PARAMS, "<Endpoint>", required=False)
        for param, line in _objects(out, "R411", params, "params"):
            _check_fields(out, "R411", _Reader(obj=param, line=line), _PARAM_FIELDS, "param")
        request, line = get("request")
        if request is not _MISSING and request is not _UNREADABLE:
            if isinstance(request, dict):
                _check_fields(out, "R411", _Reader(obj=request, line=line), _REQUEST_FIELDS, "request")
            else:
                _flag(out, "R411", line, "write `request` as an object.")
        responses = _check_list(out, "R411", get, "responses", ENDPOINT_RESPONSES, "<Endpoint>", required=False)
        for response, rline in _objects(out, "R411", responses, "responses"):
            _check_fields(out, "R411", _Reader(obj=response, line=rline), _RESPONSE_FIELDS, "response")
        filled = _filled(_description(comp))
        if filled:
            first, last = filled[0][0], filled[-1][0]
            text = "\n".join(t for number, t in _description(comp) if first <= number <= last)
            if len(text) > ENDPOINT_DESCRIPTION_CHARS:
                _flag(
                    out,
                    "R411",
                    first,
                    "shorten the description to at most %d characters; it has %d."
                    % (ENDPOINT_DESCRIPTION_CHARS, len(text)),
                )
    return out


def check_r412(page, ctx):
    out = _Findings()
    for comp in page.components_named("Endpoint"):
        filled = _filled(_description(comp))
        if filled:
            number, text = filled[0]
            if not _opens_with_glyph_and_bold(text):
                _flag(out, "R412", number, "open the description with its glyph and a bold lead-in: `<glyph> **<lead-in>** ...`.")
            for number, text in filled:
                word = _CHANGE_RE.search(text)
                if word is not None:
                    _flag(
                        out,
                        "R412",
                        number,
                        "take the word `%s` out of the description; `change` and `was` say it." % word.group(0),
                    )
        for param, line in _dict_items(comp, "params"):
            description = param.get("description")
            word = _CHANGE_RE.search(description) if isinstance(description, str) else None
            if word is not None:
                _flag(
                    out,
                    "R412",
                    line,
                    "take the word `%s` out of the param description; `change` and `was` say it." % word.group(0),
                )
    return out


# ---------------------------------------------------------------------------
# R413, R416: OpenAPI spec and JSON explorer
# ---------------------------------------------------------------------------

_OPENAPI_3_RE = re.compile(r"3\.\d")


def _parse_json(text):
    """`(document, None)` or `(None, why)`."""
    try:
        return json.loads(text), None
    except (ValueError, RecursionError):
        return None, "write it as one JSON document (JSON, not YAML)"


def _openapi_problem(text):
    document, why = _parse_json(text)
    if why is not None:
        return "write `spec` as a JSON document (JSON, not YAML)."
    if not isinstance(document, dict):
        return "write `spec` as a JSON object holding an OpenAPI 3 or Swagger 2 document."
    openapi = document.get("openapi")
    if isinstance(openapi, str) and _OPENAPI_3_RE.match(openapi):
        return None
    if document.get("swagger") == "2.0":
        return None
    return "give `spec` an `openapi` key of 3.x or a `swagger` key of 2.0."


def check_r413(page, ctx):
    out = _Findings()
    for comp in page.components_named("OpenApi"):
        get = _Reader(comp=comp)
        _check_fields(out, "R413", get, [("dataTitle", "str", OPENAPI_TITLE_CHARS, 0, False)], "<OpenApi>")
        value, line = get("spec")
        if value is _UNREADABLE:
            continue
        if value is _MISSING:
            _flag(out, "R413", line, "add the required `spec` to this <OpenApi>.")
        elif not isinstance(value, str):
            _flag(out, "R413", line, "write `spec` as a JSON string, the whole document in one string.")
        else:
            if len(value) > OPENAPI_SPEC_CHARS:
                _flag(
                    out,
                    "R413",
                    line,
                    "shorten `spec` to at most %d characters; it has %d." % (OPENAPI_SPEC_CHARS, len(value)),
                )
            problem = _openapi_problem(value)
            if problem is not None:
                _flag(out, "R413", line, problem)
    return out


def check_r416(page, ctx):
    out = _Findings()
    for comp in page.components_named("Json"):
        get = _Reader(comp=comp)
        _check_fields(
            out,
            "R416",
            get,
            [
                ("dataTitle", "str", JSON_TITLE_CHARS, 0, False),
                ("collapsedDepth", "int", (JSON_DEPTH_MIN, JSON_DEPTH_MAX), 0, False),
            ],
            "<Json>",
        )
        value, line = get("json")
        if value is _UNREADABLE:
            continue
        if value is _MISSING:
            _flag(out, "R416", line, "add the required `json` to this <Json>.")
        elif not isinstance(value, str):
            _flag(out, "R416", line, "write `json` as a string, the payload as JSON text.")
        else:
            if len(value) > JSON_CHARS:
                _flag(
                    out,
                    "R416",
                    line,
                    "shorten `json` to at most %d characters; it has %d." % (JSON_CHARS, len(value)),
                )
            if _parse_json(value)[1] is not None:
                _flag(out, "R416", line, "write `json` as JSON text that parses.")
    return out


# ---------------------------------------------------------------------------
# R418-R424: wireframe
# ---------------------------------------------------------------------------

_SCREEN_FIELDS = [
    ("surface", "enum", SURFACES, 0, True),
    ("caption", "str", WIREFRAME_CAPTION_CHARS, 0, False),
    ("frame", "enum", FRAMES, 0, False),
    ("renderMode", "enum", RENDER_MODES, 0, False),
    ("skeleton", "bool", None, 0, False),
]


def check_r418(page, ctx):
    out = _Findings()
    for comp in _screens(page):
        get = _Reader(comp=comp)
        _check_fields(out, "R418", get, _SCREEN_FIELDS, "<Screen>")
        for name, limit in (("html", WIREFRAME_HTML_CHARS), ("css", WIREFRAME_CSS_CHARS)):
            value, line = get(name)
            if isinstance(value, str) and len(value) > limit:
                _flag(
                    out,
                    "R418",
                    line,
                    "shorten `%s` to at most %d characters; it has %d." % (name, limit, len(value)),
                )
        _check_list(out, "R418", get, "screen", SCREEN_KIT_ITEMS, "<Screen>", required=False)
    return out


# blocks/wireframe.md:5: the tags a fragment holds none of, and the kit tree that is not written
_FORBIDDEN_TAG_RE = re.compile(r"<\s*(html|head|body|script|style)\b", re.I)
_STYLE_ATTR_RE = re.compile(r"""\bstyle\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)
_DECLARATION_RE = re.compile(r"(?<![A-Za-z-])([A-Za-z-]+)\s*:\s*([^;{}]*)")
_HEX_COLOUR_RE = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
_FUNCTION_COLOUR_RE = re.compile(r"\b(?:rgba?|hsla?)\s*\(", re.I)
_VARIABLE_RE = re.compile(r"var\(\s*--([A-Za-z0-9_-]+)")


def _colour_in(css):
    """The first colour written other than through a `--wf-*` token in the
    declarations of `css`, or None (blocks/wireframe.md:5)."""
    for _prop, value in _DECLARATION_RE.findall(css):
        hexed = _HEX_COLOUR_RE.search(value)
        if hexed:
            return hexed.group(0)
        function = _FUNCTION_COLOUR_RE.search(value)
        if function:
            return function.group(0)
        for match in _VARIABLE_RE.finditer(value):
            if not match.group(1).startswith("wf-"):
                return "var(--%s)" % match.group(1)
    return None


def _screen_defects(comp):
    """`(line, message)` of what a screen holds against blocks/wireframe.md:5: a kit
    tree, no `html`, a forbidden tag or colour, kit components inside."""
    found = []
    kit = comp.attrs.get("screen")
    if kit is not None:
        found.append((kit.line, "write the screen as `html`, a semantic HTML fragment, never as the kit tree in `screen`."))
    html = comp.attrs.get("html")
    if html is None:
        found.append((comp.line, "add `html`, a semantic HTML fragment, to this <Screen>."))
    elif html.ok and isinstance(html.value, str):
        tag = _FORBIDDEN_TAG_RE.search(html.value)
        if tag:
            found.append((html.line, "take the <%s> tag out of `html`; the fragment holds no <html>, <head>, <body>, <script> or <style> tag." % tag.group(1).lower()))
        for style in _STYLE_ATTR_RE.finditer(html.value):
            colour = _colour_in(style.group(1) if style.group(1) is not None else style.group(2))
            if colour:
                found.append((html.line, "colour `html` only through `--wf-*` tokens, not `%s`." % colour))
    css = comp.attrs.get("css")
    if css is not None and css.ok and isinstance(css.value, str):
        colour = _colour_in(css.value)
        if colour:
            found.append((css.line, "colour `css` only through `--wf-*` tokens, not `%s`." % colour))
    for kit_comp in _components(comp):
        found.append((kit_comp.line, "take the kit component <%s> out of the <Screen>; write `html` instead." % kit_comp.name))
    return found


def check_r419(page, ctx):
    out = _Findings()
    for comp in _screens(page):
        for line, message in _screen_defects(comp):
            _flag(out, "R419", line, message)
    return out


def _declarations(css):
    return [(prop.lower(), value.strip().lower()) for prop, value in _DECLARATION_RE.findall(css)]


def _auto_margin(prop, value):
    tokens = value.replace("!important", "").split()
    if prop == "margin-inline":
        return len(tokens) > 0 and all(token == "auto" for token in tokens)
    if prop == "margin":
        if len(tokens) == 1:
            return tokens[0] == "auto"
        if len(tokens) in (2, 3):
            return tokens[1] == "auto"
        if len(tokens) == 4:
            return tokens[1] == "auto" and tokens[3] == "auto"
    return False


def _page_like_problems(css):
    """What a page-like screen's css lacks (blocks/wireframe.md:6): padding, and a
    wrapper with a max-width that centres."""
    problems = []
    if not any(prop == "padding" or prop.startswith("padding-") for prop, _value in _declarations(css)):
        problems.append("give the outer element padding")
    centred = False
    for block in re.findall(r"\{([^{}]*)\}", css):
        rules = _declarations(block)
        if any(prop == "max-width" for prop, _value in rules) and any(
            _auto_margin(prop, value) for prop, value in rules
        ):
            centred = True
    if not centred:
        problems.append("centre the content in a wrapper with a `max-width` and `margin-inline: auto`")
    return problems


def check_r420(page, ctx):
    out = _Findings()
    for comp in _screens(page):
        if comp.value("surface") not in PAGE_LIKE_SURFACES:
            continue
        css = comp.attrs.get("css")
        if css is None:
            _flag(
                out,
                "R420",
                comp.line,
                "add `css` to this page-like screen: padding on the outer element and a centred wrapper.",
            )
        elif css.ok and isinstance(css.value, str):
            problems = _page_like_problems(css.value)
            if problems:
                _flag(out, "R420", css.line, "in a page-like screen, %s." % ", and ".join(problems))
    return out


def check_r421(page, ctx):
    out = _Findings()
    for comp in _screens(page):
        frame = comp.attrs.get("frame")
        if frame is not None:
            _flag(out, "R421", frame.line, "leave `frame` unset; a plan and a recap already draw a wireframe framed.")
    return out


_TAG_RE = re.compile(r"<[^<>]*>")


def check_r422(page, ctx):
    out = _Findings()
    words = set()
    for lang in ("en", "hu"):
        words.add(labels.heading("before", lang).lower())
        words.add(labels.heading("after", lang).lower())
    for comp in _screens(page):
        html = comp.attrs.get("html")
        if html is None or not html.ok or not isinstance(html.value, str):
            continue
        for text in _TAG_RE.split(html.value):
            if text.strip().lower() in words:
                _flag(
                    out,
                    "R422",
                    html.line,
                    "take the label \"%s\" out of the screen; the label is the `###` heading above the block." % text.strip(),
                )
    for block in page.components_named("WireframeBlock"):
        heading = _heading_directly_above(page, block.line)
        if heading is None or heading.level != 3:
            _flag(
                out,
                "R422",
                block.line,
                "put this <WireframeBlock> directly under a `###` heading that labels it.",
            )
    return out


def check_r423(page, ctx):
    out = _Findings()
    if not page.folder.active:
        return out
    for block in page.components_named("WireframeBlock"):
        screens = _children_named(block, "Screen")
        if not screens:
            _flag(out, "R423", block.line, "put exactly one <Screen ... /> inside this <WireframeBlock>.")
        elif len(screens) > 1:
            _flag(out, "R423", screens[1].line, "keep one <Screen> in a <WireframeBlock>; give each screen its own block.")
        for screen in screens:
            for name in ("html", "css"):
                attr = screen.attrs.get(name)
                if attr is not None and attr.ok and (attr.kind != "expr" or not isinstance(attr.value, str)):
                    _flag(
                        out,
                        "R423",
                        attr.line,
                        "write `%s` as a JSON string attribute, `%s={\"...\"}`." % (name, name),
                    )
    return out


def check_r424(page, ctx):
    out = _Findings()
    for block in page.components_named("WireframeBlock"):
        above = [h for h in page.headings if h.line < block.line]
        if not above:
            continue
        heading = max(above, key=lambda h: h.line)
        if heading.level == 3 and not _heading_has_glyph(heading):
            _flag(
                out,
                "R424",
                heading.line,
                "open the heading of this wireframe with a glyph, `### 2.2 <glyph> After`.",
            )
    return out


# ---------------------------------------------------------------------------
# R426, R427: question form
# ---------------------------------------------------------------------------

_QUESTION_FIELDS = [
    ("id", "str", QUESTION_ID_CHARS, 1, True),
    ("title", "str", QUESTION_TITLE_CHARS, 1, True),
    ("mode", "enum", QUESTION_MODES, 0, True),
    ("subtitle", "str", QUESTION_SUBTITLE_CHARS, 0, False),
    ("allowOther", "bool", None, 0, False),
    ("required", "bool", None, 0, False),
    ("placeholder", "str", QUESTION_PLACEHOLDER_CHARS, 0, False),
]
_OPTION_FIELDS = [
    ("id", "str", OPTION_ID_CHARS, 1, True),
    ("label", "str", OPTION_LABEL_CHARS, 1, True),
    ("detail", "str", OPTION_DETAIL_CHARS, 0, False),
    ("recommended", "bool", None, 0, False),
]


def check_r426(page, ctx):
    out = _Findings()
    for comp in page.components_named("QuestionForm"):
        get = _Reader(comp=comp)
        _check_fields(out, "R426", get, [("submitLabel", "str", SUBMIT_LABEL_CHARS, 0, False)], "<QuestionForm>")
        items = _check_list(out, "R426", get, "questions", QUESTIONS, "<QuestionForm>", minimum=1)
        for question, line in _objects(out, "R426", items, "questions"):
            qget = _Reader(obj=question, line=line)
            _check_fields(out, "R426", qget, _QUESTION_FIELDS, "question")
            options = _check_list(out, "R426", qget, "options", QUESTION_OPTIONS, "question", required=False)
            for option, oline in _objects(out, "R426", options, "options"):
                _check_fields(out, "R426", _Reader(obj=option, line=oline), _OPTION_FIELDS, "option")
    return out


def _plain_text_problem(name, value):
    if "**" in value or "`" in value:
        return "write `%s` as plain text: no `**` and no backtick." % name
    return None


def check_r427(page, ctx):
    out = _Findings()
    for comp in page.components_named("QuestionForm"):
        for question, line in _dict_items(comp, "questions"):
            for name in ("title", "subtitle", "placeholder"):
                value = question.get(name)
                problem = _plain_text_problem(name, value) if isinstance(value, str) else None
                if problem is not None:
                    _flag(out, "R427", line, problem)
            subtitle = question.get("subtitle")
            if isinstance(subtitle, str) and "\n" in subtitle:
                _flag(out, "R427", line, "keep `subtitle` to the one line of context the question needs.")
            for option, _oline in _nested_dicts(question, "options", line):
                for name in ("label", "detail"):
                    value = option.get(name)
                    problem = _plain_text_problem(name, value) if isinstance(value, str) else None
                    if problem is not None:
                        _flag(out, "R427", line, problem)
                label = option.get("label")
                if isinstance(label, str) and _RECOMMENDED_RE.search(label):
                    _flag(
                        out,
                        "R427",
                        line,
                        "take the word `recommended` out of the label; write `recommended: true` on the option.",
                    )
    return out


# ---------------------------------------------------------------------------
# R429-R434: canvas
# ---------------------------------------------------------------------------


def check_r429(page, ctx):
    out = _Findings()
    if not page.folder.active:
        return out
    for comp in page.components:
        if comp.name in CANVAS_TAGS:
            _flag(
                out,
                "R429",
                comp.line,
                "move this <%s> to `canvas.mdx`; the canvas is not a block of `plan.mdx`." % comp.name,
            )
    return out


_ARTBOARD_FIELDS = [
    ("id", "str", ARTBOARD_ID_CHARS, 1, True),
    ("label", "str", ARTBOARD_LABEL_CHARS, 0, False),
    ("surface", "enum", SURFACES, 0, False),
    ("height", "num", ARTBOARD_HEIGHT_MIN, 0, False),
]
_CONNECTOR_FIELDS = [
    ("from", "str", None, 1, True),
    ("to", "str", None, 1, True),
    ("label", "str", CONNECTOR_LABEL_CHARS, 0, False),
]
_ANNOTATION_FIELDS = [
    ("id", "str", None, 1, True),
    ("text", "str", ANNOTATION_TEXT_CHARS, 1, True),
    ("title", "str", ANNOTATION_TITLE_CHARS, 0, False),
]


def _canvas_components(page):
    doc = _folder_doc(page, "canvas.mdx")
    return [] if doc is None else doc.components


def check_r430(page, ctx):
    out = _Findings("canvas.mdx: ")
    for comp in _canvas_components(page):
        get = _Reader(comp=comp)
        if comp.name == "DesignBoard":
            _check_fields(out, "R430", get, [("title", "str", BOARD_TITLE_CHARS, 0, False)], "<DesignBoard>")
            _check_list(out, "R430", get, "sections", BOARD_SECTIONS, "<DesignBoard>", required=False)
            for name, limit in (("Artboard", ARTBOARDS), ("Connector", CONNECTORS), ("Annotation", ANNOTATIONS)):
                kids = _children_named(comp, name)
                if len(kids) > limit:
                    _flag(
                        out,
                        "R430",
                        kids[limit].line,
                        "keep a <DesignBoard> to at most %d <%s> components; this one is past the limit." % (limit, name),
                    )
        elif comp.name == "Artboard":
            _check_fields(out, "R430", get, _ARTBOARD_FIELDS, "<Artboard>")
            label = comp.value("label")
            if isinstance(label, str) and label != "":
                if not _children_named(comp, "Screen") and comp.attrs.get("blockId") is None:
                    _flag(
                        out,
                        "R430",
                        comp.line,
                        "give this labelled <Artboard> a <Screen> or a `blockId`; a frame with a label and neither is rejected.",
                    )
        elif comp.name == "Connector":
            _check_fields(out, "R430", get, _CONNECTOR_FIELDS, "<Connector>")
        elif comp.name == "Annotation":
            _check_fields(out, "R430", get, _ANNOTATION_FIELDS, "<Annotation>")
    return out


def check_r431(page, ctx):
    out = _Findings("canvas.mdx: ")
    for comp in _canvas_components(page):
        if comp.name != "Screen":
            continue
        for line, message in _screen_defects(comp):
            _flag(out, "R431", line, message)
    return out


def check_r433(page, ctx):
    out = _Findings("canvas.mdx: ")
    for comp in _canvas_components(page):
        if comp.name != "Annotation":
            continue
        _check_fields(
            out,
            "R433",
            _Reader(comp=comp),
            [("targetId", "str", None, 1, True), ("placement", "str", None, 1, True)],
            "<Annotation>",
        )
        for name in ("type", "x", "y"):
            attr = comp.attrs.get(name)
            if attr is not None:
                _flag(out, "R433", attr.line, "leave `%s` out of an annotation; place it with `targetId` and `placement`." % name)
    return out


def check_r434(page, ctx):
    out = _Findings("canvas.mdx: ")
    for comp in _canvas_components(page):
        if comp.name != "Artboard":
            continue
        label = comp.attrs.get("label")
        if label is not None and label.ok and isinstance(label.value, str):
            if split_leading_glyph(label.value)[0] is None:
                _flag(out, "R434", label.line, "open the artboard label with its screen's glyph.")
    return out


# ---------------------------------------------------------------------------
# R436, R437: custom HTML
# ---------------------------------------------------------------------------

_HTML_BLOCK_TAG_RE = re.compile(r"<\s*(html|head|body|script|style|iframe|form)\b", re.I)
_HTML_TAG_RE = re.compile(r"<[^<>]*>")
_HANDLER_RE = re.compile(r"\s(on[A-Za-z]+)\s*=", re.I)


def check_r436(page, ctx):
    out = _Findings()
    for comp in page.components_named("HtmlBlock"):
        get = _Reader(comp=comp)
        _check_fields(
            out,
            "R436",
            get,
            [
                ("html", "str", HTML_BLOCK_HTML_CHARS, 0, True),
                ("css", "str", HTML_BLOCK_CSS_CHARS, 0, False),
                ("caption", "str", HTML_BLOCK_CAPTION_CHARS, 0, False),
            ],
            "<HtmlBlock>",
        )
        for attr in comp.attr_list:
            if attr.name not in HTML_BLOCK_ATTRS:
                _flag(
                    out,
                    "R436",
                    attr.line,
                    "leave `%s` out of an <HtmlBlock>; it takes `html`, `css` and `caption` only." % attr.name,
                )
        html = comp.attrs.get("html")
        if html is not None and html.ok and isinstance(html.value, str):
            tag = _HTML_BLOCK_TAG_RE.search(html.value)
            if tag:
                _flag(out, "R436", html.line, "take the <%s> tag out of `html`." % tag.group(1).lower())
            for element in _HTML_TAG_RE.findall(html.value):
                handler = _HANDLER_RE.search(element)
                if handler:
                    _flag(out, "R436", html.line, "take the `%s` handler attribute out of `html`." % handler.group(1))
    return out


def check_r437(page, ctx):
    out = _Findings()
    for comp in page.components_named("HtmlBlock"):
        heading = _heading_directly_above(page, comp.line)
        if heading is None or heading.level != 3:
            _flag(
                out,
                "R437",
                comp.line,
                "put this <HtmlBlock> directly under a `###` heading that names what the fragment is.",
            )
    return out


# ---------------------------------------------------------------------------
# R439, R440: image
# ---------------------------------------------------------------------------

_IMAGE_FIELDS = [
    ("alt", "str", IMAGE_ALT_CHARS, 1, True),
    ("url", "str", IMAGE_URL_CHARS, 0, False),
    ("caption", "str", IMAGE_CAPTION_CHARS, 0, False),
    ("fit", "enum", IMAGE_FITS, 0, False),
]


def check_r439(page, ctx):
    out = _Findings()
    for comp in page.components_named("Image"):
        get = _Reader(comp=comp)
        _check_fields(out, "R439", get, _IMAGE_FIELDS, "<Image>")
        asset = comp.attrs.get("assetId")
        if asset is not None:
            _flag(out, "R439", asset.line, "leave `assetId` out; name the image through `url`.")
        url, line = get("url")
        if url is _MISSING:
            _flag(out, "R439", line, "add `url` to this <Image>; `assetId` is not written.")
        elif isinstance(url, str) and page.folder.active:
            if not url.startswith(IMAGE_FOLDER) or url == IMAGE_FOLDER:
                _flag(
                    out,
                    "R439",
                    line,
                    "in a folder, put the image file in `%s` and write `url` as `%s<file>`, not `%s`."
                    % (IMAGE_FOLDER, IMAGE_FOLDER, url),
                )
            elif url not in page.folder.files:
                _flag(out, "R439", line, "add the file `%s` to the folder, or point `url` at a file it holds." % url)
    return out


def check_r440(page, ctx):
    out = _Findings()
    for comp in page.components_named("Image"):
        above = _line_above(page, comp.line)
        if above < 1 or split_leading_glyph(page.line(above).strip())[0] is None:
            _flag(
                out,
                "R440",
                comp.line,
                "add a glyph-led line above this image saying what to look at.",
            )
    return out


# ---------------------------------------------------------------------------
# R441, R442, R443: blocks to write none of
# ---------------------------------------------------------------------------


def check_r441(page, ctx):
    out = _Findings()
    for comp in page.components_named(IMPLEMENTATION_MAP_TAG):
        _flag(out, "R441", comp.line, "write a <FileTree> instead of this <%s>." % comp.name)
    return out


def check_r442(page, ctx):
    out = _Findings()
    for comp in page.components:
        if comp.name == LEGACY_WIREFRAME_TAG:
            _flag(out, "R442", comp.line, "write a wireframe with `html` instead of this <%s>." % comp.name)
        regions = comp.attrs.get("regions")
        if regions is not None:
            _flag(out, "R442", regions.line, "leave `regions` out; write the screen as `html`.")
    return out


def check_r443(page, ctx):
    out = _Findings()
    for comp in page.components_named(VISUAL_QUESTIONS_TAG):
        _flag(out, "R443", comp.line, "write the questions in the one <QuestionForm> instead of this <%s>." % comp.name)
    return out


# ---------------------------------------------------------------------------
# R445, R446: prototype
# ---------------------------------------------------------------------------

_PROTOTYPE_SCREEN_FIELDS = [
    ("id", "str", PROTOTYPE_SCREEN_ID_CHARS, 1, True),
    ("html", "str", PROTOTYPE_HTML_CHARS, 0, True),
    ("css", "str", PROTOTYPE_CSS_CHARS, 0, False),
    ("title", "str", PROTOTYPE_SCREEN_TITLE_CHARS, 0, False),
    ("summary", "str", PROTOTYPE_SUMMARY_CHARS, 0, False),
    ("surface", "enum", SURFACES, 0, False),
    ("renderMode", "enum", RENDER_MODES, 0, False),
]
_TRANSITION_FIELDS = [
    ("from", "str", None, 1, True),
    ("to", "str", None, 1, True),
    ("label", "str", TRANSITION_LABEL_CHARS, 0, False),
    ("trigger", "str", TRANSITION_TRIGGER_CHARS, 0, False),
]
_PROTOTYPE_FIELDS = [
    ("title", "str", PROTOTYPE_TITLE_CHARS, 0, False),
    ("brief", "str", PROTOTYPE_BRIEF_CHARS, 0, False),
]
_GOTO_RE = re.compile(r"""data-goto\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def _canvas_twins(page):
    """`{artboard id: its <Screen>}` of canvas.mdx: the screens a prototype
    screen of the same id must match."""
    twins = {}
    for comp in _canvas_components(page):
        if comp.name != "Artboard":
            continue
        artboard_id = comp.value("id")
        screens = _children_named(comp, "Screen")
        if isinstance(artboard_id, str) and screens:
            twins[artboard_id] = screens[0]
    return twins


def check_r445(page, ctx):
    doc = _folder_doc(page, "prototype.mdx")
    out = _Findings("prototype.mdx: ")
    if doc is None:
        return out
    screens = [comp for comp in doc.components if comp.name == "PrototypeScreen"]
    ids = set(comp.value("id") for comp in screens if isinstance(comp.value("id"), str))
    twins = _canvas_twins(page)
    for proto in [comp for comp in doc.components if comp.name == "Prototype"]:
        _check_fields(out, "R445", _Reader(comp=proto), _PROTOTYPE_FIELDS, "<Prototype>")
        kids = _children_named(proto, "PrototypeScreen")
        if not kids:
            _flag(out, "R445", proto.line, "give this <Prototype> at least one <PrototypeScreen>.")
        elif len(kids) > PROTOTYPE_SCREENS:
            _flag(
                out,
                "R445",
                kids[PROTOTYPE_SCREENS].line,
                "keep a <Prototype> to at most %d screens; this one is past the limit." % PROTOTYPE_SCREENS,
            )
        moves = _children_named(proto, "PrototypeTransition")
        if len(moves) > PROTOTYPE_TRANSITIONS:
            _flag(
                out,
                "R445",
                moves[PROTOTYPE_TRANSITIONS].line,
                "keep a <Prototype> to at most %d transitions; this one is past the limit." % PROTOTYPE_TRANSITIONS,
            )
    for comp in screens:
        get = _Reader(comp=comp)
        _check_fields(out, "R445", get, _PROTOTYPE_SCREEN_FIELDS, "<PrototypeScreen>")
        _check_list(out, "R445", get, "state", PROTOTYPE_STATE_ITEMS, "<PrototypeScreen>", required=False)
        html = comp.attrs.get("html")
        if html is not None and html.ok and isinstance(html.value, str):
            for match in _GOTO_RE.finditer(html.value):
                target = match.group(1) if match.group(1) is not None else match.group(2)
                if target not in ids:
                    _flag(out, "R445", html.line, "point `data-goto=\"%s\"` at the id of a screen of this prototype." % target)
        twin = twins.get(comp.value("id")) if isinstance(comp.value("id"), str) else None
        if twin is not None:
            for name in ("html", "css"):
                mine = comp.attrs.get(name)
                theirs = twin.attrs.get(name)
                if (mine is not None and not mine.ok) or (theirs is not None and not theirs.ok):
                    continue
                if mine is None and name == "html":
                    continue
                if (mine.value if mine is not None else None) != (theirs.value if theirs is not None else None):
                    _flag(
                        out,
                        "R445",
                        mine.line if mine is not None else comp.line,
                        "keep the `%s` of this screen the same as its canvas twin's, the <Artboard> of the same id." % name,
                    )
    for comp in [comp for comp in doc.components if comp.name == "PrototypeTransition"]:
        _check_fields(out, "R445", _Reader(comp=comp), _TRANSITION_FIELDS, "<PrototypeTransition>")
    return out


def check_r446(page, ctx):
    out = _Findings("prototype.mdx: ")
    doc = _folder_doc(page, "prototype.mdx")
    if doc is None:
        return out
    for comp in doc.components:
        if comp.name != "PrototypeScreen":
            continue
        title = comp.attrs.get("title")
        if title is not None and title.ok and isinstance(title.value, str):
            if split_leading_glyph(title.value)[0] is None:
                _flag(out, "R446", title.line, "open the screen title with its glyph.")
    return out


# ---------------------------------------------------------------------------
# R447, R448, R449: markdown that is not a block
# ---------------------------------------------------------------------------

_QUOTE_LINE_RE = re.compile('^\U0001F4AC \\*\\*[^*]+:\\*\\*\\s+".*"?\\s*$')
_TASK_RE = re.compile(r"^\[[ xX]\](?:\s|$)")


def check_r447(page, ctx):
    out = _Findings()
    for _start, quoted in page.blockquote_groups:
        first_line, first_text = quoted[0]
        if not _QUOTE_LINE_RE.match(first_text.strip()):
            _flag(
                out,
                "R447",
                first_line,
                "write a quote as `> \U0001F4AC **<name>:** \"<words>\"`, or make it a callout.",
            )
    return out


def check_r448(page, ctx):
    out = _Findings()
    for item in page.list_items:
        if item.marker == "-" and _TASK_RE.match(item.raw):
            _flag(out, "R448", item.line, "write the items the reader ticks off as a <Checklist>, not `- [ ]`.")
    return out


def check_r449(page, ctx):
    out = _Findings()
    for table in page.tables:
        if table.sep_line is not None:
            _flag(out, "R449", table.header_line, "write this table as a <Table>, not a pipe table.")
    return out


RULES = [
    Rule("R399", SOURCES["R399"], check_r399),
    Rule("R400", SOURCES["R400"], check_r400),
    Rule("R401", SOURCES["R401"], check_r401),
    Rule("R402", SOURCES["R402"], check_r402),
    Rule("R403", SOURCES["R403"], check_r403),
    Rule("R405", SOURCES["R405"], check_r405),
    Rule("R406", SOURCES["R406"], check_r406),
    Rule("R408", SOURCES["R408"], check_r408),
    Rule("R409", SOURCES["R409"], check_r409),
    Rule("R411", SOURCES["R411"], check_r411),
    Rule("R412", SOURCES["R412"], check_r412),
    Rule("R413", SOURCES["R413"], check_r413),
    Rule("R416", SOURCES["R416"], check_r416),
    Rule("R418", SOURCES["R418"], check_r418),
    Rule("R419", SOURCES["R419"], check_r419),
    Rule("R420", SOURCES["R420"], check_r420),
    Rule("R421", SOURCES["R421"], check_r421),
    Rule("R422", SOURCES["R422"], check_r422),
    Rule("R423", SOURCES["R423"], check_r423),
    Rule("R424", SOURCES["R424"], check_r424),
    Rule("R426", SOURCES["R426"], check_r426),
    Rule("R427", SOURCES["R427"], check_r427),
    Rule("R429", SOURCES["R429"], check_r429),
    Rule("R430", SOURCES["R430"], check_r430),
    Rule("R431", SOURCES["R431"], check_r431),
    Rule("R433", SOURCES["R433"], check_r433),
    Rule("R434", SOURCES["R434"], check_r434),
    Rule("R436", SOURCES["R436"], check_r436),
    Rule("R437", SOURCES["R437"], check_r437),
    Rule("R439", SOURCES["R439"], check_r439),
    Rule("R440", SOURCES["R440"], check_r440),
    Rule("R441", SOURCES["R441"], check_r441),
    Rule("R442", SOURCES["R442"], check_r442),
    Rule("R443", SOURCES["R443"], check_r443),
    Rule("R445", SOURCES["R445"], check_r445),
    Rule("R446", SOURCES["R446"], check_r446),
    Rule("R447", SOURCES["R447"], check_r447),
    Rule("R448", SOURCES["R448"], check_r448),
    Rule("R449", SOURCES["R449"], check_r449),
]
