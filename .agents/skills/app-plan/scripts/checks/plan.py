"""R225, R229, R231-R239, R241, R242, R244, R246, R251, R252, R254-R256, R259,
R261, R266, R270, R280, R281 and R288: the plan skeleton's rules
(skeleton-plan.md), checked on a page of kind `plan`.

Every section is found by its glyph and its label, never by its number: the
skeleton renumbers whichever sections the request fills (skeleton-plan.md:5),
so a number is content the page reshapes. R225 and R270 do not read section
numbers at all (R128 owns them). R229 checks that text follows the state
label on the status line and that the link of the fact-base line opens with
the register glyph; a link line that is not the fact base is not read.
R237's Result column is optional and its fresh-plan reading applies only
when there is no base (OQ-20). R234's sentence count is not checked (OQ-10).

R246 and R266 are checked in their M part only: R246 on a plan with no base
(no row carries the user label and no row has a D ID), R266 as "no `<Table>`
with an empty `rows`". Their Q parts, taken with `--base`, belong to the
plan-update module, which registers both ids again.

The section helpers are public so the plan-update module can import them:
`section_by_glyph_or_label`, `heading_matches_glyph_and_label`,
`heading_opens_with`, `scope_section`, `is_another_plan_section`,
`decision_log_section`, `facts_section`, `area_sections`, `order_section`,
`risks_section`, `section_role`, `tables_in_section`, `first_table_in_section`
and `components_in_section`.

Every label, heading, column and state label comes from `checks.labels`; the
glyphs and the ID letters are the skeleton's own (skeleton-plan.md:27-142,
design.md:109-140).
"""

import re

import mdx_page
from checks import labels
from check_page import LINK_RE, Finding, Rule, split_leading_glyph

# ---------------------------------------------------------------------------
# Sources: the Where column of each rule's inventory row
# ---------------------------------------------------------------------------

SOURCES = {
    "R225": "skeleton-plan.md:5",
    "R229": "skeleton-plan.md:21-23",
    "R231": "skeleton-plan.md:37-41",
    "R232": "skeleton-plan.md:43-49",
    "R233": "skeleton-plan.md:53-59",
    "R234": "skeleton-plan.md:63-71",
    "R235": "skeleton-plan.md:75-83",
    "R236": "skeleton-plan.md:85-89",
    "R237": "skeleton-plan.md:93-109",
    "R238": "skeleton-plan.md:113-117",
    "R239": "skeleton-plan.md:119-126",
    "R241": "skeleton-plan.md:131",
    "R242": "skeleton-plan.md:131",
    "R244": "skeleton-plan.md:132",
    "R246": "skeleton-plan.md:132",
    "R251": "skeleton-plan.md:133",
    "R252": "skeleton-plan.md:133",
    "R254": "skeleton-plan.md:134",
    "R255": "skeleton-plan.md:134",
    "R256": "skeleton-plan.md:134",
    "R259": "skeleton-plan.md:135",
    "R261": "skeleton-plan.md:135",
    "R266": "skeleton-plan.md:136",
    "R270": "skeleton-plan.md:138",
    "R280": "skeleton-plan.md:140",
    "R281": "skeleton-plan.md:141",
    "R288": "skeleton-plan.md:142",
}

NOT_CHECKED = [
    (
        "R234",
        "the one-sentence part of the lead paragraph is not checked (OQ-10): the "
        "skill gives no rule for counting sentences, so only a lead paragraph "
        "that cites at least one F ID is read",
    ),
    (
        "R237",
        "the Result column is optional (OQ-20): a measurement table without it "
        "is not flagged, and one that has it must hold it directly before "
        "State; the fresh-plan reading (every Result cell an en dash, every "
        "State cell to measure) applies only when the checker has no base",
    ),
]

# ---------------------------------------------------------------------------
# The skeleton's glyphs (skeleton-plan.md:19-142) and ID letters
# (design.md:140)
# ---------------------------------------------------------------------------

SHORT_GLYPH = "\U000026A1"  # in short, skeleton-plan.md:27
SCOPE_GLYPH = "\U0001F5FA"  # scope, skeleton-plan.md:37
DECISION_LOG_GLYPH = "\U0001F9ED"  # decision log, skeleton-plan.md:53
FACTS_GLYPH = "\U0001F52C"  # facts, skeleton-plan.md:63
ORDER_GLYPH = "\U0001F6E3"  # order of the work, skeleton-plan.md:93
RISKS_GLYPH = "\U000026A0"  # risks and open decisions, skeleton-plan.md:113
SOURCES_GLYPH = "\U0001F4DA"  # sources, the last numbered section (design.md:216)
STATUS_GLYPH = "\U0001F4CC"  # skeleton-plan.md:21
LINK_GLYPH = "\U0001F517"  # skeleton-plan.md:23
REGISTER_GLYPH = "\U0001F4D2"  # skeleton-plan.md:23
LEFT_OUT_GLYPH = "\U0000270B"  # skeleton-plan.md:45
GOAL_GLYPH = "\U0001F3AF"  # skeleton-plan.md:131
ARROW_GLYPH = "\U000027A1"  # skeleton-plan.md:70
DRAFT_GLYPH = "\U00002757"  # skeleton-plan.md:81
CAUTION_GLYPH = "\U000026A0"  # skeleton-plan.md:134
QUESTION_GLYPH = "\U00002753"  # skeleton-plan.md:119
PURPLE_GLYPH = "\U0001F7E3"  # skeleton-plan.md:142, design.md:149

# Column positions of the template tables (skeleton-plan.md:39, :69, :87,
# :107, :115).
WHERE_COLUMN = 1  # scope table: where it is in the plan
CONSEQUENCE_COLUMN = 3  # facts table: what follows from it
ROLE_COLUMN = 1  # user stories: the role
ACCEPTANCE_COLUMN = 4  # user stories: the acceptance
RESULT_COLUMN = 3  # measurement table: the result, before the state
TOPIC_COLUMN = 1  # risks table: the topic
PROPOSAL_COLUMN = 2  # risks table: the proposal
FIRST_STORY = 1  # the story ids count up from US1 (skeleton-plan.md:85)

EMPTY_VALUE = "\U00002013"  # the empty value of a cell (design.md:142)
RANGE_DASH = "\U00002013"  # `US1-US<n>` (skeleton-plan.md:85)

# The state-label words the plan's cells use (skeleton-plan.md:56-58, :108);
# the label of each language is the one at the same place of the state list.
_STATE_WORDS = ("USER", "GIVEN", "PROPOSAL", "TO MEASURE")


