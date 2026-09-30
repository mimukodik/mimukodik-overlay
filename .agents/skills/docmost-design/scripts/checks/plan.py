"""Plan-skeleton rules, plus the plan+register general rules (R076, R114,
R121, R122, R123, R153) that belong to this unit's scope.

Every rule row is cited by its rules.md ID; SOURCES gives the skill
file:line from that row's Where column so findings can point back to it.
"""

import re

from check_page import (
    Finding,
    Rule,
    STATUS_BADGE_RE,
    LINK_RE,
    find_tables_in_lines,
    split_leading_glyph,
)

# ---------------------------------------------------------------------------
# Sources (the Where column of each rule's row in rules.md)
# ---------------------------------------------------------------------------

SOURCES = {
    "R024": "SKILL.md:25",
    "R076": "design.md:31",
    "R114": "design.md:108",
    "R121": "design.md:121",
    "R122": "design.md:122",
    "R123": "design.md:123",
    "R153": "blocks.md:75-86",
    "R186": "skeleton-plan.md:28-40",
    "R187": "skeleton-plan.md:44-50",
    "R188": "skeleton-plan.md:54-68",
    "R189": "skeleton-plan.md:72-90",
    "R190": "skeleton-plan.md:93-104",
    "R191": "skeleton-plan.md:107-115",
    "R193": "skeleton-plan.md:120",
    "R194": "skeleton-plan.md:121",
    "R195": "skeleton-plan.md:122",
    "R197": "skeleton-plan.md:123",
    "R198": "skeleton-plan.md:125",
    "R200": "skeleton-plan.md:127",
}

PLAN_KINDS = {"plan"}
PLAN_REGISTER_KINDS = {"plan", "register"}

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

ROW_ID_RE = re.compile(r"\b[A-Z]{1,3}\d+\b")


def _norm(s):
    return (s or "").replace("️", "").strip()


def _strip_bullet(text):
    m = re.match(r"^-\s+(.*)$", text)
    if m:
        return m.group(1)
    m = re.match(r"^\d+\.\s+(.*)$", text)
    if m:
        return m.group(1)
    return text


def _cited_ids(text):
    masked = LINK_RE.sub(lambda m: m.group(1), text or "")
    return set(ROW_ID_RE.findall(masked))


def _all_row_ids(page):
    ids = set()
    for t in page.tables:
        for row in t.rows:
            if row:
                cell = row[0].strip()
                if re.match(r"^[A-Z]{1,3}\d+$", cell):
                    ids.add(cell)
    return ids


def _section_by_glyph_or_label(page, glyph, labels):
    """Find a "##" section by its skeleton-fixed glyph, or, failing that,
    its skeleton label text with any leading '<n>. ' stripped, rather than
    by its number: the skeleton renumbers whichever sections the request
    fills, in order (skeleton-plan.md:5), so a section's number is content
    the page reshapes, never a stable identity."""
    for sec in page.sections():
        if _norm(sec.heading.glyph) == _norm(glyph):
            return sec
    for sec in page.sections():
        m = re.match(r"^\d+\.\s+(.*)$", sec.heading.text)
        label = m.group(1).strip() if m else sec.heading.text.strip()
        if label in labels:
            return sec
    return None


def _heading_matches_glyph_and_label(sec, glyph, label):
    """True when sec's heading carries the skeleton's fixed glyph and
    label, whatever number the page's own renumbering (skeleton-plan.md:5)
    currently gives it: the number is the section's position, which R096
    (checks/common.py) already verifies, not part of what a heading-wording
    rule such as R186/R187/R191 checks."""
    if _norm(sec.heading.glyph) != _norm(glyph):
        return False
    m = re.match(r"^\d+\.\s+(.*)$", sec.heading.text)
    if not m:
        return False
    return _norm(m.group(1).strip()) == _norm(label)


def _tables_in_section(page, sec):
    if sec is None:
        return []
    return [t for t in page.tables if sec.start_line <= t.header_line <= sec.end_line]


def _first_table_in_section(page, sec):
    ts = _tables_in_section(page, sec)
    return ts[0] if ts else None


def _details_in_section(page, sec):
    if sec is None:
        return []
    return [d for d in page.details_blocks if sec.start_line <= d.start_line <= sec.end_line]


def _table_in_details(page, d):
    """The plan skeleton's facts and user-story tables live inside a
    <details> block, which parse_page's top-level loop treats as one
    opaque span, so they never reach page.tables (a parser gap; see the
    report). find_tables_in_lines re-parses just this block's raw lines."""
    if d is None or d.end_line is None:
        return None
    ts = find_tables_in_lines(page.lines, d.start_line + 1, d.end_line - 1)
    return ts[0] if ts else None


# ---------------------------------------------------------------------------
# R024 -- the opening callout carries at most one status line
# ---------------------------------------------------------------------------


