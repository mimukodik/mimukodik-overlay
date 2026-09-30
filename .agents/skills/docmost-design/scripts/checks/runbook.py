"""Runbook-skeleton rules, plus the shared plan/register/runbook table-ID and
comparison-table rows (R104, R110, R111) and the shared plan/runbook
diagram rows (R125, R127, R157, R158), assigned whole to this unit per the
brief ("plan, register, runbook: R104 R110 R111" and similar rows are this
unit's, not split across the plan/register units).

Every rule row is cited by its rules.md ID; SOURCES gives the skill
file:line from that row's Where column so findings can point back to it.
"""

import re

from check_page import (
    Finding,
    Rule,
    split_leading_glyph,
)

SOURCES = {
    "R104": "design.md:106",
    "R110": "design.md:107",
    "R111": "design.md:108",
    "R125": "design.md:127",
    "R127": "design.md:129",
    "R130": "design.md:130",
    "R132": "design.md:131",
    "R138": "design.md:136",
    "R139": "design.md:137",
    "R157": "blocks.md:123",
    "R158": "blocks.md:124",
    "R221": "skeleton-runbook.md:9",
    "R223": "skeleton-runbook.md:28-38 / skeleton-runbook.md:124",
    "R224": "skeleton-runbook.md:41-50",
    "R225": "skeleton-runbook.md:54-63",
    "R226": "skeleton-runbook.md:66-90",
    "R227": "skeleton-runbook.md:93-97",
    "R228": "skeleton-runbook.md:100-110",
    "R229": "skeleton-runbook.md:114-119",
    "R236": "skeleton-runbook.md:126",
    "R239": "skeleton-runbook.md:127",
    "R245": "skeleton-runbook.md:134",
}

INLINE_CODE_RE = re.compile(r"`[^`]*`")
VERDICT_GLYPHS = ("✅", "❌", "⚠️", "⚠", "⛔", "❓")
COLOUR_GLYPHS = ("\U0001F7E0", "\U0001F7E2", "\U0001F535", "\U0001F7E3")


def _norm(glyph):
    return (glyph or "").replace("️", "")


def _h2(page):
    return [h for h in page.headings if h.level == 2]


IN_SHORT_GLYPH = "\U000026A1"  # ⚡, skeleton-runbook.md:20's fixed "0. In short"


def _has_in_short_heading(page):
    return any(_norm(h.glyph) == _norm(IN_SHORT_GLYPH) for h in _h2(page))


def _is_another_runbook_section(page, h):
    """True when h positively identifies as one of the runbook's OTHER
    skeleton sections: step-by-step 🛠️ (skeleton-runbook.md:66-90,
    STEP_HEADING_RE), escalation 🆘 (skeleton-runbook.md:93-97,
    ESCALATION_HEADING_RE), known gaps ⚠️ (skeleton-runbook.md:114-119,
    GAPS_HEADING_RE), the "ways compared" section (skeleton-runbook.md:41-50:
    both its own heading glyph and label are free, but its table is fixed
    to 'Way | ... | State' in its first and last columns, per
    _is_ways_table; design.md:128 confirms it is "one table" and that
    "the choice is an info callout"), or the "what to collect first"
    section (skeleton-runbook.md:54-63: also a free heading, but its table
    is fixed to 'Input | Format | Where it comes from | ...' per
    _is_inputs_table; design.md:129 confirms "the inputs are collected...
    in the skeleton's table"). Used to reject a heading that is merely
    numbered '1.' after "how it works" itself was cut
    (skeleton-runbook.md:5's renumbering applies to every section, "how it
    works" included; skeleton-runbook.md:133, "otherwise it is cut, like
    every section the request does not fill") -- in that case the section
    now numbered '1.' is genuinely one of these others, not a garbled "how
    it works" section."""
    if STEP_HEADING_RE.match(h.text) or ESCALATION_HEADING_RE.match(h.text) or GAPS_HEADING_RE.match(h.text):
        return True
    start, end = _section_range(page, h)
    for t in page.tables:
        if start <= t.header_line <= end and (_is_ways_table(t) or _is_inputs_table(t)):
            return True
    return False


