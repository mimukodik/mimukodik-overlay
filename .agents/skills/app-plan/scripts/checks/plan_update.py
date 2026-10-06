"""R138, R243, R246, R258, R260, R262, R263, R265-R269, R272-R276, R278,
R285, R286 and R289: the plan-update rules (design.md:140,
skeleton-plan.md:131-142), each read against `--base`.

Every rule returns nothing when the check context holds no base page
(`ctx["base"]` is None). R138 applies to a page of any kind that has a base;
every other rule applies to a page of kind `plan`. The `--base` inheritance
filter (a finding the base page also has is left out) is `check_page`'s and
is not repeated here.

R246 and R266 are registered by `checks/plan.py` too, for their M part (a
fresh plan holds no user decision and no empty table). This module registers
both ids again for their Q part only; `plan` keeps their M part, and the pin
file of each module pins the id once.

The readings this module takes (the request text is not an input, so the
draft is compared with the base alone):

* a base row "stays" when the draft has a row with the same ID; a row that was
  renumbered is found by its other cells staying word for word;
* a `K` row is removed when its ID is not among the draft's `K` rows; a
  question is answered when its id is not in the draft's question form; a
  decision-log row is new when its ID is not in the base's log, and relabelled
  when its state label is another one than the base row's; a measurement is
  newly verified when its State was another label in the base and is the
  verified label in the draft;
* an ID is named by a cell or a line when it stands there as a whole token: a
  hyphen next to it is a boundary, so "S1-S3" names S1 and S3;
* a cell or a fact or decision text of the base may change only when it cited a
  removed `K` ID, or pointed at the open-questions heading that left with its
  form (R243, R278); which words it changes to is not read (R279 is left);
* R263 reads only "a removed K row comes with a new decision-log row"; R274
  reads the final parentheses of the `0. In short` bullets and their order (the
  bullets unchanged from the base first, the new ones after them); R289 reads an
  update whose returned results are all disproved or partly, and whether a
  text "only claims" a measurement is still to be done is not read;
* R285 is R274 and R275 restricted to the measurements that came back verified;
* R273 is its M part: the Result column stands directly before State, and a
  row still to measure holds the empty value in it.

Sections come from `checks.plan`'s public helpers (glyph and label first,
never a number); every label, heading, column and state label comes from
`checks.labels`. Ids and glyphs are the skeleton's own (skeleton-plan.md:
27-142, design.md:140).
"""

import difflib
import re

from checks import labels
from checks.plan import (
    DGP_RE,
    DRAFT_GLYPH,
    EMPTY_VALUE,
    ID_RE,
    MEASURE_ID_RE,
    PROPOSAL_COLUMN,
    QUESTION_GLYPH,
    RISK_ID_RE,
    ROW_ID_RE,
    SHORT_GLYPH,
    decision_log_section,
    facts_section,
    first_table_in_section,
    risks_section,
    scope_section,
    section_by_glyph_or_label,
    tables_in_section,
)
from check_page import LINK_RE, Finding, Rule, split_leading_glyph

# ---------------------------------------------------------------------------
# Sources: the Where column of each rule's inventory row
# ---------------------------------------------------------------------------

SOURCES = {
    "R138": "design.md:140",
    "R243": "skeleton-plan.md:131",
    "R246": "skeleton-plan.md:132",
    "R258": "skeleton-plan.md:135",
    "R260": "skeleton-plan.md:135",
    "R262": "skeleton-plan.md:136",
    "R263": "skeleton-plan.md:136",
    "R265": "skeleton-plan.md:136",
    "R266": "skeleton-plan.md:136",
    "R267": "skeleton-plan.md:137",
    "R268": "skeleton-plan.md:137",
    "R269": "skeleton-plan.md:137",
    "R272": "skeleton-plan.md:139",
    "R273": "skeleton-plan.md:139",
    "R274": "skeleton-plan.md:139",
    "R275": "skeleton-plan.md:139",
    "R276": "skeleton-plan.md:139",
    "R278": "skeleton-plan.md:139",
    "R285": "skeleton-plan.md:142",
    "R286": "skeleton-plan.md:142",
    "R289": "skeleton-plan.md:142",
}

NOT_CHECKED = [
    (
        "R263",
        "read against the base, a K row the update removed comes with a new "
        "decision-log row in the same update; which ID and label that row takes "
        "is not checked: a D row with the user label is right when the user "
        "settled the risk and a P row with the proposal label when a "
        "measurement did, and telling the two apart needs the request text, "
        "which the checker does not take; whether a risk is settled is judgement",
    ),
    (
        "R274",
        "the Q part is read (the `0. In short` bullets' final parentheses hold "
        "the ID of every new or relabelled D/P row and of every newly verified "
        "measurement with no such row, and the bullets unchanged from the base "
        "come first); whether a bullet names a settled item and states how it "
        "was settled is not checked, because it is judgement",
    ),
    (
        "R289",
        "the Q part is read (for an update whose only returned results are "
        "disproved or partly, the K row naming the measurement, every Draft "
        "callout and the `0. In short` bullets equal the base, and no D/P row is "
        "new, except a new P row citing no measurement and a new `0. In short` "
        "bullet ending only in the IDs of such rows); which text only claims the "
        "measurement is still to be done is not checked, because it is "
        "judgement, and the message that hands the update over is not on the "
        "page",
    ),
]

UPDATE_KINDS = ["plan"]