def check_r024(page, ctx):
    out = []
    oc = page.opening_callout()
    if oc is None:
        return out
    count = 0
    extra_line = None
    for (ln, t) in oc.body:
        if t.strip().startswith("\U0001F4CC"):
            count += 1
            if count == 2:
                extra_line = ln
    if count > 1:
        out.append(
            Finding(
                "R024",
                extra_line,
                "keep at most one \U0001F4CC line in the opening callout; it replaces the plain "
                "one and never stands beside it.",
                SOURCES["R024"],
            )
        )
    return out


# ---------------------------------------------------------------------------
# R076, R114 -- a "->" consequence cites what it rests on
# ---------------------------------------------------------------------------


def _r076_findings(page, rule_id):
    out = []
    for t in page.tables:
        for ridx, row in enumerate(t.rows):
            for cell in row:
                if "➡" not in cell:
                    continue
                after = cell[cell.find("➡"):]
                if not _cited_ids(after):
                    out.append(
                        Finding(
                            rule_id,
                            t.row_lines[ridx],
                            "cite the row ID this ➡️ consequence follows from.",
                            SOURCES[rule_id],
                        )
                    )
    for lineno, raw in enumerate(page.lines, start=1):
        if page.line_kind[lineno - 1] in ("table", "code"):
            continue
        if "➡" not in raw:
            continue
        after = raw[raw.find("➡"):]
        if not _cited_ids(after):
            out.append(
                Finding(
                    rule_id,
                    lineno,
                    "cite the row ID this ➡️ consequence follows from.",
                    SOURCES[rule_id],
                )
            )
    return out


def check_r076(page, ctx):
    return _r076_findings(page, "R076")


def check_r114(page, ctx):
    return _r076_findings(page, "R114")


# ---------------------------------------------------------------------------
# R121 -- collapsing (mechanical M part only; the S part -- judging what
# belongs collapsed -- needs judgement this checker never guesses at)
# ---------------------------------------------------------------------------

DECISION_LOG_HEADERS = (
    ["#", "Decision", "Who decided"],
    ["#", "Döntés", "Ki döntött"],
)


NUM_LIST_ITEM_RE = re.compile(r"^\s*\d+\.\s+\S")


