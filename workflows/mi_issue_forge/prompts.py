"""Prompt assembly, prompt recognition, reply parsing and program comment texts.

Everything here is pure: the data files are read once by ``load_texts`` and the
rest works on the returned ``Texts``.

``fill`` is a 1:1 port of ``tools/assemble.py`` from the spec package. Its
output must stay byte-equal to the ``golden/`` files; the golden tests compare
bytes. The prompt files carry the first line ``@pixi -rsn=high``, so a posted
prompt is a real Pixi mention.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, NamedTuple

LANGUAGES = ("en", "hu")
PROMPT_KINDS = ("elaborate", "review")
ISSUE_TYPES = ("Bug", "Feature", "Improvement", "Research")

F = "```"
LBL = {
    "en": dict(
        common="Common skeleton (every type):",
        sec="{t} sections (in place of <type-specific sections>):",
        ex="Filled example ({t}):",
    ),
    "hu": dict(
        common="Közös váz (minden típus):",
        sec="{t} szakaszai (a <típusonkénti szakaszok> helyére):",
        ex="Kitöltött példa ({t}):",
    ),
}
SECTIONED = ("Bug", "Feature", "Improvement")

_TEMPLATE_NAMES = (
    "common",
    "bug",
    "feature",
    "improvement",
    "bug-example",
    "feature-example",
    "improvement-example",
    "research-example",
)
HEAD_CHARS = 80


class PromptFilesError(RuntimeError):
    """A prompt or template file is missing or is not valid UTF-8."""


@dataclass(frozen=True)
class Texts:
    files: Mapping[str, str]
    sha256: Mapping[str, str]


def expected_paths() -> list[str]:
    paths = [f"prompts/{kind}.{lang}.md" for kind in PROMPT_KINDS for lang in LANGUAGES]
    paths += [f"templates/{lang}/{name}.md" for lang in LANGUAGES for name in _TEMPLATE_NAMES]
    return paths


def load_texts(data_dir: Path) -> Texts:
    """Read all 20 data files as bytes, decode UTF-8, translate no newlines."""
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


def _tpl(texts: Texts, lang: str, name: str) -> str:
    return _read(texts, "templates", lang, name + ".md")


def _blk(label: str, body: str) -> str:
    return f"{label}\n{F}markdown\n{body}\n{F}"


def _templates(texts: Texts, lang: str) -> str:
    labels = LBL[lang]
    out = [_blk(labels["common"], _tpl(texts, lang, "common"))]
    for t in SECTIONED:
        out += [
            _blk(labels["sec"].format(t=t), _tpl(texts, lang, t.lower())),
            _blk(labels["ex"].format(t=t), _tpl(texts, lang, t.lower() + "-example")),
        ]
    out.append(_blk(labels["ex"].format(t="Research"), _tpl(texts, lang, "research-example")))
    return "\n\n".join(out)


def _type_template(texts: Texts, lang: str, type_: str) -> str:
    labels = LBL[lang]
    out = [_blk(labels["common"], _tpl(texts, lang, "common"))]
    if type_ in SECTIONED:
        out.append(_blk(labels["sec"].format(t=type_), _tpl(texts, lang, type_.lower())))
    out.append(_blk(labels["ex"].format(t=type_), _tpl(texts, lang, type_.lower() + "-example")))
    return "\n\n".join(out)


def fill(texts: Texts, kind: str, lang: str, type_: str | None = None) -> str:
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}")
    if kind == "elaborate":
        source = _read(texts, "prompts", f"elaborate.{lang}.md")
        if source.count("{{templates}}") != 1:
            raise ValueError("elaborate prompt needs exactly one {{templates}} placeholder")
        return source.replace("{{templates}}", _templates(texts, lang))
    if kind == "review":
        if type_ not in ISSUE_TYPES:
            raise ValueError(f"review needs one of {ISSUE_TYPES}, got {type_!r}")
        source = _read(texts, "prompts", f"review.{lang}.md")
        if source.count("{{type_template}}") != 1:
            raise ValueError("review prompt needs exactly one {{type_template}} placeholder")
        return source.replace("{{type_template}}", _type_template(texts, lang, type_))
    raise ValueError(f"unknown prompt kind {kind!r}")


def prompt_body(texts: Texts, kind: str, lang: str, type_: str | None = None) -> str:
    return fill(texts, kind, lang, type_) + "\n"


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

    Only the body of the terminal agent activity is passed in, never the
    comment. There is no markdown stripping, so ``**Verdict:** Ready`` is
    unreadable.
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
    },
}


def program_text(code: str, lang: str, **params: object) -> str:
    return TEXTS[lang][code].format(**params)
