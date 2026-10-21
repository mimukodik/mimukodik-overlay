"""Stage 2 (execution) prompts: assembly, recognition, meta read-back, reply parsers, program texts.

Pure, like ``prompts.py``, which stays untouched. This module imports ``normalize``, ``F`` and
``PromptFilesError`` from it and keeps every stage-2 name under the ``exec`` prefix.

``exec_fill`` is a 1:1 port of ``stage-2/tools/assemble.py`` from the spec package. Its output must
stay byte-equal to the ``golden_execute/`` fixtures, which are produced by the unmodified reference
script and never by this module. One deliberate difference, which no golden can see: the reference
substitutes the placeholders one after another and then asserts that no ``{{`` is left, so a person's
request that contains ``{{`` would stop every prompt of that issue. Here the placeholders are
substituted in one pass and the guard looks at the template, so a value is never read as a template.

The program keeps no state: ``parse_exec_prompt`` reads the PR, the commit, the round, the first new
finding number, the passed finding ids and the "was there a request" bit back from the posted prompt
body. The wording the patterns rely on is pinned by tests against the files.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from mi_issue_forge.prompts import LANGUAGES, F, PromptFilesError, normalize

EXEC_KINDS = ("implement", "pr_review", "fix")
FILE_STEM = {"implement": "implement", "pr_review": "code-review", "fix": "fix"}
# The name of the kind in the package script and in the example files ("review" in the package).
ASSEMBLE_KIND = {"implement": "implement", "pr_review": "review", "fix": "fix"}
HEAD_CHARS = 80


# --- files -------------------------------------------------------------------


@dataclass(frozen=True)
class ExecTexts:
    files: Mapping[str, str]
    sha256: Mapping[str, str]


def exec_expected_paths() -> list[str]:
    return [f"execute/{FILE_STEM[kind]}.{lang}.md" for kind in EXEC_KINDS for lang in LANGUAGES]


def load_exec_texts(data_dir: Path) -> ExecTexts:
    """Read the 6 data files as bytes, decode UTF-8, translate no newlines."""
    files: dict[str, str] = {}
    digests: dict[str, str] = {}
    for rel in exec_expected_paths():
        try:
            raw = (data_dir / rel).read_bytes()
            files[rel] = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise PromptFilesError(f"{rel}: {type(exc).__name__}") from exc
        digests[rel] = hashlib.sha256(raw).hexdigest()
    return ExecTexts(files=files, sha256=digests)


# --- assembly (port of tools/assemble.py) ------------------------------------

ASSEMBLY_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "verify_preview": (
            "Verify on the preview, {preview}; first make sure it serves the pull request's last "
            "commit, using the repository's wait command where it has one."
        ),
        "verify_none": "This repository has no preview: run the app and the tests in your sandbox.",
        "rule_first": "Report every finding you have.",
        "rule_later": "This is not the first review: report a new finding only if it is blocking.",
        "request_head": (
            "Sent back by {name} on {date}, with the request below. Follow it; where it conflicts "
            "with the description, the request wins:"
        ),
        # DECISION (BER-980 M2, user 2026-10-20): a continuation after pixi-needs-human is no send-back.
        "answer_head": (
            "Answered by {name} on {date}, with the request below. Follow it; where it conflicts "
            "with the description, the request wins:"
        ),
        "fix_answer": "Fix: {status} — {note}",
        "none": "- None",
    },
    "hu": {
        "verify_preview": (
            "A preview-n ellenőrizz: {preview}; előbb győződj meg róla, hogy a pull request utolsó "
            "commitját szolgálja ki, ahol van, a repó várakozó parancsával."
        ),
        "verify_none": (
            "Ennek a repónak nincs preview-ja: a sandboxodban futtasd az alkalmazást és a teszteket."
        ),
        "rule_first": "Minden hibát jelezz, amelyet találsz.",
        "rule_later": "Ez nem az első review: új hibát csak akkor jelezz, ha blokkoló.",
        "request_head": (
            "Visszaküldte: {name}, {date}. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, "
            "a kérés az irányadó:"
        ),
        "answer_head": (
            "Válaszolt: {name}, {date}. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, "
            "a kérés az irányadó:"
        ),
        "fix_answer": "Javítás válasza: {status} — {note}",
        "none": "- Nincs",
    },
}
PLACEHOLDERS = {
    "implement": ("human_request",),
    "pr_review": (
        "pr_url", "head_sha", "round", "human_request", "verify_on",
        "previous_findings", "new_findings_rule", "next_finding",
    ),
    "fix": ("pr_url", "round", "human_request", "findings", "verify_on"),
}


@dataclass(frozen=True)
class Finding:
    id: int
    severity: str  # blocking | non-blocking
    location: str
    text: str
    evidence: str


@dataclass(frozen=True)
class PrevFinding:
    finding: Finding
    fix_status: str  # Fixed | Not fixed
    fix_note: str


@dataclass(frozen=True)
class Request:
    name: str
    date: str  # "YYYY-MM-DD", UTC
    body: str
    # BER-980 M2: True = the heading says "Sent back by" (E21, or E19 after the budget stop of E10 / M3);
    # False = "Answered by" (a continuation after any other pixi-needs-human, E19_E2_FIRST_START too).
    sent_back: bool = True


@dataclass(frozen=True)
class FixFirst:
    """BER-980 K4 (D-28..D-32): the paragraph "Fix this first (try n of max)" at the end of a prompt that sends the same
    step back to Pixi. SKELETON (S0): carried in ``ExecContext`` and ``PromptMeta``, rendered and read back by S1."""

    try_no: int  # 2..max
    max_tries: int
    code: str  # draft_base | pr_link | format | draft_green | no_commit | risk_quote
    text: str  # the finished "<failure> <what to do>" sentence(s), rendered by ``fix_first_text``


@dataclass(frozen=True)
class StopLine:
    """BER-980 K5 (D-38): where and why the previous step stopped, the line before the requests of a continued step."""

    step: str  # implement | pr_review | fix
    reason: str  # one line, at most 500 characters
    source: str  # pixi | review | program


@dataclass(frozen=True)
class ReplyProblem:
    """BER-980 D-30: what exactly is wrong with a reply that cannot be read: a key of ``REPLY_PROBLEM_TEXT`` (added
    by S1) and its parameters. SKELETON (S0): no reader sets it yet."""

    code: str
    params: Mapping[str, str]


@dataclass(frozen=True)
class ExecContext:
    kind: str
    requests: tuple[Request, ...] = ()
    pr_url: str | None = None
    round: int | None = None
    preview: str | None = None
    head_sha: str | None = None
    previous_findings: tuple[PrevFinding, ...] = ()
    next_finding: int | None = None
    findings: tuple[Finding, ...] = ()
    fix_first: FixFirst | None = None  # BER-980 K4: the send-back paragraph; not rendered yet (S1)
    stopped: StopLine | None = None  # BER-980 K5: the stop line before the requests; not rendered yet (S1)


def finding_line(f: Finding) -> str:
    """A finding exactly as the review reported it."""
    return f"- F{f.id} [{f.severity}] {f.location} — {f.text} — Evidence: {f.evidence}"


def fix_first_text(code: str, kind: str, lang: str, **params: str) -> str:
    """BER-980 K4: the "<failure> <what to do>" text of a send-back, for the failure ``code`` of the step ``kind`` in the
    language ``lang`` (the sentences of the plan's chapter 5). SKELETON (S0): the empty text; S1 fills it in."""
    return ""


def human_request(lang: str, requests: tuple[Request, ...] | list[Request]) -> str:
    """Each person's comment: a heading, then the comment quoted (empty lines as ``>``). The heading is
    "Sent back by" for a send-back and "Answered by" for a continuation (BER-980 M2)."""
    blocks = []
    for r in requests:
        quoted = "\n".join("> " + line if line else ">" for line in r.body.split("\n"))
        head = ASSEMBLY_TEXT[lang]["request_head" if r.sent_back else "answer_head"]
        blocks.append(head.format(name=r.name, date=r.date) + "\n\n" + quoted)
    return "\n\n".join(blocks)


def _need(value: object, name: str, kind: str) -> None:
    if value is None:
        raise ValueError(f"{kind} prompt needs {name}")


def exec_values(kind: str, lang: str, ctx: ExecContext) -> dict[str, str]:
    t = ASSEMBLY_TEXT[lang]
    v = {"human_request": human_request(lang, ctx.requests)}
    if kind == "implement":
        return v
    _need(ctx.pr_url, "pr_url", kind)
    _need(ctx.round, "round", kind)
    v["pr_url"] = str(ctx.pr_url)
    v["round"] = str(ctx.round)
    v["verify_on"] = t["verify_preview"].format(preview=ctx.preview) if ctx.preview else t["verify_none"]
    if kind == "pr_review":
        _need(ctx.head_sha, "head_sha", kind)
        _need(ctx.next_finding, "next_finding", kind)
        v["head_sha"] = str(ctx.head_sha)
        lines: list[str] = []
        for p in ctx.previous_findings:
            lines.append(finding_line(p.finding))
            lines.append("  " + t["fix_answer"].format(status=p.fix_status, note=p.fix_note))
        v["previous_findings"] = "\n".join(lines) if lines else t["none"]
        v["new_findings_rule"] = t["rule_first"] if ctx.round == 1 else t["rule_later"]
        v["next_finding"] = str(ctx.next_finding)
    else:
        v["findings"] = (
            "\n".join(finding_line(f) for f in ctx.findings) if ctx.findings else t["none"]
        )
    return v


_PLACEHOLDER_RE = re.compile(r"\{\{(\w*)\}\}")


def exec_fill(texts: ExecTexts, kind: str, lang: str, ctx: ExecContext) -> str:
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}")
    if kind not in EXEC_KINDS:
        raise ValueError(f"unknown prompt kind {kind!r}")
    source = texts.files[f"execute/{FILE_STEM[kind]}.{lang}.md"].rstrip("\n")
    wanted = PLACEHOLDERS[kind]
    for name in wanted:
        if source.count("{{" + name + "}}") != 1:
            raise ValueError(f"{kind}.{lang}: placeholder {{{{{name}}}}} must occur exactly once")
    if any(m.group(1) not in wanted for m in _PLACEHOLDER_RE.finditer(source)) or (
        _PLACEHOLDER_RE.sub("", source).count("{{")
    ):
        raise ValueError(f"{kind}.{lang}: unknown placeholder left in the file")
    values = exec_values(kind, lang, ctx)
    if not values["human_request"]:
        # No request: the placeholder's paragraph goes, with the blank line after it.
        key = "{{human_request}}\n\n"
        if source.count(key) != 1:
            raise ValueError(f"{kind}.{lang}: {{{{human_request}}}} must be followed by a blank line")
        source = source.replace(key, "")
        values = {k: v for k, v in values.items() if k != "human_request"}
    return _PLACEHOLDER_RE.sub(lambda m: values[m.group(1)], source)


