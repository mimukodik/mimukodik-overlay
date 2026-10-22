"""Prompt assembly, prompt recognition, reply parsing and program comment texts.

Everything here is pure: the data files are read once by ``load_texts`` and the
rest works on the returned ``Texts``. The only other I/O is ``load_templates``, which reads the
template files for the description heading check (BER-973).

``fill`` is a 1:1 port of ``tools/assemble.py`` from the spec package. Its
output must stay byte-equal to the ``golden/`` files; the golden tests compare
bytes. The prompt files carry the first line ``@pixi -rsn=high``, so a posted
prompt is a real Pixi mention.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, NamedTuple

LANGUAGES = ("en", "hu")
PROMPT_KINDS = ("elaborate", "review")
ISSUE_TYPES = ("Bug", "Feature", "Improvement", "Research")

F = "```"
PROMPTS_REPO_NAME = "mi-issue-forge-prompts"


def prompts_repo(owner: str) -> str:
    """The checkout of the prompts repository in Pixi's sandbox, which every prompt names. The owner is the one setting
    ``GITHUB_OWNER`` (BER-985, owner 2026-10-21 19:5x Budapest: "Egy beállításból"); no text of the program names it."""
    return f"~/github/{owner}/{PROMPTS_REPO_NAME}"


def _intro(lang: str, owner: str) -> str:
    return {
        "en": f"Read these files in {prompts_repo(owner)} and follow them",
        "hu": f"Olvasd el ezeket a fájlokat a {prompts_repo(owner)} mappában, és kövesd őket",
    }[lang]


ORDER = {
    "en": ". Read en/common.md first; once you have decided the type, read only that type's files:",
    "hu": ". Először a hu/common.md-t, majd ha eldöntötted a típust, csak annak a típusnak a fájljait:",
}
SECTIONED = ("Bug", "Feature", "Improvement")
HEAD_CHARS = 80


class PromptFilesError(RuntimeError):
    """A prompt file is missing or is not valid UTF-8."""


@dataclass(frozen=True)
class Texts:
    files: Mapping[str, str]
    sha256: Mapping[str, str]


def expected_paths() -> list[str]:
    return [f"prompts/{kind}.{lang}.md" for kind in PROMPT_KINDS for lang in LANGUAGES]


def load_texts(data_dir: Path) -> Texts:
    """Read all 4 data files as bytes, decode UTF-8, translate no newlines."""
    files: dict[str, str] = {}
    digests: dict[str, str] = {}
    for rel in expected_paths():
        try:
            raw = (data_dir / rel).read_bytes()
            files[rel] = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise PromptFilesError(f"{rel}: {type(exc).__name__}") from exc
        digests[rel] = hashlib.sha256(raw).hexdigest()
    return Texts(files=files, sha256=digests)


def _read(texts: Texts, *parts: str) -> str:
    return texts.files["/".join(parts)].rstrip("\n")


def _files(lang: str, type_: str) -> list[str]:
    names = [type_.lower() + "-example"]
    if type_ in SECTIONED:
        names.insert(0, type_.lower())
    return [f"{lang}/{name}.md" for name in names]


def _templates(lang: str, owner: str) -> str:
    out = [_intro(lang, owner) + ORDER[lang]]
    out += [f"- {t}: {', '.join(_files(lang, t))}" for t in ISSUE_TYPES]
    return "\n".join(out)


def _type_template(lang: str, type_: str, owner: str) -> str:
    return f"{_intro(lang, owner)}: {', '.join([f'{lang}/common.md'] + _files(lang, type_))}"


# DECISION (BER-980 D-96, TEMPORARY, owner 2026-10-21 23:50:16, 23:55:43 and 2026-10-22 00:07:12 Budapest): the repository's own
# guides, which the prompts of a repository in ``GUIDES_REPOS`` point at. The paths are the convention the owner set; the
# program never checks that the files exist.
GUIDE_FILES = {
    "develop": ".agents/guides/HOW_TO_DEVELOP.md",
    "review": ".agents/guides/HOW_TO_REVIEW.md",
    "test": ".agents/guides/HOW_TO_TEST.md",
}
# The reason a Bug's "Reproduced on" line gives when the test guide is missing (the template's "Not reproduced: <reason>").
# The hu sentence translates this reason on purpose: the hu bug.md field is Hungarian, so its reason reads in Hungarian.
GUIDE_MISSING_REASON = "HOW_TO_TEST.md missing"
_NOT_REPRODUCED = {
    "en": f"If that file is missing, a Bug's \"Reproduced on\" line reads \"Not reproduced: {GUIDE_MISSING_REASON}\".",
    "hu": "Ha ez a fájl hiányzik, a Bug „Reprodukálva” sora így szól: „Nem sikerült reprodukálni: HOW_TO_TEST.md hiányzik”.",
}
# Stage 1 never has the pull request: the description's Repository line, or the whole list, is all it knows. ``{repos}`` is
# the list, ``{test}`` the test guide. The sentence of ``elaborate`` goes after "...subagents." (a leading space), the one of
# ``review`` before "Check these in parallel..." (a trailing space).
TEST_GUIDE_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "elaborate_if": (
            " If the repository is one of these: {repos}, read its {test} before you or a subagent run its app or its "
            "tests, and run them as it says: to reproduce a Bug, and for every command whose output you give as evidence. "
            + _NOT_REPRODUCED["en"]
        ),
        "review": (
            "Read the repository's {test} and give it to every subagent below that runs the app, its tests or a command "
            "for evidence: they run them as it says. " + _NOT_REPRODUCED["en"] + " "
        ),
        "review_if": (
            "If the repository is one of these: {repos}, read its {test} and give it to every subagent below that runs the "
            "app, its tests or a command for evidence: they run them as it says. " + _NOT_REPRODUCED["en"] + " "
        ),
    },
    "hu": {
        "elaborate_if": (
            " Ha a repó ezek egyike: {repos}, olvasd el a {test} fájlját, mielőtt te vagy egy subagent az alkalmazását vagy "
            "a tesztjeit futtatjátok, és úgy futtassátok, ahogy az leírja: egy Bug reprodukálásakor, és minden parancsnál, "
            "amelynek a kimenetét bizonyítékként adod meg. " + _NOT_REPRODUCED["hu"]
        ),
        "review": (
            "Olvasd el a repó {test} fájlját, és add oda minden lenti subagentnek, amely az alkalmazást, a teszteket vagy "
            "egy bizonyító parancsot futtat: úgy futtatják, ahogy az leírja. " + _NOT_REPRODUCED["hu"] + " "
        ),
        "review_if": (
            "Ha a repó ezek egyike: {repos}, olvasd el a {test} fájlját, és add oda minden lenti subagentnek, amely az "
            "alkalmazást, a teszteket vagy egy bizonyító parancsot futtat: úgy futtatják, ahogy az leírja. "
            + _NOT_REPRODUCED["hu"] + " "
        ),
    },
}
# The template's own label (the repository line of common.md, en and hu), read from the saved description. Linear stores
# Markdown, so escapes are dropped first; case is ignored; a line in any other form (a link, a placeholder) reads as nothing.
_REPO_LINE_RE = re.compile(
    r"^[ \t]*[-*][ \t]+(?:Repository|Repó)[ \t]*:[ \t]*`?([A-Za-z0-9._-]+/[A-Za-z0-9._-]+)`?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)


def description_repo(description: str) -> str | None:
    """The ``owner/name`` on the first ``- Repository:`` / ``- Repó:`` line of ``description``, or None when there is none
    or it is not in that form."""
    match = _REPO_LINE_RE.search(_ESCAPE_RE.sub(r"\1", description))
    return match.group(1) if match else None


def guides_listed(repo: str | None, repos: Iterable[str]) -> bool:
    """Whether ``repo`` (``owner/name``) is one of ``repos``; GitHub ignores the case of a name, so does this."""
    return repo is not None and repo.casefold() in {r.casefold() for r in repos}


def stage1_test_guide(kind: str, lang: str, description: str, repos: Iterable[str]) -> str:
    """The ``{{test_guide}}`` value of a stage-1 prompt (D-96); "" leaves the prompt as it was.

    ``elaborate`` is built before the repository is known (Pixi finds it itself), so while the list is not empty it always
    gets the conditional sentence. ``review`` reads the description's Repository line: a listed repository gets the
    direct sentence, another one nothing, an unreadable line the conditional sentence."""
    listed = tuple(repos)
    if not listed:
        return ""
    t = TEST_GUIDE_TEXT[lang]
    values = {"repos": ", ".join(listed), "test": GUIDE_FILES["test"]}
    if kind == "elaborate":
        return t["elaborate_if"].format(**values)
    repo = description_repo(description)
    if repo is None:
        return t["review_if"].format(**values)
    return t["review"].format(**values) if guides_listed(repo, listed) else ""


def fill(
    texts: Texts, kind: str, lang: str, type_: str | None = None, *, owner: str, guide: str = ""
) -> str:
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}")
    if kind == "elaborate":
        source = _read(texts, "prompts", f"elaborate.{lang}.md")
        if source.count("{{templates}}") != 1:
            raise ValueError("elaborate prompt needs exactly one {{templates}} placeholder")
        return _substitute(
            source,
            {"templates": _templates(lang, owner), "test_guide": guide, "reply_format": reply_format_path(owner, kind, lang)},
        )
    if kind == "review":
        if type_ not in ISSUE_TYPES:
            raise ValueError(f"review needs one of {ISSUE_TYPES}, got {type_!r}")
        source = _read(texts, "prompts", f"review.{lang}.md")
        if source.count("{{type_template}}") != 1:
            raise ValueError("review prompt needs exactly one {{type_template}} placeholder")
        return _substitute(
            source,
            {
                "type_template": _type_template(lang, type_, owner),
                "test_guide": guide,
                "reply_format": reply_format_path(owner, kind, lang),
            },
        )
    raise ValueError(f"unknown prompt kind {kind!r}")


def _substitute(source: str, values: Mapping[str, str]) -> str:
    """Every ``{{name}}`` of ``values`` replaced in one pass, so a value is never read as a template. BER-980 D-96: the
    ``{{test_guide}}`` placeholder must occur exactly once (its value is "" for a repository that is not on the list), and
    so must ``{{reply_format}}``, the file that holds the reply formats."""
    for name in ("test_guide", "reply_format"):
        if source.count("{{" + name + "}}") != 1:
            raise ValueError("stage-1 prompt needs exactly one {{" + name + "}} placeholder")
    return re.sub(r"\{\{(" + "|".join(values) + r")\}\}", lambda m: values[m.group(1)], source)


def prompt_body(
    texts: Texts, kind: str, lang: str, type_: str | None = None, fix: str | None = None, *, owner: str, guide: str = ""
) -> str:
    """The posted comment. ``fix`` is the BER-973 fix sentence: one blank line after the file list."""
    out = fill(texts, kind, lang, type_, owner=owner, guide=guide)
    if fix:
        out += "\n\n" + fix
    return out + "\n"


# --- prompt recognition ----------------------------------------------------

_ESCAPE_RE = re.compile(r"\\([!-/:-@\[-`{-~])")
_SPACE_RE = re.compile(r"\s+")


def normalize(s: str) -> str:
    return _SPACE_RE.sub(" ", _ESCAPE_RE.sub(r"\1", s)).strip()


def _rest_after_first_line(body: str) -> str:
    _, _, rest = body.partition("\n")
    return rest


def prompt_heads(texts: Texts) -> dict[tuple[str, str], str]:
    """Normalized first 80 characters of each prompt after its mention line."""
    heads: dict[tuple[str, str], str] = {}
    for kind in PROMPT_KINDS:
        for lang in LANGUAGES:
            rest = _rest_after_first_line(texts.files[f"prompts/{kind}.{lang}.md"])
            paragraph = next((p for p in re.split(r"\n\s*\n", rest) if p.strip()), "")
            heads[(kind, lang)] = normalize(paragraph)[:HEAD_CHARS]
    return heads


def prompt_kind(body: str, heads: Mapping[tuple[str, str], str]) -> str | None:
    """"elaborate", "review" or None. Both languages always count."""
    if not body.startswith("@pixi"):
        return None
    rest = normalize(_rest_after_first_line(body))
    for (kind, _lang), head in heads.items():
        if head and rest.startswith(head):
            return kind
    return None


# --- reply parsing -----------------------------------------------------------

_KEYWORD_RE = re.compile(r"^(Type|Duplicate of|Needs human|Verdict):\s*(.*\S)\s*$")
_IDENTIFIER_RE = re.compile(r"^[A-Z][A-Z0-9]*-\d+$")
_ALLOWED_KEYWORDS = {
    "elaborate": ("Type", "Duplicate of", "Needs human"),
    "review": ("Verdict",),
}
_VERDICTS = ("Ready", "Fixed", "Needs human")

ReplyStatus = Literal["ok", "unreadable", "wrong_step"]


class Reply(NamedTuple):
    status: ReplyStatus
    keyword: str | None
    value: str | None


def parse_reply(kind: str, body: str | None, ignore_fences: bool = True) -> Reply:
    """Read the keyword line of Pixi's final answer (spec 02, "A válasz olvasása").

    This is the reader of the replies to the prompts posted before the JSON block (``json_reply_prompt`` is
    false for them); ``parse_reply_json`` reads the others.

    Only Pixi's final answer is passed in, never the comment. For a
    finished ``complete``/``response`` session that is the exact text porta stored
    for the turn (``PortaClient.execution_result``). The body of the Linear terminal
    agent activity, which Linear may rewrite or cut, is never parsed for such a session:
    when porta's text is over its size cap the body is only the truncation marker, which
    holds no keyword line and so reads as unreadable. There is no markdown stripping, so
    ``**Verdict:** Ready`` is unreadable.
    """
    if not body:
        return Reply("unreadable", None, None)
    found: list[tuple[str, str]] = []
    in_fence = False
    for line in body.splitlines():
        stripped = line.strip()
        if ignore_fences and stripped.startswith(F):
            in_fence = not in_fence
            continue
        if ignore_fences and in_fence:
            continue
        match = _KEYWORD_RE.match(stripped)
        if match:
            found.append((match.group(1), match.group(2)))
    if len(found) != 1:
        return Reply("unreadable", None, None)
    keyword, value = found[0]
    if keyword not in _ALLOWED_KEYWORDS[kind]:
        return Reply("wrong_step", keyword, value)
    if keyword == "Type" and value not in ISSUE_TYPES:
        return Reply("unreadable", keyword, value)
    if keyword == "Verdict" and value not in _VERDICTS:
        return Reply("unreadable", keyword, value)
    if keyword == "Duplicate of" and not _IDENTIFIER_RE.match(value):
        return Reply("unreadable", keyword, value)
    return Reply("ok", keyword, value)


# --- the JSON block ---------------------------------------------

TRUNCATED_SUFFIX = "\n[truncated]"
BAD_LINE_MAX = 200  # characters of the quoted text in a problem


@dataclass(frozen=True)
class ReplyProblem:
    """What exactly is wrong with a reply that cannot be read: a key of ``REPLY_PROBLEM_TEXT`` and its
    parameters (the placeholders of that text)."""

    code: str
    params: Mapping[str, str]


# The fixed phrase of the reply-format sentence in every prompt that asks for the block (en, hu), compared after ``normalize`` and with the
# backticks left out, so that a Markdown store that turns the inline ``` into a code span or escapes it still shows the phrase.
# A prompt posted before the json block does not have it.
JSON_REPLY_MARKERS = ("as one json block at the end of the reply", "egyetlen json blokkban a válaszod végén")
_JSON_OPEN = F + "json"


def json_reply_prompt(body: str) -> bool:
    """Whether the posted prompt asks for the reply as one ``json`` block. The program reads its own prompt
    and does not guess: a reply to a prompt that does not ask for the block is read by the line reader."""
    text = normalize(body).replace("`", "")
    return any(marker in text for marker in JSON_REPLY_MARKERS)


class _DuplicateKey(Exception):
    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, value in pairs:
        if key in out:
            raise _DuplicateKey(key)
        out[key] = value
    return out


def _reject_constant(name: str) -> object:
    raise ValueError(f"{name} is not JSON")


def _short(text: str) -> str:
    return text if len(text) <= BAD_LINE_MAX else text[: BAD_LINE_MAX - 1].rstrip() + "…"


def json_reply(body: str | None) -> dict[str, object] | ReplyProblem:
    """The JSON object of Pixi's reply, or the problem.

    The reply ends with one fenced ``json`` block: its last line (whitespace after it is ignored) is the closing fence, and the
    nearest line above it that is the opening ``json`` fence starts it. Anything else is ``no_block``, or ``after_block`` when
    there is text after a closed block. Several blocks: the last one counts. A key twice (at any depth) is ``twice``, an
    undecodable text or a value that is not an object is ``bad_json``."""
    if not body or not body.strip():
        return ReplyProblem("empty", {})
    if body.rstrip().endswith(TRUNCATED_SUFFIX):
        return ReplyProblem("truncated", {})
    lines = body.rstrip().split("\n")
    if lines[-1].strip() != F:
        opens = [i for i, line in enumerate(lines) if line.strip() == _JSON_OPEN]
        if opens:
            closes = [i for i in range(opens[-1] + 1, len(lines)) if lines[i].strip() == F]
            if closes:
                after = next((line.strip() for line in lines[closes[0] + 1 :] if line.strip()), "")
                return ReplyProblem("after_block", {"line": _short(after)})
        return ReplyProblem("no_block", {})
    start = len(lines) - 2
    while start >= 0 and lines[start].strip() != _JSON_OPEN:
        if lines[start].lstrip().startswith(F):  # another fence in between: the closing fence is not this block's
            return ReplyProblem("no_block", {})
        start -= 1
    if start < 0:
        return ReplyProblem("no_block", {})
    text = "\n".join(lines[start + 1 : -1])
    try:
        value = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_reject_constant)
    except _DuplicateKey as exc:
        return ReplyProblem("twice", {"keyword": _short(exc.key)})
    except (ValueError, RecursionError) as exc:
        return ReplyProblem("bad_json", {"error": _short(" ".join(str(exc).split()))})
    if not isinstance(value, dict):
        return ReplyProblem("bad_json", {"error": "the block holds " + type(value).__name__ + ", not an object"})
    return value


def one_line(value: str) -> str:
    """A string of the block as the line readers saw it: stripped, line breaks joined into one space."""
    return re.sub(r"\s*[\r\n]+\s*", " ", value).strip()


_ELABORATE_KEYS = frozenset({"Type", "Summary", "Assumptions", "Open questions", "Duplicate of", "Needs human"})
_REVIEW_KEYS = frozenset({"Verdict", "Changed", "Unresolved"})
# The keys the reply-format file of each stage-1 step holds (``load_reply_format``); the stage-2 steps are in ``exec_prompts``.
STAGE1_REPLY_KEYS = {"elaborate": _ELABORATE_KEYS, "review": _REVIEW_KEYS}
_TYPE_KEYS = frozenset({"Type", "Summary", "Assumptions", "Open questions"})


def _text(value: object) -> str | None:
    """A non-empty string (stripped and in one line), or None."""
    if not isinstance(value, str):
        return None
    text = one_line(value)
    return text or None


def _word(value: object) -> str:
    """A string of the block trimmed the way the old line reader trimmed a value; anything else is "" (never a valid value)."""
    return one_line(value) if isinstance(value, str) else ""


def _count(value: object) -> bool:
    return type(value) is int and value >= 0


def _string_list(value: object) -> bool:
    return isinstance(value, list) and all(_text(item) is not None for item in value)


def parse_reply_json(kind: str, body: str | None) -> Reply:
    """The reader of the reply to a prompt that asks for one ``json`` block, with the result of
    ``parse_reply``. Keys are the keywords of the old lines, case-sensitive.

    elaborate: exactly ``Type``, ``Summary``, ``Assumptions`` and ``Open questions``, or ``Duplicate of`` alone, or ``Needs human``
    alone. review: exactly ``Verdict``, ``Changed`` and ``Unresolved``. A block with the keys of the other step only is
    ``wrong_step``. Summary, Changed and Unresolved are checked here, though the old reader never read them."""
    obj = json_reply(body)
    if isinstance(obj, ReplyProblem):
        return Reply("unreadable", None, None)
    keys = set(obj)
    own, other = (_ELABORATE_KEYS, _REVIEW_KEYS) if kind == "elaborate" else (_REVIEW_KEYS, _ELABORATE_KEYS)
    if keys & other and not keys & own:
        first = next(key for key in obj if key in other)
        return Reply("wrong_step", first, None)
    if kind == "review":
        verdict = _word(obj.get("Verdict"))
        if keys != _REVIEW_KEYS or verdict not in _VERDICTS:
            return Reply("unreadable", "Verdict", None)
        if not (_string_list(obj["Changed"]) and _string_list(obj["Unresolved"])):
            return Reply("unreadable", "Verdict", verdict)
        return Reply("ok", "Verdict", verdict)
    if keys == {"Duplicate of"}:
        value = _word(obj["Duplicate of"])
        if not _IDENTIFIER_RE.fullmatch(value):
            return Reply("unreadable", "Duplicate of", None)
        return Reply("ok", "Duplicate of", value)
    if keys == {"Needs human"}:
        text = _text(obj["Needs human"])
        return Reply("ok", "Needs human", text) if text else Reply("unreadable", "Needs human", None)
    if keys == _TYPE_KEYS:
        value = _word(obj["Type"])
        if value not in ISSUE_TYPES:
            return Reply("unreadable", "Type", None)
        if _text(obj["Summary"]) is None or not (_count(obj["Assumptions"]) and _count(obj["Open questions"])):
            return Reply("unreadable", "Type", value)
        return Reply("ok", "Type", value)
    return Reply("unreadable", None, None)


# --- description headings (BER-973) -------------------------------------------

PLACEHOLDER = {"en": "<type-specific sections>", "hu": "<típusonkénti szakaszok>"}
TYPE_FILES = {t: t.lower() + ".md" for t in SECTIONED}  # Research has no type file
DETAIL = {
    "en": {"missing": 'missing "{heading}"', "out_of_order": '"{heading}" is out of order'},
    "hu": {"missing": "hiányzik: „{heading}”", "out_of_order": "rossz helyen: „{heading}”"},
}
FIX_PREFIX = {"en": "Fix this first:", "hu": "Ezt javítsd először:"}
FIX_SENTENCE = {
    "en": "Fix this first: the saved description does not follow the {type} template ({detail}).",
    "hu": "Ezt javítsd először: a mentett leírás nem követi a(z) {type} sablont ({detail}).",
}


class TemplateFilesError(RuntimeError):
    """A template file is missing, not valid UTF-8, or common.md lacks its single placeholder."""


@dataclass(frozen=True)
class Templates:
    expected: Mapping[str, tuple[str, ...]]  # issue type -> expected level-2 headings, in order


class HeadingProblem(NamedTuple):
    kind: Literal["missing", "out_of_order"]
    heading: str  # the full "## X" line


def level2_headings(text: str, unescape: bool = False) -> list[str]:
    """Level-2 headings ("## " at line start) outside fenced code blocks, right-stripped.

    Same as ``headings(text, 2)`` in the prompts repo's tools/check.py. ``unescape`` also drops
    markdown backslash escapes (Linear stores them in a saved description).
    """
    out: list[str] = []
    fenced = False
    for line in text.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            out.append(_ESCAPE_RE.sub(r"\1", line.rstrip()) if unescape else line.rstrip())
    return out


def expected_headings(common: str, type_text: str | None, placeholder: str) -> list[str]:
    """common.md's level-2 headings with the type file's inserted at the placeholder line
    (``expected_sections`` in tools/check.py). Research has no type file."""
    out: list[str] = []
    fenced = False
    for line in common.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        if fenced:
            continue
        if line.rstrip() == placeholder:
            out += level2_headings(type_text) if type_text else []
        elif line.startswith("## "):
            out.append(line.rstrip())
    return out


def load_templates(templates_dir: Path, lang: str) -> Templates:
    """Read ``<lang>/common.md`` and the type files as bytes, decode UTF-8, build the expected headings."""

    def read(name: str) -> str:
        rel = f"{lang}/{name}"
        try:
            return (templates_dir / rel).read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise TemplateFilesError(f"{rel}: {type(exc).__name__}") from exc

    placeholder = PLACEHOLDER[lang]
    common = read("common.md")
    if sum(1 for line in common.split("\n") if line.rstrip() == placeholder) != 1:
        raise TemplateFilesError(f"{lang}/common.md: placeholder not exactly once")
    expected: dict[str, tuple[str, ...]] = {}
    for type_ in ISSUE_TYPES:
        type_text = read(TYPE_FILES[type_]) if type_ in TYPE_FILES else None
        expected[type_] = tuple(expected_headings(common, type_text, placeholder))
    return Templates(expected=expected)


# DECISION (BER-985, owner 2026-10-21, D-70): the review prompt tells the reviewer to read <lang>/code-review.md of the
# prompts repository first. The program holds no part of that method; it only checks that the file can be read and
# logs its hash, so a run can be traced to the exact text the reviewer was told to follow.
REVIEW_METHOD = {lang: f"{lang}/code-review.md" for lang in LANGUAGES}


def review_method_path(owner: str, lang: str) -> str:
    """The file the review prompt tells the reviewer to read, in Pixi's sandbox (BER-985, task #124). It is built from the
    same ``REVIEW_METHOD`` path the program checks (``load_review_method``) and logs (``ReviewMethod.path``), under the
    prompts repository of the configured owner."""
    return f"{prompts_repo(owner)}/{REVIEW_METHOD[lang]}"


@dataclass(frozen=True)
class ReviewMethod:
    path: str  # "en/code-review.md"
    sha256: str  # of the file's bytes


def load_review_method(templates_dir: Path, lang: str) -> ReviewMethod:
    """Read ``<lang>/code-review.md`` as bytes and decode UTF-8 (BER-985, D-70): the method the review prompt names.

    Raises ``TemplateFilesError`` for a missing or undecodable file, and for an empty one, like ``load_templates``.
    """
    rel = REVIEW_METHOD[lang]
    try:
        raw = (templates_dir / rel).read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise TemplateFilesError(f"{rel}: {type(exc).__name__}") from exc
    if not text.strip():
        raise TemplateFilesError(f"{rel}: empty")
    return ReviewMethod(path=rel, sha256=hashlib.sha256(raw).hexdigest())


# The json reply formats of the five Pixi steps are not in the prompts: each prompt names its step's file in the prompts
# repository and tells Pixi to read it before it replies, so a step's context holds only its own format. The program does
# not hold the format text. Before it posts a prompt it reads the file from the host's checkout of the live branch and
# checks that the keys the file quotes are exactly the keys its own reader of that step knows (``load_reply_format``): a
# file that is missing, empty, or newer or older than the reader stops the step before a prompt is posted, not after a
# whole Pixi run. The file names carry the step names of the data files (``code-review`` is the pull request review).
REPLY_FORMAT_STEM = {
    "elaborate": "elaborate",
    "review": "review",
    "implement": "implement",
    "pr_review": "code-review",
    "fix": "fix",
}
REPLY_FORMAT = {kind: "{lang}/reply-" + stem + ".md" for kind, stem in REPLY_FORMAT_STEM.items()}


def reply_format_rel(kind: str, lang: str) -> str:
    """The file of the step's reply formats inside the prompts repository, such as ``en/reply-fix.md``."""
    return REPLY_FORMAT[kind].format(lang=lang)