# The states the update rules read; each word is the English state label
# without its glyph, and both languages' labels come from the labels module.
S_USER = "USER"
S_TO_MEASURE = "TO MEASURE"
S_VERIFIED = "VERIFIED"
S_PARTLY = "PARTLY"
S_DISPROVED = "DISPROVED"
RETURNED_STATES = (S_VERIFIED, S_PARTLY, S_DISPROVED)
NOT_VERIFIED_RETURNED = (S_PARTLY, S_DISPROVED)

LANGS = ("en", "hu")

# Column positions of the template tables (skeleton-plan.md:39, :55, :69,
# :115): the decision log's Decision cell and the facts table's Fact cell are
# the second column, as is the scope table's "Where it is in the plan"; the
# risks table's "Proposal" is `checks.plan`'s PROPOSAL_COLUMN.
TEXT_COLUMN = 1
SCOPE_WHERE_COLUMN = 1
RISK_PROPOSAL_COLUMN = PROPOSAL_COLUMN

# The ID letters of the rows an update writes: `D` decision, `P` proposal
# (skeleton-plan.md:135-136, design.md:140).
NEW_ROW_LETTERS = "DP"
BULLET_MARKER = "- "  # a `0. In short` bullet (skeleton-plan.md:27-35)

_TOKEN_EDGE = r"A-Za-z0-9_"


def _state_words():
    """[(word, [label of each language])] in the order of the state list."""
    english = labels.state_labels("en")
    hungarian = labels.state_labels("hu")
    found = []
    for i, label in enumerate(english):
        variants = [label]
        if i < len(hungarian) and hungarian[i] not in variants:
            variants.append(hungarian[i])
        found.append((label.split(" ", 1)[-1], variants))
    return found


_STATES = _state_words()
# Only the two words `checks.plan` also needs are required: a template that
# renames another state label leaves the rules reading it silent, never failing.
for _needed in (S_USER, S_TO_MEASURE):
    if _needed not in [w for w, _v in _STATES]:
        raise RuntimeError("no state label ends in %r in labels.state_labels('en')" % _needed)


def _both(key):
    return set(labels.heading(key, lang) for lang in LANGS)


def _both_labels(key):
    return set(labels.label(key, lang) for lang in LANGS)


def _measurement_columns(lang):
    return labels.columns("measurements", lang)


_RESULT_NAMES = set(_measurement_columns(lang)[-2] for lang in LANGS)
_STATE_NAMES = set(_measurement_columns(lang)[-1] for lang in LANGS)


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


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _norm(text):
    return (text or "").replace("\U0000FE0F", "").strip()


def _has_token(text, identifier):
    """True when `identifier` stands in `text` as a whole token (a hyphen or a
    dash beside it is a boundary)."""
    pattern = r"(?<![%s])%s(?![%s])" % (_TOKEN_EDGE, re.escape(identifier), _TOKEN_EDGE)
    return re.search(pattern, text or "") is not None


def _cited_ids(text):
    """The IDs a text names, link texts kept and link targets dropped."""
    masked = LINK_RE.sub(lambda m: m.group(1), text or "")
    return set(ID_RE.findall(masked))


def _measure_ids(text):
    return set(i for i in _cited_ids(text) if MEASURE_ID_RE.match(i))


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


def _state_word(cell):
    """The state word whose label opens `cell` in either language, or None."""
    for word, variants in _STATES:
        for label in variants:
            if _after_label(cell, label) is not None:
                return word
    return None


def _lead(text):
    """(glyph or None, bold label or None) of a line `<glyph> **<label>** ...`."""
    glyph, rest = split_leading_glyph((text or "").strip())
    match = re.match(r"^\*\*([^*]+)\*\*", rest)
    return glyph, (match.group(1) if match else None)


def _first_by_id(rows):
    found = {}
    for row in rows:
        found.setdefault(row.id, row)
    return found


def _number_of(row_id):
    match = re.match(r"^[A-Z]{1,3}(\d+)$", row_id)
    return int(match.group(1)) if match else None


class _Row(object):
    """One row of a table: its stripped cells, its ID (first cell) and the
    line the row starts on."""

    def __init__(self, table, index):
        self.table = table
        self.cells = [c.strip() for c in table.rows[index]]
        self.id = self.cells[0].strip().strip("`").strip() if self.cells else ""
        if index < len(table.row_lines):
            self.line = table.row_lines[index]
        else:
            self.line = table.header_line

    def cell(self, index):
        return self.cells[index] if 0 <= index < len(self.cells) else ""

    def state_word(self):
        """The state word of the row's last cell that opens with a label."""
        for cell in reversed(self.cells[1:]):
            word = _state_word(cell)
            if word is not None:
                return word
        return None


def _rows_of(table):
    return [_Row(table, i) for i in range(len(table.rows))]


def _id_rows(page):
    """Every row of every table whose first cell is an ID."""
    found = []
    for table in page.tables:
        for row in _rows_of(table):
            if ROW_ID_RE.match(row.id):
                found.append(row)
    return found


def _title_line(page):
    return page.title_line_no or 1


def _header(table):
    return [c.strip() for c in table.header]


# ---------------------------------------------------------------------------
# What each page holds, found by glyph and label (never by number)
# ---------------------------------------------------------------------------


def _decision_rows(page):
    """(table, [rows with a D, G or P ID]) of the decision log."""
    table = first_table_in_section(page, decision_log_section(page))
    rows = []
    if table is not None:
        rows = [r for r in _rows_of(table) if DGP_RE.match(r.id)]
    return table, rows


def _decision_line(page):
    """The line a finding about the decision log's missing rows sits on: its
    table's tag, else its heading, else the title."""
    table, _rows = _decision_rows(page)
    if table is not None:
        return table.header_line
    section = decision_log_section(page)
    if section is not None:
        return section.start_line
    return _title_line(page)