def exec_prompt_body(texts: ExecTexts, kind: str, lang: str, ctx: ExecContext) -> str:
    """The posted comment: the filled prompt and one trailing newline."""
    return exec_fill(texts, kind, lang, ctx) + "\n"


# --- recognition -------------------------------------------------------------

_ESCAPE_RE = re.compile(r"\\([!-/:-@\[-`{-~])")
_URL_AFTER_HEAD_RE = re.compile(
    r"^ (?:https://\S+|<https://\S+>|\[https://\S+\]\(https://\S+\))"
)


def _unescape(s: str) -> str:
    """Drop Markdown backslash escapes but keep every line break (``normalize`` also joins lines)."""
    return _ESCAPE_RE.sub(r"\1", s)


def _first_paragraph_after_mention(source: str) -> str:
    _, _, rest = source.partition("\n")
    return next((p for p in re.split(r"\n\s*\n", rest) if p.strip()), "")


def exec_heads(texts: ExecTexts) -> dict[tuple[str, str], str]:
    """The text that identifies each posted prompt, computed from the files.

    ``implement``: the normalised first 80 characters of the first paragraph after the mention line,
    like stage 1. ``pr_review`` and ``fix`` open with a placeholder, so the head is the normalised
    constant prefix before the first ``{{`` of that paragraph.
    """
    heads: dict[tuple[str, str], str] = {}
    for kind in EXEC_KINDS:
        for lang in LANGUAGES:
            paragraph = _first_paragraph_after_mention(texts.files[f"execute/{FILE_STEM[kind]}.{lang}.md"])
            if kind == "implement":
                head = normalize(paragraph)[:HEAD_CHARS]
            else:
                head = normalize(paragraph.partition("{{")[0])
            if not head:
                raise ValueError(f"{kind}.{lang}: the first paragraph gives no recognition head")
            heads[(kind, lang)] = head
    return heads


def exec_prompt_kind(body: str, heads: Mapping[tuple[str, str], str]) -> str | None:
    """"implement", "pr_review", "fix" or None. Both languages always count."""
    if not body.startswith("@pixi"):
        return None
    _, _, after_mention = body.partition("\n")
    rest = normalize(after_mention)
    for (kind, _lang), head in heads.items():
        if not head or not rest.startswith(head):
            continue
        if kind == "implement":
            return kind
        if _URL_AFTER_HEAD_RE.match(rest[len(head):]):
            return kind
    return None


# --- meta read-back ------------------------------------------------------------

# The first words of each prompt, the only language marker a posted body needs. A test asserts that
# each is a prefix of the matching recognition head computed from the files.
LANG_MARKERS = {
    "implement": {"en": "Implement this issue", "hu": "Valósítsd meg ezt az issue-t"},
    "pr_review": {"en": "Review pull request", "hu": "Nézd át ennek az issue-nak a pull requestjét:"},
    "fix": {"en": "Fix pull request", "hu": "Javítsd ennek az issue-nak a pull requestjét:"},
}
# The line before the findings list: the list runs from the next line to the first blank line.
SECTION_LABELS = {
    ("pr_review", "en"): "Previous findings, with the fix's answer to each:",
    ("pr_review", "hu"): "A korábbi hibák, mindegyiknél a javítás válaszával:",
    ("fix", "en"): "Findings to resolve:",
    ("fix", "hu"): "A javítandó hibák:",
}
# Any owner: the read-back returns the URL the program posted, and ``exec_logic.parse_pr_url`` checks it
# against ``GITHUB_OWNER``. A literal owner here would let the two disagree when GITHUB_OWNER changes.
_PR_URL_RE = re.compile(r"https://github\.com/[^/\s>)\]]+/[^/\s>)\]]+/pull/\d+")
_COMMIT_RE = {
    "en": re.compile(r"commit ([0-9a-f]{40})\)"),
    "hu": re.compile(r"\(commit: ([0-9a-f]{40})\)"),
}
_ROUND_RE = {
    ("pr_review", "en"): re.compile(r"this is review (\d+)"),
    ("pr_review", "hu"): re.compile(r"A review sorszáma: (\d+)\."),
    ("fix", "en"): re.compile(r"this is fix (\d+)"),
    ("fix", "hu"): re.compile(r"A javítás sorszáma: (\d+)\."),
}
_NEXT_FINDING_RE = {
    "en": re.compile(r"numbered on from F(\d+),"),
    "hu": re.compile(r"F(\d+)-tól tovább számozva"),
}
_FINDING_ID_RE = re.compile(r"^[-*] F(\d+) \[")
# Both headings of a human request (M2): a paragraph that starts with either one marks "there was a request".
REQUEST_PREFIXES: dict[str, tuple[str, ...]] = {
    lang: tuple(ASSEMBLY_TEXT[lang][head].partition("{name}")[0] for head in ("request_head", "answer_head"))
    for lang in LANGUAGES
}


@dataclass(frozen=True)
class PromptMeta:
    pr_url: str | None
    head_sha: str | None
    round: int | None
    lang: str
    next_finding: int | None
    previous_ids: frozenset[int]
    finding_ids: frozenset[int]
    has_request: bool
    fix_first: FixFirst | None = None  # BER-980 K4: read back from the closing paragraph (S1)
    stopped: StopLine | None = None  # BER-980 K5: read back from the stop line (S1)


def _lang_of(kind: str, text: str) -> str:
    rest = normalize(text.partition("\n")[2])
    for lang in LANGUAGES:
        if rest.startswith(LANG_MARKERS[kind][lang]):
            return lang
    raise ValueError(f"not a {kind} prompt")


def _findings_section_ids(kind: str, lang: str, text: str) -> frozenset[int]:
    lines = text.split("\n")
    label = SECTION_LABELS[(kind, lang)]
    start = next((i + 1 for i, line in enumerate(lines) if line.strip() == label), None)
    if start is None:
        section = lines  # the label was reworded: every finding line of the body
    else:
        end = start
        while end < len(lines) and lines[end].strip():
            end += 1
        section = lines[start:end]
    ids = (_FINDING_ID_RE.match(line) for line in section)
    return frozenset(int(m.group(1)) for m in ids if m)


def parse_exec_prompt(kind: str, body: str) -> PromptMeta:
    """Read the state back from a posted prompt body; never recompute it. Raises ValueError for a
    body that is not a prompt of this kind."""
    if kind not in EXEC_KINDS:
        raise ValueError(f"unknown prompt kind {kind!r}")
    text = _unescape(body)
    lang = _lang_of(kind, text)
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    has_request = any(p.lstrip().startswith(REQUEST_PREFIXES[lang]) for p in paragraphs)
    if kind == "implement":
        return PromptMeta(None, None, None, lang, None, frozenset(), frozenset(), has_request)
    first = _first_paragraph_after_mention(text)
    pr = _PR_URL_RE.search(first)
    rnd = _ROUND_RE[(kind, lang)].search(first)
    if kind == "fix":
        return PromptMeta(
            pr.group(0) if pr else None, None, int(rnd.group(1)) if rnd else None, lang,
            None, frozenset(), _findings_section_ids(kind, lang, text), has_request,
        )
    commit = _COMMIT_RE[lang].search(first)
    nxt = _NEXT_FINDING_RE[lang].findall(text)  # the format template is the last mention
    return PromptMeta(
        pr.group(0) if pr else None, commit.group(1) if commit else None,
        int(rnd.group(1)) if rnd else None, lang, int(nxt[-1]) if nxt else None,
        _findings_section_ids(kind, lang, text), frozenset(), has_request,
    )


# --- reply parsing -------------------------------------------------------------

ExecReplyStatus = Literal["ok", "unreadable", "wrong_step", "truncated"]
TRUNCATED_SUFFIX = "\n[truncated]"