def _state_table():
    table = {}
    english = labels.state_labels("en")
    for word in _STATE_WORDS:
        table[word] = {}
        for i, label in enumerate(english):
            if label.split(" ", 1)[-1] != word:
                continue
            for lang in ("en", "hu"):
                own = labels.state_labels(lang)
                table[word][lang] = own[i] if i < len(own) else label
        if not table[word]:
            raise RuntimeError("no state label ends in %r in labels.state_labels('en')" % word)
    return table


_STATE = _state_table()

ID_RE = re.compile(r"\b[A-Z]{1,3}\d+\b")
ROW_ID_RE = re.compile(r"^[A-Z]{1,3}\d+$")
DGP_RE = re.compile(r"^([DGP])(\d+)$")
FACT_ID_RE = re.compile(r"^F\d+$")
STORY_ID_RE = re.compile(r"^US(\d+)$")
MEASURE_ID_RE = re.compile(r"^S\d+$")
RISK_ID_RE = re.compile(r"^K\d+$")
_NUMBERED_RE = re.compile(r"^\d+\.\s+(.*)$")
_SECTION_REF_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)+|\d+\.)(?!\w)")
_BOLD_LEAD_RE = re.compile(r"^\*\*([^*]+)\*\*\s*(.*)$")
_ITEM_RE = re.compile(r"^\s*-\s+(.*)$")

_ROLE_RANK = {
    "short": 0,
    "scope": 1,
    "decisions": 2,
    "facts": 3,
    "area": 4,
    "order": 5,
    "risks": 6,
}
_ROLE_NAME = {
    "short": "in short",
    "scope": "scope",
    "decisions": "decision log",
    "facts": "facts",
    "area": "area",
    "order": "order of the work",
    "risks": "risks and open decisions",
}
_ROLE_GLYPHS = [
    ("short", SHORT_GLYPH),
    ("scope", SCOPE_GLYPH),
    ("decisions", DECISION_LOG_GLYPH),
    ("facts", FACTS_GLYPH),
    ("order", ORDER_GLYPH),
    ("risks", RISKS_GLYPH),
    ("sources", SOURCES_GLYPH),
]


def _both(key):
    """The heading text of `key` in both languages."""
    return set([labels.heading(key, "en"), labels.heading(key, "hu")])


_ROLE_LABELS = [
    ("short", _both("in-short")),
    ("scope", _both("scope")),
    ("decisions", _both("decision-log")),
    ("risks", _both("risks")),
    ("sources", _both("sources")),
]

PLAN_KINDS = ["plan"]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


class _Found(object):
    """The findings of one rule on one page, one per (line, message)."""

    def __init__(self, rule_id):
        self.rule_id = rule_id
        self.items = []
        self._seen = set()

    def add(self, line, message):
        key = (line, message)
        if key in self._seen:
            return
        self._seen.add(key)
        self.items.append(Finding(self.rule_id, line, message, SOURCES[self.rule_id]))


def _norm(text):
    return (text or "").replace("\U0000FE0F", "").strip()


def _same_glyph(glyph, wanted):
    return glyph is not None and _norm(glyph) == _norm(wanted)


def _lead(text):
    """(glyph or None, bold label or None, rest) of a line:
    `<glyph> **<label>** <rest>`."""
    glyph, rest = split_leading_glyph(text.strip())
    match = _BOLD_LEAD_RE.match(rest)
    if match:
        return glyph, match.group(1), match.group(2)
    return glyph, None, rest


def _cited_ids(text):
    """The IDs a cell names, link texts kept and link targets dropped."""
    masked = LINK_RE.sub(lambda m: m.group(1), text or "")
    return set(ID_RE.findall(masked))


def _row_id(row):
    return row[0].strip().strip("`").strip() if row else ""


def _cell(row, index):
    return row[index].strip() if len(row) > index else ""


def _row_line(table, index):
    if index < len(table.row_lines):
        return table.row_lines[index]
    return table.header_line


def _header(table):
    return [c.strip() for c in table.header]


def _label_variants(word):
    """The label of state-word `word` in every language."""
    return list(_STATE[word].values())


def _label_of(word, lang):
    return _STATE[word].get(lang) or _label_variants(word)[0]


def _after_label(cell, label):
    """The text after `label` when `cell` opens with it as a whole label,
    else None."""
    text = (cell or "").strip()
    if not text.startswith(label):
        return None
    rest = text[len(label) :]
    if rest[:1].isalnum() or rest[:1] == "_":
        return None
    return rest


def _state_of(cell, words):
    """(word, text after its label) for the first of `words` whose label
    opens `cell` in either language, else (None, None)."""
    for word in words:
        for label in _label_variants(word):
            rest = _after_label(cell, label)
            if rest is not None:
                return word, rest
    return None, None


def _contains_word(text, needle):
    return re.search(r"(?<!\w)%s(?!\w)" % re.escape(needle), text or "") is not None


def _contains_id(text, identifier):
    return re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(identifier), text or "") is not None


def _next_nonblank(page, line):
    """The first non-blank line number after `line`, or None."""
    for number in range(line + 1, page.n + 1):
        if page.line(number).strip() != "":
            return number
    return None


def _previous_nonblank(page, line):
    for number in range(line - 1, 0, -1):
        if page.line(number).strip() != "":
            return number
    return None


def _first_block_after(page, start, stop):
    """The first line after `start`, up to `stop`, that is neither blank nor
    a `---` rule: the first block that follows something."""
    for number in range(start + 1, min(stop, page.n) + 1):
        if page.line_kind[number - 1] in ("blank", "divider"):
            continue
        if page.line(number).strip() == "":
            continue
        return number
    return None


# ---------------------------------------------------------------------------
# Section identity: by glyph and label, never by number
# ---------------------------------------------------------------------------


def _heading_label(sec):
    """A heading's text without its glyph and its `<n>. `."""
    match = _NUMBERED_RE.match(sec.heading.text)
    return (match.group(1) if match else sec.heading.text).strip()


def section_by_glyph_or_label(page, glyph, label_set):
    """The first `##` section whose heading carries `glyph`, else the first
    whose label (its text without `<n>. `) is in `label_set`. The skeleton
    renumbers whichever sections the request fills (skeleton-plan.md:5), so
    a number is never an identity."""
    for sec in page.sections():
        if _norm(sec.heading.glyph) == _norm(glyph):
            return sec
    for sec in page.sections():
        if _heading_label(sec) in label_set:
            return sec
    return None