def _how_it_works_heading(page):
    """Find the runbook's "how it works" section heading
    (skeleton-runbook.md:28-38, skeleton-runbook.hu.md:20-30). Its own
    heading takes the title's topic glyph rather than a fixed one
    (skeleton-runbook.md:127), so unlike a fixed-glyph section it carries
    no glyph or label to look up by at all.

    Only when '0. In short' is present does a heading literally numbered
    '1.' count, and even then only when it does not positively identify as
    one of the runbook's other sections: every section renumbers to fill
    the gaps the request leaves, including "how it works" itself
    (skeleton-runbook.md:5, :133), so a heading numbered '1.' after it was
    cut is genuinely a different section (most often "the ways compared",
    or step-by-step) that moved up, not a garbled "how it works" section --
    '_is_another_runbook_section' rejects that case by checking the
    candidate against every other section's own fixed identity. What the
    '0. In short' guard rules out is the section *before* "how it works"
    moving it, which would mean it is no longer numbered '1.' at all;
    calib-judged-1.tsv row 150 is the case this fallback does still need: a
    runbook whose section 1 keeps its position (nothing before or
    including it was cut) and its own topic glyph, but carries no 'how it
    works' content at all, while a *later* section happens to carry a
    mermaid diagram of its own -- picking a section by content match alone
    would misidentify that later section as section 1 instead. Only when
    '0. In short' is missing -- meaning it was itself cut and this section
    renumbered to '0.' -- does content take over: the only runbook section
    skeleton-runbook.md opens with a 'flowchart' mermaid diagram right
    after the heading."""
    if _has_in_short_heading(page):
        for h in _h2(page):
            if re.match(r"^1\.\s", h.text) and not _is_another_runbook_section(page, h):
                return h
        return None
    for h in _h2(page):
        start, end = _section_range(page, h)
        for cb in page.code_blocks:
            if cb.lang == "mermaid" and start <= cb.start_line <= end:
                if cb.content_text().lstrip().startswith("flowchart"):
                    return h
    return None


def _section_range(page, heading):
    h2 = _h2(page)
    idx = h2.index(heading)
    end = (h2[idx + 1].line - 1) if idx + 1 < len(h2) else page.n
    return heading.line, end


def _top_bullets_in_range(page, start, end):
    return [
        li
        for li in page.list_items
        if li.marker == "-" and li.indent == 0 and start <= li.line <= end
    ]


# ---------------------------------------------------------------------------
# R221 -- the runbook title's question form
# ---------------------------------------------------------------------------

ISSUE_KEY = r"[A-Z]+-\d+"
R221_PLAIN_RE = re.compile(r"^[^:]+:\s.+\?$")
R221_ISSUE_RE = re.compile(r"^" + ISSUE_KEY + r" · [^:]+:\s.+\?$")


def check_r221(page, ctx):
    out = []
    if page.title_glyph is None:
        return out  # R014 already flags a missing title glyph
    text = page.title_text.strip()
    if not (R221_PLAIN_RE.match(text) or R221_ISSUE_RE.match(text)):
        out.append(
            Finding(
                "R221",
                1,
                "write the runbook title as '<subject>: <question>?' or "
                "'<ISSUE-KEY> · <subject>: <question>?'.",
                SOURCES["R221"],
            )
        )
    return out


# ---------------------------------------------------------------------------
# R223, R236, R238(NOT_CHECKED), R239 -- section 1, "how the system works"
# ---------------------------------------------------------------------------


def check_r223(page, ctx):
    out = []
    h = _how_it_works_heading(page)
    if h is None:
        return out
    start, end = _section_range(page, h)
    bullets = _top_bullets_in_range(page, start, end)
    seen_warning = False
    seen_symptom = False
    for li in bullets:
        g = _norm(li.glyph)
        if g == "\U0001F527":  # 🔧
            if seen_warning or seen_symptom:
                out.append(
                    Finding(
                        "R223",
                        li.line,
                        "put every \U0001F527 part bullet before any ⚠️/❌ bullet in section 1.",
                        SOURCES["R223"],
                    )
                )
        elif g in ("⚠", "⚠️"):
            if seen_symptom:
                out.append(
                    Finding(
                        "R223",
                        li.line,
                        "put every ⚠️ bullet before any ❌ bullet in section 1.",
                        SOURCES["R223"],
                    )
                )
            seen_warning = True
        elif g == "❌":
            seen_symptom = True
    return out


ESCALATE_WORD_RE = re.compile(r"\b(escalat\w*|eszkal\w*)\b", re.I)
TIME_SPAN_RE = re.compile(r"\b\d+\s*(minute|minutes|perc|hour|hours|óra)\b", re.I)