_KEYWORD_RE = re.compile(
    r"^(PR|Preview|Needs human|Verdict|Risk basis|Risk|Previous findings|New findings|Blocked by|Fixes|CI):"
)
_FORMAT_KEYS = {
    "implement": frozenset({"PR", "Preview", "Needs human"}),
    "pr_review": frozenset({"Verdict", "Risk", "Risk basis", "Previous findings", "New findings", "Blocked by"}),
    "fix": frozenset({"Fixes", "CI", "Preview", "Needs human"}),
}
# Keywords that belong to one step's format only; "Needs human" and "Preview" are shared by two.
_EXCLUSIVE_KEYS = {
    kind: keys - frozenset().union(*(other for k, other in _FORMAT_KEYS.items() if k != kind))
    for kind, keys in _FORMAT_KEYS.items()
}
_VERDICTS = ("Approve", "Changes requested", "Needs human")
_PREVIEW_URL_RE = re.compile(r"^Preview:\s*(https?://\S+)\s*$")
_PREVIEW_NONE_RE = re.compile(r"^Preview:\s*None:\s*(\S.*?)\s*$")
_PR_LINE_RE = re.compile(r"^PR:\s*(\S+)\s*$")
_NEEDS_HUMAN_RE = re.compile(r"^Needs human:\s*(\S.*?)\s*$")
_VERDICT_RE = re.compile(r"^Verdict:\s*(Approve|Changes requested|Needs human)\s*$")
_RISK_RE = re.compile(r"^Risk:\s*(LOW|HIGH)\s*$")
_RISK_BASIS_RE = re.compile(r"^Risk basis:\s*$")
_RISK_LINE_RE = re.compile(r"^- \S.*$")
_PREVIOUS_HEAD_RE = re.compile(r"^Previous findings:\s*$")
_PREVIOUS_RE = re.compile(r"^- F(\d+): (Resolved|Open) — (\S.*)$")
_NEW_HEAD_RE = re.compile(r"^New findings:\s*$")
_NEW_RE = re.compile(r"^- F(\d+) \[(blocking|non-blocking)\] (\S+) — (.+) — Evidence: (\S.*)$")
_BLOCKED_RE = re.compile(r"^Blocked by:\s*(\S.*?)\s*$")
_NONE_LINE = "- None"
_FIXES_HEAD_RE = re.compile(r"^Fixes:\s*$")
_FIX_LINE_RE = re.compile(r"^- F(\d+): (Fixed|Not fixed) — (\S.*)$")
_FIX_REQUEST_RE = re.compile(r"^- Request: (Fixed|Not fixed) — (\S.*)$")
_CI_RE = re.compile(r"^CI:\s*(green|red: \S.*?)\s*$")


@dataclass(frozen=True)
class ImplementReply:
    status: ExecReplyStatus
    pr_url: str | None = None
    preview: str | None = None  # a URL, or None when the reply says "None: <why>"
    preview_note: str | None = None
    needs_human: str | None = None
    needs_human_pr_url: str | None = None  # BER-980 D-31: the pull request link in the Needs human text (S1)
    problem: ReplyProblem | None = None  # BER-980 D-30: why the reply is not ok (S1)


@dataclass(frozen=True)
class PreviousResult:
    id: int
    state: str  # Resolved | Open
    note: str


@dataclass(frozen=True)
class ReviewReply:
    status: ExecReplyStatus
    verdict: str | None = None
    risk: str | None = None
    risk_basis: tuple[str, ...] = ()
    previous: tuple[PreviousResult, ...] = ()
    new_findings: tuple[Finding, ...] = ()
    blocked_by: str | None = None
    problem: ReplyProblem | None = None  # BER-980 D-30: why the reply is not ok (S1)


@dataclass(frozen=True)
class FixResult:
    id: int
    status: str  # Fixed | Not fixed
    note: str


@dataclass(frozen=True)
class FixReply:
    status: ExecReplyStatus
    fixes: tuple[FixResult, ...] = ()
    request: FixResult | None = None  # id 0
    ci: str | None = None
    preview: str | None = None
    preview_note: str | None = None
    needs_human: str | None = None
    needs_human_pr_url: str | None = None  # BER-980 D-31 (S1)
    problem: ReplyProblem | None = None  # BER-980 D-30 (S1)


def _visible_lines(body: str, ignore_fences: bool) -> list[str]:
    """The stripped, non-empty lines the program reads; lines inside code fences are invisible."""
    out: list[str] = []
    in_fence = False
    for line in body.splitlines():
        stripped = line.strip()
        if ignore_fences and stripped.startswith(F):
            in_fence = not in_fence
            continue
        if ignore_fences and in_fence:
            continue
        if stripped:
            out.append(stripped)
    return out


def _keywords(lines: list[str]) -> list[tuple[int, str]]:
    found = []
    for i, line in enumerate(lines):
        m = _KEYWORD_RE.match(line)
        if m:
            found.append((i, m.group(1)))
    return found


def _start(body: str | None, ignore_fences: bool) -> tuple[ExecReplyStatus | None, list[str]]:
    """Common start: a status when the reply is decided already (empty, truncated)."""
    if not body or not body.strip():
        return "unreadable", []
    if body.rstrip().endswith(TRUNCATED_SUFFIX):
        return "truncated", []
    return None, _visible_lines(body, ignore_fences)


def _bad(kind: str, lines: list[str]) -> ExecReplyStatus:
    """Why a reply that failed its own step's format is unreadable.

    ``wrong_step`` when it carries a keyword that only another step's format has and none that only
    this step's format has (for example ``Verdict:`` in an implement reply); otherwise ``unreadable``.
    ``Needs human:`` and ``Preview:`` are shared by two formats, so they never decide this alone.
    """
    present = {kw for _, kw in _keywords(lines)}
    others = frozenset().union(*(keys for k, keys in _EXCLUSIVE_KEYS.items() if k != kind))
    if not present & _EXCLUSIVE_KEYS[kind] and present & others:
        return "wrong_step"
    return "unreadable"


def _count(keywords: list[tuple[int, str]], name: str) -> int:
    return sum(1 for _, kw in keywords if kw == name)


def parse_implement_reply(body: str | None, ignore_fences: bool = True) -> ImplementReply:
    """Exactly one block: ``PR:`` then ``Preview:`` on the next non-empty line, or one ``Needs human:``."""
    status, lines = _start(body, ignore_fences)
    if status:
        return ImplementReply(status)
    bad = ImplementReply(_bad("implement", lines))
    kws = _keywords(lines)
    prs, previews, humans = _count(kws, "PR"), _count(kws, "Preview"), _count(kws, "Needs human")
    if humans == 1 and prs == 0 and previews == 0:
        m = _NEEDS_HUMAN_RE.match(next(line for line in lines if line.startswith("Needs human:")))
        return ImplementReply("ok", needs_human=m.group(1)) if m else bad
    if prs == 1 and previews == 1 and humans == 0:
        i = next(i for i, line in enumerate(lines) if line.startswith("PR:"))
        pr = _PR_LINE_RE.match(lines[i])
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        url, none = _PREVIEW_URL_RE.match(nxt), _PREVIEW_NONE_RE.match(nxt)
        if pr and url:
            return ImplementReply("ok", pr_url=pr.group(1), preview=url.group(1))
        if pr and none:
            return ImplementReply("ok", pr_url=pr.group(1), preview_note=none.group(1))
    return bad


def parse_review_reply(
    body: str | None,
    ignore_fences: bool = True,
    expected_previous: frozenset[int] = frozenset(),
    next_finding: int = 1,
) -> ReviewReply:
    """The review block, in order, from the one ``Verdict:`` line; consistency rules of spec 7.

    ``expected_previous`` and ``next_finding`` come from the reply's own posted prompt
    (``PromptMeta``), never from a recomputation.
    """
    status, lines = _start(body, ignore_fences)
    if status:
        return ReviewReply(status)
    bad = ReviewReply(_bad("pr_review", lines))
    kws = _keywords(lines)
    for name in _FORMAT_KEYS["pr_review"]:
        if _count(kws, name) != 1:  # a keyword twice, or two blocks, or a missing line
            return bad
    pos = next(i for i, kw in kws if kw == "Verdict")
    m_verdict = _VERDICT_RE.match(lines[pos])
    m_risk = _RISK_RE.match(lines[pos + 1]) if pos + 1 < len(lines) else None
    if not (m_verdict and m_risk):
        return bad
    pos += 2
    if pos >= len(lines) or not _RISK_BASIS_RE.match(lines[pos]):
        return bad
    pos += 1
    basis: list[str] = []
    while pos < len(lines) and _RISK_LINE_RE.match(lines[pos]):
        basis.append(lines[pos])
        pos += 1
    if not basis or pos >= len(lines) or not _PREVIOUS_HEAD_RE.match(lines[pos]):
        return bad
    pos += 1
    previous: list[PreviousResult] = []
    if pos < len(lines) and lines[pos] == _NONE_LINE:
        pos += 1
    else:
        while pos < len(lines) and (m := _PREVIOUS_RE.match(lines[pos])):
            previous.append(PreviousResult(int(m.group(1)), m.group(2), m.group(3)))
            pos += 1
        if not previous:
            return bad
    if pos >= len(lines) or not _NEW_HEAD_RE.match(lines[pos]):
        return bad
    pos += 1
    new: list[Finding] = []
    if pos < len(lines) and lines[pos] == _NONE_LINE:
        pos += 1
    else:
        while pos < len(lines) and (m := _NEW_RE.match(lines[pos])):
            new.append(Finding(int(m.group(1)), m.group(2), m.group(3), m.group(4), m.group(5)))
            pos += 1
        if not new:
            return bad
    blocked = _BLOCKED_RE.match(lines[pos]) if pos < len(lines) else None
    if not blocked:
        return bad
    # Consistency (spec 7). Any failure makes the reply unreadable.
    ids = [p.id for p in previous]
    if len(set(ids)) != len(ids) or frozenset(ids) != expected_previous:
        return bad
    if [f.id for f in new] != list(range(next_finding, next_finding + len(new))):
        return bad
    new_blocking = any(f.severity == "blocking" for f in new)
    open_previous = any(p.state == "Open" for p in previous)
    verdict = m_verdict.group(1)
    if verdict == "Approve" and (new_blocking or open_previous):
        return bad
    if verdict == "Changes requested" and not (new_blocking or open_previous):
        return bad
    return ReviewReply(
        "ok", verdict, m_risk.group(1), tuple(basis), tuple(previous), tuple(new), blocked.group(1)
    )