def heading_matches_glyph_and_label(sec, glyph, label):
    """True when the heading is `<glyph> <n>. <label>`, whatever the number."""
    if _norm(sec.heading.glyph) != _norm(glyph):
        return False
    match = _NUMBERED_RE.match(sec.heading.text)
    if not match:
        return False
    return _norm(match.group(1)) == _norm(label)


def heading_opens_with(sec, glyph):
    """True when the heading opens `<glyph> <n>. `, its label free."""
    return _norm(sec.heading.glyph) == _norm(glyph) and _NUMBERED_RE.match(sec.heading.text) is not None


def tables_in_section(page, sec):
    if sec is None:
        return []
    return [t for t in page.tables if sec.start_line <= t.header_line <= sec.end_line]


def first_table_in_section(page, sec):
    found = tables_in_section(page, sec)
    return found[0] if found else None


def components_in_section(page, sec, name):
    if sec is None:
        return []
    return [c for c in page.components_named(name) if sec.start_line <= c.line <= sec.end_line]


def _looks_like_facts_table(t):
    if _header(t) in (labels.columns("facts", "en"), labels.columns("facts", "hu")):
        return True
    return any(FACT_ID_RE.match(_row_id(row)) for row in t.rows)


def _looks_like_story_table(t):
    if _header(t) in (labels.columns("stories", "en"), labels.columns("stories", "hu")):
        return True
    return any(STORY_ID_RE.match(_row_id(row)) for row in t.rows)


def _measurement_columns(lang):
    """The two forms of the measurement table's columns: with the Result
    column, and without it (OQ-20: the Result column is optional)."""
    full = labels.columns("measurements", lang)
    return full, full[:-2] + full[-1:]


def _looks_like_measurement_table(t):
    header = _header(t)
    for lang in ("en", "hu"):
        if header in _measurement_columns(lang):
            return True
    return any(MEASURE_ID_RE.match(_row_id(row)) for row in t.rows)


def _section_holding(page, looks_like):
    for sec in page.sections():
        if any(looks_like(t) for t in tables_in_section(page, sec)):
            return sec
    return None


def _has_in_short_section(page):
    return any(_norm(sec.heading.glyph) == _norm(SHORT_GLYPH) for sec in page.sections())


def is_another_plan_section(page, sec):
    """True when `sec` is positively one of the plan's other sections: the
    decision log, the facts, the order of the work or the risks by glyph, the
    decision log or the risks by label, or a section holding the facts, the
    user-story or the measurement table. It rejects a heading merely numbered
    `1.` after the scope section was cut (skeleton-plan.md:5)."""
    glyph = _norm(sec.heading.glyph)
    for other in (DECISION_LOG_GLYPH, FACTS_GLYPH, ORDER_GLYPH, RISKS_GLYPH):
        if glyph == _norm(other):
            return True
    if _heading_label(sec) in _both("decision-log") | _both("risks"):
        return True
    for t in tables_in_section(page, sec):
        if _looks_like_facts_table(t) or _looks_like_story_table(t) or _looks_like_measurement_table(t):
            return True
    return False


def scope_section(page):
    """The scope section, by glyph or label first. Only when neither is on
    the page does a `##` heading numbered `1.` count, and only when
    `0. In short` is there and the heading is none of the plan's other
    sections: then it is the scope section with its glyph and label both
    garbled."""
    sec = section_by_glyph_or_label(page, SCOPE_GLYPH, _both("scope"))
    if sec is not None:
        return sec
    if _has_in_short_section(page):
        for candidate in page.sections():
            if re.match(r"^1\.\s", candidate.heading.text) and not is_another_plan_section(page, candidate):
                return candidate
    return None


def decision_log_section(page):
    return section_by_glyph_or_label(page, DECISION_LOG_GLYPH, _both("decision-log"))


def facts_section(page):
    """The facts section: by its glyph (its label is free), else the section
    that holds the facts table."""
    for sec in page.sections():
        if _norm(sec.heading.glyph) == _norm(FACTS_GLYPH):
            return sec
    return _section_holding(page, _looks_like_facts_table)


def order_section(page):
    """The order-of-the-work section: by its glyph (its label is free), else
    the section that holds the measurement table."""
    for sec in page.sections():
        if _norm(sec.heading.glyph) == _norm(ORDER_GLYPH):
            return sec
    return _section_holding(page, _looks_like_measurement_table)


def risks_section(page):
    return section_by_glyph_or_label(page, RISKS_GLYPH, _both("risks"))


def section_role(page, sec):
    """`short`, `scope`, `decisions`, `facts`, `order`, `risks`, `sources`,
    or `area` for any other section (its glyph and label are the topic's)."""
    glyph = _norm(sec.heading.glyph)
    if glyph:
        for role, wanted in _ROLE_GLYPHS:
            if glyph == _norm(wanted):
                return role
    label = _heading_label(sec)
    for role, label_set in _ROLE_LABELS:
        if label in label_set:
            return role
    if _same_section(facts_section(page), sec):
        return "facts"
    if _same_section(order_section(page), sec):
        return "order"
    if _same_section(scope_section(page), sec):
        return "scope"
    return "area"


def _same_section(found, sec):
    """`page.sections()` builds new objects on every call, so two sections
    are the same when they start on the same line."""
    return found is not None and found.start_line == sec.start_line


def area_sections(page):
    return [sec for sec in page.sections() if section_role(page, sec) == "area"]


def _section_numbers(page):
    """The numbers the `##` and `###` headings carry, without the dot."""
    found = set()
    for h in page.headings:
        if h.level in (2, 3):
            match = re.match(r"^(\d+(?:\.\d+)*)\.?(?:\s|$)", h.text.strip())
            if match:
                found.add(match.group(1))
    return found


def _all_row_ids(page):
    found = set()
    for t in page.tables:
        for row in t.rows:
            cell = _row_id(row)
            if ROW_ID_RE.match(cell):
                found.add(cell)
    return found


def _decision_rows(page):
    """(table, [(index, row id, group letter, number)]) of the decision log:
    the rows whose ID is D, G or P followed by a number; the table is None
    when the plan has no decision log."""
    t = first_table_in_section(page, decision_log_section(page))
    found = []
    if t is None:
        return t, found
    for index, row in enumerate(t.rows):
        match = DGP_RE.match(_row_id(row))
        if match:
            found.append((index, _row_id(row), match.group(1), int(match.group(2))))
    return t, found


def _callout_lead(callout):
    """(line, glyph, bold label, rest) of a callout's first content line, or
    None."""
    line, text = callout.first_content_line()
    if line is None:
        return None
    glyph, name, rest = _lead(text)
    return line, glyph, name, rest