def reply_format_path(owner: str, kind: str, lang: str) -> str:
    """The file the prompt tells Pixi to read, in Pixi's sandbox. It is built from the same relative path the program
    checks (``load_reply_format``) and logs (``ReplyFormat.path``), under the prompts repository of the configured owner."""
    return f"{prompts_repo(owner)}/{reply_format_rel(kind, lang)}"


@dataclass(frozen=True)
class ReplyFormat:
    path: str  # "en/reply-fix.md"
    sha256: str  # of the file's bytes


_JSON_STRING_RE = re.compile(r'"((?:[^"\\\n]|\\.)*)"(\s*:)?')


def reply_format_keys(text: str) -> frozenset[str]:
    """Every quoted key (``"Name":``) inside the ``json`` blocks of a reply-format file. The strings are read one by one,
    so a quoted word inside a value is never taken for a key."""
    keys: set[str] = set()
    inside = False
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith(F):
            if inside:
                inside = False
            elif stripped[len(F):].strip().lower() == "json":
                inside = True
            continue
        if inside:
            keys.update(m.group(1) for m in _JSON_STRING_RE.finditer(line) if m.group(2))
    return frozenset(keys)


def load_reply_format(templates_dir: Path, kind: str, lang: str, keys: Iterable[str]) -> ReplyFormat:
    """Read the step's reply-format file as bytes, decode UTF-8, and check its keys against ``keys``, the keys the
    program's reader of that step knows.

    Raises ``TemplateFilesError`` for a missing or undecodable file, for an empty one, for a file with no ``json`` block, and
    for a file whose keys differ from ``keys``: the message names the key the reader does not know, or the key the file
    lacks. Values are not compared; a reader rejects an unknown value itself.
    """
    rel = reply_format_rel(kind, lang)
    try:
        raw = (templates_dir / rel).read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise TemplateFilesError(f"{rel}: cannot be read ({type(exc).__name__})") from exc
    if not text.strip():
        raise TemplateFilesError(f"{rel}: the file is empty")
    found = reply_format_keys(text)
    if not found:
        raise TemplateFilesError(f"{rel}: no json block with keys")
    known = frozenset(keys)
    extra, missing = sorted(found - known), sorted(known - found)
    if extra:
        raise TemplateFilesError(f"{rel}: a key the program does not read: {', '.join(extra)}")
    if missing:
        raise TemplateFilesError(f"{rel}: a key the program needs is missing: {', '.join(missing)}")
    return ReplyFormat(path=rel, sha256=hashlib.sha256(raw).hexdigest())