def _risks_line(page, fallback):
    """The line a finding about a missing K row sits on: the tag of the table
    that holds the K rows, else the risks heading, else `fallback`."""
    for row in _id_rows(page):
        if RISK_ID_RE.match(row.id):
            return row.table.header_line
    section = risks_section(page)
    if section is not None:
        table = first_table_in_section(page, section)
        return table.header_line if table is not None else section.start_line
    return fallback


def _looks_like_facts(table):
    if _header(table) in (labels.columns("facts", "en"), labels.columns("facts", "hu")):
        return True
    return any(re.match(r"^F\d+$", (r[0] if r else "").strip().strip("`").strip()) for r in table.rows)


def _facts_table(page):
    section = facts_section(page)
    if section is None:
        return None
    tables = tables_in_section(page, section)
    for table in tables:
        if _looks_like_facts(table):
            return table
    return tables[0] if tables else None


def _is_measurement_table(table):
    header = _header(table)
    for lang in LANGS:
        full = _measurement_columns(lang)
        if header in (full, full[:-2] + full[-1:]):
            return True
    return any(MEASURE_ID_RE.match((r[0] if r else "").strip().strip("`").strip()) for r in table.rows)


def _column_index(table, names):
    for i, name in enumerate(_header(table)):
        if name in names:
            return i
    return None


def _measurements(page):
    """{S id: (state word or None, row)} of every measurement table row."""
    found = {}
    for table in page.tables:
        if not _is_measurement_table(table):
            continue
        state_index = _column_index(table, _STATE_NAMES)
        for row in _rows_of(table):
            if not MEASURE_ID_RE.match(row.id):
                continue
            if state_index is not None and state_index < len(row.cells):
                word = _state_word(row.cells[state_index])
            else:
                word = row.state_word()
            found.setdefault(row.id, (word, row))
    return found


def _questions(page):
    """{question id: (question dict, the line it starts on)} of every form."""
    found = {}
    for form in page.components_named("QuestionForm"):
        attr = form.attrs.get("questions")
        if attr is None or not attr.ok or not isinstance(attr.value, list):
            continue
        for i, question in enumerate(attr.value):
            if not isinstance(question, dict) or not isinstance(question.get("id"), str):
                continue
            line = attr.item_lines[i] if i < len(attr.item_lines) else form.line
            found.setdefault(question["id"], (question, line))
    return found


def _has_open_questions_heading(page):
    for h in page.headings:
        if h.level != 3:
            continue
        glyph_ok = h.glyph is not None and _norm(h.glyph) == _norm(QUESTION_GLYPH)
        if glyph_ok or h.text.strip() in _both("open-questions"):
            return True
    return False


class _Callout(object):
    """A callout with the id of its component, its first content line and the
    IDs its text names."""

    def __init__(self, callout, ident):
        self.start_line = callout.start_line
        self.id = ident
        self.body = callout.body
        _line, first = callout.first_content_line()
        self.first_text = (first or "").strip()
        self.glyph, self.name = _lead(self.first_text)
        self.text = "\n".join(t for (_n, t) in callout.body).strip()
        self.cited = _cited_ids(self.text)

    def is_led_by(self, key):
        return (
            self.glyph is not None
            and _norm(self.glyph) == _norm(DRAFT_GLYPH)
            and self.name in _both_labels(key)
        )

    def same_as(self, other):
        return (self.id is not None and self.id == other.id) or self.text == other.text


def _callouts(page):
    ids = {}
    for comp in page.components_named("Callout"):
        value = comp.value("id")
        ids[comp.line] = value if isinstance(value, str) else None
    return [_Callout(c, ids.get(c.start_line)) for c in page.callouts]


def _draft_callouts(callouts):
    return [c for c in callouts if c.is_led_by("draft")]


def _preliminary_callouts(callouts):
    return [c for c in callouts if c.is_led_by("preliminary")]


def _in_short(page):
    """(section, callout or None, [(line, text) of its `- ` bullets]) of the
    `0. In short` section, or None when the page has none."""
    section = section_by_glyph_or_label(page, SHORT_GLYPH, _both("in-short"))
    if section is None:
        return None
    callout = None
    for candidate in page.callouts:
        if section.start_line <= candidate.start_line <= section.end_line:
            callout = candidate
            break
    bullets = []
    if callout is not None:
        for line, text in callout.body:
            if text.strip().startswith(BULLET_MARKER):
                bullets.append((line, text.strip()))
    return section, callout, bullets


def _bullet_ids(text):
    """The IDs in a bullet's final parentheses (a period after them, or one
    before them, is left alone)."""
    match = re.search(r"\(([^()]*)\)[\s.]*$", (text or "").strip())
    if match is None:
        return set()
    return _cited_ids(match.group(1))