def _draft_callouts(page):
    """The callouts led by the draft glyph and the Draft label (either language)."""
    names = (labels.label("draft", "en"), labels.label("draft", "hu"))
    found = []
    for callout in page.callouts:
        lead = _callout_lead(callout)
        if lead is not None and _same_glyph(lead[1], DRAFT_GLYPH) and lead[2] in names:
            found.append(callout)
    return found


def _open_questions_headings(page):
    """The `###` headings that head the question form: by the question glyph,
    or by the label (either language)."""
    found = []
    for h in page.headings:
        if h.level != 3:
            continue
        if _same_glyph(h.glyph, QUESTION_GLYPH) or h.text.strip() in _both("open-questions"):
            found.append(h)
    return found


def _question_forms(page):
    return page.components_named("QuestionForm")


def _questions(page):
    """[(form, question dict, the line it starts on)] of every question of
    every form whose `questions` is a list; an element that is not an object
    is left to the schema rules."""
    found = []
    for form in _question_forms(page):
        attr = form.attrs.get("questions")
        if attr is None or not attr.ok or not isinstance(attr.value, list):
            continue
        for i, question in enumerate(attr.value):
            if isinstance(question, dict):
                line = attr.item_lines[i] if i < len(attr.item_lines) else form.line
                found.append((form, question, line))
    return found


def _options(question):
    options = question.get("options")
    if not isinstance(options, list):
        return []
    return [o for o in options if isinstance(o, dict)]


def _option_labels(question):
    return [o["label"] for o in _options(question) if isinstance(o.get("label"), str) and o["label"].strip()]


def _text(value):
    return value.strip() if isinstance(value, str) else ""


# ---------------------------------------------------------------------------
# R225: the sections stand in template order
# ---------------------------------------------------------------------------

_TEMPLATE_ORDER = (
    "in short, scope, decision log, facts, the areas, order of the work, risks and open decisions"
)


def check_r225(page, ctx):
    out = _Found("R225")
    previous = None
    for sec in page.sections():
        role = section_role(page, sec)
        if role == "sources":
            # the sources section is the last numbered section when the
            # request asks for sources (design.md:216); the template's order
            # does not place it, so it is neither ordered nor an area
            continue
        if previous is not None and _ROLE_RANK[role] < _ROLE_RANK[previous]:
            out.add(
                sec.heading.line,
                "put the %s section before the %s section: the sections keep the template order (%s)."
                % (_ROLE_NAME[role], _ROLE_NAME[previous], _TEMPLATE_ORDER),
            )
        previous = role
    return out.items


# ---------------------------------------------------------------------------
# R229: the opening callout's status and fact base lines
# ---------------------------------------------------------------------------


def check_r229(page, ctx):
    out = _Found("R229")
    opening = page.opening_callout()
    if opening is None:
        return out.items
    status = (labels.label("status", "en"), labels.label("status", "hu"))
    fact_base = (labels.label("fact-base", "en"), labels.label("fact-base", "hu"))
    states = sorted(set(labels.state_labels("en")) | set(labels.state_labels("hu")), key=len, reverse=True)
    for line, text in opening.body:
        glyph, name, rest = _lead(text)
        if _same_glyph(glyph, STATUS_GLYPH) and name in status:
            for state in states:
                after = _after_label(rest, state)
                if after is not None:
                    if not re.search(r"\w", after):
                        out.add(line, "follow the state label with one sentence on where the plan stands.")
                    break
        elif _same_glyph(glyph, LINK_GLYPH) and name in fact_base:
            link = LINK_RE.search(rest)
            if link is not None:
                first, _text_rest = split_leading_glyph(link.group(1).strip())
                if not _same_glyph(first, REGISTER_GLYPH):
                    out.add(line, "open the fact base link's text with the register glyph \U0001F4D2.")
    return out.items


# ---------------------------------------------------------------------------
# R231: the scope section
# ---------------------------------------------------------------------------


def _scope_where_findings(page, t, out):
    existing_ids = _all_row_ids(page)
    numbers = _section_numbers(page)
    for index, row in enumerate(t.rows):
        cell = _cell(row, WHERE_COLUMN)
        ids = ID_RE.findall(cell)
        refs = [r.rstrip(".") for r in _SECTION_REF_RE.findall(cell)]
        line = _row_line(t, index)
        # skeleton-plan.md:137 allows a pointer to `### ❓ Open questions`.
        _glyph, rest = split_leading_glyph(cell)
        if rest.strip() in _both("open-questions"):
            continue
        if not ids and not refs:
            out.add(line, "name in the 'Where' cell the section number or the ID that covers the item.")
            continue
        missing = [i for i in ids if i not in existing_ids] + [r for r in refs if r not in numbers]
        if missing:
            out.add(
                line,
                "the 'Where' cell names %s, which the plan does not have: cite a section number or an ID that exists."
                % ", ".join(missing),
            )


def check_r231(page, ctx):
    lang = ctx["lang"]
    out = _Found("R231")
    sec = scope_section(page)
    if sec is None:
        return out.items
    label = labels.heading("scope", lang)
    if not heading_matches_glyph_and_label(sec, SCOPE_GLYPH, label):
        out.add(
            sec.heading.line,
            "write the scope heading as '%s <n>. %s' (the number follows the page's own renumbering)."
            % (SCOPE_GLYPH + "\U0000FE0F", label),
        )
    t = first_table_in_section(page, sec)
    if t is not None:
        columns = labels.columns("scope", lang)
        if _header(t) != columns:
            out.add(t.header_line, "use the scope table columns %r." % (columns,))
        if len(t.header) > WHERE_COLUMN:
            _scope_where_findings(page, t, out)
    return out.items


# ---------------------------------------------------------------------------
# R232: the left-out callout
# ---------------------------------------------------------------------------


def check_r232(page, ctx):
    lang = ctx["lang"]
    out = _Found("R232")
    want = labels.label("left-out", lang)
    for callout in page.callouts:
        lead = _callout_lead(callout)
        if lead is None or not _same_glyph(lead[1], LEFT_OUT_GLYPH):
            continue
        first_line, _glyph, name, _rest = lead
        if callout.ctype != "info":
            out.add(callout.start_line, 'give the left-out callout tone="info".')
        if name != want:
            out.add(first_line, "open the left-out callout with %s **%s**." % (LEFT_OUT_GLYPH, want))
        for line, text in callout.body:
            if line <= first_line:
                continue
            item = _ITEM_RE.match(text)
            if not item:
                continue
            glyph, rest = split_leading_glyph(item.group(1).strip())
            if glyph is None:
                out.add(line, "open the item with a topic glyph: '- <glyph> **<Item>:** <why>'.")
            if not re.match(r"^\*\*[^*]+\*\*", rest):
                out.add(line, "give the item a bold lead-in: '- <glyph> **<Item>:** <why>'.")
    return out.items


