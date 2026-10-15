"""R198, R214-R222, R353, R355-R358, R360, R361, R364: the folder and the
component syntax of a `plan.mdx`.

The MDX folder form (round-trip.md:64-85) and the MDX rules of the block
catalogue (blocks.md:20-29, blocks/rich-text.md:1-13, blocks/rich-text.md:37-38): what the folder holds and how it is
named, the frontmatter, the body's blocks and tags, the placeholders, the
code attributes, the block ids and their number, the blank lines around
markdown children, the attributes the design leaves unset or renames, the
typed line break, the RichText block that nothing refers to and the divider.

R216, R219, R220, R221 and R356 turn the parse problems of `mdx_page` into
findings (`page.problems`): `frontmatter` -> R216, `unclosed-tag`,
`stray-close` and `mismatched-close` -> R219, `stray-angle` -> R220,
`template-substitution` -> R221, `bad-attr`, `not-a-json-string` and
`not-a-literal` -> R356.

A finding on the folder or on the frontmatter as a whole, which has no line
of its own, sits on line 1.
"""

import collections
import re

import mdx_page
from check_page import Finding, Rule

SOURCES = {
    "R198": "round-trip.md:14",
    "R214": "round-trip.md:68",
    "R215": "round-trip.md:68",
    "R216": "round-trip.md:69-78",
    "R217": "round-trip.md:80",
    "R218": "round-trip.md:81",
    "R219": "round-trip.md:82",
    "R220": "round-trip.md:83",
    "R221": "round-trip.md:84",
    "R222": "round-trip.md:85",
    "R353": "blocks.md:20",
    "R355": "blocks.md:25",
    "R356": "blocks.md:26",
    "R357": "blocks.md:27",
    "R358": "blocks.md:28",
    "R360": "blocks/rich-text.md:5",
    "R361": "blocks/rich-text.md:13",
    "R364": "blocks/rich-text.md:37-38",
}

NOT_CHECKED = [
    (
        "R215",
        "only the characters are checked (letters, digits and hyphens, no whitespace); "
        "the skill sets no case rule, no transliteration rule and no length (OQ-11), "
        "and whether the name is a short form of the title is judgement",
    ),
]

# round-trip.md:14: at most 2000 blocks, an id of at most 120 characters.
MAX_BLOCKS = 2000
MAX_ID_LENGTH = 120

# round-trip.md:68: the files a document's folder may hold.
FOLDER_FILES = ("plan.mdx", "canvas.mdx", "prototype.mdx", ".plan-state.json")
FOLDER_ASSETS = "assets/"

# round-trip.md:69-78: the frontmatter keys, and a recap's last two.
FRONTMATTER_KEYS = ("title", "brief")
RECAP_KEYS = ("kind", "localOnly")
RECAP_KIND = "recap"

# The block catalogue of plan.mdx (blocks/<block>.md and blocks-more.md).
CATALOGUE = (
    "RichText",
    "Table",
    "Callout",
    "Checklist",
    "Code",
    "CodeTabs",
    "AnnotatedCode",
    "Diff",
    "Diagram",
    "Mermaid",
    "FileTree",
    "DataModel",
    "Endpoint",
    "OpenApi",
    "Json",
    "WireframeBlock",
    "Screen",
    "QuestionForm",
    "HtmlBlock",
    "Image",
)

# round-trip.md:84: the components whose code is a JSON string attribute.
CODE_COMPONENTS = ("Code", "AnnotatedCode", "Diff")
CODE_ATTRS = ("code", "before", "after")

# blocks.md:20: the tags with markdown between their opening and closing tags.
MARKDOWN_PARENTS = ("RichText", "Callout", "Endpoint", "Diagram")

# blocks.md:25: the envelope fields the design leaves unset.
UNSET_ATTRS = ("title", "summary", "editable")

# blocks.md:27: the data fields that take another attribute name in MDX.
RENAMED = (
    ("Endpoint", "summary"),
    ("FileTree", "title"),
    ("Json", "title"),
    ("OpenApi", "title"),
)


def _f(rule_id, line, message):
    return Finding(rule_id, line, message, SOURCES[rule_id])


def _problems(page, kinds):
    return [p for p in page.problems if p.kind in kinds]


def _ids(page):
    """Every component's id as a string: `(component, attribute, value)`."""
    found = []
    for comp in page.components:
        attr = comp.attrs.get("id")
        if attr is not None and attr.ok and isinstance(attr.value, str):
            found.append((comp, attr, attr.value))
    return found


def _is_screen_of_wireframe(comp):
    return comp.name == "Screen" and comp.parent is not None and comp.parent.name == "WireframeBlock"