def parse_fix_reply(
    body: str | None,
    ignore_fences: bool = True,
    expected_ids: frozenset[int] = frozenset(),
    has_request: bool = False,
) -> FixReply:
    """``Fixes:`` / ``CI:`` / ``Preview:`` in order, or exactly one ``Needs human:`` line.

    ``expected_ids`` and ``has_request`` come from the reply's own posted prompt (``PromptMeta``).
    """
    status, lines = _start(body, ignore_fences)
    if status:
        return FixReply(status)
    bad = FixReply(_bad("fix", lines))
    kws = _keywords(lines)
    fixes_n, ci_n, prev_n, human_n = (
        _count(kws, "Fixes"), _count(kws, "CI"), _count(kws, "Preview"), _count(kws, "Needs human"),
    )
    if human_n == 1 and fixes_n == ci_n == prev_n == 0:
        m = _NEEDS_HUMAN_RE.match(next(line for line in lines if line.startswith("Needs human:")))
        return FixReply("ok", needs_human=m.group(1)) if m else bad
    if not (fixes_n == ci_n == prev_n == 1 and human_n == 0):
        return bad
    i = next(i for i, kw in kws if kw == "Fixes")
    if not _FIXES_HEAD_RE.match(lines[i]):
        return bad
    i += 1
    results: list[FixResult] = []
    request: FixResult | None = None
    while i < len(lines) and not _KEYWORD_RE.match(lines[i]):
        fx, rq = _FIX_LINE_RE.match(lines[i]), _FIX_REQUEST_RE.match(lines[i])
        if fx:
            results.append(FixResult(int(fx.group(1)), fx.group(2), fx.group(3)))
        elif rq and request is None:
            request = FixResult(0, rq.group(1), rq.group(2))
        else:
            return bad
        i += 1
    ci = _CI_RE.match(lines[i]) if i < len(lines) else None
    nxt = lines[i + 1] if i + 1 < len(lines) else ""
    url, none = _PREVIEW_URL_RE.match(nxt), _PREVIEW_NONE_RE.match(nxt)
    if not ci or not (url or none):
        return bad
    ids = [r.id for r in results]
    if len(set(ids)) != len(ids) or frozenset(ids) != expected_ids:
        return bad
    if (request is not None) != has_request:
        return bad
    return FixReply(
        "ok", tuple(results), request, ci.group(1),
        url.group(1) if url else None, none.group(1) if none else None,
    )


# --- sent-back marker -----------------------------------------------------------

SENT_BACK_LINE = "mi-issue-forge: sent back (+{extra} rounds, once per issue)"
_SENT_BACK_RE = re.compile(r"mi-issue-forge: sent back \(\+\d+ rounds, once per issue\)")


def is_sent_back(body: str) -> bool:
    """The program's own send-back comment, by its fixed first line (any number of extra rounds)."""
    return _SENT_BACK_RE.fullmatch(normalize(body.partition("\n")[0])) is not None


# --- program comment texts -------------------------------------------------------