# ---------------------------------------------------------------------------
# R233: the decision-log section
# ---------------------------------------------------------------------------


def check_r233(page, ctx):
    lang = ctx["lang"]
    out = _Found("R233")
    sec = decision_log_section(page)
    if sec is None:
        return out.items
    label = labels.heading("decision-log", lang)
    if not heading_matches_glyph_and_label(sec, DECISION_LOG_GLYPH, label):
        out.add(
            sec.heading.line,
            "write the decision-log heading as '%s <n>. %s' (the number follows the page's own renumbering)."
            % (DECISION_LOG_GLYPH, label),
        )
    t = first_table_in_section(page, sec)
    if t is not None:
        columns = labels.columns("decisions", lang)
        if _header(t) != columns:
            out.add(t.header_line, "use the decision-log table columns %r." % (columns,))
    return out.items


# ---------------------------------------------------------------------------
# R234: the facts section
# ---------------------------------------------------------------------------


def _lead_paragraph(page, sec):
    """(first line number, text) of the paragraph directly under the section
    heading, or None."""
    number = sec.heading.line + 1
    while number <= min(sec.end_line, page.n) and page.line(number).strip() == "":
        number += 1
    if number > min(sec.end_line, page.n) or page.line_kind[number - 1] != "paragraph":
        return None
    first = number
    parts = []
    while number <= min(sec.end_line, page.n) and page.line_kind[number - 1] == "paragraph":
        parts.append(page.line(number))
        number += 1
    return first, " ".join(parts)


def check_r234(page, ctx):
    lang = ctx["lang"]
    out = _Found("R234")
    sec = facts_section(page)
    if sec is None:
        return out.items
    if not heading_opens_with(sec, FACTS_GLYPH):
        out.add(
            sec.heading.line,
            "open the facts heading with %s and the section number: '## %s <n>. <the facts that shape the plan>'."
            % (FACTS_GLYPH, FACTS_GLYPH),
        )
    number = re.match(r"^(\d+)\.", sec.heading.text)
    t = first_table_in_section(page, sec)

    lead = _lead_paragraph(page, sec)
    if lead is None:
        out.add(sec.heading.line, "put one sentence under the heading that names, by ID, the facts that drive most decisions.")
    # An update carries the base's sentence word for word (skeleton-plan.md:139), so only a plan with no base is asked for the F ID.
    elif ctx.get("base") is None and not re.search(r"\bF\d+\b", lead[1]):
        out.add(lead[0], "cite by ID (F1) the facts that drive most decisions in this sentence.")

    subsections = [h for h in page.headings if h.level == 3 and sec.start_line <= h.line <= sec.end_line]
    if not subsections:
        out.add(
            t.header_line if t is not None else sec.heading.line,
            "put the facts table under a '### <n>.1 <all N facts, with source and consequence>' heading.",
        )
    else:
        sub = subsections[0]
        match = re.match(r"^(\d+)\.(\d+)(?:\s|$)", sub.text.strip())
        if not (match and match.group(2) == "1" and (number is None or match.group(1) == number.group(1))):
            out.add(
                sub.line,
                "write the subsection heading as '### %s.1 <all N facts, with source and consequence>'."
                % (number.group(1) if number else "<n>"),
            )

    if t is not None:
        columns = labels.columns("facts", lang)
        if _header(t) != columns:
            out.add(t.header_line, "use the facts table columns %r." % (columns,))
        for index, row in enumerate(t.rows):
            line = _row_line(t, index)
            if not FACT_ID_RE.match(_row_id(row)):
                out.add(line, "give every fact row an ID of the form F<n>.")
            if len(t.header) > CONSEQUENCE_COLUMN:
                cell = _cell(row, CONSEQUENCE_COLUMN)
                glyph, _rest = split_leading_glyph(cell)
                if not _same_glyph(glyph, ARROW_GLYPH):
                    out.add(line, "open the consequence with %s." % (ARROW_GLYPH + "\U0000FE0F"))
                if not re.search(r"\b[DGP]\d+\b", cell):
                    out.add(line, "cite the decision ID (D, G or P) the fact leads to in the consequence.")
    return out.items


# ---------------------------------------------------------------------------
# R235: the area sections and their Draft callouts
# ---------------------------------------------------------------------------


def check_r235(page, ctx):
    out = _Found("R235")
    roles = [(sec, section_role(page, sec)) for sec in page.sections()]
    facts_at = [i for i, (_s, role) in enumerate(roles) if role == "facts"]
    order_at = [i for i, (_s, role) in enumerate(roles) if role == "order"]
    for i, (sec, role) in enumerate(roles):
        if role != "area":
            continue
        if (facts_at and i < facts_at[0]) or (order_at and i > order_at[0]):
            out.add(
                sec.heading.line,
                "put the area section between the facts section and the order-of-the-work section.",
            )
    for callout in _draft_callouts(page):
        if callout.ctype != "warning":
            out.add(callout.start_line, 'give the Draft callout tone="warning".')
    return out.items


# ---------------------------------------------------------------------------
# R236: the user stories
# ---------------------------------------------------------------------------


def check_r236(page, ctx):
    lang = ctx["lang"]
    out = _Found("R236")
    headings_at = dict((h.line, h) for h in page.headings)
    label = labels.heading("user-stories", lang)
    for t in page.tables:
        if not _looks_like_story_table(t):
            continue
        columns = labels.columns("stories", lang)
        if _header(t) != columns:
            out.add(t.header_line, "use the user-story table columns %r." % (columns,))
        last = None  # the last row's number, when the last row has one
        previous = FIRST_STORY - 1
        for index, row in enumerate(t.rows):
            line = _row_line(t, index)
            match = STORY_ID_RE.match(_row_id(row))
            last = None
            if not match:
                out.add(line, "give every user story an ID of the form US<n>, counting up from US1.")
            else:
                number = int(match.group(1))
                last = number
                if number != previous + 1:
                    out.add(line, "number the user stories consecutively: this row should be US%d." % (previous + 1))
                previous = number
            if len(t.header) > ROLE_COLUMN:
                glyph, _rest = split_leading_glyph(_cell(row, ROLE_COLUMN))
                if glyph is None:
                    out.add(line, "open the role cell with a glyph.")
        above = _previous_nonblank(page, t.header_line)
        heading = headings_at.get(above) if above is not None else None
        if heading is None or heading.level != 3:
            continue
        match = re.match(r"^\d+\.\d+\s+(.*)$", heading.text.strip())
        text = match.group(1).strip() if match else None
        if text is None or not (text == label or text.startswith(label + ":")):
            out.add(
                heading.line,
                "write the heading as '### <n>.<m> %s: US1%sUS<k>', k being the last row's number."
                % (label, RANGE_DASH),
            )
        elif last is not None:
            expected = "US%d%sUS%d" % (FIRST_STORY, RANGE_DASH, last)
            if text[len(label) :].lstrip(":").strip() != expected:
                out.add(heading.line, "write the story range as %s: it ends at the last row." % expected)
    return out.items


