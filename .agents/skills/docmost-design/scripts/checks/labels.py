"""R145/R146: a page prints the fixed labels of its own language verbatim
(design.md:152-153, the "Labels" table at design.md:155-172, and the Label
table at the end of rules.md, "General frame (all page kinds)").

Only the general-frame labels are checked here (the plan/register/runbook
skeleton labels belong to the later units that own those page kinds). The
check is deliberately one-directional and conservative: it flags the OTHER
language's exact fixed text appearing on a page of a given --lang, rather
than trying to decide whether a label slot "should" be present at all (that
needs the request text, which this checker never has). A custom label that
matches neither language's fixed text is left alone, because guessing is
against the brief.
"""

from check_page import BOLD_RE, STATUS_BADGE_RE, Finding, Rule

SOURCE = "design.md:152-153"

# Fixed lead-in labels that are always written as a bold span:
# "**<label>**". (en, hu)
BOLD_PAIRS = [
    ("What is this page for?", "Mire jó ez az oldal?"),
    ("Status:", "Státusz:"),
    ("Fact base:", "Tényalap:"),
    ("Based on:", "Erre épül:"),
    ("What do we expect from it?", "Mit várunk tőle?"),
    ("Method:", "Módszer:"),
    ("Recommendation:", "Ajánlás:"),
    ("Deliberately left out:", "Szándékosan kihagyva:"),
    ("Check:", "Ellenőrzés:"),
    ("Draft:", "Vázlat:"),
    ("Preliminary:", "Előzetes:"),
]

# Fixed plain-text labels that are not bold.
PLAIN_PAIRS = [
    ("(expandable)", "(kinyitható)"),
]

# Heading text after stripping a leading "<number-or-letter>. " prefix.
HEADING_PREFIX_PAIRS = [
    ("In short", "Röviden"),
    ("Sources", "Források"),
]

# Heading text compared verbatim (no numeric prefix).
HEADING_EXACT_PAIRS = [
    ("Subpages", "Aloldalak"),
]

BADGE_PAIRS = [
    ("PLAN", "TERV"),
    ("PROPOSAL", "JAVASLAT"),
    ("USER", "FELHASZNÁLÓ"),
    ("GIVEN", "ADOTT"),
    ("VERIFIED", "IGAZOLT"),
    ("PARTLY", "RÉSZBEN"),
    ("TO MEASURE", "MÉRENDŐ"),
]

import re

_HEADING_PREFIX_RE = re.compile(r"^(?:\d+\.|[A-Z]\d*\.)\s*")


def _wrong_language_findings(page, lang, rule_id):
    out = []
    if lang == "hu":
        wrong_bold = [en for (en, hu) in BOLD_PAIRS]
        wrong_plain = [en for (en, hu) in PLAIN_PAIRS]
        wrong_heading_prefix = [en for (en, hu) in HEADING_PREFIX_PAIRS]
        wrong_heading_exact = [en for (en, hu) in HEADING_EXACT_PAIRS]
        wrong_badge = [en for (en, hu) in BADGE_PAIRS]
        right_of = dict(BOLD_PAIRS + PLAIN_PAIRS + HEADING_PREFIX_PAIRS + HEADING_EXACT_PAIRS + BADGE_PAIRS)
    else:
        wrong_bold = [hu for (en, hu) in BOLD_PAIRS]
        wrong_plain = [hu for (en, hu) in PLAIN_PAIRS]
        wrong_heading_prefix = [hu for (en, hu) in HEADING_PREFIX_PAIRS]
        wrong_heading_exact = [hu for (en, hu) in HEADING_EXACT_PAIRS]
        wrong_badge = [hu for (en, hu) in BADGE_PAIRS]
        right_of = dict((hu, en) for (en, hu) in BOLD_PAIRS + PLAIN_PAIRS + HEADING_PREFIX_PAIRS + HEADING_EXACT_PAIRS + BADGE_PAIRS)

    for lineno, raw in enumerate(page.lines, start=1):
        for m in BOLD_RE.finditer(raw):
            text = m.group(1)
            if text in wrong_bold:
                out.append(
                    Finding(
                        rule_id,
                        lineno,
                        "use the label %r for a %s page, not %r."
                        % (right_of[text], lang, text),
                        SOURCE,
                    )
                )
        for phrase in wrong_plain:
            if phrase in raw:
                out.append(
                    Finding(
                        rule_id,
                        lineno,
                        "use the label %r for a %s page, not %r."
                        % (right_of[phrase], lang, phrase),
                        SOURCE,
                    )
                )
        for m in STATUS_BADGE_RE.finditer(raw):
            text = m.group(2).strip()
            if text in wrong_badge:
                out.append(
                    Finding(
                        rule_id,
                        lineno,
                        "use the badge text %r for a %s page, not %r."
                        % (right_of[text], lang, text),
                        SOURCE,
                    )
                )

    for h in page.headings:
        stripped = _HEADING_PREFIX_RE.sub("", h.text).strip()
        if stripped in wrong_heading_prefix:
            out.append(
                Finding(
                    rule_id,
                    h.line,
                    "use the heading label %r for a %s page, not %r."
                    % (right_of[stripped], lang, stripped),
                    SOURCE,
                )
            )
        if h.text.strip() in wrong_heading_exact:
            hx = h.text.strip()
            out.append(
                Finding(
                    rule_id,
                    h.line,
                    "use the heading label %r for a %s page, not %r."
                    % (right_of[hx], lang, hx),
                    SOURCE,
                )
            )
    return out


def check_r145(page, ctx):
    return _wrong_language_findings(page, "hu", "R145")


def check_r146(page, ctx):
    return _wrong_language_findings(page, "en", "R146")


RULES = [
    Rule("R145", SOURCE, check_r145, kinds=None, langs={"hu"}),
    Rule("R146", "design.md:153", check_r146, kinds=None, langs={"en"}),
]