def heading_problem(expected: Iterable[str], description: str) -> HeadingProblem | None:
    """The first expected heading that is missing or out of order, or None.

    Every expected heading must appear among the description's level-2 headings in the same
    relative order; extra headings are allowed.
    """
    found = level2_headings(description, unescape=True)
    pos = -1
    for heading in expected:
        index = next((i for i in range(pos + 1, len(found)) if found[i] == heading), None)
        if index is None:
            return HeadingProblem("out_of_order" if heading in found else "missing", heading)
        pos = index
    return None


def heading_detail(lang: str, problem: HeadingProblem) -> str:
    return DETAIL[lang][problem.kind].format(heading=problem.heading)


def fix_sentence(lang: str, type_: str, problem: HeadingProblem) -> str:
    return FIX_SENTENCE[lang].format(type=type_, detail=heading_detail(lang, problem))


def has_fix(body: str) -> bool:
    """A program review prompt that carries the fix sentence (either language)."""
    text = normalize(body)
    return any(prefix in text for prefix in FIX_PREFIX.values())


# --- program comment texts ---------------------------------------------------

# Top-level comments written with the app credential. They never contain the
# mention of Pixi (a test checks every text), and the first line names the program.
TEXTS: dict[str, dict[str, str]] = {
    "en": {  # DECISION Q6: DECIDED, user-approved 2026-10-18
        "R8_ROUNDS": (
            "mi-issue-forge: the description was still not clean after {rounds} review rounds, "
            "so I stopped. A person decides next."
        ),
        "R11_THIRD_ERROR": (
            "mi-issue-forge: Pixi's run failed or did not start {runs} times in this step, "
            "so I stopped. A person decides next."
        ),
        "R11_RUN_LIMIT": (
            "mi-issue-forge: Pixi's run hit Porta's run limit, so I did not retry it. "
            "A person decides next."
        ),
        "R11_UNREADABLE": (
            "mi-issue-forge: Pixi's reply was not in the expected format, "
            "so I could not move the issue on."
        ),
        "R11_WRONG_STEP": (
            "mi-issue-forge: Pixi's reply did not belong to this step (expected {expected})."
        ),
        "R11_QUESTION": (
            "mi-issue-forge: Pixi stopped with a question instead of writing it into the description."
        ),
        "R11_PIXI_MOVED": (
            "mi-issue-forge: Pixi changed a label or the status itself, which only the program may do."
        ),
        "R11_BAD_DUPLICATE": (
            "mi-issue-forge: Pixi named {target} as the original, but it is not an older open issue."
        ),
        "R11_STOPPED": (
            "mi-issue-forge: Pixi's run was stopped without a label change, "
            "so there is no reply to read."
        ),
        "R11_TAKEOVER": (
            "mi-issue-forge: someone changed the issue while Pixi worked, "
            "so I did not use the result."
        ),
        "R_TYPE_LABEL": (
            "mi-issue-forge: the review needs exactly one of pixi-bug, pixi-feature, "
            "pixi-improvement, pixi-research on the issue; found {n}."
        ),
        # DECISION (BER-980 E19 redesign, user 2026-10-21) D-61 (decisions 37-39, TECH-38): the comments that go
        # with the removal of the approval label (R14a) and of pixi-needs-human (R14b) outside Triage.
        "R14A_TODO_NO_EXECUTE": (
            "mi-issue-forge: You moved this issue to {state}, but it has no pixi-execute label. "
            "If Pixi should do it, add the pixi-execute label. If you do it by hand, there is nothing to do."
        ),
        "R14A_OTHER_NO_EXECUTE": (
            "mi-issue-forge: You moved this issue to {state}, so I removed the approval label. "
            "Pixi only starts from {todo}: if Pixi should do it, move it to {todo} and add the pixi-execute label. "
            "If you do it by hand, there is nothing to do."
        ),
        "R14A_OTHER_EXECUTE": (
            "mi-issue-forge: You moved this issue to {state}, so I removed the approval label. "
            "Pixi only starts from {todo}: if Pixi should do it, move it to {todo} (pixi-execute is already on it). "
            "If you do it by hand, there is nothing to do."
        ),
        "R14B_TODO": (
            "mi-issue-forge: You moved this issue to {state}, so I removed the pixi-needs-human label. "
            "Pixi's question is still unanswered. If Pixi should do it, add the pixi-execute label. "
            "If you want to answer Pixi first, move it back to {triage} and write the answer in a new comment: "
            "the elaboration starts again. If you do it by hand, there is nothing to do."
        ),
        "R14B_OTHER": (
            "mi-issue-forge: You moved this issue to {state}, so I removed the pixi-needs-human label. "
            "Pixi's question is still unanswered. If Pixi should do it, move it to {todo} and add the pixi-execute label. "
            "If you want to answer Pixi first, move it back to {triage} and write the answer in a new comment: "
            "the elaboration starts again. If you do it by hand, there is nothing to do."
        ),
        "R_HEADINGS": (
            "mi-issue-forge: the saved description does not follow the {type} template ({detail}), "
            "so I stopped. A person decides next."
        ),
        "R_TEMPLATES_UNREADABLE": (
            "mi-issue-forge: I could not read the template files to check the description, "
            "so I stopped. A person decides next."
        ),
        "R_REPLY_FORMAT_UNREADABLE": (
            "mi-issue-forge: I could not use the reply format file of this step ({detail}), "
            "so I did not post the prompt and stopped. A person decides next."
        ),
    },
    "hu": {  # DECISION Q6: placeholder Hungarian texts; LANGUAGE is "en", so they are not posted
        "R8_ROUNDS": (
            "mi-issue-forge: {rounds} ellenőrzési kör után sem lett tiszta a leírás, "
            "ezért leálltam. Ember dönt a folytatásról."
        ),
        "R11_THIRD_ERROR": (
            "mi-issue-forge: Pixi futása ebben a lépésben {runs}. alkalommal hibával ért véget "
            "vagy el sem indult, ezért leálltam. Ember dönt a folytatásról."
        ),
        "R11_RUN_LIMIT": (
            "mi-issue-forge: Pixi futása elérte a Porta futási korlátját, ezért nem próbáltam újra. "
            "Ember dönt a folytatásról."
        ),
        "R11_UNREADABLE": (
            "mi-issue-forge: Pixi válasza nem a várt formátumú volt, "
            "ezért nem tudtam továbbvinni az issue-t."
        ),
        "R11_WRONG_STEP": (
            "mi-issue-forge: Pixi válasza nem ehhez a lépéshez tartozott (várt: {expected})."
        ),
        "R11_QUESTION": (
            "mi-issue-forge: Pixi kérdéssel megállt ahelyett, hogy a leírásba írta volna."
        ),
        "R11_PIXI_MOVED": (
            "mi-issue-forge: Pixi maga váltott címkét vagy státuszt, amit csak a program tehet."
        ),
        "R11_BAD_DUPLICATE": (
            "mi-issue-forge: Pixi a(z) {target} issue-t nevezte meg eredetinek, "
            "de az nem régebbi, nyitott issue."
        ),
        "R11_STOPPED": (
            "mi-issue-forge: Pixi futását címkeváltás nélkül leállították, "
            "így nincs olvasható válasz."
        ),
        "R11_TAKEOVER": (
            "mi-issue-forge: valaki módosította az issue-t, amíg Pixi dolgozott, "
            "ezért nem használtam fel az eredményt."
        ),
        "R_TYPE_LABEL": (
            "mi-issue-forge: az ellenőrzéshez pontosan egy kell a pixi-bug, pixi-feature, "
            "pixi-improvement, pixi-research címkék közül; talált: {n}."
        ),
        "R14A_TODO_NO_EXECUTE": (
            "mi-issue-forge: {state_to} tetted, de nincs rajta pixi-execute. "
            "Ha Pixi csinálja meg, tedd fel a pixi-execute címkét. Ha kézzel csinálod, nincs teendőd."
        ),
        "R14A_OTHER_NO_EXECUTE": (
            "mi-issue-forge: {state_to} tetted, ezért levettem a jóváhagyási címkét. "
            "Pixi csak {todo_from} indul: ha Pixi csinálja meg, tedd {todo_to}, és tedd fel a pixi-execute címkét. "
            "Ha kézzel csinálod, nincs teendőd."
        ),
        "R14A_OTHER_EXECUTE": (
            "mi-issue-forge: {state_to} tetted, ezért levettem a jóváhagyási címkét. "
            "Pixi csak {todo_from} indul: ha Pixi csinálja meg, tedd {todo_to} (a pixi-execute már rajta van). "
            "Ha kézzel csinálod, nincs teendőd."
        ),
        "R14B_TODO": (
            "mi-issue-forge: {state_to} tetted, ezért levettem a pixi-needs-human címkét. "
            "Pixi kérdése válasz nélkül maradt. Ha Pixi csinálja meg, tedd fel a pixi-execute címkét. "
            "Ha előbb válaszolsz Pixinek, tedd vissza {triage_to}, és írd meg a választ egy új kommentben: "
            "a kidolgozás újraindul. Ha kézzel csinálod, nincs teendőd."
        ),
        "R14B_OTHER": (
            "mi-issue-forge: {state_to} tetted, ezért levettem a pixi-needs-human címkét. "
            "Pixi kérdése válasz nélkül maradt. Ha Pixi csinálja meg: tedd {todo_to}, és tedd fel a pixi-execute címkét. "
            "Ha előbb válaszolsz Pixinek, tedd vissza {triage_to}, és írd meg a választ egy új kommentben: "
            "a kidolgozás újraindul. Ha kézzel csinálod, nincs teendőd."
        ),
        "R_HEADINGS": (
            "mi-issue-forge: a mentett leírás nem követi a(z) {type} sablont ({detail}), "
            "ezért leálltam. Ember dönt a folytatásról."
        ),
        "R_TEMPLATES_UNREADABLE": (
            "mi-issue-forge: nem tudtam elolvasni a sablonfájlokat a leírás ellenőrzéséhez, "
            "ezért leálltam. Ember dönt a folytatásról."
        ),
        "R_REPLY_FORMAT_UNREADABLE": (
            "mi-issue-forge: nem tudtam használni a lépés válaszformátum-fájlját ({detail}), "
            "ezért nem írtam ki a promptot, és leálltam. Ember dönt a folytatásról."
        ),
    },
}