# ---------------------------------------------------------------------------
# R237: the order of the work
# ---------------------------------------------------------------------------


def check_r237(page, ctx):
    lang = ctx["lang"]
    out = _Found("R237")
    sec = order_section(page)
    if sec is None:
        return out.items
    if not heading_opens_with(sec, ORDER_GLYPH):
        out.add(
            sec.heading.line,
            "open the order-of-the-work heading with %s and the section number: '## %s <n>. <order of the work>'."
            % (ORDER_GLYPH + "\U0000FE0F", ORDER_GLYPH + "\U0000FE0F"),
        )
    diagrams = components_in_section(page, sec, "Diagram")
    # A phases table in the section is not the measurement table.
    t = next((c for c in tables_in_section(page, sec) if _looks_like_measurement_table(c)), None)
    if not diagrams:
        out.add(sec.heading.line, "add the phase <Diagram> to the section.")
    if t is None:
        out.add(sec.heading.line, "add the measurement <Table> to the section.")
        return out.items
    if diagrams and t.header_line < diagrams[0].line:
        out.add(t.header_line, "put the phase diagram above the measurement table.")
    full, without_result = _measurement_columns(lang)
    if _header(t) not in (full, without_result):
        out.add(
            t.header_line,
            "use the measurement table columns %r, or %r without the Result column (it stands directly before %r)."
            % (full, without_result, full[-1]),
        )
    fresh = ctx.get("base") is None
    to_measure = _label_variants("TO MEASURE")
    for index, row in enumerate(t.rows):
        line = _row_line(t, index)
        if not MEASURE_ID_RE.match(_row_id(row)):
            out.add(line, "give every measurement row an ID of the form S<n>.")
        if not fresh or len(row) < len(without_result):
            continue
        if len(row) == len(full) and _cell(row, RESULT_COLUMN) != EMPTY_VALUE:
            out.add(line, "a plan with no base has no result yet: write %s in the Result cell." % EMPTY_VALUE)
        if row[-1].strip() not in to_measure:
            out.add(line, "a plan with no base has every measurement still to measure: write %s in the State cell." % _label_of("TO MEASURE", lang))
    return out.items


# ---------------------------------------------------------------------------
# R238: the risks section
# ---------------------------------------------------------------------------


def check_r238(page, ctx):
    lang = ctx["lang"]
    out = _Found("R238")
    sec = risks_section(page)
    if sec is None:
        return out.items
    label = labels.heading("risks", lang)
    if not heading_matches_glyph_and_label(sec, RISKS_GLYPH, label):
        out.add(
            sec.heading.line,
            "write the risks heading as '%s <n>. %s' (the number follows the page's own renumbering)."
            % (RISKS_GLYPH + "\U0000FE0F", label),
        )
    t = first_table_in_section(page, sec)
    if t is not None:
        columns = labels.columns("risks", lang)
        if _header(t) != columns:
            out.add(t.header_line, "use the risks table columns %r." % (columns,))
        for index, row in enumerate(t.rows):
            if not RISK_ID_RE.match(_row_id(row)):
                out.add(_row_line(t, index), "give every risk row an ID of the form K<n>.")
    return out.items


# ---------------------------------------------------------------------------
# R239, R251: the question form
# ---------------------------------------------------------------------------


def _recommended_findings(page, out, message_for):
    """Every `single` question needs exactly one recommended option."""
    for _form, question, line in _questions(page):
        if question.get("mode") != "single":
            continue
        count = len([o for o in _options(question) if o.get("recommended") is True])
        if count != 1:
            out.add(line, message_for(_text(question.get("id")), count))


def _recommended_message(question_id, count):
    return "give the single question %r exactly one recommended option, not %d." % (question_id, count)


def check_r239(page, ctx):
    out = _Found("R239")
    headings_at = dict((h.line, h) for h in _open_questions_headings(page))
    for form in _question_forms(page):
        above = _previous_nonblank(page, form.line)
        if above is None or above not in headings_at:
            out.add(form.line, "put the question form under a '### %s open questions' heading." % QUESTION_GLYPH)
    for _form, question, line in _questions(page):
        if not _text(question.get("title")).endswith("?"):
            out.add(line, "end the question's title with a question mark.")
        if not _text(question.get("mode")):
            out.add(line, "set the question's mode.")
        for option in _options(question):
            if not _text(option.get("detail")):
                out.add(line, "give every option a detail that says what choosing it changes.")
    _recommended_findings(page, out, _recommended_message)
    return out.items


def check_r251(page, ctx):
    out = _Found("R251")
    _recommended_findings(page, out, _recommended_message)
    t = first_table_in_section(page, risks_section(page))
    if t is None:
        return out.items
    questions = [q for _f, q, _l in _questions(page)]
    for index, row in enumerate(t.rows):
        if not RISK_ID_RE.match(_row_id(row)) or len(row) <= TOPIC_COLUMN:
            continue
        topic = row[TOPIC_COLUMN]
        for question in questions:
            option_labels = _option_labels(question)
            if option_labels and all(_contains_word(topic, o) for o in option_labels):
                out.add(
                    _row_line(t, index),
                    "the topic states the options of the question %r: an open decision goes in one place, "
                    "the form, so drop this row." % _text(question.get("id")),
                )
    return out.items


# ---------------------------------------------------------------------------
# R252: a risk row's proposal never points to the form
# ---------------------------------------------------------------------------