def check_r236(page, ctx):
    out = []
    h = _how_it_works_heading(page)
    if h is None:
        return out
    start, end = _section_range(page, h)
    for li in _top_bullets_in_range(page, start, end):
        if _norm(li.glyph) not in ("⚠", "⚠️"):
            continue
        if ESCALATE_WORD_RE.search(li.rest) and TIME_SPAN_RE.search(li.rest):
            out.append(
                Finding(
                    "R236",
                    li.line,
                    "move this escalation time limit out of section 1's ⚠️ bullets; "
                    "it belongs in the escalation section.",
                    SOURCES["R236"],
                )
            )
    return out


def check_r239(page, ctx):
    out = []
    h = _how_it_works_heading(page)
    if h is None or page.title_glyph is None:
        return out
    hg = _norm(h.glyph)
    if hg == "\U0001F527":
        out.append(
            Finding(
                "R239",
                h.line,
                "give section 1's heading the title's own topic glyph, never \U0001F527.",
                SOURCES["R239"],
            )
        )
        return out
    if hg != _norm(page.title_glyph):
        out.append(
            Finding(
                "R239",
                h.line,
                "give section 1's heading the same glyph as the title (%r), not %r."
                % (page.title_glyph, h.glyph),
                SOURCES["R239"],
            )
        )
    return out


# ---------------------------------------------------------------------------
# R224 -- section 2, the ways table and its recommendation callout
# ---------------------------------------------------------------------------


def _is_ways_table(t):
    if len(t.header) != 4:
        return False
    h0 = t.header[0].strip().lower()
    h3 = t.header[-1].strip().lower()
    return h0 in ("way", "út") and h3 in ("state", "állapot")