# ---------------------------------------------------------------------------
# R198: the number of blocks and the length of an id
# ---------------------------------------------------------------------------


def _first_content_line(run):
    for number, text in run.lines:
        if text.strip() != "":
            return number
    return None


def check_r198(page, ctx):
    out = []
    count = 0
    for node in page.doc.nodes:
        if isinstance(node, mdx_page.MarkdownRun):
            line = _first_content_line(node)
            if line is None:
                continue
        else:
            line = node.line
        count += 1
        if count == MAX_BLOCKS + 1:
            out.append(
                _f(
                    "R198",
                    line,
                    "the page holds more than %d blocks (components and runs of prose); "
                    "merge or cut blocks from here on." % MAX_BLOCKS,
                )
            )
            break
    for _comp, attr, value in _ids(page):
        if len(value) > MAX_ID_LENGTH:
            out.append(
                _f(
                    "R198",
                    attr.line,
                    "shorten the block id to at most %d characters (it has %d)."
                    % (MAX_ID_LENGTH, len(value)),
                )
            )
    return out


# ---------------------------------------------------------------------------
# R214, R215: the folder
# ---------------------------------------------------------------------------


def check_r214(page, ctx):
    if not page.folder.active:
        return []
    out = []
    for name in page.folder.files:
        if name in FOLDER_FILES or name.startswith(FOLDER_ASSETS):
            continue
        out.append(
            _f(
                "R214",
                1,
                "remove %s from the folder: it holds plan.mdx and at most canvas.mdx, "
                "prototype.mdx, .plan-state.json and assets/." % ascii(name),
            )
        )
    return out


def check_r215(page, ctx):
    if not page.folder.active:
        return []
    name = page.folder.name
    if name != "" and all(ch.isalnum() or ch == "-" for ch in name):
        return []
    return [
        _f(
            "R215",
            1,
            "name the folder with letters, digits and hyphens only: a short "
            "hyphenated form of the title, no spaces, dots or other characters.",
        )
    ]


# ---------------------------------------------------------------------------
# R216, R217: the frontmatter
# ---------------------------------------------------------------------------


def _frontmatter_line_findings(page):
    out = []
    for problem in _problems(page, ("frontmatter",)):
        out.append(
            _f(
                "R216",
                problem.line,
                "fix the frontmatter (%s): it is key: value lines between two --- lines."
                % problem.detail,
            )
        )
    return out


def check_r216(page, ctx):
    entries = page.doc.frontmatter
    if entries is None:
        return [
            _f(
                "R216",
                1,
                "open plan.mdx with frontmatter: a --- line, title and brief, a --- line.",
            )
        ]
    out = _frontmatter_line_findings(page)
    recap = ctx["kind"] == "recap"
    wanted = FRONTMATTER_KEYS + (RECAP_KEYS if recap else ())
    by_key = collections.OrderedDict()
    for entry in entries:
        by_key.setdefault(entry.key, entry)
        if entry.key not in wanted:
            if entry.key == "status":
                continue  # R217's
            out.append(
                _f(
                    "R216",
                    entry.line,
                    "remove this key: the frontmatter holds %s only." % ", ".join(wanted),
                )
            )
    for key in wanted:
        entry = by_key.get(key)
        if entry is None:
            out.append(_f("R216", 1, "add the %s key to the frontmatter." % key))
            continue
        if key == "kind":
            if not (entry.quoted and entry.value == RECAP_KIND):
                out.append(_f("R216", entry.line, 'write kind: "%s".' % RECAP_KIND))
        elif key == "localOnly":
            if entry.value is not True:
                out.append(_f("R216", entry.line, "write localOnly: true, unquoted."))
        elif not entry.quoted:
            out.append(
                _f("R216", entry.line, "write the value of %s in double quotes." % key)
            )
    return out


def check_r217(page, ctx):
    out = []
    for entry in page.doc.frontmatter or []:
        if entry.key == "status":
            out.append(
                _f(
                    "R217",
                    entry.line,
                    "remove the status key: a folder has no status field; put the "
                    "state label on the opening callout's status line.",
                )
            )
    return out


# ---------------------------------------------------------------------------
# R218: the body's catalogue
# ---------------------------------------------------------------------------


def check_r218(page, ctx):
    out = []
    for heading in page.headings:
        if heading.level == 1:
            out.append(
                _f(
                    "R218",
                    heading.line,
                    "remove the # title heading: the title is in the frontmatter.",
                )
            )
    for comp in page.components:
        if comp.name not in CATALOGUE:
            out.append(
                _f(
                    "R218",
                    comp.line,
                    "use a catalogue component: <%s> is not one." % comp.name,
                )
            )
    return out