# BER-980 D-61 (away decision 5 reversed by the owner, 2026-10-21): the stage-1 stops that write a program comment with the
# pixi-needs-human they put on (logic._to_needs_human / _row11). R4 and R9 write none. The R14a / R14b texts are not stops.
STAGE1_STOP_CODES = frozenset({
    "R8_ROUNDS", "R11_THIRD_ERROR", "R11_RUN_LIMIT", "R11_UNREADABLE", "R11_WRONG_STEP", "R11_QUESTION",
    "R11_PIXI_MOVED", "R11_BAD_DUPLICATE", "R11_STOPPED", "R11_TAKEOVER", "R_TYPE_LABEL", "R_HEADINGS",
    "R_TEMPLATES_UNREADABLE", "R_REPLY_FORMAT_UNREADABLE",
})


def first_line_re(line: str) -> re.Pattern[str]:
    """The pattern of a normalised first line of a program text: a ``{name}`` is a wildcard (``.+?``), the rest literal."""
    parts = re.split(r"\{\w+\}", line)
    return re.compile(".+?".join(re.escape(part) for part in parts))


_STOP_FIRST_LINE_RES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (code, first_line_re(normalize(TEXTS[lang][code].partition("\n")[0])))
    for lang in LANGUAGES
    for code in sorted(STAGE1_STOP_CODES)
)