def check_r224(page, ctx):
    out = []
    for t in page.tables:
        if not _is_ways_table(t):
            continue
        for ridx, row in enumerate(t.rows):
            if len(row) < 4:
                continue
            state_cell = row[3].strip()
            if not (state_cell.startswith("✅") or state_cell.startswith("❌")):
                out.append(
                    Finding(
                        "R224",
                        t.row_lines[ridx],
                        "open this ways-table State cell with ✅ or ❌.",
                        SOURCES["R224"],
                    )
                )
        later_callouts = sorted(
            (c for c in page.callouts if c.start_line > t.end_line), key=lambda c: c.start_line
        )
        ok = False
        if later_callouts:
            rec = later_callouts[0]
            if rec.ctype == "info":
                first_ln, first_txt = rec.first_content_line()
                if first_txt and re.match(
                    r"^\U0001F9ED \*\*(Recommendation|Ajánlás):\*\*", first_txt.strip()
                ):
                    ok = True
        if not ok:
            out.append(
                Finding(
                    "R224",
                    t.header_line,
                    "follow the ways table with a ':::info' callout led by "
                    "'\U0001F9ED **Recommendation:**'.",
                    SOURCES["R224"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R225, R139 -- the inputs table and its optional trap callout
# ---------------------------------------------------------------------------


def _is_inputs_table(t):
    if len(t.header) < 3:
        return False
    h0 = t.header[0].strip().lower()
    h1 = t.header[1].strip().lower()
    h2t = t.header[2].strip().lower()
    return (
        ("input" in h0 or "bemenet" in h0)
        and ("format" in h1 or "formátum" in h1)
        and ("where it comes from" in h2t or "honnan" in h2t)
    )


def check_r225(page, ctx):
    out = []
    for t in page.tables:
        if not _is_inputs_table(t):
            continue
        if len(t.header) != 4:
            out.append(
                Finding(
                    "R225",
                    t.header_line,
                    "use exactly the four columns 'Input | Format | Where it comes from | "
                    "<this case's value>' for the inputs table.",
                    SOURCES["R225"],
                )
            )
        later_callouts = sorted(
            (c for c in page.callouts if c.start_line > t.end_line), key=lambda c: c.start_line
        )
        if later_callouts:
            c = later_callouts[0]
            if c.ctype == "warning":
                first_ln, first_txt = c.first_content_line()
                if not (first_txt and first_txt.strip().startswith("❗")):
                    out.append(
                        Finding(
                            "R225",
                            c.start_line,
                            "open the inputs trap callout with ❗.",
                            SOURCES["R225"],
                        )
                    )
    return out


def check_r139(page, ctx):
    out = []
    for t in page.tables:
        if not _is_inputs_table(t):
            continue
        first_step = next(
            (li for li in page.list_items if li.marker == "num" and li.indent == 0), None
        )
        if first_step is not None and t.header_line > first_step.line:
            out.append(
                Finding(
                    "R139",
                    t.header_line,
                    "put the inputs table before the first numbered step.",
                    SOURCES["R139"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R226 -- the fixed "Step by step" heading's glyph
# ---------------------------------------------------------------------------

STEP_HEADING_RE = re.compile(r"^\d+\.\s+(Step by step|Lépésről lépésre):")


def check_r226(page, ctx):
    out = []
    for h in _h2(page):
        if not STEP_HEADING_RE.match(h.text):
            continue
        if _norm(h.glyph) != "\U0001F6E0":
            out.append(
                Finding(
                    "R226",
                    h.line,
                    "give the step-by-step section heading its fixed glyph \U0001F6E0️.",
                    SOURCES["R226"],
                )
            )
    return out


# ---------------------------------------------------------------------------
# R227 -- the escalation section's two fixed bullets
# ---------------------------------------------------------------------------

ESCALATION_HEADING_RE = re.compile(r"^\d+\.\s+(Escalation|Eszkaláció):")


def check_r227(page, ctx):
    out = []
    h2 = _h2(page)
    for idx, h in enumerate(h2):
        if not ESCALATION_HEADING_RE.match(h.text):
            continue
        end = (h2[idx + 1].line - 1) if idx + 1 < len(h2) else page.n
        bullets = _top_bullets_in_range(page, h.line, end)
        want = [
            ("⏱️", ("When:", "Mikor:")),
            ("\U0001F464", ("To whom:", "Kihez:")),
        ]
        if len(bullets) != 2:
            out.append(
                Finding(
                    "R227",
                    h.line,
                    "give the escalation section exactly two bullets: "
                    "'⏱️ **When:**' then '\U0001F464 **To whom:**'.",
                    SOURCES["R227"],
                )
            )
            continue
        for li, (glyph, labels) in zip(bullets, want):
            m = re.match(r"^\*\*([^*]+)\*\*", li.rest)
            label_ok = bool(m) and m.group(1) in labels
            if _norm(li.glyph) != _norm(glyph) or not label_ok:
                out.append(
                    Finding(
                        "R227",
                        li.line,
                        "write this escalation bullet as '%s **%s**'." % (glyph, labels[0]),
                        SOURCES["R227"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R228, R229, R245 -- the constraint section and "Known gaps"
# ---------------------------------------------------------------------------

GAPS_HEADING_RE = re.compile(r"^\d+\.\s+(Known gaps|Ismert hiányok)\s*$")


def _known_gaps_heading(page):
    for h in _h2(page):
        if GAPS_HEADING_RE.match(h.text):
            return h
    return None


def _last_section_violation(page):
    h = _known_gaps_heading(page)
    if h is None:
        return None
    h2 = _h2(page)
    if h2[-1].line != h.line:
        return h
    return None


def check_r229(page, ctx):
    out = []
    h = _known_gaps_heading(page)
    if h is None:
        return out
    v = _last_section_violation(page)
    if v is not None:
        out.append(
            Finding(
                "R229",
                v.line,
                "make 'Known gaps' the page's last '##' section.",
                SOURCES["R229"],
            )
        )
    h2 = _h2(page)
    idx = h2.index(h)
    end = (h2[idx + 1].line - 1) if idx + 1 < len(h2) else page.n
    tables = [t for t in page.tables if h.line < t.header_line <= end]
    if not tables:
        out.append(
            Finding(
                "R229",
                h.line,
                "give the Known gaps section its '# | Gap | What to do' table.",
                SOURCES["R229"],
            )
        )
        return out
    t = tables[0]
    if len(t.header) != 3:
        out.append(
            Finding(
                "R229",
                t.header_line,
                "use exactly the three columns '# | Gap | What to do' for the Known gaps table.",
                SOURCES["R229"],
            )
        )
    for ridx, row in enumerate(t.rows):
        if len(row) < 2:
            continue
        gap_cell = row[1].strip()
        if not (gap_cell.startswith("❌") or gap_cell.startswith("\U0001F9F7")):
            out.append(
                Finding(
                    "R229",
                    t.row_lines[ridx],
                    "open this Gap cell with ❌ or \U0001F9F7.",
                    SOURCES["R229"],
                )
            )
    return out


def check_r228(page, ctx):
    v = _last_section_violation(page)
    if v is None:
        return []
    return [
        Finding(
            "R228",
            v.line,
            "the constraint section must precede 'Known gaps': keep 'Known gaps' as the "
            "page's last section.",
            SOURCES["R228"],
        )
    ]


def check_r245(page, ctx):
    v = _last_section_violation(page)
    if v is None:
        return []
    return [
        Finding(
            "R245",
            v.line,
            "the constraint section must precede 'Known gaps': keep 'Known gaps' as the "
            "page's last section.",
            SOURCES["R245"],
        )
    ]


# ---------------------------------------------------------------------------
# R130, R132, R133 -- commands and their check lines
# ---------------------------------------------------------------------------

CLI_START_RE = re.compile(
    r"^(kubectl|git|curl|npm|pnpm|yarn|docker|systemctl|journalctl|ssh|psql|aws|gcloud|helm|"
    r"terraform)\b",
    re.I,
)
SQL_START_RE = re.compile(r"^(SELECT|INSERT|UPDATE|DELETE)\b", re.I)
CHECK_LINE_RE = re.compile(r"^✅\s+\*\*(Check|Ellenőrzés):\*\*")


def _looks_like_command(text):
    t = text.strip().strip("`")
    return bool(CLI_START_RE.match(t) or SQL_START_RE.match(t))


def check_r130(page, ctx):
    out = []
    for lineno, raw in enumerate(page.lines, start=1):
        kind = page.line_kind[lineno - 1]
        if kind in ("code", "table"):
            continue
        is_check_line = bool(CHECK_LINE_RE.match(raw.strip()))
        for m in INLINE_CODE_RE.finditer(raw):
            content = m.group(0)[1:-1]
            if _looks_like_command(content) and not is_check_line:
                out.append(
                    Finding(
                        "R130",
                        lineno,
                        "put this command in its own fenced code block instead of writing it "
                        "inline, unless it sits inside a '✅ Check:' line or a check-column "
                        "table cell.",
                        SOURCES["R130"],
                    )
                )
    return out


READ_VERB_RE = re.compile(r"\b(get|status|describe|logs|show|list|select|find|top)\b", re.I)
MUTATE_VERB_RE = re.compile(
    r"\b(restart|delete|apply|rotate|update|insert|create|patch|rollout|scale|kill|drop|set)\b",
    re.I,
)


def check_r132(page, ctx):
    out = []
    for cb in page.code_blocks:
        if not cb.content:
            continue
        first_line = cb.content[0][1]
        if MUTATE_VERB_RE.search(first_line) or not READ_VERB_RE.search(first_line):
            continue
        if cb.end_line is None:
            continue
        j = cb.end_line + 1
        while j <= page.n and page.line(j).strip() == "":
            j += 1
        if j > page.n or not CHECK_LINE_RE.match(page.line(j).strip()):
            out.append(
                Finding(
                    "R132",
                    cb.start_line,
                    "follow this state-reading code block with a '✅ **Check:**' line.",
                    SOURCES["R132"],
                )
            )
    return out


# R133 and R136 are retired into NOT_CHECKED below (the brief's fix 10):
# calibration found each needs judgement the M classification in rules.md
# did not anticipate.


# ---------------------------------------------------------------------------
# R138 -- numbered steps
# ---------------------------------------------------------------------------


def check_r138(page, ctx):
    out = []
    numbered = [li for li in page.list_items if li.marker == "num" and li.indent == 0]
    h2_lines = sorted(h.line for h in page.headings if h.level == 2)

    def section_index(line):
        idx = 0
        for hl in h2_lines:
            if line > hl:
                idx += 1
        return idx

    groups = []
    cur = []
    last_sec = None
    for li in numbered:
        sec = section_index(li.line)
        if cur and sec != last_sec:
            groups.append(cur)
            cur = []
        cur.append(li)
        last_sec = sec
    if cur:
        groups.append(cur)

    for group in groups:
        start_num = group[0].num
        if start_num is None:
            continue
        for i, li in enumerate(group):
            expected = start_num + i
            if li.num != expected:
                out.append(
                    Finding(
                        "R138",
                        li.line,
                        "keep step numbers sequential across this list; expected %d here."
                        % expected,
                        SOURCES["R138"],
                    )
                )

    # The "fence stays at the list's own left margin" half of this rule is
    # not checkable with this parser: parse_page only recognises a fence
    # anchored at column 0 (r"^(`{3,})..."); an indented fence is never
    # parsed as a code block at all, so it can never reach this check.
    # Teaching the parser to recognise an indented fence would change what
    # counts as a code block for every other rule that reads page.code_blocks,
    # which is a change to the parser's existing behaviour, not an addition
    # -- out of bounds per the brief. Left unimplemented; noted in the report.
    return out


# ---------------------------------------------------------------------------
# R125, R127 -- the diagram opening its section, and its node labels
# ---------------------------------------------------------------------------


def check_r125(page, ctx):
    out = []
    for cb in page.code_blocks:
        if cb.lang != "mermaid":
            continue
        sec = page.section_for_line(cb.start_line)
        if sec is None:
            continue
        start, end = sec.heading.line + 1, cb.start_line - 1
        bad = False
        i = start
        details_by_start = {d.start_line: d for d in page.details_blocks}
        while i <= end:
            kind = page.line_kind[i - 1]
            if kind == "blank":
                i += 1
                continue
            if kind == "details" and i in details_by_start:
                d = details_by_start[i]
                if d.end_line:
                    i = d.end_line + 1
                    continue
                bad = True
                break
            if kind == "details":
                i += 1
                continue
            bad = True
            break
        if bad:
            out.append(
                Finding(
                    "R125",
                    cb.start_line,
                    "open this section with the diagram right after the heading (a collapsed "
                    "user-story list may come first, nothing else).",
                    SOURCES["R125"],
                )
            )
    return out


MERMAID_NODE_RE = re.compile(r'\["([^"]*)"\]')


def check_r127(page, ctx):
    out = []
    for cb in page.code_blocks:
        if cb.lang != "mermaid":
            continue
        for ln, t in cb.content:
            for m in MERMAID_NODE_RE.finditer(t):
                label = m.group(1)
                glyph, rest = split_leading_glyph(label)
                if glyph is None:
                    out.append(
                        Finding(
                            "R127",
                            ln,
                            "lead this mermaid node label with a glyph.",
                            SOURCES["R127"],
                        )
                    )
                    continue
                body = rest.split("<br/>", 1)[0].split("<br>", 1)[0]
                if body.strip() == "" or "<" in body:
                    out.append(
                        Finding(
                            "R127",
                            ln,
                            "give this mermaid node a short name after its glyph, then an "
                            "optional '<br/>' detail.",
                            SOURCES["R127"],
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# R157, R158 -- mermaid subgraphs and escaped angle brackets
# ---------------------------------------------------------------------------

SUBGRAPH_ANY_RE = re.compile(r"^\s*subgraph\b", re.I)
SUBGRAPH_FORM_RE = re.compile(r'^\s*subgraph\s+\S+\["(.+)"\]\s*$')


def check_r157(page, ctx):
    out = []
    for cb in page.code_blocks:
        if cb.lang != "mermaid":
            continue
        for ln, t in cb.content:
            if not SUBGRAPH_ANY_RE.match(t):
                continue
            m = SUBGRAPH_FORM_RE.match(t)
            if not m:
                out.append(
                    Finding(
                        "R157",
                        ln,
                        'write the subgraph as \'subgraph <id>["<glyph> <name>"]\'.',
                        SOURCES["R157"],
                    )
                )
                continue
            glyph, _rest = split_leading_glyph(m.group(1))
            if glyph is None:
                out.append(
                    Finding(
                        "R157",
                        ln,
                        "lead the subgraph's label with a glyph.",
                        SOURCES["R157"],
                    )
                )
    return out


LABEL_STRING_RE = re.compile(r'"([^"]*)"')
BR_TAG_RE = re.compile(r"(?i)<br\s*/?>")


def check_r158(page, ctx):
    out = []
    for cb in page.code_blocks:
        if cb.lang != "mermaid":
            continue
        for ln, t in cb.content:
            for m in LABEL_STRING_RE.finditer(t):
                cleaned = BR_TAG_RE.sub("", m.group(1))
                if "<" in cleaned or ">" in cleaned:
                    out.append(
                        Finding(
                            "R158",
                            ln,
                            "escape '<'/'>' inside this mermaid label as '&lt;'/'&gt;'.",
                            SOURCES["R158"],
                        )
                    )
    return out


# ---------------------------------------------------------------------------
# R104 -- row-ID letters by table kind (plan, register, runbook)
# ---------------------------------------------------------------------------


def _headers_lower(t):
    return [c.strip().lower() for c in t.header]


def _has(headers, pattern):
    return any(re.search(pattern, h) for h in headers)


TABLE_ID_KINDS = [
    (lambda h: _has(h, r"dönt|decision") and _has(h, r"ki dönt|who decided"), ("D", "G", "P")),
    (
        lambda h: _has(h, r"tény|fact")
        and _has(h, r"forrás|source")
        and not _has(h, r"megerősítés|confirmation"),
        ("F",),
    ),
    (lambda h: _has(h, r"^mint|^as a"), ("US",)),
    (lambda h: _has(h, r"mit mérünk|what we measure"), ("S",)),
    (lambda h: _has(h, r"téma|topic") and _has(h, r"javas|propos"), ("K",)),
    (lambda h: _has(h, r"hiány|gap") and _has(h, r"teend|what to do"), ("H",)),
]

ROW_ID_RE = re.compile(r"^([A-Za-z]+)(\d+)$")


LETTER_SECTION_RE = re.compile(r"^[A-Z]\.\s")


def check_r104(page, ctx):
    out = []
    for t in page.tables:
        headers = _headers_lower(t)
        letters = None
        for pred, allowed in TABLE_ID_KINDS:
            if pred(headers):
                letters = allowed
                break
        if letters is None:
            continue
        if ctx["kind"] == "register" and letters == ("F",):
            sec = page.section_for_line(t.header_line)
            if sec is not None and LETTER_SECTION_RE.match(sec.heading.text):
                # design.md:106, the sentence right after the letter list:
                # "A register's subject tables number their rows with the
                # subject's letter instead" -- checks/register.py's R106
                # already validates this table against its own subject
                # letter, so R104's generic "F" demand does not reach a
                # fact table under a lettered subject section.
                continue
        for ridx, row in enumerate(t.rows):
            if not row:
                continue
            cell = row[0].strip().strip("`")
            m = ROW_ID_RE.match(cell)
            if not m or m.group(1) not in letters:
                out.append(
                    Finding(
                        "R104",
                        t.row_lines[ridx],
                        "use a row ID from {%s} for this table's kind, not %r."
                        % (", ".join(letters), cell),
                        SOURCES["R104"],
                    )
                )
    return out


# ---------------------------------------------------------------------------
# R110, R111 -- comparison and ways tables
# ---------------------------------------------------------------------------


def _is_comparison_table(t):
    if len(t.header) < 3:
        return False
    rest = t.header[1:]
    return all(any(c.strip().startswith(g) for g in COLOUR_GLYPHS) for c in rest)


def check_r110(page, ctx):
    out = []
    for t in page.tables:
        if _is_ways_table(t) or not _is_comparison_table(t):
            continue
        for ridx, row in enumerate(t.rows):
            if not row:
                continue
            cell = row[0].strip()
            if not re.match(r"^\*\*[^*]+\*\*", cell):
                out.append(
                    Finding(
                        "R110",
                        t.row_lines[ridx],
                        "put this comparison row's first-column cell in bold.",
                        SOURCES["R110"],
                    )
                )
    return out


def check_r111(page, ctx):
    out = []
    for t in page.tables:
        if _is_ways_table(t):
            col = len(t.header) - 1
            for ridx, row in enumerate(t.rows):
                if col >= len(row):
                    continue
                cell = row[col].strip()
                if not any(cell.startswith(g) for g in VERDICT_GLYPHS):
                    out.append(
                        Finding(
                            "R111",
                            t.row_lines[ridx],
                            "open this ways-table State cell with a verdict glyph "
                            "(✅ ❌ ⚠️ ⛔ ❓).",
                            SOURCES["R111"],
                        )
                    )
        elif _is_comparison_table(t):
            for ridx, row in enumerate(t.rows):
                for cidx, cell in enumerate(row):
                    if cidx == 0:
                        continue
                    c = cell.strip()
                    if c and not any(c.startswith(g) for g in VERDICT_GLYPHS):
                        out.append(
                            Finding(
                                "R111",
                                t.row_lines[ridx],
                                "open this comparison cell with a verdict glyph "
                                "(✅ ❌ ⚠️ ⛔ ❓).",
                                SOURCES["R111"],
                            )
                        )
    return out


# ---------------------------------------------------------------------------
# Rule registration
# ---------------------------------------------------------------------------

RUNBOOK_ONLY = {"runbook"}
# A rework of a non-skeleton page is a how-to-type page (a reworked plan,
# runbook or register is checked under its own skeleton kind instead), so
# R130/R132/R138/R139's procedure checks (a command in its own fenced code
# block, a state-read followed by a Check line, sequential step numbers, the
# inputs table before the first step) apply to it exactly as they do to a
# how-to page.
RUNBOOK_HOW_TO = {"runbook", "how-to", "rework"}
RUNBOOK_PLAN = {"runbook", "plan"}
PLAN_REGISTER_RUNBOOK = {"plan", "register", "runbook"}

RULES = [
    Rule("R104", SOURCES["R104"], check_r104, kinds=PLAN_REGISTER_RUNBOOK),
    Rule("R110", SOURCES["R110"], check_r110, kinds=PLAN_REGISTER_RUNBOOK),
    Rule("R111", SOURCES["R111"], check_r111, kinds=PLAN_REGISTER_RUNBOOK),
    Rule("R125", SOURCES["R125"], check_r125, kinds=RUNBOOK_PLAN),
    Rule("R127", SOURCES["R127"], check_r127, kinds=RUNBOOK_PLAN),
    Rule("R130", SOURCES["R130"], check_r130, kinds=RUNBOOK_HOW_TO),
    Rule("R132", SOURCES["R132"], check_r132, kinds=RUNBOOK_HOW_TO),
    Rule("R138", SOURCES["R138"], check_r138, kinds=RUNBOOK_HOW_TO),
    Rule("R139", SOURCES["R139"], check_r139, kinds=RUNBOOK_HOW_TO),
    Rule("R157", SOURCES["R157"], check_r157, kinds=RUNBOOK_PLAN),
    Rule("R158", SOURCES["R158"], check_r158, kinds=RUNBOOK_PLAN),
    Rule("R221", SOURCES["R221"], check_r221, kinds=RUNBOOK_ONLY),
    Rule("R223", SOURCES["R223"], check_r223, kinds=RUNBOOK_ONLY),
    Rule("R224", SOURCES["R224"], check_r224, kinds=RUNBOOK_ONLY),
    Rule("R225", SOURCES["R225"], check_r225, kinds=RUNBOOK_ONLY),
    Rule("R226", SOURCES["R226"], check_r226, kinds=RUNBOOK_ONLY),
    Rule("R227", SOURCES["R227"], check_r227, kinds=RUNBOOK_ONLY),
    Rule("R228", SOURCES["R228"], check_r228, kinds=RUNBOOK_ONLY),
    Rule("R229", SOURCES["R229"], check_r229, kinds=RUNBOOK_ONLY),
    Rule("R236", SOURCES["R236"], check_r236, kinds=RUNBOOK_ONLY),
    Rule("R239", SOURCES["R239"], check_r239, kinds=RUNBOOK_ONLY),
    Rule("R245", SOURCES["R245"], check_r245, kinds=RUNBOOK_ONLY),
]

# ---------------------------------------------------------------------------
# NOT_CHECKED: in-scope rows this unit does not implement, with why.
# ---------------------------------------------------------------------------

NOT_CHECKED = [
    (
        "R133",
        "M (design.md:131), runbook/how-to. Whether the inline code or quoted "
        "span on a '✅ **Check:**' line actually names the state to compare, "
        "rather than merely being present on the line, needs judgement the M "
        "classification did not anticipate: calib-grades.tsv's "
        "luna-high-skill-lang-en-v046a/T2 shows a prose-named condition with "
        "no code/quote flagged as a false positive, and v046b/T2 shows a "
        "vague 'for inspection' line passed only because an unrelated "
        "backticked term (the queried view's own name, already stated in "
        "the command above) satisfies the has_concrete test. Retired rather "
        "than guessing a stricter mechanical test.",
    ),
    (
        "R136",
        "M (design.md:135), runbook/how-to. Whether a step needs to name its "
        "own concrete value, or may defer it to the fenced code block right "
        "after it, depends on what the request gives that step -- a "
        "judgement, not a shape a mechanical scan can settle (sample rows "
        "93-95 in the brief's calibration). Retired rather than guessing.",
    ),
    (
        "R238",
        "M (skeleton-runbook.md:127), runbook. Its Check spec is \"Every bullet describing "
        "a system part in section 1 opens with \U0001F527, never with that part's diagram/topic "
        "icon\", but *which* bullet \"describes a system part\" (as opposed to an edge, a "
        "symptom or a first check) is exactly the judgement R230 makes (\"a \U0001F527 bullet "
        "names an actual system component, never the dashboard/log/view/client used to "
        "inspect it\"), and R230 is S-classified and out of this unit's scope. Without that "
        "classification the only glyphs this checker can see in section 1 are the ones "
        "already governed by R223 (\U0001F527/⚠️/❌ ordering); flagging any *other* "
        "leading glyph there as a \"part bullet wrongly iconed\" would be guessing that the "
        "line is about a part at all (it could legitimately be a first-check bullet with "
        "its own icon per skeleton-runbook.md:124). Coding a content-matching heuristic "
        "against the mermaid diagram's own node icons was considered and rejected as "
        "guessing beyond the row's own Check spec.",
    ),
]