# ---------------------------------------------------------------------------
# R219, R220, R221: tags, placeholders, code attributes
# ---------------------------------------------------------------------------

_R219_MESSAGES = {
    "unclosed-tag": "close the tag: self-close it with /> or add its closing tag (%s).",
    "stray-close": "remove the closing tag: it closes nothing (%s).",
    "mismatched-close": "match the closing tag to the tag it closes (%s).",
}


def check_r219(page, ctx):
    out = []
    for problem in _problems(page, tuple(_R219_MESSAGES)):
        out.append(
            _f("R219", problem.line, _R219_MESSAGES[problem.kind] % problem.detail)
        )
    return out


def check_r220(page, ctx):
    lines = sorted(set(p.line for p in _problems(page, ("stray-angle",))))
    return [
        _f(
            "R220",
            line,
            "put the < ... > text in inline code or a code block, or reword it: "
            "MDX reads it as a component tag.",
        )
        for line in lines
    ]


def check_r221(page, ctx):
    out = []
    for problem in _problems(page, ("template-substitution",)):
        out.append(
            _f(
                "R221",
                problem.line,
                "write the code as a JSON string, code={\"...\"}, or as a template "
                "literal without ${...}.",
            )
        )
    for comp in page.components:
        if comp.name not in CODE_COMPONENTS:
            continue
        for attr in comp.attr_list:
            if attr.name in CODE_ATTRS and attr.kind == "string":
                out.append(
                    _f(
                        "R221",
                        attr.line,
                        "write %s as a JSON string in braces, %s={\"...\"}, not as a "
                        "quoted attribute." % (attr.name, attr.name),
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R222: unique ids
# ---------------------------------------------------------------------------


def check_r222(page, ctx):
    out = []
    seen = set()
    for _comp, attr, value in _ids(page):
        if value in seen:
            out.append(_f("R222", attr.line, "give the block an id no other block has."))
        seen.add(value)
    return out


# ---------------------------------------------------------------------------
# R353: blank lines around markdown children
# ---------------------------------------------------------------------------


def check_r353(page, ctx):
    out = []
    for comp in page.components:
        if comp.name not in MARKDOWN_PARENTS or comp.self_closing or comp.close_line is None:
            continue
        after = comp.tag_end_line  # 0-based index of the line after the opening tag
        if after < page.n and page.lines[after].strip() != "":
            out.append(
                _f(
                    "R353",
                    comp.tag_end_line,
                    "leave a blank line after the opening <%s> tag." % comp.name,
                )
            )
        before = comp.close_line - 2  # 0-based index of the line before the closing tag
        if before >= 0 and page.lines[before].strip() != "":
            out.append(
                _f(
                    "R353",
                    comp.close_line,
                    "leave a blank line before the closing </%s> tag." % comp.name,
                )
            )
    return out


# ---------------------------------------------------------------------------
# R355, R357, R358: attributes the design leaves unset or renames
# ---------------------------------------------------------------------------


def check_r355(page, ctx):
    out = []
    for comp in page.components:
        if comp.name not in CATALOGUE:
            continue
        for attr in comp.attr_list:
            if attr.name in UNSET_ATTRS:
                out.append(
                    _f(
                        "R355",
                        attr.line,
                        "remove %s from <%s>: title, summary and editable stay unset."
                        % (attr.name, comp.name),
                    )
                )
    return out


def check_r357(page, ctx):
    out = []
    for comp in page.components:
        for name, field in RENAMED:
            if comp.name != name:
                continue
            for attr in comp.attr_list:
                if attr.name == field:
                    out.append(
                        _f(
                            "R357",
                            attr.line,
                            "write %s as data%s on <%s>."
                            % (field, field[0].upper() + field[1:], comp.name),
                        )
                    )
    return out


def check_r358(page, ctx):
    out = []
    for comp in page.components:
        for attr in comp.attr_list:
            if attr.name == "dataTitle":
                out.append(
                    _f(
                        "R358",
                        attr.line,
                        "remove dataTitle from <%s>: the ### heading above the block names it."
                        % comp.name,
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R356: a block is one tag with an id and literal attributes
# ---------------------------------------------------------------------------

_R356_MESSAGES = {
    "bad-attr": "write the attribute value as a double-quoted string, or inside braces as a "
    "literal ({1}, {true}, {[...]}).",
    "not-a-json-string": "the braced string is not a valid JSON string: write it as one JSON "
    "string, with \\n for a line break and \\\" for a quote.",
    "not-a-literal": "write the braced value as a literal (a number, boolean, array, object or "
    "string), never a name or a call.",
}


def check_r356(page, ctx):
    out = []
    seen = set()
    for problem in _problems(page, tuple(_R356_MESSAGES)):
        key = (problem.line, problem.kind)
        if key in seen:
            continue
        seen.add(key)
        out.append(_f("R356", problem.line, _R356_MESSAGES[problem.kind]))
    for comp in page.components:
        if "id" in comp.attrs or _is_screen_of_wireframe(comp):
            continue
        out.append(
            _f("R356", comp.line, 'give <%s> an id attribute, id="...".' % comp.name)
        )
    return out


# ---------------------------------------------------------------------------
# R360: a typed \n in prose
# ---------------------------------------------------------------------------


def _code_close(text, start, width):
    n = len(text)
    p = start
    while p < n:
        if text[p] == "`":
            q = p
            while q < n and text[q] == "`":
                q += 1
            if q - p == width:
                return q
            p = q
        else:
            p += 1
    return None


def _outside_inline_code(text):
    out = []
    n = len(text)
    i = 0
    while i < n:
        if text[i] == "`":
            j = i
            while j < n and text[j] == "`":
                j += 1
            close = _code_close(text, j, j - i)
            if close is None:
                out.append(text[i:j])
                i = j
            else:
                i = close
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def check_r360(page, ctx):
    out = []
    for run in page.doc.runs:
        fenced = set()
        last = run.end_line
        for fence in run.fences:
            end = fence.end_line if fence.end_line is not None else last
            fenced.update(range(fence.start_line, end + 1))
        for number, text in run.lines:
            if number in fenced:
                continue
            if "\\n" in _outside_inline_code(text):
                out.append(
                    _f(
                        "R360",
                        number,
                        "write a real line break instead of a typed backslash and n.",
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R361: a RichText block something else refers to
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]+")


def check_r361(page, ctx):
    rich = [(attr, value) for comp, attr, value in _ids(page) if comp.name == "RichText"]
    if not rich:
        return []
    text = "\n".join(page.lines)
    tokens = collections.Counter(_TOKEN_RE.findall(text))
    out = []
    for attr, value in rich:
        if _TOKEN_RE.fullmatch(value):
            count = tokens[value]
        else:
            count = text.count(value)
        if count < 2:  # its own id, and nothing else
            out.append(
                _f(
                    "R361",
                    attr.line,
                    "write this prose at the top level as plain markdown: nothing refers to "
                    "the RichText id.",
                )
            )
    return out


# ---------------------------------------------------------------------------
# R364: the divider before a ## heading only
# ---------------------------------------------------------------------------


def check_r364(page, ctx):
    level = dict((h.line, h.level) for h in page.headings)
    out = []
    for divider in page.dividers:
        j = divider  # 0-based index of the line after the divider
        while j < page.n and page.lines[j].strip() == "":
            j += 1
        if j >= page.n or level.get(j + 1) != 2:
            out.append(
                _f(
                    "R364",
                    divider,
                    "remove the --- divider: it goes only before a ## section heading.",
                )
            )
    return out


RULES = [
    Rule("R198", SOURCES["R198"], check_r198, kinds=None, langs=None),
    Rule("R214", SOURCES["R214"], check_r214, kinds=None, langs=None),
    Rule("R215", SOURCES["R215"], check_r215, kinds=None, langs=None),
    Rule("R216", SOURCES["R216"], check_r216, kinds=None, langs=None),
    Rule("R217", SOURCES["R217"], check_r217, kinds=None, langs=None),
    Rule("R218", SOURCES["R218"], check_r218, kinds=None, langs=None),
    Rule("R219", SOURCES["R219"], check_r219, kinds=None, langs=None),
    Rule("R220", SOURCES["R220"], check_r220, kinds=None, langs=None),
    Rule("R221", SOURCES["R221"], check_r221, kinds=None, langs=None),
    Rule("R222", SOURCES["R222"], check_r222, kinds=None, langs=None),
    Rule("R353", SOURCES["R353"], check_r353, kinds=None, langs=None),
    Rule("R355", SOURCES["R355"], check_r355, kinds=None, langs=None),
    Rule("R356", SOURCES["R356"], check_r356, kinds=None, langs=None),
    Rule("R357", SOURCES["R357"], check_r357, kinds=None, langs=None),
    Rule("R358", SOURCES["R358"], check_r358, kinds=None, langs=None),
    Rule("R360", SOURCES["R360"], check_r360, kinds=None, langs=None),
    Rule("R361", SOURCES["R361"], check_r361, kinds=None, langs=None),
    Rule("R364", SOURCES["R364"], check_r364, kinds=None, langs=None),
]