def check_r252(page, ctx):
    out = _Found("R252")
    t = first_table_in_section(page, risks_section(page))
    if t is None:
        return out.items
    question_ids = [_text(q.get("id")) for _f, q, _l in _questions(page)]
    question_ids = [i for i in question_ids if i]
    for index, row in enumerate(t.rows):
        if not RISK_ID_RE.match(_row_id(row)) or len(row) <= PROPOSAL_COLUMN:
            continue
        proposal = row[PROPOSAL_COLUMN]
        line = _row_line(t, index)
        points = QUESTION_GLYPH in proposal
        points = points or any(_contains_word(proposal, h) for h in _both("open-questions"))
        points = points or any(_contains_id(proposal, i) for i in question_ids)
        if points:
            out.add(
                line,
                "a risk row whose proposal only points to the question form is a second place: "
                "state the handling, or remove the row.",
            )
    return out.items


# ---------------------------------------------------------------------------
# R241, R242: the scope section holds the scope table and nothing else
# ---------------------------------------------------------------------------


def check_r241(page, ctx):
    sec = scope_section(page)
    if sec is not None and first_table_in_section(page, sec) is not None:
        return []
    scope_columns = (labels.columns("scope", "en"), labels.columns("scope", "hu"))
    for t in page.tables:
        if _header(t) in scope_columns:
            return []
    out = _Found("R241")
    line = sec.heading.line if sec is not None else (page.title_line_no or 1)
    out.add(line, "add the scope <Table>: the scope table is in every plan, whatever else is cut.")
    return out.items


def _goal_led(text):
    stripped = text.strip()
    item = _ITEM_RE.match(stripped)
    if item:
        stripped = item.group(1).strip()
    glyph, _rest = split_leading_glyph(stripped)
    return _same_glyph(glyph, GOAL_GLYPH)


_GOAL_MESSAGE = (
    "move this goal line to the opening callout's %s line: the scope section holds only "
    "the scope table and the left-out note." % GOAL_GLYPH
)


def check_r242(page, ctx):
    out = _Found("R242")
    sec = scope_section(page)
    if sec is None or page.doc is None:
        return out.items
    callouts_at = dict((c.start_line, c) for c in page.callouts)
    tables = 0
    left_out = 0
    for node in page.doc.nodes:
        if isinstance(node, mdx_page.Component):
            if not (sec.start_line <= node.line <= sec.end_line):
                continue
            callout = callouts_at.get(node.line) if node.name == "Callout" else None
            if node.name == "Table":
                tables += 1
                if tables > 1:
                    out.add(node.line, "the scope section holds only the scope table: move this table out.")
            elif callout is not None:
                lead = _callout_lead(callout)
                if lead is not None and _same_glyph(lead[1], LEFT_OUT_GLYPH):
                    left_out += 1
                    if left_out > 1:
                        out.add(node.line, "the scope section holds at most one left-out callout: merge this one into it.")
                else:
                    out.add(node.line, "the scope section holds only the scope table and the left-out callout: move this callout out.")
                for line, text in callout.body:
                    if _goal_led(text):
                        out.add(line, _GOAL_MESSAGE)
            else:
                out.add(node.line, "the scope section holds only the scope table and the left-out callout: move this block out.")
        else:
            in_block = False
            for line, text in node.lines:
                if not (sec.start_line <= line <= sec.end_line) or text.strip() == "":
                    in_block = False
                    continue
                if line == sec.heading.line or page.line_kind[line - 1] == "divider":
                    in_block = False
                    continue
                if _goal_led(text):
                    out.add(line, _GOAL_MESSAGE)
                elif not in_block:
                    out.add(line, "the scope section holds only the scope table and the left-out callout: move this text out.")
                in_block = True
    return out.items


# ---------------------------------------------------------------------------
# R244, R246, R259: the decision log's rows
# ---------------------------------------------------------------------------


def check_r244(page, ctx):
    lang = ctx["lang"]
    out = _Found("R244")
    t = first_table_in_section(page, decision_log_section(page))
    if t is None:
        return out.items
    existing = _all_row_ids(page)
    for index, row in enumerate(t.rows):
        rid = _row_id(row)
        line = _row_line(t, index)
        match = DGP_RE.match(rid)
        if not match:
            out.add(line, "give every decision-log row an ID of the form D<n>, G<n> or P<n>, not %r." % rid)
            continue
        cell = row[-1] if len(row) > 1 else ""
        letter = match.group(1)
        if letter == "D":
            word, _rest = _state_of(cell, ["USER"])
            if word is None:
                out.add(line, "row %s is a decision the user settled: its 'Who decided' cell is %s." % (rid, _label_of("USER", lang)))
        elif letter == "G":
            word, _rest = _state_of(cell, ["GIVEN"])
            if word is None:
                out.add(line, "row %s is a given: its 'Who decided' cell is %s." % (rid, _label_of("GIVEN", lang)))
        else:
            word, rest = _state_of(cell, ["PROPOSAL", "USER"])
            if word is None:
                out.add(
                    line,
                    "row %s is a proposal: its 'Who decided' cell opens with %s, or %s once the user accepted it."
                    % (rid, _label_of("PROPOSAL", lang), _label_of("USER", lang)),
                )
                continue
            cited = _cited_ids(rest)
            if not cited:
                out.add(line, "name in row %s, after the label, the IDs the proposal follows from." % rid)
            missing = sorted(i for i in cited if i not in existing)
            if missing:
                out.add(line, "row %s cites %s, which the plan does not have." % (rid, ", ".join(missing)))
    return out.items


def check_r246(page, ctx):
    if ctx.get("base") is not None:
        return []
    lang = ctx["lang"]
    out = _Found("R246")
    t = first_table_in_section(page, decision_log_section(page))
    if t is None:
        return out.items
    for index, row in enumerate(t.rows):
        rid = _row_id(row)
        cell = row[-1] if len(row) > 1 else ""
        user_label, _rest = _state_of(cell, ["USER"])
        if user_label is not None or (DGP_RE.match(rid) and rid.startswith("D")):
            out.add(
                _row_line(t, index),
                "a plan with no base has no decision the user settled: every choice in the first request is a "
                "given, so write row %s as a G row with %s." % (rid, _label_of("GIVEN", lang)),
            )
    return out.items


def check_r259(page, ctx):
    out = _Found("R259")
    t, rows = _decision_rows(page)
    if t is None:
        return out.items
    group = {"D": 0, "G": 1, "P": 2}
    previous = None
    for index, rid, letter, number in rows:
        key = (group[letter], number)
        if previous is not None and key < previous[0]:
            out.add(
                _row_line(t, index),
                "order the decision log D rows first, then G rows, then P rows, IDs ascending in each group: "
                "%s comes after %s." % (rid, previous[1]),
            )
        previous = (key, rid)
    return out.items


# ---------------------------------------------------------------------------
# R254, R255, R256: a risk is stated once
# ---------------------------------------------------------------------------