def stop_comment_code(body: str) -> str | None:
    """The stage-1 stop code (``STAGE1_STOP_CODES``) of a program comment, read back from its first line in either language
    (a ``{name}`` is a wildcard); None for any other text. The same method as ``exec_prompts.exec_comment_code``."""
    first = normalize(body.partition("\n")[0])
    return next((code for code, pattern in _STOP_FIRST_LINE_RES if pattern.fullmatch(first)), None)


_BACK_VOWELS = "aáoóuú"
_VOWELS = _BACK_VOWELS + "eéiíöőüű"


def _hu_suffix(name: str, back: str, front: str) -> str:
    """BER-980 D-61 (TECH-38 (4)): the Hungarian case suffix by the last vowel of the name, joined with a hyphen.
    The last vowel a, á, o, ó, u, ú takes the back form, any other vowel (and a name with none) the front form."""
    last = next((ch for ch in reversed(name.lower()) if ch in _VOWELS), "")
    return f"{name}-{back if last in _BACK_VOWELS and last else front}"


def hu_to(name: str) -> str:
    """the Hungarian "to" suffix on a state name (``-ba`` or ``-be``)."""
    return _hu_suffix(name, "ba", "be")


def hu_from(name: str) -> str:
    """the Hungarian "from" suffix on a state name (``-ból`` or ``-ből``)."""
    return _hu_suffix(name, "ból", "ből")


def program_text(code: str, lang: str, **params: object) -> str:
    return TEXTS[lang][code].format(**params)