# Top-level comments written with the app credential. They never contain the mention of Pixi, and
# every text starts with "mi-issue-forge:". The multi-line ones take their lists as parameters.
EXEC_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        # DECISION (BER-980, 2026-10-20, D-16; the user delegated the approval of the texts, D-22): three-part texts
        "E1_TYPE_LABEL": (
            "mi-issue-forge: execution did not start: the issue needs exactly one type label.\n"
            "\n"
            "What happened: execution needs exactly one of pixi-bug, pixi-feature, pixi-improvement on the issue; it has {n}.\n"
            "\n"
            "What I did: I did not start Pixi; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- leave exactly one of pixi-bug, pixi-feature, pixi-improvement on the issue, then remove pixi-needs-human: execution starts next round;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E2_RESEARCH": (
            "mi-issue-forge: execution does not take Research issues.\n"
            "\n"
            "What happened: the issue carries pixi-research, and a Research issue has no pull request to make.\n"
            "\n"
            "What I did: I did not start Pixi; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- remove pixi-execute: the issue leaves execution, and the next round takes pixi-needs-human off;\n"
            "- or, if this is not a Research issue, swap pixi-research for one of pixi-bug, pixi-feature, pixi-improvement, then remove pixi-needs-human: execution starts next round."
        ),
        "E4_PR_CHECK": (
            "mi-issue-forge: the pull request in Pixi's reply did not pass the check.\n"
            "\n"
            "What happened: pull request {pr} {failed}. Pixi's tries so far: {tries}.\n"
            "\n"
            "What I did: I did not start the review; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- fix the pull request ({fix}), then remove pixi-needs-human: {next};\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E4_NO_PR": (
            "mi-issue-forge: I found no pull request to work on.\n"
            "\n"
            "What happened: {failed}.\n"
            "\n"
            "What I did: I did not start the {step} step; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- remove pixi-needs-human: next round Pixi gets the implement step again, and continues on this issue's open pull request or opens one;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E24_PR_NOT_OPEN": (
            "mi-issue-forge: the pull request is already {state}, so I did not post the {step} prompt.\n"
            "\n"
            "What happened: pull request {pr} is {state} on GitHub, and the next step was the {step} prompt.\n"
            "\n"
            "What I did: I did not post the prompt; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- if it was merged: remove pixi-needs-human; next round I see the merge and take pixi-execute off;\n"
            "- if it was closed by mistake: reopen it, then remove pixi-needs-human: execution continues next round;\n"
            "- if it was closed on purpose: remove pixi-needs-human to have Pixi implement the issue again, or remove pixi-execute to stop execution."
        ),
        "E19_MANUAL_ONLY": (
            "mi-issue-forge: this issue was already sent back once; execution has stopped for good.\n"
            "\n"
            "What happened: the issue came back to execution after its one send-back, and there is no further round.\n"
            "\n"
            "What I did: I started nothing; the issue is now pixi-manual-only, and mi-issue-forge will not touch it again.\n"
            "\n"
            "What you can do:\n"
            "- take the pull request further by hand: fix, review and merge it yourself;\n"
            "- remove pixi-execute once you no longer need it on the issue."
        ),
        "E21_MANUAL_ONLY": (
            "mi-issue-forge: this issue was already sent back once; execution has stopped for good.\n"
            "\n"
            "What happened: the issue came back to execution after its one send-back, and there is no further round.\n"
            "\n"
            "What I did: I started nothing; the issue is now pixi-manual-only, and mi-issue-forge will not touch it again.\n"
            "\n"
            "What you can do:\n"
            "- take the pull request further by hand: fix, review and merge it yourself;\n"
            "- remove pixi-execute once you no longer need it on the issue."
        ),
        # DECISION (BER-980 E19 redesign, user 2026-10-20, D-27, D-37, D-39, D-40, D-44, D-46, D-54): the comments of the
        # stops that ask a person for a new comment. The first line is the fixed recognition line; the body is the
        # three-part text (D-22: the texts are ours to write).
        "E5_NEEDS_HUMAN": (
            "mi-issue-forge: Pixi stopped in the {step} step and needs a person.\n"
            "\n"
            "What happened: in the {step} step Pixi could not go on and replied with a Needs human line; its reply is in its session on this issue.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- read Pixi's reply in its session, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the same step continues, and its prompt carries your comment and what Pixi stopped on;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E12_NEEDS_HUMAN": (
            "mi-issue-forge: the review could not finish and needs a person.\n"
            "\n"
            "What happened: the reviewer gave the verdict Needs human, and its Blocked by line names what stopped it; the review is in its session on this issue.\n"
            "\n"
            "What I did: I did not start a fix; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- read the review, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the review runs again, and its prompt carries your comment and what the reviewer was blocked by;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E19_NEEDS_COMMENT": (
            "mi-issue-forge: I need a new comment before I continue.\n"
            "\n"
            "What happened: you removed {label}, but there is no new comment from you on this issue since I stopped, so I do not know what to change.\n"
            "\n"
            "What I did: I put {label} back; nothing else changed.\n"
            "\n"
            "What you can do:\n"
            "- write a new comment on this issue (not a reply in Pixi's thread), then remove {label} last; I act 5 minutes after your last change;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E21_NEEDS_COMMENT": (
            "mi-issue-forge: I need a new comment before I send the pull request back.\n"
            "\n"
            "What happened: you removed pixi-awaiting-merge, but there is no new comment from you on this issue since the review approved the pull request, so I do not know what to change.\n"
            "\n"
            "What I did: I put pixi-awaiting-merge back; the pull request was not sent back.\n"
            "\n"
            "What you can do:\n"
            "- to send it back: write a new comment on this issue (not a reply in Pixi's thread) with what you want, then remove pixi-awaiting-merge last; I act 5 minutes after your last change (once per issue);\n"
            "- or merge the pull request yourself: next round I take pixi-awaiting-merge and pixi-execute off;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E21_HEAD_MOVED": (
            "mi-issue-forge: the pull request changed after the review, so I did not send it back.\n"
            "\n"
            "What happened: the review looked at commit {judged} of pull request {pr}, but its head is now {head}: a commit arrived after the review.\n"
            "\n"
            "What I did: I put pixi-awaiting-merge back; Pixi got nothing.\n"
            "\n"
            "What you can do:\n"
            "- to have the new commit reviewed: write a new comment on this issue (not a reply in Pixi's thread), then swap pixi-awaiting-merge for pixi-code-review; I act 5 minutes after your last change: a new review of the new head starts, with no fix round and no send-back used;\n"
            "- or to send it back to Pixi: write a new comment with what you want, then swap pixi-awaiting-merge for pixi-fixing (the one send-back per issue);\n"
            "- or merge the pull request yourself, or remove pixi-execute to stop execution."
        ),
        "E23_MANUAL_ONLY_BACK": (
            "mi-issue-forge: pixi-manual-only stays on: tell me which way to go.\n"
            "\n"
            "What happened: you removed pixi-manual-only alone, but the rounds of this issue are used up, and the label alone does not say what Pixi should do.\n"
            "\n"
            "What I did: I put pixi-manual-only back; nothing else changed.\n"
            "\n"
            "What you can do:\n"
            "- to have Pixi fix once more: write a new comment on this issue (not a reply in Pixi's thread), then swap pixi-manual-only for pixi-fixing; I act 5 minutes after your last change: one fix and its review run, and a person merges;\n"
            "- or to start from the beginning: put the issue in Todo, then remove pixi-manual-only last (execution starts only from Todo);\n"
            "- or take the pull request further by hand, and remove pixi-execute."
        ),
        "E26_PIXI_IN_PR": (
            "mi-issue-forge: Pixi was asked in the pull request too, so I stopped: two Pixis would work at once.\n"
            "\n"
            "What happened: a comment on pull request {pr} mentions Pixi ({url}), and a mention on GitHub starts a second Pixi on the pull request while this step runs. Do not mention Pixi in the pull requests of mi-issue-forge; ask on the Linear issue.\n"
            "\n"
            "What I did: I stopped this step; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- ask on the Linear issue instead: write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the step continues from the issue;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E6_SWAP_NEEDS_COMMENT": (
            "mi-issue-forge: I need a new comment before I start the step you chose.\n"
            "\n"
            "What happened: you put {label} on the issue, but there is no new comment from you on this issue since I stopped, so I do not know what to change.\n"
            "\n"
            "What I did: I took {label} off again and put the label I had stopped on back; nothing started.\n"
            "\n"
            "What you can do:\n"
            "- write a new comment on this issue (not a reply in Pixi's thread), then put {label} on last; I act 5 minutes after your last change;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E6_SWAP_CHECK_FAILED": (
            "mi-issue-forge: the step you chose cannot start yet.\n"
            "\n"
            "What happened: you put the label of a step on the issue, but {failed}.\n"
            "\n"
            "What I did: I did not start Pixi; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- fix what is listed, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues from the step Pixi stopped in;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_THIRD_ERROR": (
            "mi-issue-forge: Pixi's run failed {runs} times in the {step} step, so I stopped.\n"
            "\n"
            "What happened: in the {step} step Pixi's session ended with an error, or no session opened within 15 minutes, {runs} times.\n"
            "\n"
            "What I did: I did not retry it; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- look at Pixi's sessions on this issue for the cause and fix it, then remove pixi-needs-human: execution continues next round;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_RUN_LIMIT": (
            "mi-issue-forge: Pixi's run hit Porta's 24-hour limit in the {step} step, so I did not retry it.\n"
            "\n"
            "What happened: Pixi's session in the {step} step ended with Porta's run limit error (max_duration_exceeded).\n"
            "\n"
            "What I did: I did not retry it; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- check what Pixi got done in that session; if the step is too big, narrow the issue's Scope or split the issue, then remove pixi-needs-human: execution continues next round;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_TOO_MANY_ACTIVITIES": (
            "mi-issue-forge: I could not find Pixi's reply in its {step} session.\n"
            "\n"
            "What happened: Pixi's session in the {step} step has more than 1000 activities, more than I can read, so I could not read Pixi's reply.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- read Pixi's reply in the session yourself and act on it, then remove pixi-needs-human: execution continues next round;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_PIXI_MOVED": (
            "mi-issue-forge: Pixi changed the issue in a way only a person or mi-issue-forge may.\n"
            "\n"
            "What happened: after the {step} prompt, Pixi changed a label, or moved the issue to Done, Canceled, Duplicate, Backlog or Triage.\n"
            "\n"
            "What I did: I did not read Pixi's reply; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- set the labels and the status the way you want them;\n"
            "- to continue execution: put the issue in Todo or In Progress, then remove pixi-needs-human: execution continues next round;\n"
            "- to have the description elaborated again: leave the issue in Triage and remove pixi-needs-human;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_QUESTION": (
            "mi-issue-forge: Pixi stopped with a question in the {step} step.\n"
            "\n"
            "What happened: Pixi asked a question instead of replying in the expected format.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- answer the question in the issue's description or in a comment, then remove pixi-needs-human: execution continues next round, and the next prompt carries your comment;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_STOPPED": (
            "mi-issue-forge: Pixi's run in the {step} step was stopped, so there is no reply to read.\n"
            "\n"
            "What happened: the session was stopped (for example with the Stop button), and no label changed.\n"
            "\n"
            "What I did: I did not retry it; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- if the stop was a mistake, remove pixi-needs-human: execution continues next round;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_TRUNCATED": (
            "mi-issue-forge: Pixi's reply in the {step} step was cut off, so I could not read it.\n"
            "\n"
            "What happened: Porta cut the reply at 50 000 characters and ended it with [truncated], so the reply's format is incomplete.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- check what Pixi did (the pull request and the reply), then remove pixi-needs-human: execution continues next round;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_UNREADABLE": (
            "mi-issue-forge: Pixi's reply in the {step} step was not in the expected format.\n"
            "\n"
            "What happened: I expected {expected}, and the reply did not follow that format, so I could not read it.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- read Pixi's reply and act on it, then remove pixi-needs-human: execution continues next round;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_WRONG_STEP": (
            "mi-issue-forge: Pixi's reply does not belong to the {step} step.\n"
            "\n"
            "What happened: I expected {expected}, and the reply has the keywords of another step.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- read Pixi's reply and act on it, then remove pixi-needs-human: execution continues next round;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E10_ROUNDS_SEND_BACK_LEFT": (
            "mi-issue-forge: the fix rounds are used up.\n"
            "\n"
            "What happened: after {rounds} fix rounds, pull request {pr} still has open blocking findings:\n"
            "{findings}\n"
            "\n"
            "What I did: I did not start another fix; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- send it back once (+{extra} rounds, once per issue): comment what you want, then remove pixi-needs-human; the next prompt carries your comment;\n"
            "- or take the pull request further by hand, and remove pixi-execute;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E11_MANUAL_ONLY": (
            "mi-issue-forge: the send-back rounds are used up; execution has stopped for good.\n"
            "\n"
            "What happened: after the send-back rounds, pull request {pr} still has open blocking findings:\n"
            "{findings}\n"
            "\n"
            "What I did: I did not start another fix; the issue is now pixi-manual-only, and mi-issue-forge will not touch it again.\n"
            "\n"
            "What you can do:\n"
            "- take the pull request further by hand: fix, review and merge it yourself;\n"
            "- or close the pull request if the change is not needed, and remove pixi-execute."
        ),
        "E8_NOT_MERGED": (
            "mi-issue-forge: the review approved the pull request, but I did not merge it.\n"
            "\n"
            "What happened: the review approved {pr_url}, but these merge conditions failed: {failed}.\n"
            "Non-blocking findings:\n"
            "{non_blocking}\n"
            "\n"
            "What I did: I did not merge it; the issue is now pixi-awaiting-merge.\n"
            "\n"
            "What you can do:\n"
            "- merge the pull request yourself: next round I take pixi-awaiting-merge and pixi-execute off;\n"
            "- or comment what you want and remove pixi-awaiting-merge to send it back (once per issue);\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E25_GITHUB_UNREADABLE": (
            "mi-issue-forge: GitHub refuses to answer for this pull request, so I stopped.\n"
            "\n"
            "What happened: GitHub answered {answer} when I read {what} for pull request {pr}. Likely cause: {cause}. A retry will not change this answer.\n"
            "\n"
            "What I did: I stopped this step; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- {fix}, then remove pixi-needs-human: execution continues next round;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E25_GITHUB_UNAVAILABLE": (
            "mi-issue-forge: GitHub has not answered for {minutes} minutes, so I stopped.\n"
            "\n"
            "What happened: this step has been waiting since {since}; in this round I read {what} for pull request {pr} twice, and GitHub answered {answer}. Likely cause: {cause}.\n"
            "\n"
            "What I did: I stopped this step; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- {fix}; once GitHub answers again, remove pixi-needs-human: execution continues next round;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E25_GITHUB_UNREADABLE_GATE": (
            "mi-issue-forge: GitHub refuses to answer for this pull request, so I cannot see whether it was merged.\n"
            "\n"
            "What happened: GitHub answered {answer} when I read pull request {pr}. Likely cause: {cause}. A retry will not change this answer.\n"
            "\n"
            "What I did: nothing else; the issue stays pixi-awaiting-merge, and I read the pull request again every round.\n"
            "\n"
            "What you can do:\n"
            "- {fix}: then the next round sees the merge as usual;\n"
            "- or, after you merged it, remove pixi-execute: the next round takes pixi-awaiting-merge off."
        ),
        "SENT_BACK": (
            SENT_BACK_LINE + "\n"
            "The next {kind} prompt carries the request; after these rounds there is no further "
            "send-back."
        ),
        "E7_MERGED": (
            "mi-issue-forge: merged {pr_url} ({method}, commit {sha}). All conditions held:\n"
            "{conditions}\n"
            "Reviewer's risk basis:\n"
            "{risk_basis}\n"
            "pixi-post-review stays until a person has looked at it."
        ),
    },
    "hu": {
        # DECISION (BER-980, 2026-10-20, D-16; the user delegated the approval of the texts, D-22): three-part texts; LANGUAGE is "en", so these are not posted
        "E1_TYPE_LABEL": (
            "mi-issue-forge: a végrehajtás nem indult el: az issue-ra pontosan egy típuscímke kell.\n"
            "\n"
            "Mi történt: a végrehajtáshoz pontosan egy kell az issue-n a pixi-bug, pixi-feature, pixi-improvement közül; most {n} van rajta.\n"
            "\n"
            "Mit tettem: nem indítottam el Pixit; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- hagyj az issue-n pontosan egyet a pixi-bug, pixi-feature, pixi-improvement közül, aztán vedd le a pixi-needs-human címkét: a végrehajtás a következő körben indul;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E2_RESEARCH": (
            "mi-issue-forge: a végrehajtás Research issue-t nem visz.\n"
            "\n"
            "Mi történt: az issue-n pixi-research van, és egy Research issue-hoz nincs mihez pull requestet nyitni.\n"
            "\n"
            "Mit tettem: nem indítottam el Pixit; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- vedd le a pixi-execute címkét: az issue kikerül a végrehajtásból, és a következő kör leveszi a pixi-needs-human címkét;\n"
            "- vagy, ha ez nem Research issue, cseréld a pixi-research címkét a pixi-bug, pixi-feature, pixi-improvement egyikére, aztán vedd le a pixi-needs-human címkét: a végrehajtás a következő körben indul."
        ),
        "E4_PR_CHECK": (
            "mi-issue-forge: a Pixi válaszában szereplő pull request nem ment át az ellenőrzésen.\n"
            "\n"
            "Mi történt: a(z) {pr} pull request: {failed}. Pixi próbái eddig: {tries}.\n"
            "\n"
            "Mit tettem: nem indítottam el a reviewt; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- javítsd a pull requestet ({fix}), aztán vedd le a pixi-needs-human címkét: {next};\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E4_NO_PR": (
            "mi-issue-forge: nem találtam pull requestet, amelyen dolgozni lehet.\n"
            "\n"
            "Mi történt: {failed}.\n"
            "\n"
            "Mit tettem: nem indítottam el a(z) {step} lépést; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- vedd le a pixi-needs-human címkét: a következő körben Pixi újra megkapja a megvalósító lépést, és az issue nyitott pull requestjén folytatja, vagy nyit egyet;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E24_PR_NOT_OPEN": (
            "mi-issue-forge: a pull request már {state}, ezért nem írtam ki a(z) {step} promptot.\n"
            "\n"
            "Mi történt: a(z) {pr} pull request a GitHubon {state}, és a következő lépés a(z) {step} prompt lett volna.\n"
            "\n"
            "Mit tettem: nem írtam ki a promptot; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- ha merge-elték: vedd le a pixi-needs-human címkét; a következő körben látom a merge-et, és leveszem a pixi-execute címkét;\n"
            "- ha tévedésből zárták le: nyisd meg újra, aztán vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- ha szándékosan zárták le: vedd le a pixi-needs-human címkét, és Pixi újra megvalósítja az issue-t, vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E19_MANUAL_ONLY": (
            "mi-issue-forge: ezt az issue-t már egyszer visszadobták; a végrehajtás végleg leállt.\n"
            "\n"
            "Mi történt: az issue az egyetlen visszadobása után újra a végrehajtáshoz került, és több kör nem jár.\n"
            "\n"
            "Mit tettem: semmit nem indítottam; az issue most pixi-manual-only, és a mi-issue-forge többé nem nyúl hozzá.\n"
            "\n"
            "Mit tehetsz:\n"
            "- vidd tovább a pull requestet kézzel: javítsd, nézd át, és merge-eld magad;\n"
            "- vedd le a pixi-execute címkét, ha már nem kell az issue-n."
        ),
        "E21_MANUAL_ONLY": (
            "mi-issue-forge: ezt az issue-t már egyszer visszadobták; a végrehajtás végleg leállt.\n"
            "\n"
            "Mi történt: az issue az egyetlen visszadobása után újra a végrehajtáshoz került, és több kör nem jár.\n"
            "\n"
            "Mit tettem: semmit nem indítottam; az issue most pixi-manual-only, és a mi-issue-forge többé nem nyúl hozzá.\n"
            "\n"
            "Mit tehetsz:\n"
            "- vidd tovább a pull requestet kézzel: javítsd, nézd át, és merge-eld magad;\n"
            "- vedd le a pixi-execute címkét, ha már nem kell az issue-n."
        ),
        # DECISION (BER-980 E19 redesign, user 2026-10-20, D-27, D-37, D-39, D-40, D-44, D-46, D-54): the comments of the stops that ask a person for a new comment; LANGUAGE is "en", so these are not posted
        "E5_NEEDS_HUMAN": (
            "mi-issue-forge: Pixi megállt a(z) {step} lépésben, ember kell.\n"
            "\n"
            "Mi történt: a(z) {step} lépésben Pixi nem tudott továbbmenni, és Needs human sorral válaszolt; a válasza a sessionjében van ezen az issue-n.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- olvasd el Pixi válaszát a sessionjében, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: ugyanaz a lépés folytatódik, és a prompt viszi a kommentedet, meg azt, min Pixi megállt;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E12_NEEDS_HUMAN": (
            "mi-issue-forge: a review nem tudott befejeződni, ember kell.\n"
            "\n"
            "Mi történt: a reviewer Needs human ítéletet adott, és a Blocked by sora megnevezi, mi állította meg; a review a sessionjében van ezen az issue-n.\n"
            "\n"
            "Mit tettem: nem indítottam javítást; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- olvasd el a reviewt, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a review újra lefut, és a prompt viszi a kommentedet, meg azt, min a reviewer elakadt;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E19_NEEDS_COMMENT": (
            "mi-issue-forge: a folytatás előtt egy új kommentre van szükségem.\n"
            "\n"
            "Mi történt: levetted a(z) {label} címkét, de amióta megálltam, nincs tőled új komment ezen az issue-n, ezért nem tudom, mit változtassak.\n"
            "\n"
            "Mit tettem: visszatettem a(z) {label} címkét; mást nem változtattam.\n"
            "\n"
            "Mit tehetsz:\n"
            "- írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a(z) {label} címkét; 5 perccel az utolsó változtatásod után lépek;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E21_NEEDS_COMMENT": (
            "mi-issue-forge: a pull request visszaküldése előtt egy új kommentre van szükségem.\n"
            "\n"
            "Mi történt: levetted a pixi-awaiting-merge címkét, de amióta a review jóváhagyta a pull requestet, nincs tőled új komment ezen az issue-n, ezért nem tudom, mit változtassak.\n"
            "\n"
            "Mit tettem: visszatettem a pixi-awaiting-merge címkét; a pull requestet nem küldtem vissza.\n"
            "\n"
            "Mit tehetsz:\n"
            "- ha vissza akarod küldeni: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj) azzal, amit kérsz, és a végén vedd le a pixi-awaiting-merge címkét; 5 perccel az utolsó változtatásod után lépek (issue-nként egyszer);\n"
            "- vagy merge-eld magad a pull requestet: a következő körben leveszem a pixi-awaiting-merge és a pixi-execute címkét;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E21_HEAD_MOVED": (
            "mi-issue-forge: a pull request a review után megváltozott, ezért nem küldtem vissza.\n"
            "\n"
            "Mi történt: a review a(z) {pr} pull request {judged} commitját nézte, de a feje most {head}: a review után új commit érkezett.\n"
            "\n"
            "Mit tettem: visszatettem a pixi-awaiting-merge címkét; Pixi nem kapott semmit.\n"
            "\n"
            "Mit tehetsz:\n"
            "- ha az új commitot át kell nézni: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), aztán cseréld a pixi-awaiting-merge címkét pixi-code-review-ra; 5 perccel az utolsó változtatásod után lépek: az új fejre új review indul, javítási kör és visszaküldés fogyasztása nélkül;\n"
            "- vagy ha vissza akarod küldeni Pixinek: írd meg kommentben, mit kérsz, aztán cseréld a pixi-awaiting-merge címkét pixi-fixing-re (az issue-nkénti egyetlen visszaküldés);\n"
            "- vagy merge-eld magad a pull requestet, vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E23_MANUAL_ONLY_BACK": (
            "mi-issue-forge: a pixi-manual-only rajta marad: írd meg, melyik úton menjek.\n"
            "\n"
            "Mi történt: a pixi-manual-only címkét egyedül vetted le, de az issue körei elfogytak, és a címke önmagában nem mondja meg, mit tegyen Pixi.\n"
            "\n"
            "Mit tettem: visszatettem a pixi-manual-only címkét; mást nem változtattam.\n"
            "\n"
            "Mit tehetsz:\n"
            "- ha még egyszer javíttatni akarod Pixivel: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), aztán cseréld a pixi-manual-only címkét pixi-fixing-re; 5 perccel az utolsó változtatásod után lépek: egy javítás és a review-ja fut le, a merge-et ember végzi;\n"
            "- vagy ha elölről akarod kezdeni: tedd az issue-t Todo-ba, és a végén vedd le a pixi-manual-only címkét (a végrehajtás csak Todo-ból indul);\n"
            "- vagy vidd tovább a pull requestet kézzel, és vedd le a pixi-execute címkét."
        ),
        "E26_PIXI_IN_PR": (
            "mi-issue-forge: Pixit a pull requestben is megszólították, ezért megálltam: két Pixi dolgozna egyszerre.\n"
            "\n"
            "Mi történt: a(z) {pr} pull request egy kommentje megemlíti Pixit ({url}), és a GitHubon az említés második Pixit indít a pull requesten, amíg ez a lépés fut. A mi-issue-forge pull requestjeiben ne szólítsd meg Pixit; a Linear-issue-n kérj.\n"
            "\n"
            "Mit tettem: leállítottam ezt a lépést; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- kérj inkább a Linear-issue-n: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a lépés az issue-ról folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E6_SWAP_NEEDS_COMMENT": (
            "mi-issue-forge: a választott lépés előtt egy új kommentre van szükségem.\n"
            "\n"
            "Mi történt: feltetted a(z) {label} címkét az issue-ra, de amióta megálltam, nincs tőled új komment ezen az issue-n, ezért nem tudom, mit változtassak.\n"
            "\n"
            "Mit tettem: újra levettem a(z) {label} címkét, és visszatettem azt a címkét, amelyen megálltam; semmi nem indult el.\n"
            "\n"
            "Mit tehetsz:\n"
            "- írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén told fel a(z) {label} címkét; 5 perccel az utolsó változtatásod után lépek;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E6_SWAP_CHECK_FAILED": (
            "mi-issue-forge: a választott lépés még nem indulhat.\n"
            "\n"
            "Mi történt: feltetted egy lépés címkéjét az issue-ra, de {failed}.\n"
            "\n"
            "Mit tettem: nem indítottam el Pixit; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- hárítsd el, ami fent áll, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás abból a lépésből folytatódik, ahol Pixi megállt;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_THIRD_ERROR": (
            "mi-issue-forge: Pixi futása a(z) {step} lépésben {runs} alkalommal hibázott, ezért leálltam.\n"
            "\n"
            "Mi történt: a(z) {step} lépésben Pixi sessionje {runs} alkalommal hibával ért véget, vagy 15 percig nem nyílt hozzá session.\n"
            "\n"
            "Mit tettem: nem próbáltam újra; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- nézd meg Pixi sessionjeiben ezen az issue-n, mi volt az ok, és hárítsd el, aztán vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_RUN_LIMIT": (
            "mi-issue-forge: Pixi futása a(z) {step} lépésben elérte a Porta 24 órás korlátját, ezért nem próbáltam újra.\n"
            "\n"
            "Mi történt: Pixi sessionje a(z) {step} lépésben a Porta futási korlátjának hibájával ért véget (max_duration_exceeded).\n"
            "\n"
            "Mit tettem: nem próbáltam újra; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- nézd meg, mit végzett el Pixi abban a sessionben; ha a lépés túl nagy, szűkítsd az issue Hatókörét, vagy bontsd több issue-ra, aztán vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_TOO_MANY_ACTIVITIES": (
            "mi-issue-forge: nem találtam Pixi válaszát a(z) {step} lépés sessionjében.\n"
            "\n"
            "Mi történt: Pixi sessionjében a(z) {step} lépésben több mint 1000 tevékenység van, több, mint amennyit olvasni tudok, ezért nem tudtam elolvasni Pixi válaszát.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- olvasd el Pixi válaszát a sessionben, és járj el aszerint, aztán vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_PIXI_MOVED": (
            "mi-issue-forge: Pixi olyat változtatott az issue-n, amit csak ember vagy a mi-issue-forge tehet.\n"
            "\n"
            "Mi történt: a(z) {step} prompt után Pixi címkét váltott, vagy Done, Canceled, Duplicate, Backlog vagy Triage státuszba tette az issue-t.\n"
            "\n"
            "Mit tettem: nem olvastam el Pixi válaszát; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- állítsd be a címkéket és a státuszt úgy, ahogy szeretnéd;\n"
            "- ha folytatódjon a végrehajtás: tedd az issue-t Todo-ba vagy In Progressbe, aztán vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- ha a leírást újra ki kell dolgozni: hagyd az issue-t Triage-ben, és vedd le a pixi-needs-human címkét;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_QUESTION": (
            "mi-issue-forge: Pixi a(z) {step} lépésben kérdéssel megállt.\n"
            "\n"
            "Mi történt: Pixi kérdést tett fel ahelyett, hogy a várt formátumban válaszolt volna.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- válaszolj a kérdésre az issue leírásában vagy egy kommentben, aztán vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás, és a következő prompt viszi a kommentedet;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_STOPPED": (
            "mi-issue-forge: Pixi futását a(z) {step} lépésben leállították, így nincs olvasható válasz.\n"
            "\n"
            "Mi történt: a sessiont leállították (például a Stop gombbal), és címke nem változott.\n"
            "\n"
            "Mit tettem: nem próbáltam újra; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- ha a leállítás tévedés volt, vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_TRUNCATED": (
            "mi-issue-forge: Pixi válasza a(z) {step} lépésben csonka, ezért nem tudtam elolvasni.\n"
            "\n"
            "Mi történt: a Porta a választ 50 000 karakternél levágta, és „[truncated]” sorral zárta, így a válasz formátuma nem teljes.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- nézd meg, mit csinált Pixi (a pull requestet és a választ), aztán vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_UNREADABLE": (
            "mi-issue-forge: Pixi válasza a(z) {step} lépésben nem a várt formátumú.\n"
            "\n"
            "Mi történt: ezt vártam: {expected}, de a válasz nem ezt a formátumot követte, ezért nem tudtam elolvasni.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- olvasd el Pixi válaszát, és járj el aszerint, aztán vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_WRONG_STEP": (
            "mi-issue-forge: Pixi válasza nem a(z) {step} lépéshez tartozik.\n"
            "\n"
            "Mi történt: ezt vártam: {expected}, de a válaszban egy másik lépés kulcsszavai vannak.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- olvasd el Pixi válaszát, és járj el aszerint, aztán vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E10_ROUNDS_SEND_BACK_LEFT": (
            "mi-issue-forge: a javítási körök elfogytak.\n"
            "\n"
            "Mi történt: {rounds} javítási kör után a(z) {pr} pull requesten még nyitott blokkoló hibák vannak:\n"
            "{findings}\n"
            "\n"
            "Mit tettem: nem indítottam új javítást; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- dobd vissza egyszer (+{extra} kör, issue-nként egyszer): kommentben írd meg, mit kérsz, aztán vedd le a pixi-needs-human címkét; a következő prompt viszi a kommentedet;\n"
            "- vagy vidd tovább a pull requestet kézzel, és vedd le a pixi-execute címkét;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E11_MANUAL_ONLY": (
            "mi-issue-forge: a visszadobás utáni körök is elfogytak; a végrehajtás végleg leállt.\n"
            "\n"
            "Mi történt: a visszadobás utáni körök után a(z) {pr} pull requesten még nyitott blokkoló hibák vannak:\n"
            "{findings}\n"
            "\n"
            "Mit tettem: nem indítottam új javítást; az issue most pixi-manual-only, és a mi-issue-forge többé nem nyúl hozzá.\n"
            "\n"
            "Mit tehetsz:\n"
            "- vidd tovább a pull requestet kézzel: javítsd, nézd át, és merge-eld magad;\n"
            "- vagy zárd le a pull requestet, ha a változás nem kell, és vedd le a pixi-execute címkét."
        ),
        "E8_NOT_MERGED": (
            "mi-issue-forge: a review jóváhagyta a pull requestet, de nem merge-eltem.\n"
            "\n"
            "Mi történt: a review jóváhagyta ezt: {pr_url}, de ezek a merge-feltételek nem teljesültek: {failed}.\n"
            "Nem blokkoló hibák:\n"
            "{non_blocking}\n"
            "\n"
            "Mit tettem: nem merge-eltem; az issue most pixi-awaiting-merge.\n"
            "\n"
            "Mit tehetsz:\n"
            "- merge-eld magad a pull requestet: a következő körben leveszem a pixi-awaiting-merge és a pixi-execute címkét;\n"
            "- vagy kommentben írd meg, mit kérsz, és vedd le a pixi-awaiting-merge címkét, hogy visszaküldd (issue-nként egyszer);\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E25_GITHUB_UNREADABLE": (
            "mi-issue-forge: a GitHub nem ad választ erre a pull requestre, ezért leálltam.\n"
            "\n"
            "Mi történt: amikor a(z) {pr} pull requesthez {what} olvastam, a GitHub ezt válaszolta: {answer}. A valószínű ok: {cause}. Újrapróbálva sem változna a válasz.\n"
            "\n"
            "Mit tettem: leállítottam ezt a lépést; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- {fix}, aztán vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E25_GITHUB_UNAVAILABLE": (
            "mi-issue-forge: a GitHub {minutes} perce nem válaszol, ezért leálltam.\n"
            "\n"
            "Mi történt: ez a lépés {since} óta vár; ebben a körben kétszer olvastam {what} a(z) {pr} pull requesthez, és a GitHub ezt válaszolta: {answer}. A valószínű ok: {cause}.\n"
            "\n"
            "Mit tettem: leállítottam ezt a lépést; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- {fix}; ha a GitHub újra válaszol, vedd le a pixi-needs-human címkét: a következő körben folytatódik a végrehajtás;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E25_GITHUB_UNREADABLE_GATE": (
            "mi-issue-forge: a GitHub nem ad választ erre a pull requestre, ezért nem látom, merge-elték-e.\n"
            "\n"
            "Mi történt: amikor a(z) {pr} pull requestet olvastam, a GitHub ezt válaszolta: {answer}. A valószínű ok: {cause}. Újrapróbálva sem változna a válasz.\n"
            "\n"
            "Mit tettem: mást nem; az issue pixi-awaiting-merge marad, és minden körben újra olvasom a pull requestet.\n"
            "\n"
            "Mit tehetsz:\n"
            "- {fix}: utána a következő kör a szokott módon látja a merge-et;\n"
            "- vagy, ha már merge-elted, vedd le a pixi-execute címkét: a következő kör leveszi a pixi-awaiting-merge címkét."
        ),
        "SENT_BACK": (
            SENT_BACK_LINE + "\n"
            "A következő {kind} prompt viszi a kérést; ezek után a körök után több visszadobás nincs."
        ),
        "E7_MERGED": (
            "mi-issue-forge: merge-eltem a(z) {pr_url} PR-t ({method}, commit {sha}). "
            "Minden feltétel teljesült:\n"
            "{conditions}\n"
            "A reviewer kockázati indoklása:\n"
            "{risk_basis}\n"
            "A pixi-post-review addig marad, amíg ember át nem nézte."
        ),
    },
}

# Parameter values the texts take as English words; the Hungarian texts show their own words.
EXEC_WORDS: dict[str, dict[str, str]] = {
    "en": {},
    "hu": {
        "merged": "merge-elve",
        "closed": "lezárva",
        "implement": "megvalósító",
        "review": "review",
        "fix": "javító",
        "merge check": "merge-ellenőrző",
    },
}
_LOCALIZED_PARAMS = ("state", "step", "kind")
# The word before a check name in an E4 comment.
CHECK_WORD = {"en": "check", "hu": "ellenőrzés"}
# {next} of E4_PR_CHECK: what happens once the person has fixed the pull request and removed pixi-needs-human.
NEXT_TEXT: dict[str, dict[str, str]] = {
    "en": {"review": "the review starts next round", "continue": "the review of the fix starts next round"},
    "hu": {
        "review": "a következő körben indul a review",
        "continue": "a következő körben indul a javítás review-ja",
    },
}

# E4 building blocks: code -> (what, check name, fix). The first three have no check and no fix;
# they say why no pull request could be read (E4_NO_PR). ``{url}``, ``{owner}``, ``{pr}``, ``{base}``,
# ``{default}``, ``{head}`` and ``{identifier}`` are filled in by the decision.
PR_CHECK_TEXT: dict[str, dict[str, tuple[str, str, str]]] = {
    "en": {
        "url": ("Pixi's reply gives {url}, which is not a pull request URL of the form https://github.com/{owner}/<repo>/pull/<number>", "", ""),
        "not_found": ("pull request {pr} was not found on GitHub (the repository is readable)", "", ""),
        "no_pr": ("no pull request is known for this issue", "", ""),
        "not_open": ("is not open", "open", "reopen it"),
        "draft": ("is still a draft", "not draft", "mark it ready"),
        "base": ("has base {base}, not the repository's default branch {default}", "base is the default branch", "change its base to {default}"),
        "base_unknown": ("has a base I could not compare: the repository's default branch could not be read", "base is the default branch", "check the repository on GitHub"),
        "head_ref": ("is on branch {head}, whose name does not contain {identifier}", "branch names the issue", "open it from a branch whose name contains {identifier}"),
    },
    "hu": {
        "url": ("Pixi válasza ezt adja: {url}, ez nem https://github.com/{owner}/<repo>/pull/<szám> alakú pull request-URL", "", ""),
        "not_found": ("a(z) {pr} pull request nincs meg a GitHubon (a repó olvasható)", "", ""),
        "no_pr": ("ehhez az issue-hoz nem ismerek pull requestet", "", ""),
        "not_open": ("nincs nyitva", "nyitott", "nyisd meg újra"),
        "draft": ("még draft", "nem draft", "tedd reviewra késszé (ready)"),
        "base": ("az alapága {base}, nem a repó alapértelmezett ága, a(z) {default}", "az alapág a repó alapértelmezett ága", "állítsd az alapágát erre: {default}"),
        "base_unknown": ("az alapágát nem tudtam összevetni: a repó alapértelmezett ágát nem tudtam kiolvasni", "az alapág a repó alapértelmezett ága", "nézd meg a repót a GitHubon"),
        "head_ref": ("a(z) {head} branchen van, amelynek a nevében nincs benne a(z) {identifier}", "a branch neve tartalmazza az issue azonosítóját", "nyisd meg egy olyan branchről, amelynek a nevében benne van a(z) {identifier}"),
    },
}

# GitHub read kinds (``GhTransient.read``) as the comment names them.
GITHUB_READS: dict[str, dict[str, str]] = {
    "en": {
        "pull": "the pull request",
        "repo": "the repository",
        "pull_files": "the file list",
        "workflow_runs": "the GitHub Actions runs",
        "user": "the token's own login",
    },
    "hu": {
        "pull": "a pull requestet",
        "repo": "a repót",
        "pull_files": "a fájllistát",
        "workflow_runs": "a GitHub Actions-futásokat",
        "user": "a token saját felhasználónevét",
    },
}

# GitHub causes: cause key (``GhTransient.cause_key``) -> (likely cause, what to do). ``{repo}`` is the
# repository name.
GITHUB_CAUSES: dict[str, dict[str, tuple[str, str]]] = {
    "en": {
        "repo_not_visible": ("the token cannot see the repository {repo}", "give the GitHub token (GH_PAT_AGENT_REPOS) read access to {repo}"),
        "gone": ("the repository or the pull request is gone", "check that {repo} and the pull request still exist"),
        "invalid": ("GitHub refused the request as invalid", "check the pull request on GitHub, and if it looks fine, tell the mi-issue-forge maintainer"),
        "refused": ("GitHub refuses this request", "check the pull request on GitHub, and if it looks fine, tell the mi-issue-forge maintainer"),
        "network": ("GitHub could not be reached (network error or timeout)", "check GitHub's status and the sandbox's network"),
        "server": ("GitHub has a server error", "wait until GitHub works again"),
        "auth": ("the GitHub token is not accepted: it expired or was revoked", "renew the GitHub token (GH_PAT_AGENT_REPOS, Pixi's org token in 1Password vault berek, owned by pixi-mimukodik)"),
        "forbidden": ("the GitHub token lacks a permission for {repo}, or GitHub's rate limit was hit", "check the token's (GH_PAT_AGENT_REPOS) permissions for {repo}, such as Actions: Read-only for the workflow runs, or wait for the rate limit to reset"),
        "timeout": ("GitHub timed out", "wait until GitHub answers again"),
        "rate_limit": ("GitHub's rate limit was hit", "wait for the rate limit to reset"),
        "not_found": ("GitHub answers 404 for something that should exist", "check that the pull request and its last commit still exist"),
        "no_client": ("the program has no GitHub client: the GitHub token is not set up", "set up the GitHub token (GH_PAT_AGENT_REPOS, Pixi's org token in 1Password vault berek) for the workflow"),
    },
    "hu": {
        "repo_not_visible": ("a token nem látja a(z) {repo} repót", "adj a GitHub-tokennek (GH_PAT_AGENT_REPOS) olvasási jogot a(z) {repo} repóhoz"),
        "gone": ("a repó vagy a pull request megszűnt", "nézd meg, megvan-e még a(z) {repo} és a pull request"),
        "invalid": ("a GitHub érvénytelennek vette a kérést", "nézd meg a pull requestet a GitHubon, és ha rendben van, szólj a mi-issue-forge karbantartójának"),
        "refused": ("a GitHub elutasítja ezt a kérést", "nézd meg a pull requestet a GitHubon, és ha rendben van, szólj a mi-issue-forge karbantartójának"),
        "network": ("a GitHub nem volt elérhető (hálózati hiba vagy időtúllépés)", "nézd meg a GitHub állapotát és a sandbox hálózatát"),
        "server": ("a GitHubon szerverhiba van", "várd meg, amíg a GitHub újra működik"),
        "auth": ("a GitHub nem fogadja el a tokent: lejárt vagy visszavonták", "újítsd meg a GitHub-tokent (GH_PAT_AGENT_REPOS, Pixi szervezeti tokenje a berek 1Password-tárolóban, a pixi-mimukodik fiók tulajdona)"),
        "forbidden": ("a tokennek nincs meg egy joga a(z) {repo} repóhoz, vagy elérte a GitHub sebességkorlátját", "nézd meg a token (GH_PAT_AGENT_REPOS) jogait a(z) {repo} repóhoz, például az Actions: Read-only jogot a workflow-futásokhoz, vagy várd meg, amíg a sebességkorlát lejár"),
        "timeout": ("a GitHub időtúllépéssel válaszolt", "várd meg, amíg a GitHub újra válaszol"),
        "rate_limit": ("elérte a GitHub sebességkorlátját", "várd meg, amíg a sebességkorlát lejár"),
        "not_found": ("a GitHub 404-et ad valamire, aminek léteznie kell", "nézd meg, megvan-e még a pull request és az utolsó commitja"),
        "no_client": ("a programnak nincs GitHub-kliense: a GitHub-token nincs beállítva", "állítsd be a workflow GitHub-tokenjét (GH_PAT_AGENT_REPOS, Pixi szervezeti tokenje a berek 1Password-tárolóban)"),
    },
}


# Recognition of the program's own comments (BER-980 M1): the first line of every text, normalised. A
# ``{name}`` in a first line (E15_*, E24, E25_GITHUB_UNAVAILABLE) is a wildcard, so each code is told apart
# by its fixed words. The two MANUAL_ONLY codes share one text and read back as ``E19_MANUAL_ONLY``.
EXEC_FIRST_LINES: dict[str, dict[str, str]] = {
    lang: {code: normalize(text.partition("\n")[0]) for code, text in texts.items()}
    for lang, texts in EXEC_TEXTS.items()
}


def _first_line_re(line: str) -> re.Pattern[str]:
    parts = re.split(r"\{\w+\}", line)
    return re.compile(".+?".join(re.escape(part) for part in parts))


_FIRST_LINE_RES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (code, _first_line_re(line))
    for lang in EXEC_FIRST_LINES
    for code, line in EXEC_FIRST_LINES[lang].items()
)


def exec_comment_code(body: str) -> str | None:
    """The code of a program comment (a key of ``EXEC_TEXTS``), read back from its first line; None for any
    other comment. Both languages count. ``E21_MANUAL_ONLY`` reads as ``E19_MANUAL_ONLY`` (the same text)."""
    first = normalize(body.partition("\n")[0])
    for code, pattern in _FIRST_LINE_RES:
        if pattern.fullmatch(first):
            return code
    return None


def exec_program_text(code: str, lang: str, **params: object) -> str:
    """A program comment. ``state`` (merged | closed), ``step`` and ``kind`` (implement | review |
    fix) are English words and are shown in the language of the text."""
    words = EXEC_WORDS[lang]
    shown = {
        k: words.get(v, v) if k in _LOCALIZED_PARAMS and isinstance(v, str) else v
        for k, v in params.items()
    }
    return EXEC_TEXTS[lang][code].format(**shown)