def check_r254(page, ctx):
    out = _Found("R254")
    option_labels = []
    for _form, question, _line in _questions(page):
        option_labels.extend(_option_labels(question))
    if not option_labels:
        return out.items
    for callout in _draft_callouts(page):
        for line, text in callout.body:
            if any(_contains_word(text, o) for o in option_labels):
                out.add(
                    line,
                    "say what the part waits on, naming the question by its heading and never with its options.",
                )
    return out.items


def check_r255(page, ctx):
    out = _Found("R255")
    sec = risks_section(page)
    t = first_table_in_section(page, sec)
    if t is not None and t.end_line is not None:
        for callout in page.callouts:
            if t.end_line < callout.start_line <= sec.end_line:
                out.add(
                    callout.start_line,
                    "no callout stands under the risks table: a risk is stated once, in its row.",
                )
    for callout in page.callouts:
        lead = _callout_lead(callout)
        if lead is None or not _same_glyph(lead[1], CAUTION_GLYPH):
            continue
        if any(re.search(r"\bK\d+\b", text) for _line, text in callout.body):
            out.add(
                callout.start_line,
                "a callout that states a risk the risks table holds is a second place: cite its K ID in the prose instead.",
            )
    return out.items


def check_r256(page, ctx):
    out = _Found("R256")
    t = first_table_in_section(page, scope_section(page))
    if t is None or len(t.header) <= WHERE_COLUMN:
        return out.items
    for index, row in enumerate(t.rows):
        cell = _cell(row, WHERE_COLUMN)
        if not re.search(r"\bK\d+\b", cell):
            continue
        rest = _SECTION_REF_RE.sub("", ID_RE.sub("", cell))
        if re.search(r"\w", rest):
            out.add(
                _row_line(t, index),
                "the 'Where' cell of a request item that names a risk holds the K ID and section numbers only.",
            )
    return out.items


# ---------------------------------------------------------------------------
# R261, R266, R270: the empty form, the empty table, the removed section
# ---------------------------------------------------------------------------


def check_r261(page, ctx):
    out = _Found("R261")
    form_lines = set(c.line for c in _question_forms(page))
    for form in _question_forms(page):
        attr = form.attrs.get("questions")
        if attr is not None and attr.ok and isinstance(attr.value, list) and not attr.value:
            out.add(form.line, "remove the question form and its heading: a form holds at least one question.")
    for h in _open_questions_headings(page):
        if _next_nonblank(page, h.line) not in form_lines:
            out.add(h.line, "put the question form directly under this heading, or remove the heading with it.")
    return out.items


def check_r266(page, ctx):
    out = _Found("R266")
    for comp in page.components_named("Table"):
        attr = comp.attrs.get("rows")
        if attr is not None and attr.ok and isinstance(attr.value, list) and not attr.value:
            out.add(comp.line, "remove this table: a table with no row carries nothing.")
    return out.items


def check_r270(page, ctx):
    out = _Found("R270")
    sec = risks_section(page)
    if sec is not None:
        holds = components_in_section(page, sec, "Table") or components_in_section(page, sec, "QuestionForm")
        if not holds:
            out.add(
                sec.heading.line,
                "remove the risks section, with the rule above its heading: it holds neither a risks table nor a question form.",
            )
    last = page.n
    while last > 0 and page.line(last).strip() == "":
        last -= 1
    if last > 0 and page.line_kind[last - 1] == "divider":
        out.add(last, "remove this closing rule: nothing follows it.")
    return out.items


# ---------------------------------------------------------------------------
# R280, R281: the facts and the user stories close their sections
# ---------------------------------------------------------------------------


def check_r280(page, ctx):
    out = _Found("R280")
    sec = facts_section(page)
    t = first_table_in_section(page, sec)
    if t is None or t.end_line is None:
        return out.items
    line = _first_block_after(page, t.end_line, sec.end_line)
    if line is not None:
        out.add(line, "the facts table comes last in its section: move this block above the sentence that names the facts.")
    return out.items


def check_r281(page, ctx):
    out = _Found("R281")
    headings_at = dict((h.line, h) for h in page.headings)
    for t in page.tables:
        if not _looks_like_story_table(t):
            continue
        above = _previous_nonblank(page, t.header_line)
        heading = headings_at.get(above) if above is not None else None
        if heading is None or heading.level != 3:
            out.add(t.header_line, "put the user stories directly under their own '###' heading.")
        sec = page.section_for_line(t.header_line)
        if sec is not None and t.end_line is not None:
            line = _first_block_after(page, t.end_line, sec.end_line)
            if line is not None:
                out.add(line, "the user stories close their section: move this block above the '###' heading of the stories.")
        if len(t.header) > ACCEPTANCE_COLUMN:
            for index, row in enumerate(t.rows):
                if _cell(row, ACCEPTANCE_COLUMN) == "":
                    out.add(_row_line(t, index), "give the story an acceptance a person can check.")
    return out.items


# ---------------------------------------------------------------------------
# R288: no legend table in a plan unless it uses the purple circle
# ---------------------------------------------------------------------------


def check_r288(page, ctx):
    out = _Found("R288")
    if any(PURPLE_GLYPH in line for line in page.lines):
        return out.items
    legend = (labels.columns("legend", "en"), labels.columns("legend", "hu"))
    for t in page.tables:
        if _header(t) in legend:
            out.add(t.header_line, "remove the legend table: the plan uses no colour that needs one.")
    return out.items


# ---------------------------------------------------------------------------
# Rule registration
# ---------------------------------------------------------------------------

_CHECKS = [
    ("R225", check_r225),
    ("R229", check_r229),
    ("R231", check_r231),
    ("R232", check_r232),
    ("R233", check_r233),
    ("R234", check_r234),
    ("R235", check_r235),
    ("R236", check_r236),
    ("R237", check_r237),
    ("R238", check_r238),
    ("R239", check_r239),
    ("R241", check_r241),
    ("R242", check_r242),
    ("R244", check_r244),
    ("R246", check_r246),
    ("R251", check_r251),
    ("R252", check_r252),
    ("R254", check_r254),
    ("R255", check_r255),
    ("R256", check_r256),
    ("R259", check_r259),
    ("R261", check_r261),
    ("R266", check_r266),
    ("R270", check_r270),
    ("R280", check_r280),
    ("R281", check_r281),
    ("R288", check_r288),
]

RULES = [Rule(rid, SOURCES[rid], fn, kinds=list(PLAN_KINDS), langs=None) for rid, fn in _CHECKS]