def check_r121(page, ctx):
    out = []
    for d in page.details_blocks:
        end = d.end_line if d.end_line else page.n
        # A <details> block is one opaque span to parse_page (its own
        # line_kind), so a numbered list or a table nested inside it never
        # reaches page.list_items/page.tables (a parser gap; see the
        # report): scan the block's raw lines and find_tables_in_lines
        # directly instead of relying on those page-level lists.
        for lineno in range(d.start_line + 1, end):
            if NUM_LIST_ITEM_RE.match(page.line(lineno)):
                out.append(
                    Finding(
                        "R121",
                        lineno,
                        "do not nest a numbered step list inside a collapsible; steps are never collapsed.",
                        SOURCES["R121"],
                    )
                )
        for t in find_tables_in_lines(page.lines, d.start_line + 1, end - 1):
            header = [c.strip() for c in t.header]
            if header in DECISION_LOG_HEADERS:
                out.append(
                    Finding(
                        "R121",
                        t.header_line,
                        "do not nest the decision-log table inside a collapsible; decisions are never collapsed.",
                        SOURCES["R121"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R122 -- the sentence above a collapsible names its row IDs
# ---------------------------------------------------------------------------


def check_r122(page, ctx):
    out = []
    for d in page.details_blocks:
        j = d.start_line - 1
        while j >= 1 and page.line(j).strip() == "":
            j -= 1
        if j < 1:
            out.append(
                Finding(
                    "R122",
                    d.start_line,
                    "put a sentence or bold lead-in naming this collapsible's row IDs right above it.",
                    SOURCES["R122"],
                )
            )
            continue
        prev = page.line(j).strip()
        if not _cited_ids(prev):
            out.append(
                Finding(
                    "R122",
                    d.start_line,
                    "the line right above this collapsible must cite at least one row ID (e.g. F1, D2, US1).",
                    SOURCES["R122"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R123 -- the <summary> line's shape
# ---------------------------------------------------------------------------

ROW_RANGE_TOKEN_RE = re.compile(r"(?:\d+|[A-Z]+\d+[–-][A-Z]*\d+)")
SUMMARY_TAIL_RE = re.compile(r"\((?:expandable|kinyitható)\)\s*$")


def check_r123(page, ctx):
    out = []
    for d in page.details_blocks:
        if d.summary_text is None:
            out.append(
                Finding("R123", d.start_line, "give this collapsible a <summary> line.", SOURCES["R123"])
            )
            continue
        text = d.summary_text.strip()
        glyph, rest = split_leading_glyph(text)
        ok = (
            glyph is not None
            and bool(ROW_RANGE_TOKEN_RE.search(rest))
            and bool(SUMMARY_TAIL_RE.search(text))
        )
        if not ok:
            out.append(
                Finding(
                    "R123",
                    d.summary_line or d.start_line,
                    "write the summary as '<glyph> <what is inside, with a count or ID range> "
                    "(expandable)' (or hu '(kinyitható)').",
                    SOURCES["R123"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R153 -- the collapsible's four-part HTML structure
# ---------------------------------------------------------------------------

DETAILS_CONTENT_OPEN_RE = re.compile(r'^<div data-type="detailsContent">\s*$')
DIV_CLOSE_RE = re.compile(r"^</div>\s*$")


def check_r153(page, ctx):
    out = []
    for d in page.details_blocks:
        if d.end_line is None:
            out.append(
                Finding("R153", d.start_line, "close this <details> block with </details>.", SOURCES["R153"])
            )
            continue
        lines_in = [page.line(k) for k in range(d.start_line, d.end_line + 1)]
        has_content_open = any(DETAILS_CONTENT_OPEN_RE.match(l) for l in lines_in)
        k = d.end_line - 1
        while k >= d.start_line and page.line(k).strip() == "":
            k -= 1
        has_div_close = k >= d.start_line and DIV_CLOSE_RE.match(page.line(k).strip())
        if not (has_content_open and has_div_close):
            out.append(
                Finding(
                    "R153",
                    d.start_line,
                    'write the collapsible as <details><summary>...</summary>'
                    '<div data-type="detailsContent">...</div></details>.',
                    SOURCES["R153"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R186 -- section 1, Scope and deliberate omissions
# ---------------------------------------------------------------------------

SCOPE_GLYPH = "\U0001F5FA️"  # 🗺️
SCOPE_LABEL = {
    "en": "Scope and deliberate omissions",
    "hu": "Hatókör és szándékos kihagyások",
}
SCOPE_TABLE_HEADERS = {
    "en": ["In the request", "Where it is in the plan"],
    "hu": ["A kérésben", "Hol van a tervben"],
}

IN_SHORT_GLYPH = "\U000026A1"  # ⚡, skeleton-plan.md:20's fixed "0. In short"
FACTS_GLYPH = "\U0001F52C"  # 🔬, skeleton-plan.md:54 / skeleton-plan.hu.md:46


def _has_in_short_section(page):
    return any(_norm(sec.heading.glyph) == _norm(IN_SHORT_GLYPH) for sec in page.sections())


def _section_holds_facts_or_user_story_table(page, sec):
    """True when sec's own tables (top-level or inside a <details> block)
    look like the facts table (skeleton-plan.md:62-64) or the user-story
    table (skeleton-plan.md:78-80): the content only sections 3 and 4
    carry, used to tell a real section 3 or 4 apart from a garbled section
    1 that happens to share its current number."""
    for d in _details_in_section(page, sec):
        t = _table_in_details(page, d)
        if t is not None and (_looks_like_facts_table(t) or _looks_like_user_story_table(t)):
            return True
    for t in _tables_in_section(page, sec):
        if _looks_like_facts_table(t) or _looks_like_user_story_table(t):
            return True
    return False


def _is_another_plan_section(page, sec):
    """True when sec positively identifies as one of the plan's OTHER
    skeleton sections: decision log 🧭 (skeleton-plan.md:44,
    skeleton-plan.hu.md:36), facts 🔬 (skeleton-plan.md:54,
    skeleton-plan.hu.md:46), order-of-work 🛣️ or its fixed label
    (skeleton-plan.md:93, skeleton-plan.hu.md:85), risks ⚠️
    (skeleton-plan.md:107, skeleton-plan.hu.md:99), or a section holding
    the facts or user-story table that only sections 3 and 4 carry. Used
    to reject a heading that is merely numbered '1.' after the scope
    section itself was cut (skeleton-plan.md:5's renumbering applies to
    every section, scope included: "keep the ones the request fills... and
    renumber them"; skeleton-runbook.md:133 states the same rule's
    consequence plainly, "otherwise it is cut, like every section the
    request does not fill") -- in that case the section now numbered '1.'
    is genuinely one of these others, not a garbled scope section."""
    glyph = _norm(sec.heading.glyph)
    if glyph in (
        _norm(DECISION_LOG_GLYPH),
        _norm(FACTS_GLYPH),
        _norm(ORDER_OF_WORK_GLYPH),
        _norm(RISKS_GLYPH),
    ):
        return True
    m = re.match(r"^\d+\.\s+(.*)$", sec.heading.text)
    label = m.group(1).strip() if m else sec.heading.text.strip()
    known_labels = (
        set(DECISION_LOG_LABEL.values()) | set(ORDER_OF_WORK_LABELS) | set(RISKS_LABEL.values())
    )
    if label in known_labels:
        return True
    return _section_holds_facts_or_user_story_table(page, sec)


def _scope_section(page):
    """Find the plan's "scope and deliberate omissions" section
    (skeleton-plan.md:28, skeleton-plan.hu.md:20) by its fixed glyph 🗺️ or
    its skeleton label first.

    Only when neither is found anywhere does a heading literally numbered
    '1.' count, and only when '0. In short' is also present: since every
    section renumbers to fill the gaps the request leaves, including scope
    itself (skeleton-plan.md:5), a heading numbered '1.' after scope was
    cut is genuinely a different section (decision log, most often) that
    moved up, not a garbled scope section -- '_is_another_plan_section'
    rejects that case by checking the candidate against every other
    section's own fixed identity. What the '0. In short' guard rules out
    is the section *before* scope moving it, which would mean scope itself
    is no longer numbered '1.' at all; calib-judged-1.tsv rows 107-109 are
    the case this fallback does still need: a plan whose section 1 keeps
    its position (nothing before or including it was cut) but garbles both
    the glyph and the label, which a glyph/label-only lookup misses and
    which none of the other sections' identities match either."""
    sec = _section_by_glyph_or_label(page, SCOPE_GLYPH, set(SCOPE_LABEL.values()))
    if sec is not None:
        return sec
    if _has_in_short_section(page):
        for s in page.sections():
            if re.match(r"^1\.\s", s.heading.text) and not _is_another_plan_section(page, s):
                return s
    return None


def check_r186(page, ctx):
    out = []
    lang = ctx["lang"]
    sec = _scope_section(page)
    if sec is None:
        return out
    if not _heading_matches_glyph_and_label(sec, SCOPE_GLYPH, SCOPE_LABEL[lang]):
        out.append(
            Finding(
                "R186",
                sec.heading.line,
                "write the scope heading as '<n>. %s' with its \U0001F5FA️ glyph "
                "(the number follows the page's own renumbering, skeleton-plan.md:5)."
                % SCOPE_LABEL[lang],
                SOURCES["R186"],
            )
        )
    t = _first_table_in_section(page, sec)
    if t is not None:
        header = [c.strip() for c in t.header]
        if header != SCOPE_TABLE_HEADERS[lang]:
            out.append(
                Finding(
                    "R186",
                    t.header_line,
                    "use the scope table headers %r." % (SCOPE_TABLE_HEADERS[lang],),
                    SOURCES["R186"],
                )
            )
    for c in page.callouts:
        if not (sec.start_line <= c.start_line <= sec.end_line):
            continue
        if c.ctype != "note":
            continue
        if c.form != "html":
            out.append(
                Finding(
                    "R186",
                    c.start_line,
                    "write the deliberate-omission note in its HTML callout form, not ':::note'.",
                    SOURCES["R186"],
                )
            )
            continue
        first_ln, first_txt = c.first_content_line()
        if first_txt is not None:
            glyph, _rest = split_leading_glyph(first_txt.strip())
            if _norm(glyph) != "✋":
                out.append(
                    Finding(
                        "R186",
                        first_ln,
                        "lead the deliberate-omission note with ✋.",
                        SOURCES["R186"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R187 -- section 2, Decision log
# ---------------------------------------------------------------------------

DECISION_LOG_GLYPH = "\U0001F9ED"  # 🧭
DECISION_LOG_LABEL = {
    "en": "Decision log",
    "hu": "Döntésnapló",
}
DECISION_LOG_TABLE_HEADERS = {
    "en": ["#", "Decision", "Who decided"],
    "hu": ["#", "Döntés", "Ki döntött"],
}


def _decision_log_section(page):
    """Find the plan's decision-log section (skeleton-plan.md:44,
    skeleton-plan.hu.md:36) by its fixed glyph 🧭 or its skeleton label,
    never by assuming it is section '2.' (skeleton-plan.md:5)."""
    return _section_by_glyph_or_label(page, DECISION_LOG_GLYPH, set(DECISION_LOG_LABEL.values()))


def _decision_log_table(page):
    sec = _decision_log_section(page)
    return _first_table_in_section(page, sec)


def check_r187(page, ctx):
    out = []
    lang = ctx["lang"]
    sec = _decision_log_section(page)
    if sec is None:
        return out
    if not _heading_matches_glyph_and_label(sec, DECISION_LOG_GLYPH, DECISION_LOG_LABEL[lang]):
        out.append(
            Finding(
                "R187",
                sec.heading.line,
                "write the decision-log heading as '<n>. %s' with its \U0001F9ED glyph "
                "(the number follows the page's own renumbering, skeleton-plan.md:5)."
                % DECISION_LOG_LABEL[lang],
                SOURCES["R187"],
            )
        )
    t = _first_table_in_section(page, sec)
    if t is not None:
        header = [c.strip() for c in t.header]
        if header != DECISION_LOG_TABLE_HEADERS[lang]:
            out.append(
                Finding(
                    "R187",
                    t.header_line,
                    "use the decision-log table headers %r." % (DECISION_LOG_TABLE_HEADERS[lang],),
                    SOURCES["R187"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R188 -- section 3, the facts that shape the plan
# ---------------------------------------------------------------------------

FACTS_TABLE_HEADERS = {
    "en": ["#", "Fact", "Source", "What follows from it"],
    "hu": ["#", "Tény", "Forrás", "Mi következik belőle"],
}


def _looks_like_facts_table(t):
    header = [c.strip() for c in t.header]
    if header == FACTS_TABLE_HEADERS["en"] or header == FACTS_TABLE_HEADERS["hu"]:
        return True
    for row in t.rows:
        if row and re.match(r"^F\d+$", row[0].strip()):
            return True
    return False


def _find_facts_table_by_content(page):
    """Find the plan's facts table (skeleton-plan.md:54-68 /
    skeleton-plan.hu.md:46-60) by its own content -- an F<n> row ID or the
    skeleton's facts-table header, in either language -- rather than by
    assuming it always sits in the section numbered '3.': a plan that
    restructures or merges sections can keep it elsewhere, or carry none at
    all. Returns (details_block_or_None, table_or_None); table is None when
    the page has no facts table anywhere."""
    for d in page.details_blocks:
        t = _table_in_details(page, d)
        if t is not None and _looks_like_facts_table(t):
            return d, t
    for t in page.tables:
        if _looks_like_facts_table(t):
            return None, t
    return None, None


def check_r188(page, ctx):
    out = []
    lang = ctx["lang"]
    d, t = _find_facts_table_by_content(page)
    if t is None:
        # No F-id facts table anywhere on the page: nothing to collapse.
        return out
    if d is None:
        out.append(
            Finding(
                "R188",
                t.header_line,
                "collapse the facts table under a <details> block in this section.",
                SOURCES["R188"],
            )
        )
        return out
    sec = page.section_for_line(d.start_line)
    lower_bound = sec.start_line if sec else 1
    j = d.start_line - 1
    while j >= lower_bound and page.line(j).strip() == "":
        j -= 1
    lead_ok = j >= lower_bound and bool(re.search(r"\bF\d+\b", page.line(j)))
    if not lead_ok:
        out.append(
            Finding(
                "R188",
                d.start_line,
                "put a one-sentence lead citing fact IDs (e.g. F1) right above this collapsible.",
                SOURCES["R188"],
            )
        )
    header = [c.strip() for c in t.header]
    if header != FACTS_TABLE_HEADERS[lang]:
        out.append(
            Finding(
                "R188",
                t.header_line,
                "use the facts table headers %r." % (FACTS_TABLE_HEADERS[lang],),
                SOURCES["R188"],
            )
        )
    return out


# ---------------------------------------------------------------------------
# R189 -- section 4, one area of the plan
# ---------------------------------------------------------------------------

USER_STORY_TABLE_HEADERS = {
    "en": ["#", "As a…", "I want…", "because…", "✅ Acceptance"],
    "hu": ["#", "Mint…", "szeretném, hogy…", "mert…", "✅ Elfogadás"],
}

# skeleton-plan.md:72's per-area section ("<topic glyph> 4. <One section
# per area of the plan>") has both a free glyph and a free heading label,
# so unlike every other section it cannot be found by glyph, label or
# number: it is identified only by the fixed content it may carry -- the
# user-story table (skeleton-plan.md:78) and the ❗ Draft callout
# (skeleton-plan.md:88) -- which is why this rule scans those by content
# across the whole page instead of bounding itself to one "section 4".

DRAFT_LABELS = {"**Draft:**", "**Vázlat:**"}


def _looks_like_user_story_table(t):
    header = [c.strip() for c in t.header]
    if header == USER_STORY_TABLE_HEADERS["en"] or header == USER_STORY_TABLE_HEADERS["hu"]:
        return True
    for row in t.rows:
        if row and re.match(r"^US\d+$", row[0].strip()):
            return True
    return False


def _find_user_story_table_by_content(page):
    """Find the plan's user-story table (skeleton-plan.md:74-83) by its own
    content -- a US<n> row ID or the skeleton's user-story header, in
    either language -- rather than by the section numbered '4.', which the
    per-area section is not reliably even when present (skeleton-plan.md:5,
    72)."""
    for d in page.details_blocks:
        t = _table_in_details(page, d)
        if t is not None and _looks_like_user_story_table(t):
            return t
    return None


def check_r189(page, ctx):
    out = []
    lang = ctx["lang"]
    t = _find_user_story_table_by_content(page)
    if t is not None:
        header = [c.strip() for c in t.header]
        if header != USER_STORY_TABLE_HEADERS[lang]:
            out.append(
                Finding(
                    "R189",
                    t.header_line,
                    "use the user-story table headers %r." % (USER_STORY_TABLE_HEADERS[lang],),
                    SOURCES["R189"],
                )
            )
    for c in page.callouts:
        first_ln, first_txt = c.first_content_line()
        if first_txt is None:
            continue
        glyph, rest = split_leading_glyph(first_txt.strip())
        if _norm(glyph) != "❗":
            continue
        if not any(rest.strip().startswith(lbl) for lbl in DRAFT_LABELS):
            continue
        if not (c.form == "fence" and c.ctype == "warning"):
            out.append(
                Finding(
                    "R189",
                    c.start_line,
                    "write the ❗ Draft callout as ':::warning', not this form.",
                    SOURCES["R189"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R190 -- section 5, the order of the work
# ---------------------------------------------------------------------------

MEASUREMENT_TABLE_HEADERS = {
    "en": ["#", "What we measure", "Why", "State"],
    "hu": ["#", "Mit mérünk", "Miért", "Állapot"],
}
TO_MEASURE_LABELS = {"TO MEASURE", "MÉRENDŐ"}

ORDER_OF_WORK_GLYPH = "\U0001F6E3️"  # 🛣️
ORDER_OF_WORK_LABELS = {"Order of the work", "A munka sorrendje"}


def _order_of_work_section(page):
    """Find the plan's "order of the work" section (skeleton-plan.md:93,
    skeleton-plan.hu.md:85) by its fixed glyph 🛣️ or, failing that, its
    skeleton label in either language, rather than assuming it is always
    the section numbered '5.': a plan that restructures its sections can
    keep the phase diagram under a different number, or merge it into an
    earlier section and carry no dedicated order-of-work section at all."""
    for sec in page.sections():
        if _norm(sec.heading.glyph) == _norm(ORDER_OF_WORK_GLYPH):
            return sec
    for sec in page.sections():
        m = re.match(r"^\d+\.\s+(.*)$", sec.heading.text)
        label = m.group(1).strip() if m else sec.heading.text.strip()
        if label in ORDER_OF_WORK_LABELS:
            return sec
    return None


def check_r190(page, ctx):
    out = []
    lang = ctx["lang"]
    sec = _order_of_work_section(page)
    if sec is None:
        return out
    mermaid_ok = False
    for cb in page.code_blocks:
        if cb.lang == "mermaid" and sec.start_line <= cb.start_line <= sec.end_line:
            if cb.content_text().lstrip().startswith("flowchart LR"):
                mermaid_ok = True
    if not mermaid_ok:
        out.append(
            Finding(
                "R190",
                sec.heading.line,
                "add a 'flowchart LR' mermaid diagram to this section.",
                SOURCES["R190"],
            )
        )
    t = _first_table_in_section(page, sec)
    if t is not None:
        header = [c.strip() for c in t.header]
        if header == MEASUREMENT_TABLE_HEADERS[lang]:
            for ridx, row in enumerate(t.rows):
                if not row:
                    continue
                last_cell = row[-1]
                m = STATUS_BADGE_RE.search(last_cell)
                label = m.group(2).strip() if m else None
                color = (m.group(1) or "gray").lower() if m else None
                if label not in TO_MEASURE_LABELS or color != "red":
                    out.append(
                        Finding(
                            "R190",
                            t.row_lines[ridx],
                            "give this measurement row a red TO MEASURE (or hu MÉRENDŐ) "
                            "badge in its State column.",
                            SOURCES["R190"],
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# R191 -- section 6, Risks and open decisions, and the trailing Subpages
# ---------------------------------------------------------------------------

RISKS_GLYPH = "⚠️"
RISKS_LABEL = {
    "en": "Risks and open decisions",
    "hu": "Kockázatok és nyitott döntések",
}
RISKS_TABLE_HEADERS = {
    "en": ["#", "Topic", "Proposal"],
    "hu": ["#", "Téma", "Javaslat"],
}
SUBPAGES_HEADING_TEXT = {"en": "Subpages", "hu": "Aloldalak"}


def _risks_section(page):
    """Find the plan's risks-and-open-decisions section (skeleton-plan.md:107,
    skeleton-plan.hu.md:99) by its fixed glyph ⚠️ or its skeleton label,
    never by assuming it is section '6.' (skeleton-plan.md:5)."""
    return _section_by_glyph_or_label(page, RISKS_GLYPH, set(RISKS_LABEL.values()))


def _risks_table(page):
    sec = _risks_section(page)
    return _first_table_in_section(page, sec)


def check_r191(page, ctx):
    out = []
    lang = ctx["lang"]
    sec = _risks_section(page)
    if sec is not None:
        if not _heading_matches_glyph_and_label(sec, RISKS_GLYPH, RISKS_LABEL[lang]):
            out.append(
                Finding(
                    "R191",
                    sec.heading.line,
                    "write the risks heading as '<n>. %s' with its ⚠️ glyph "
                    "(the number follows the page's own renumbering, skeleton-plan.md:5)."
                    % RISKS_LABEL[lang],
                    SOURCES["R191"],
                )
            )
        t = _first_table_in_section(page, sec)
        if t is not None:
            header = [c.strip() for c in t.header]
            if header != RISKS_TABLE_HEADERS[lang]:
                out.append(
                    Finding(
                        "R191",
                        t.header_line,
                        "use the risks table headers %r." % (RISKS_TABLE_HEADERS[lang],),
                        SOURCES["R191"],
                    )
                )
    for h in page.headings:
        if h.level == 3 and h.text.strip() == SUBPAGES_HEADING_TEXT[lang]:
            k = h.line + 1
            trailing_ok = True
            while k <= page.n:
                s = page.line(k).strip()
                if s != "" and s != '<div data-type="subpages"></div>':
                    trailing_ok = False
                    break
                k += 1
            if not trailing_ok:
                out.append(
                    Finding(
                        "R191",
                        h.line,
                        "make '### \U0001F4CE Subpages' the last block on the page.",
                        SOURCES["R191"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R193 -- no goal line in section 1
# ---------------------------------------------------------------------------


def check_r193(page, ctx):
    out = []
    sec = _scope_section(page)
    if sec is None:
        return out
    for c in page.callouts:
        if sec.start_line <= c.start_line <= sec.end_line:
            for (ln, t) in c.body:
                if t.strip().startswith("\U0001F3AF"):
                    out.append(
                        Finding(
                            "R193",
                            ln,
                            "move this \U0001F3AF goal line to the opening callout; section 1 "
                            "holds only the scope table and the ✋ note.",
                            SOURCES["R193"],
                        )
                    )
    excluded_kinds = ("table", "code", "callout-body", "callout-open", "callout-close", "blank", "heading", "divider")
    for lineno in range(sec.start_line, sec.end_line + 1):
        if page.line_kind[lineno - 1] in excluded_kinds:
            continue
        content = _strip_bullet(page.line(lineno).strip())
        if content.startswith("\U0001F3AF"):
            out.append(
                Finding(
                    "R193",
                    lineno,
                    "move this \U0001F3AF goal line to the opening callout; section 1 "
                    "holds only the scope table and the ✋ note.",
                    SOURCES["R193"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R194 -- decision-log badges: D=USER, G=GIVEN, P=PROPOSAL with a citation
# ---------------------------------------------------------------------------

BADGE_EXPECT_BY_PREFIX = {
    "D": {"colors": {"green"}, "labels": {"USER", "FELHASZNÁLÓ"}},
    "G": {"colors": {"green"}, "labels": {"GIVEN", "ADOTT"}},
    "P": {"colors": {"blue"}, "labels": {"PROPOSAL", "JAVASLAT"}},
}


def check_r194(page, ctx):
    out = []
    t = _decision_log_table(page)
    if t is None:
        return out
    for ridx, row in enumerate(t.rows):
        if not row:
            continue
        rid = row[0].strip()
        m = re.match(r"^([DGP])\d+$", rid)
        if not m:
            continue
        expect = BADGE_EXPECT_BY_PREFIX[m.group(1)]
        last_cell = row[-1] if len(row) > 1 else ""
        bm = STATUS_BADGE_RE.search(last_cell)
        label = bm.group(2).strip() if bm else None
        color = (bm.group(1) or "gray").lower() if bm else None
        if label not in expect["labels"] or color not in expect["colors"]:
            out.append(
                Finding(
                    "R194",
                    t.row_lines[ridx],
                    "row %r needs a %s badge, not %r/%r."
                    % (rid, "/".join(sorted(expect["labels"])), color, label),
                    SOURCES["R194"],
                )
            )
        if m.group(1) == "P" and not _cited_ids(last_cell):
            out.append(
                Finding(
                    "R194",
                    t.row_lines[ridx],
                    "cite the IDs this proposal follows from in row %r." % rid,
                    SOURCES["R194"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R195 -- the decision log carries only USER/GIVEN/PROPOSAL, one per cell
# ---------------------------------------------------------------------------

ALLOWED_BADGES_SEC2 = {"USER", "GIVEN", "PROPOSAL", "FELHASZNÁLÓ", "ADOTT", "JAVASLAT"}


def check_r195(page, ctx):
    out = []
    t = _decision_log_table(page)
    if t is None:
        return out
    for ridx, row in enumerate(t.rows):
        if not row:
            continue
        last_cell = row[-1]
        matches = list(STATUS_BADGE_RE.finditer(last_cell))
        if len(matches) > 1:
            out.append(
                Finding(
                    "R195",
                    t.row_lines[ridx],
                    "put only one badge in the decision-log's badge cell.",
                    SOURCES["R195"],
                )
            )
        for bm in matches:
            label = bm.group(2).strip()
            if label not in ALLOWED_BADGES_SEC2:
                out.append(
                    Finding(
                        "R195",
                        t.row_lines[ridx],
                        "the decision log allows only USER/GIVEN/PROPOSAL badges, not %r." % label,
                        SOURCES["R195"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R197 -- a proposal or an open risk cites an existing D/G/F id
# ---------------------------------------------------------------------------


def check_r197(page, ctx):
    out = []
    existing = _all_row_ids(page)
    dgf_ids = set(i for i in existing if re.match(r"^[DGF]\d+$", i))
    t = _decision_log_table(page)
    if t is not None:
        for ridx, row in enumerate(t.rows):
            if not row:
                continue
            rid = row[0].strip()
            if not re.match(r"^P\d+$", rid):
                continue
            last_cell = row[-1] if len(row) > 1 else ""
            cited = _cited_ids(last_cell)
            if not (cited & dgf_ids):
                out.append(
                    Finding(
                        "R197",
                        t.row_lines[ridx],
                        "row %r must cite an existing D/G/F ID it follows from." % rid,
                        SOURCES["R197"],
                    )
                )
    rt = _risks_table(page)
    if rt is not None:
        header = [c.strip() for c in rt.header]
        if header in (RISKS_TABLE_HEADERS["en"], RISKS_TABLE_HEADERS["hu"]):
            for ridx, row in enumerate(rt.rows):
                if not row:
                    continue
                cell = row[-1].strip()
                if cell == "–":
                    continue
                cited = _cited_ids(cell)
                if not (cited & dgf_ids):
                    out.append(
                        Finding(
                            "R197",
                            rt.row_lines[ridx],
                            "this risk's Proposal cell must be '–' or cite an existing D/G/F ID.",
                            SOURCES["R197"],
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# R198 -- a fact with no external source cites the request
# ---------------------------------------------------------------------------

REQUEST_LABELS = {"**Request**", "**Kérés**"}


def check_r198(page, ctx):
    out = []
    _, t = _find_facts_table_by_content(page)
    if t is None:
        return out
    header = [c.strip() for c in t.header]
    if header not in (FACTS_TABLE_HEADERS["en"], FACTS_TABLE_HEADERS["hu"]):
        return out
    for ridx, row in enumerate(t.rows):
        if len(row) < 3:
            continue
        rid = row[0].strip()
        if not re.match(r"^F\d+$", rid):
            continue
        source_cell = row[2].strip()
        has_link = bool(LINK_RE.search(source_cell))
        if not has_link and source_cell not in REQUEST_LABELS:
            out.append(
                Finding(
                    "R198",
                    t.row_lines[ridx],
                    "a fact with no external source cites '**Request**' (or hu '**Kérés**') "
                    "in its Source cell, not %r." % source_cell,
                    SOURCES["R198"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R200 -- mechanical M part only: a '0.' node precedes the '1.' phase node
# ---------------------------------------------------------------------------

MERMAID_NODE_RE = re.compile(r'\["([^"]*)"\]')


def check_r200(page, ctx):
    out = []
    sec = _order_of_work_section(page)
    if sec is None:
        return out
    for cb in page.code_blocks:
        if cb.lang != "mermaid" or not (sec.start_line <= cb.start_line <= sec.end_line):
            continue
        zero_line = None
        one_line = None
        for (ln, t) in cb.content:
            for m in MERMAID_NODE_RE.finditer(t):
                label = m.group(1)
                _glyph, rest = split_leading_glyph(label)
                if zero_line is None and re.match(r"^0\.", rest):
                    zero_line = ln
                if one_line is None and re.match(r"^1\.", rest):
                    one_line = ln
        if zero_line is not None and one_line is not None and zero_line > one_line:
            out.append(
                Finding(
                    "R200",
                    zero_line,
                    "put the '0.' measurement node before the '1.' phase node in this diagram.",
                    SOURCES["R200"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# Rule registration
# ---------------------------------------------------------------------------

RULES = [
    Rule("R024", SOURCES["R024"], check_r024, kinds=PLAN_KINDS),
    Rule("R076", SOURCES["R076"], check_r076, kinds=PLAN_REGISTER_KINDS),
    Rule("R114", SOURCES["R114"], check_r114, kinds=PLAN_REGISTER_KINDS),
    Rule("R121", SOURCES["R121"], check_r121, kinds=PLAN_REGISTER_KINDS),
    Rule("R122", SOURCES["R122"], check_r122, kinds=PLAN_REGISTER_KINDS),
    Rule("R123", SOURCES["R123"], check_r123, kinds=PLAN_REGISTER_KINDS),
    Rule("R153", SOURCES["R153"], check_r153, kinds=PLAN_REGISTER_KINDS),
    Rule("R186", SOURCES["R186"], check_r186, kinds=PLAN_KINDS),
    Rule("R187", SOURCES["R187"], check_r187, kinds=PLAN_KINDS),
    Rule("R188", SOURCES["R188"], check_r188, kinds=PLAN_KINDS),
    Rule("R189", SOURCES["R189"], check_r189, kinds=PLAN_KINDS),
    Rule("R190", SOURCES["R190"], check_r190, kinds=PLAN_KINDS),
    Rule("R191", SOURCES["R191"], check_r191, kinds=PLAN_KINDS),
    Rule("R193", SOURCES["R193"], check_r193, kinds=PLAN_KINDS),
    Rule("R194", SOURCES["R194"], check_r194, kinds=PLAN_KINDS),
    Rule("R195", SOURCES["R195"], check_r195, kinds=PLAN_KINDS),
    Rule("R197", SOURCES["R197"], check_r197, kinds=PLAN_KINDS),
    Rule("R198", SOURCES["R198"], check_r198, kinds=PLAN_KINDS),
    Rule("R200", SOURCES["R200"], check_r200, kinds=PLAN_KINDS),
]

# ---------------------------------------------------------------------------
# NOT_CHECKED: none. Every row in this unit's scope is at least partially
# mechanical; R121 and R200 carry a composite class (S/M and Q/M/S) whose
# non-mechanical parts (judging what belongs collapsed; whether the request
# names something to measure; a redundancy judgement between sections 4 and
# 5; whether a measurement's returned result appears in the request) this
# module deliberately does not implement, per the brief's "For a composite
# class ... implement only the mechanical part the Check spec names."
# ---------------------------------------------------------------------------

NOT_CHECKED = []