def _aligned(base, page):
    """[((base line, text), kind, [(draft line, text)])] for every non-blank
    base line, from a line diff of the two pages: `equal` (the same line),
    `replace` (the line or block it became) or `delete`."""
    base_lines = [(n, t.strip()) for n, t in enumerate(base.lines, 1) if t.strip()]
    lines = [(n, t.strip()) for n, t in enumerate(page.lines, 1) if t.strip()]
    matcher = difflib.SequenceMatcher(None, [t for _n, t in base_lines], [t for _n, t in lines], autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        for k in range(i1, i2):
            if tag == "equal":
                out.append((base_lines[k], "equal", [lines[j1 + k - i1]]))
            elif tag == "replace":
                if i2 - i1 == j2 - j1:
                    out.append((base_lines[k], "replace", [lines[j1 + k - i1]]))
                else:
                    out.append((base_lines[k], "replace", lines[j1:j2]))
            else:
                out.append((base_lines[k], "delete", []))
    return out


# ---------------------------------------------------------------------------
# The update: what the draft changed against its base
# ---------------------------------------------------------------------------


class _Update(object):
    def __init__(self, page, base):
        self.page = page
        self.base = base

        self.base_id_rows = _id_rows(base)
        self.id_rows = _id_rows(page)

        self.base_dec_table, self.base_dec = _decision_rows(base)
        self.dec_table, self.dec = _decision_rows(page)
        base_dec_by_id = _first_by_id(self.base_dec)
        self.new_dp = [r for r in self.dec if r.id[0] in NEW_ROW_LETTERS and r.id not in base_dec_by_id]
        self.changed_dp = list(self.new_dp)
        for row in self.dec:
            old = base_dec_by_id.get(row.id)
            if old is None or row.id[0] not in NEW_ROW_LETTERS:
                continue
            before, after = old.state_word(), row.state_word()
            if before is not None and after is not None and before != after:
                self.changed_dp.append(row)

        # skeleton-plan.md:139: a base row the update rewrote to settle a measurement is a
        # row it wrote for that measurement.
        self.rewritten_dp = [
            row
            for row in self.dec
            if row.id in base_dec_by_id
            and row.id[0] in NEW_ROW_LETTERS
            and row.cell(1) != base_dec_by_id[row.id].cell(1)
        ]

        self.base_k = _first_by_id([r for r in self.base_id_rows if RISK_ID_RE.match(r.id)])
        self.k = _first_by_id([r for r in self.id_rows if RISK_ID_RE.match(r.id)])
        self.removed_k = [i for i in self.base_k if i not in self.k]

        self.base_q = _questions(base)
        self.q = _questions(page)
        self.answered = [i for i in self.base_q if i not in self.q]
        self.pointer_texts = sorted(_both("open-questions"))
        self.pointer_gone = _has_open_questions_heading(base) and not _has_open_questions_heading(page)

        self.base_meas = _measurements(base)
        self.meas = _measurements(page)
        self.newly_verified = []
        self.returned = {}
        for sid, (word, _row) in self.meas.items():
            if sid not in self.base_meas:
                continue
            before = self.base_meas[sid][0]
            if word == S_VERIFIED and before is not None and before != S_VERIFIED:
                self.newly_verified.append(sid)
            if word in RETURNED_STATES and before is not None and before != word:
                self.returned[sid] = word

        self.base_callouts = _callouts(base)
        self.callouts = _callouts(page)

    def new_dp_ids(self):
        return [r.id for r in self.new_dp]

    def points_at_answered(self, text):
        """True when a base text points at the open-questions heading that
        left the page with its form."""
        return self.pointer_gone and any(p in (text or "") for p in self.pointer_texts)

    def cites_removed(self, text):
        return any(_has_token(text, k) for k in self.removed_k)

    def repointable(self, text):
        """True when a base text may change: it cited a removed K row or the
        answered question's heading."""
        return self.cites_removed(text) or self.points_at_answered(text)

    def cites_new_row(self, text):
        return any(_has_token(text, i) for i in self.new_dp_ids())

    def rows_citing(self, sid):
        """The rows the update wrote for `sid`: the new or relabelled D/P rows
        and the base rows it rewrote to settle the measurement."""
        written = self.changed_dp + [r for r in self.rewritten_dp if r not in self.changed_dp]
        return [r for r in written if any(_has_token(c, sid) for c in r.cells[1:])]

    def bullet_needs(self, measurements=None):
        """The IDs a bullet of `0. In short` has to end with: the new or
        relabelled D/P rows, and each newly verified measurement with no such
        row (only those measurements when `measurements` is given)."""
        need = []
        if measurements is None:
            need.extend(r.id for r in self.changed_dp)
            pool = self.newly_verified
        else:
            pool = measurements
        for sid in pool:
            rows = self.rows_citing(sid)
            if measurements is not None:
                need.extend(r.id for r in rows)
            if not rows:
                need.append(sid)
        seen = []
        for identifier in need:
            if identifier not in seen:
                seen.append(identifier)
        return seen


def _update(page, ctx):
    base = ctx.get("base")
    if base is None:
        return None
    cached = getattr(page, "_plan_update", None)
    if cached is not None and cached[0] is base:
        return cached[1]
    update = _Update(page, base)
    page._plan_update = (base, update)
    return update


# ---------------------------------------------------------------------------
# R138: a row keeps its ID
# ---------------------------------------------------------------------------


def _renumbered(base_rows, rows):
    """[(draft row, the base ID its other cells still hold)] for a draft row
    whose cells after the ID equal those of a base row with another ID."""
    found = []
    for row in rows:
        rest = row.cells[1:]
        if not any(rest):
            continue
        same = [b for b in base_rows if b.cells[1:] == rest]
        if same and all(b.id != row.id for b in same):
            found.append((row, same[0].id))
    return found


def check_r138(page, ctx):
    base = ctx.get("base")
    if base is None:
        return []
    out = _Found("R138")
    for row, old_id in _renumbered(_id_rows(base), _id_rows(page)):
        out.add(
            row.line,
            "row %s holds the cells the base gave to %s: a row keeps its ID when the document is updated or "
            "rewritten, so write it as %s again." % (row.id, old_id, old_id),
        )
    return out.items


# ---------------------------------------------------------------------------
# R243: an update adds no row to the scope table
# ---------------------------------------------------------------------------


def check_r243(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R243")
    table = first_table_in_section(page, scope_section(page))
    base_table = first_table_in_section(upd.base, scope_section(upd.base))
    if table is None or base_table is None:
        return out.items
    base_rows = _rows_of(base_table)
    rows = _rows_of(table)
    pool = {}
    for row in base_rows:
        pool.setdefault(row.id, []).append(row)
    matched = []
    for row in rows:
        stock = pool.get(row.id)
        if stock:
            matched.append((row, stock.pop(0)))
        else:
            out.add(
                row.line,
                "the scope table maps the request the plan was written for: an update adds no row to it and "
                "changes no first cell, so remove row %r or restore its base cell." % row.id[:40],
            )
    gone = [r for stock in pool.values() for r in stock]
    if gone:
        out.add(
            table.header_line,
            "the scope table lost the row %r of the base: an update removes no row from it." % gone[0].id[:40],
        )
    for row, old in matched:
        if row.cell(SCOPE_WHERE_COLUMN) != old.cell(SCOPE_WHERE_COLUMN) and not upd.repointable(
            old.cell(SCOPE_WHERE_COLUMN)
        ):
            out.add(
                row.line,
                "the scope row %r changes its place in the plan, but it cites no removed K row and no answered "
                "question: only a re-pointed ID may change here." % row.id[:40],
            )
    return out.items


# ---------------------------------------------------------------------------
# R246 (Q part): a decision the user settled settles something held open
# ---------------------------------------------------------------------------


def check_r246(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R246")
    base_ids = set(r.id for r in upd.base_dec)
    base_proposals = set(r.id for r in upd.base_dec if r.id.startswith("P"))
    available = len(upd.removed_k) + len(upd.answered)
    candidates = []
    for row in upd.dec:
        if row.id in base_ids or row.state_word() != S_USER:
            continue
        text = " ".join(row.cells[1:-1])
        if any(_has_token(text, p) for p in base_proposals):
            continue
        candidates.append(row)
    for row in candidates[available:]:
        out.add(
            row.line,
            "row %s carries the user label but settles no question, risk row or proposal the base held open: "
            "a choice the request states about something the plan did not hold open is a given." % row.id,
        )
    return out.items


# ---------------------------------------------------------------------------
# R258: the form keeps the questions that have no answer, as they were
# ---------------------------------------------------------------------------


def check_r258(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R258")
    for qid, (question, _line) in upd.base_q.items():
        if qid not in upd.q:
            continue
        current, line = upd.q[qid]
        if current != question:
            out.add(
                line,
                "question %r has no answer, so it stays in the form exactly as the base had it (title, options, "
                "recommended flag)." % qid,
            )
    return out.items


# ---------------------------------------------------------------------------
# R260: a removed K ID is never given to a new risk
# ---------------------------------------------------------------------------


def check_r260(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R260")
    numbers = [n for n in (_number_of(i) for i in upd.base_k) if n is not None]
    if not numbers:
        return out.items
    highest = max(numbers)
    for kid, row in upd.k.items():
        number = _number_of(kid)
        if kid in upd.base_k or number is None:
            continue
        if number <= highest:
            out.add(
                row.line,
                "a new risk takes an ID above the base's highest K ID (K%d), never a removed or free lower one, so "
                "a search for a removed ID finds nothing." % highest,
            )
    return out.items


# ---------------------------------------------------------------------------
# R262, R263, R265: a settled risk leaves with its new row
# ---------------------------------------------------------------------------


def _shortfall_message(ids):
    return (
        "the K row %s left the risks table with no new row in the decision log: the removal and the new row are "
        "one change." % ", ".join(ids)
    )


def check_r262(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R262")
    removed = []
    for kid, base_row in upd.base_k.items():
        named = _measure_ids(base_row.cell(RISK_PROPOSAL_COLUMN))
        if not named or not all(upd.meas.get(s, (None,))[0] == S_VERIFIED for s in named):
            continue
        if kid in upd.k:
            out.add(
                upd.k[kid].line,
                "every measurement row %s names came back verified, so the risk is settled: remove this row from "
                "the risks table and write it as a new row of the decision log." % kid,
            )
        else:
            removed.append(kid)
    if removed and len(upd.new_dp) < len(removed):
        out.add(_decision_line(page), _shortfall_message(removed))
    return out.items


def check_r263(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R263")
    if upd.removed_k and not upd.new_dp:
        out.add(_decision_line(page), _shortfall_message(upd.removed_k))
    return out.items


def check_r265(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R265")
    for kid, base_row in upd.base_k.items():
        row = upd.k.get(kid)
        if row is not None and row.cells != base_row.cells:
            out.add(
                row.line,
                "the K row %s stays only byte-identical to the base: a settled row is never kept relabelled or "
                "reworded, and an unsettled one is left alone." % kid,
            )
    if len(upd.removed_k) > len(upd.new_dp):
        out.add(_decision_line(page), _shortfall_message(upd.removed_k))
    return out.items


# ---------------------------------------------------------------------------
# R266 (Q part): the K rows that stay keep their IDs
# ---------------------------------------------------------------------------


def check_r266(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R266")
    base_rows = list(upd.base_k.values())
    rows = [r for r in upd.id_rows if RISK_ID_RE.match(r.id)]
    for row, old_id in _renumbered(base_rows, rows):
        out.add(
            row.line,
            "the K row %s holds the cells of the base row %s: the K rows that stay keep their IDs, because the prose "
            "cites rows by ID." % (row.id, old_id),
        )
    return out.items


# ---------------------------------------------------------------------------
# R267, R268, R269: every citation of the removed K row is re-pointed
# ---------------------------------------------------------------------------


def _base_citing_lines(upd):
    """[((base line, text), kind, partners)] of the base lines that cited a
    removed K ID or pointed at the answered question's heading."""
    if not upd.removed_k and not upd.pointer_gone:
        return []
    found = []
    for item in _aligned(upd.base, upd.page):
        text = item[0][1]
        if upd.cites_removed(text) or upd.points_at_answered(text):
            found.append(item)
    return found


def check_r267(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R267")
    for (_bline, _btext), kind, partners in _base_citing_lines(upd):
        if kind == "delete" or not partners:
            continue
        if kind == "replace" and any(upd.cites_new_row(t) for _n, t in partners):
            continue
        out.add(
            partners[0][0],
            "this line cited a removed K row or the answered question and has to cite the ID of the new "
            "decision-log row in its place%s." % (" (new: %s)" % ", ".join(upd.new_dp_ids()) if upd.new_dp else ""),
        )
    return out.items


def check_r268(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R268")
    for (_bline, btext), kind, partners in _base_citing_lines(upd):
        if kind != "replace":
            continue
        if upd.cites_removed(btext):
            for number, text in partners:
                if upd.cites_new_row(text) and upd.cites_removed(text):
                    out.add(
                        number,
                        "the old ID does not stay beside the new one: remove the removed K ID from this line and keep "
                        "the new row's ID.",
                    )
        if any(upd.cites_new_row(t) for _n, t in partners):
            continue
        # In a many-line hunk the partner that gained an S ID may have replaced another base line, so only a one-to-one replacement is judged.
        if len(partners) != 1:
            continue
        before = _measure_ids(btext)
        for number, text in partners:
            if _measure_ids(text) - before:
                out.add(
                    number,
                    "the measurement's S ID does not stand in for the new ID: cite the new decision-log row here, "
                    "because the S row says what was measured and the new row what it settled.",
                )
                break
    return out.items


def check_r269(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R269")
    for number, text in enumerate(page.lines, 1):
        for kid in upd.removed_k:
            if _has_token(text, kid):
                out.add(
                    number,
                    "%s was removed from the risks table: no text of the finished plan cites it, so cite the new "
                    "row's ID instead." % kid,
                )
    return out.items


# ---------------------------------------------------------------------------
# R272, R278: no other row, no rewritten row
# ---------------------------------------------------------------------------


def _fact_rows(page):
    table = _facts_table(page)
    if table is None:
        return None, []
    return table, _rows_of(table)


def check_r272(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R272")
    base_table, base_rows = _fact_rows(upd.base)
    table, rows = _fact_rows(page)
    base_ids = set(r.id for r in base_rows)
    ids = set(r.id for r in rows)
    if base_table is None:
        return out.items
    for row in rows:
        if row.id not in base_ids:
            out.add(
                row.line,
                "an update adds no fact row: the result has its own cell, so remove row %r." % row.id[:40],
            )
    gone = [r.id for r in base_rows if r.id not in ids]
    if gone:
        line = table.header_line if table is not None else _title_line(page)
        out.add(line, "the facts table lost the row %s of the base: an update removes no fact." % ", ".join(gone))
    return out.items


def check_r278(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R278")
    _bt, base_facts = _fact_rows(upd.base)
    _t, facts = _fact_rows(page)
    pairs = [(upd.base_dec, upd.dec, "decision"), (base_facts, facts, "fact")]
    for base_rows, rows, kind in pairs:
        by_id = _first_by_id(base_rows)
        for row in rows:
            old = by_id.get(row.id)
            if old is None or row.cell(TEXT_COLUMN) == old.cell(TEXT_COLUMN):
                continue
            if upd.repointable(old.cell(TEXT_COLUMN)):
                continue
            out.add(
                row.line,
                "the %s cell of row %s is never rewritten to say an item is settled or done: keep the base text, "
                "changing only a re-pointed ID." % (kind, row.id),
            )
    return out.items


# ---------------------------------------------------------------------------
# R273 (M part): the Result column stands directly before State
# ---------------------------------------------------------------------------


def check_r273(page, ctx):
    if ctx.get("base") is None:
        return []
    out = _Found("R273")
    for table in page.tables:
        if not _is_measurement_table(table):
            continue
        result_index = _column_index(table, _RESULT_NAMES)
        state_index = _column_index(table, _STATE_NAMES)
        if result_index is None or state_index is None:
            continue
        if result_index != state_index - 1:
            out.add(
                table.header_line,
                "put the Result column directly before the State column of this measurement table.",
            )
            continue
        for row in _rows_of(table):
            if state_index >= len(row.cells) or _state_word(row.cells[state_index]) != S_TO_MEASURE:
                continue
            if row.cell(result_index) != EMPTY_VALUE:
                out.add(
                    row.line,
                    "row %s is still to measure, so its Result cell holds the empty value %s." % (row.id, EMPTY_VALUE),
                )
    return out.items


# ---------------------------------------------------------------------------
# R274, R285: the `0. In short` bullets cite the rows the update wrote
# ---------------------------------------------------------------------------


def _missing_bullets(upd, need):
    """(callout line, [IDs no bullet ends with]) or None when the page has no
    `0. In short` callout or nothing is missing."""
    found = _in_short(upd.page)
    if found is None:
        return None
    _section, callout, bullets = found
    cited = set()
    for _line, text in bullets:
        cited |= _bullet_ids(text)
    missing = [i for i in need if i not in cited]
    if not missing:
        return None
    line = callout.start_line if callout is not None else found[0].start_line
    return line, missing


def _rewrites(base_texts, texts):
    """The indexes of `texts` that stand in place of one of `base_texts`:
    each base bullet takes the most similar bullet not taken yet."""
    taken = set()
    for old in base_texts:
        best, best_ratio = None, -1.0
        for j, text in enumerate(texts):
            if j in taken:
                continue
            ratio = difflib.SequenceMatcher(None, old, text, autojunk=False).ratio()
            if ratio > best_ratio:
                best, best_ratio = j, ratio
        if best is not None:
            taken.add(best)
    return taken


def _bullet_kinds(upd):
    """[(line, kind)] of the draft's bullets against the base's: `equal` (the
    same bullet), `rewritten` (a bullet in place of a base one) or `new`."""
    base_found = _in_short(upd.base)
    found = _in_short(upd.page)
    if found is None:
        return []
    base_texts = [t for _n, t in base_found[2]] if base_found else []
    bullets = found[2]
    matcher = difflib.SequenceMatcher(None, base_texts, [t for _n, t in bullets], autojunk=False)
    kinds = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        rewrites = set()
        if tag == "replace":
            rewrites = _rewrites(base_texts[i1:i2], [t for _n, t in bullets[j1:j2]])
        for j in range(j1, j2):
            if tag == "equal":
                kind = "equal"
            elif tag == "replace" and (j - j1) in rewrites:
                kind = "rewritten"
            else:
                kind = "new"
            kinds.append((bullets[j][0], kind))
    return kinds


def check_r274(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R274")
    if _in_short(page) is None:
        return out.items
    missing = _missing_bullets(upd, upd.bullet_needs())
    if missing is not None:
        line, ids = missing
        out.add(
            line,
            "no bullet of `0. In short` ends in parentheses with %s: each new or relabelled decision-log row, and "
            "each verified measurement with no such row, gets a bullet." % ", ".join(ids),
        )
    kinds = _bullet_kinds(upd)
    last_equal = max([i for i, (_l, k) in enumerate(kinds) if k == "equal"] or [-1])
    for i, (line, kind) in enumerate(kinds):
        if kind == "new" and i < last_equal:
            out.add(
                line,
                "a new bullet goes after the callout's last: the bullets unchanged from the base come first.",
            )
    return out.items


def check_r285(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R285")
    if not upd.newly_verified:
        return out.items
    missing = _missing_bullets(upd, upd.bullet_needs(upd.newly_verified))
    if missing is not None:
        line, ids = missing
        out.add(
            line,
            "a measurement that came back verified is a settled item: a bullet of `0. In short` has to end in "
            "parentheses with %s." % ", ".join(ids),
        )
    settled = set(upd.newly_verified)
    for base_callout in _draft_callouts(upd.base_callouts):
        if not base_callout.cited or not base_callout.cited <= settled:
            continue
        for callout in _draft_callouts(upd.callouts):
            if callout.same_as(base_callout):
                out.add(
                    callout.start_line,
                    "this Draft callout waits on a measurement that came back verified alone: remove it.",
                )
                break
    return out.items


# ---------------------------------------------------------------------------
# R275: a Draft callout that waits on a settled item alone goes
# ---------------------------------------------------------------------------


def check_r275(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R275")
    settled = set(upd.removed_k) | set(upd.newly_verified)
    for base_callout in _draft_callouts(upd.base_callouts):
        if not base_callout.cited or not base_callout.cited <= settled:
            continue
        for callout in _draft_callouts(upd.callouts):
            if callout.same_as(base_callout):
                out.add(
                    callout.start_line,
                    "this Draft callout waits on %s alone, which the update settled: remove it."
                    % ", ".join(sorted(base_callout.cited)),
                )
                break
    return out.items


# ---------------------------------------------------------------------------
# R276: a surviving heading keeps its glyph and number
# ---------------------------------------------------------------------------


class _Head(object):
    def __init__(self, heading, rank):
        self.heading = heading
        self.rank = rank
        self.line = heading.line
        self.glyph = _norm(heading.glyph) or None
        text = heading.text.strip()
        match = re.match(r"^(\d+)\.\s+(.*)$", text)
        sub = re.match(r"^(\d+)\.(\d+)\.?\s+(.*)$", text)
        self.number = None
        self.sub_number = None
        self.label = text
        if sub:
            self.number = int(sub.group(1))
            self.sub_number = int(sub.group(2))
            self.label = sub.group(3).strip()
        elif match:
            self.number = int(match.group(1))
            self.label = match.group(2).strip()


def _heads(page, level):
    return [_Head(h, rank) for rank, h in enumerate(h for h in page.headings if h.level == level)]


def _pair_heads(base_heads, heads):
    """[(base head, draft head)]: glyph and label together first, then glyph
    alone, then label alone."""
    used = set()
    pairs = []
    rules = (
        lambda b, d: b.glyph is not None and b.glyph == d.glyph and b.label == d.label,
        lambda b, d: b.glyph is not None and b.glyph == d.glyph,
        lambda b, d: b.label != "" and b.label == d.label,
    )
    taken = set()
    for rule in rules:
        for b in base_heads:
            if id(b) in taken:
                continue
            for d in heads:
                if id(d) in used:
                    continue
                if rule(b, d):
                    used.add(id(d))
                    taken.add(id(b))
                    pairs.append((b, d))
                    break
    return pairs


def check_r276(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R276")
    for b, d in _pair_heads(_heads(upd.base, 2), _heads(page, 2)):
        if b.glyph != d.glyph:
            out.add(d.line, "a surviving heading keeps its glyph: the base's heading had %s." % (b.glyph or "none"))
        if b.number is not None and d.number is not None:
            expected = b.number + (d.rank - b.rank)
            if d.number != expected:
                out.add(
                    d.line,
                    "a surviving heading keeps its number, renumbered after a removed section only: this one is "
                    "number %d, so write %d." % (d.number, expected),
                )
    level2 = _heads(page, 2)
    base_subs = [h for h in _heads(upd.base, 3) if h.sub_number is not None]
    subs = [h for h in _heads(page, 3) if h.sub_number is not None]
    used = set()
    for b in base_subs:
        for d in subs:
            if id(d) in used or d.label != b.label:
                continue
            used.add(id(d))
            parents = [p for p in level2 if p.line < d.line]
            if parents and parents[-1].number is not None and parents[-1].number != d.number:
                out.add(
                    d.line,
                    "a subsection number starts with its section's number: this one sits under section %d."
                    % parents[-1].number,
                )
            break
    return out.items


# ---------------------------------------------------------------------------
# R286 (M part): no Preliminary callout the base did not have
# ---------------------------------------------------------------------------


def check_r286(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R286")
    base_callouts = _preliminary_callouts(upd.base_callouts)
    for callout in _preliminary_callouts(upd.callouts):
        if not any(callout.same_as(b) for b in base_callouts):
            out.add(
                callout.start_line,
                "an update adds no Preliminary callout: the state label already marks a partly result as unfinished.",
            )
    return out.items


# ---------------------------------------------------------------------------
# R289: a disproved or partly measurement settles nothing by itself
# ---------------------------------------------------------------------------


def _lost_callouts(base_callouts, texts, drafts):
    """The base callouts whose text is not in the draft and that no draft
    callout replaces under the same id (a replaced one is flagged there)."""
    lost = []
    for callout in base_callouts:
        if callout.text in texts:
            continue
        if any(callout.id is not None and callout.id == d.id for d in drafts):
            continue
        lost.append(callout)
    return lost


def check_r289(page, ctx):
    upd = _update(page, ctx)
    if upd is None:
        return []
    out = _Found("R289")
    if not upd.returned or any(w not in NOT_VERIFIED_RETURNED for w in upd.returned.values()):
        return out.items
    returned = sorted(upd.returned)
    table_line = upd.meas[returned[0]][1].table.header_line
    # a new P row that cites no measurement is no claim about a returned result
    exempt = {r.id for r in upd.new_dp if r.id.startswith("P") and not _measure_ids(" ".join(r.cells[1:]))}

    for kid, base_row in upd.base_k.items():
        if not any(s in returned for s in _measure_ids(base_row.cell(RISK_PROPOSAL_COLUMN))):
            continue
        row = upd.k.get(kid)
        if row is None:
            out.add(
                _risks_line(page, table_line),
                "the K row %s names a measurement that did not come back verified: it stays." % kid,
            )
        elif row.cells != base_row.cells:
            out.add(
                row.line,
                "the K row %s names a measurement that did not come back verified: it keeps its text." % kid,
            )

    base_drafts = _draft_callouts(upd.base_callouts)
    drafts = _draft_callouts(upd.callouts)
    base_texts = [c.text for c in base_drafts]
    texts = [c.text for c in drafts]
    for callout in drafts:
        if callout.text not in base_texts:
            out.add(
                callout.start_line,
                "an update whose results are disproved or partly leaves every Draft callout as it was.",
            )
    for callout in _lost_callouts(base_drafts, texts, drafts):
        out.add(table_line, "the Draft callout %r of the base is gone: it stays as it was." % callout.first_text[:40])

    base_short = _in_short(upd.base)
    short = _in_short(page)
    if base_short is not None:
        base_bullets = [t for _n, t in base_short[2]]
        if short is None:
            out.add(_title_line(page), "the `0. In short` section of the base is gone: its bullets stay as they were.")
        else:
            bullets = short[2]
            kept = set(t for _n, t in bullets)
            lost_base = any(t not in kept for t in base_bullets)
            for line, text in bullets:
                if text not in base_bullets:
                    ids = _bullet_ids(text)
                    # a rewritten base bullet is no new bullet
                    if ids and ids <= exempt and not lost_base:
                        continue
                    out.add(line, "`0. In short` gains no bullet and rewrites none when a measurement is disproved or partly.")
            if [t for _n, t in bullets] != base_bullets and not any(t not in base_bullets for _n, t in bullets):
                line = short[1].start_line if short[1] is not None else short[0].start_line
                out.add(line, "the bullets of `0. In short` stay as the base had them, in the same order.")

    for row in upd.new_dp:
        if row.id in exempt:
            continue
        out.add(
            row.line,
            "a measurement that did not come back verified settles nothing by itself: remove the new row %s." % row.id,
        )
    return out.items


# ---------------------------------------------------------------------------
# Rule registration
# ---------------------------------------------------------------------------

_CHECKS = [
    ("R138", check_r138),
    ("R243", check_r243),
    ("R246", check_r246),
    ("R258", check_r258),
    ("R260", check_r260),
    ("R262", check_r262),
    ("R263", check_r263),
    ("R265", check_r265),
    ("R266", check_r266),
    ("R267", check_r267),
    ("R268", check_r268),
    ("R269", check_r269),
    ("R272", check_r272),
    ("R273", check_r273),
    ("R274", check_r274),
    ("R275", check_r275),
    ("R276", check_r276),
    ("R278", check_r278),
    ("R285", check_r285),
    ("R286", check_r286),
    ("R289", check_r289),
]

RULES = [
    Rule(rid, SOURCES[rid], fn, kinds=(None if rid == "R138" else list(UPDATE_KINDS)), langs=None)
    for rid, fn in _CHECKS
]
