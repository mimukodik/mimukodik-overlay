"""BER-985 D-71: the code changes between the commit an issue description was read at and the default branch now.

An issue description cites code as ``<path>:<lines> @ <sha> `<quote>```. Between the day the description was
written and the day Pixi starts the work, the code can move: the cited line is no longer where the description
says, or the quote is gone. This module is pure: it reads the references out of a description, compares them with
the text of the files as they are now, and writes one paragraph for the implement prompt. The GitHub reads and the
wiring are in ``github.py`` and ``execute.py``.

The program knows nothing about any project: it reads only the shape of a reference (a path, lines, a SHA and a
quote), and the labels the issue templates fix (``Repository`` / ``Code read at``, in both languages).

Outcome of one reference, searched on the default branch now (DECISION BER-985, owner 2026-10-21, "Változáslista +
idézetkeresés", Q10 every cited file, Q12 at most ``DRIFT_MAX_FILES`` files):

- ``same``: every quote is on a cited line;
- ``moved``: the file changed and every quote is found, but not on the cited lines (``line`` is the nearest hit);
- ``wrong_line``: the file did not change and every quote is found, but not on the cited lines (the description's
  line number was wrong from the start);
- ``moved_file``: the file was renamed; searched in the new path;
- ``not_found``: a quote has no hit (``quote`` names the first missing one when the reference has more than one);
- ``gone``: the file is not on the branch any more;
- ``not_checked``: ``why`` says why (an older commit, too many cited files, no quote, a file too large to read, a path
  that is not a plain path inside the repository: ``bad_path``).

DECISION (BER-985 D-92, task #121): a cited path, a renamed path and the repository name become part of a GitHub URL, so
the module refuses what could leave the repository (``safe_path``, ``safe_repo_name``). The client refuses it again
(``github.safe_repo_path``); the two copies are on purpose, because this module stays import-pure.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

LANGUAGES = ("en", "hu")

# The labels of the issue templates (``common.md``): the repository and the commit the description was read at.
_REPO_RE = re.compile(r"^[*-]\s+(?:Repository|Repó):\s*(\S+/\S+)\s*$", re.MULTILINE)
_READ_AT_RE = re.compile(r"^[*-]\s+(?:Code read at|Kód olvasva):\s*([0-9a-f]{7,40})\b", re.MULTILINE)

# ``<path>:<lines> @ <sha>``; the path may be missing (the previous path of the text is meant), and the whole
# reference may stand in backticks. A mention without ``@ <sha>`` is no reference.
_REF_RE = re.compile(
    r"(?P<tick>`?)(?P<path>(?:[\w.@+-]+/)*[\w.@+-]*\w)?:"
    r"(?P<lines>\d+(?:[–-]\d+)?(?:,\d+(?:[–-]\d+)?)*)`? @ (?P<sha>[0-9a-f]{7,40})\b"
)
_QUOTE_RE = re.compile(r"\s*(?:/\s*)?`([^`\n]+)`")
_NEXT_REF_RE = re.compile(r"\s*@ [0-9a-f]{7,40}\b")
_ELLIPSIS_RE = re.compile(r"…|\.\.\.")
_REPO_NAME_RE = re.compile(r"[A-Za-z0-9._-]+")


def safe_path(path: str) -> bool:
    """A plain path inside a repository: not empty, no leading ``/``, no ``\\`` or ``%``, no character that is not
    printable (control, format, bidi and line separators), and no segment that is empty, ``.`` or ``..``."""
    if not path or path.startswith("/") or "\\" in path or "%" in path:
        return False
    if not all(ch.isprintable() for ch in path):
        return False
    return all(segment not in ("", ".", "..") for segment in path.split("/"))


def safe_repo_name(name: str) -> bool:
    """A repository name: letters, digits, ``.``, ``_`` and ``-``, and not ``.`` or ``..``."""
    return _REPO_NAME_RE.fullmatch(name) is not None and name not in (".", "..")


@dataclass(frozen=True)
class Ref:
    """One reference of a description."""

    path: str
    lines: tuple[tuple[int, int], ...]  # (first, last) of every cited range or line
    lines_text: str  # as written, e.g. "244-261" or "76,167,411"
    sha: str
    quotes: tuple[str, ...]
    inherited: bool  # the path was not written, it is the previous reference's
    bad_path: bool = False  # the path is not a plain path inside the repository (``safe_path``): never read, never checked


@dataclass(frozen=True)
class FileState:
    """What is known of one cited file on the branch now."""

    path: str
    changed: bool | None  # None: the compare was cut short and does not list the file (read as changed)
    new_path: str | None = None  # the file was renamed: where it is now
    text: str | None = None  # the file now (the new path's after a rename); None when it was not read
    gone: bool = False
    too_large: bool = False
    bad_path: bool = False  # the renamed path is not a plain path inside the repository: nothing was read


@dataclass(frozen=True)
class Outcome:
    ref: Ref
    kind: str  # same | moved | wrong_line | moved_file | not_found | gone | not_checked
    line: int | None = None
    also: tuple[int, ...] = ()
    new_path: str | None = None
    quote: str | None = None  # not_found with more than one quote: the first missing one
    why: str | None = None  # not_checked: older_commit | too_many | no_quote | too_large | bad_path


@dataclass(frozen=True)
class Report:
    sha: str  # the commit the description was read at
    branch: str
    head: str  # the branch's commit now
    cited: int  # distinct cited files
    changed: int  # of those, the files that changed (or may have: the compare was cut short)
    outcomes: tuple[Outcome, ...] = field(default_factory=tuple)

    def counts(self) -> dict[str, int]:
        found: dict[str, int] = {"same": 0, "moved": 0, "wrong_line": 0, "not_found": 0, "not_checked": 0}
        for o in self.outcomes:
            key = {"moved_file": "moved", "gone": "not_found"}.get(o.kind, o.kind)
            found[key] += 1
        return found


# --- reading a description ----------------------------------------------------------------------------------


def parse_context(description: str) -> tuple[str | None, str | None]:
    """(repository ``owner/name``, Code read at SHA) of the Context bullets; None for one that is missing."""
    repo = _REPO_RE.search(description)
    sha = _READ_AT_RE.search(description)
    return (repo.group(1) if repo else None, sha.group(1) if sha else None)


def _line_ranges(text: str) -> tuple[tuple[int, int], ...]:
    out = []
    for part in text.split(","):
        first, _, last = part.replace("–", "-").partition("-")
        out.append((int(first), int(last or first)))
    return tuple(out)


def parse_refs(description: str) -> list[Ref]:
    """Every ``path:lines @ sha`` of the description with the quotes right after it, in the order of the text.

    A reference without a path takes the previous reference's path (``inherited``); one before any path is skipped.
    A repeated reference (same path, lines, SHA and quotes) is listed once."""
    refs: list[Ref] = []
    seen: set[tuple] = set()
    previous: str | None = None
    for line in description.split("\n"):
        for m in _REF_RE.finditer(line):
            path = m.group("path")
            inherited = path is None
            if inherited:
                path = previous
            if path is None:
                continue
            previous = path
            quotes: list[str] = []
            pos = m.end()
            while True:
                q = _QUOTE_RE.match(line, pos)
                if q is None or _NEXT_REF_RE.match(line, q.end()):
                    break  # no quote, or what looks like one is the path of the next reference
                quotes.append(q.group(1))
                pos = q.end()
            ref = Ref(
                path, _line_ranges(m.group("lines")), m.group("lines"), m.group("sha"), tuple(quotes), inherited,
                bad_path=not safe_path(path),
            )
            key = (ref.path, ref.lines_text, ref.sha, ref.quotes)
            if key not in seen:
                seen.add(key)
                refs.append(ref)
    return refs


def same_commit(a: str, b: str) -> bool:
    """A SHA counts as the other when one is a prefix of the other."""
    a, b = a.lower(), b.lower()
    return a.startswith(b) or b.startswith(a)


def cited_paths(refs: Sequence[Ref]) -> list[str]:
    """The distinct cited files in the order of their first reference. A reference with an unsafe path is left out."""
    return list(dict.fromkeys(r.path for r in refs if not r.bad_path))


def _checkable(ref: Ref, code_read_at: str) -> bool:
    return same_commit(ref.sha, code_read_at) and bool(ref.quotes)


def paths_to_read(refs: Sequence[Ref], code_read_at: str, max_files: int) -> list[str]:
    """The files the program reads: the first ``max_files`` cited files, and of those only the ones with a reference
    that can be checked (at the Code read at commit, with a quote)."""
    first = cited_paths(refs)[:max_files]
    return [p for p in first if any(r.path == p and _checkable(r, code_read_at) for r in refs)]


def change_of(
    path: str, entries: Sequence[tuple[str, str | None, str]], truncated: bool
) -> tuple[bool | None, str | None, bool]:
    """(changed, new path, removed) of a cited file, from the files a compare lists as (filename, previous filename,
    status). A file the compare does not list did not change, unless the list was cut short (then ``None``: unknown,
    read as changed)."""
    for filename, previous, status in entries:
        if previous == path and filename != path:
            return True, filename, False
        if filename == path:
            return True, None, status == "removed"
    return (None if truncated else False), None, False


# --- searching --------------------------------------------------------------------------------------------


def _squash(s: str) -> str:
    return " ".join(s.split())


def _hits(lines: Sequence[str], quote: str) -> list[int]:
    """The 1-based numbers of the lines that hold the quote. A quote with ``…`` or ``...`` is its parts, in that order
    on one line."""
    parts = [p for p in (_squash(x) for x in _ELLIPSIS_RE.split(quote)) if p]
    if not parts:
        return []
    found = []
    for number, line in enumerate(lines, 1):
        at = 0
        flat = _squash(line)
        for part in parts:
            i = flat.find(part, at)
            if i < 0:
                break
            at = i + len(part)
        else:
            found.append(number)
    return found


def _inside(ref: Ref, number: int) -> bool:
    return any(first <= number <= last for first, last in ref.lines)


def _nearest(ref: Ref, hits: Sequence[int]) -> tuple[int, tuple[int, ...]]:
    first = ref.lines[0][0]
    ordered = sorted(hits, key=lambda n: (abs(n - first), n))
    return ordered[0], tuple(ordered[1:3])


def _check_one(ref: Ref, state: FileState) -> Outcome:
    if state.bad_path:
        return Outcome(ref, "not_checked", why="bad_path")
    if state.gone:
        return Outcome(ref, "gone")
    if state.too_large:
        return Outcome(ref, "not_checked", why="too_large")
    if state.text is None:
        return Outcome(ref, "not_checked", why="too_large")
    lines = state.text.split("\n")
    per_quote = [(q, _hits(lines, q)) for q in ref.quotes]
    missing = [q for q, hits in per_quote if not hits]
    if missing:
        return Outcome(ref, "not_found", quote=missing[0] if len(ref.quotes) > 1 else None)
    off = [hits for _, hits in per_quote if not any(_inside(ref, n) for n in hits)]
    if state.new_path is not None:
        hits = (off or [per_quote[0][1]])[0]
        line, also = _nearest(ref, hits)
        return Outcome(ref, "moved_file", line, also, new_path=state.new_path)
    if not off:
        return Outcome(ref, "same")
    line, also = _nearest(ref, off[0])
    return Outcome(ref, "wrong_line" if state.changed is False else "moved", line, also)


def check(
    refs: Sequence[Ref], code_read_at: str, files: Mapping[str, FileState], max_files: int
) -> list[Outcome]:
    """One outcome per reference, in the order of the references (see the module text)."""
    allowed = set(cited_paths(refs)[:max_files])
    out: list[Outcome] = []
    for ref in refs:
        if ref.bad_path:
            out.append(Outcome(ref, "not_checked", why="bad_path"))
        elif not same_commit(ref.sha, code_read_at):
            out.append(Outcome(ref, "not_checked", why="older_commit"))
        elif ref.path not in allowed:
            out.append(Outcome(ref, "not_checked", why="too_many"))
        elif not ref.quotes:
            out.append(Outcome(ref, "not_checked", why="no_quote"))
        else:
            state = files.get(ref.path)
            out.append(_check_one(ref, state) if state is not None else Outcome(ref, "not_checked", why="too_large"))
    return out


def report(
    refs: Sequence[Ref],
    code_read_at: str,
    branch: str,
    head: str,
    files: Mapping[str, FileState],
    max_files: int,
) -> Report:
    cited = cited_paths(refs)
    changed = sum(1 for p in cited if (files[p].changed is not False if p in files else False))
    return Report(code_read_at, branch, head, len(cited), changed, tuple(check(refs, code_read_at, files, max_files)))


# --- the paragraph ----------------------------------------------------------------------------------------

TEXT = {
    "en": {
        "head": (
            "Code changes since the description was read (Code read at {sha}, now {branch} at {head}): "
            "{changed} of the {cited} files it cites changed on {branch}. "
            "Each quoted reference, searched for on {branch} now:"
        ),
        "item": "- `{path}:{lines} @ {sha}` — {outcome}",
        "tail": (
            "Resolve every \"not found\" item again on the current code before you rely on it; "
            "where the result changes what the description says, step 1 decides what you do."
        ),
        "none": (
            "Code changes since the description was read (Code read at {sha}, now {branch} at {head}): "
            "none of the {cited} files it cites changed, and every quoted reference is at its line."
        ),
        "failure": (
            "The program could not compare the code since {sha} ({reason}): "
            "resolve every reference the description cites on the current code yourself."
        ),
        "same": "same place",
        "moved": "moved, now line {line}",
        "also": " (also {rest})",
        "wrong_line": "the description's line number is wrong, correct: {line}",
        "moved_file": "moved to {new_path}, line {line}",
        "not_found": "not found",
        "not_found_quote": "not found: `{quote}`",
        "gone": "not found: the file is gone on {branch}",
        "not_checked": "not checked: {why}",
        "why": {
            "older_commit": "points at an older commit",
            "too_many": "too many cited files",
            "no_quote": "no quote to search for",
            "too_large": "the file is too large to read",
            "bad_path": "the path is not a plain path inside the repository",
        },
        "bad_repo": "the Repository line does not name a repository",
    },
    "hu": {
        "head": (
            "Kódváltozás a leírás olvasása óta (Kód olvasva: {sha}, most: {branch}, {head}): "
            "a leírás {cited} hivatkozott fájljából {changed} változott a(z) {branch} ágon. "
            "Minden idézett hivatkozás, most a(z) {branch} ágon újrakeresve:"
        ),
        "item": "- `{path}:{lines} @ {sha}` — {outcome}",
        "tail": (
            "Minden „nem található” tételt oldj fel újra a mostani kódon, mielőtt építesz rá; "
            "ahol az eredmény mást mond, mint a leírás, az 1. lépés dönti el, mit teszel."
        ),
        "none": (
            "Kódváltozás a leírás olvasása óta (Kód olvasva: {sha}, most: {branch}, {head}): "
            "a leírás {cited} hivatkozott fájlja közül egy sem változott, és minden idézett hivatkozás a saját során áll."
        ),
        "failure": (
            "A program nem tudta összevetni a kódot a(z) {sha} óta ({reason}): "
            "a leírás minden hivatkozását magad oldd fel a mostani kódon."
        ),
        "same": "ugyanott",
        "moved": "áthelyeződött, új sor: {line}",
        "also": " (még: {rest})",
        "wrong_line": "a leírás sorszáma rossz, helyesen: {line}",
        "moved_file": "átkerült ide: {new_path}, {line}. sor",
        "not_found": "nem található",
        "not_found_quote": "nem található: `{quote}`",
        "gone": "nem található: a fájl már nincs a(z) {branch} ágon",
        "not_checked": "nincs ellenőrizve: {why}",
        "why": {
            "older_commit": "régebbi commitra mutat",
            "too_many": "túl sok hivatkozott fájl",
            "no_quote": "nincs keresendő idézet",
            "too_large": "a fájl túl nagy az olvasáshoz",
            "bad_path": "a fájlút nem egyszerű, repón belüli útvonal",
        },
        "bad_repo": "a Repó sor nem repónevet ad meg",
    },
}

# The paragraphs the program writes start with these words (read back from a posted prompt, see ``exec_prompts``).
PREFIXES = {
    "en": (
        "Code changes since the description was read (",
        "The program could not compare the code since ",
    ),
    "hu": (
        "Kódváltozás a leírás olvasása óta (",
        "A program nem tudta összevetni a kódot",
    ),
}


def _outcome_text(lang: str, o: Outcome, branch: str) -> str:
    t = TEXT[lang]
    if o.kind == "same":
        return t["same"]
    if o.kind in ("moved", "wrong_line", "moved_file"):
        text = t[o.kind].format(line=o.line, new_path=o.new_path)
        if o.also and o.kind != "wrong_line":
            text += t["also"].format(rest=", ".join(str(n) for n in o.also))
        return text
    if o.kind == "not_found":
        return t["not_found_quote"].format(quote=o.quote) if o.quote else t["not_found"]
    if o.kind == "gone":
        return t["gone"].format(branch=branch)
    return t["not_checked"].format(why=t["why"][o.why or "too_large"])


def render(lang: str, rep: Report) -> str:
    """The paragraph for the implement prompt: lines joined by one line break, no blank line inside."""
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}")
    t = TEXT[lang]
    facts = {"sha": rep.sha, "branch": rep.branch, "head": rep.head, "cited": rep.cited, "changed": rep.changed}
    if rep.changed == 0 and rep.outcomes and all(o.kind == "same" for o in rep.outcomes):
        return t["none"].format(**facts)
    lines = [t["head"].format(**facts)]
    for o in rep.outcomes:
        lines.append(
            t["item"].format(
                path=o.ref.path, lines=o.ref.lines_text, sha=o.ref.sha, outcome=_outcome_text(lang, o, rep.branch)
            )
        )
    lines.append(t["tail"])
    return "\n".join(lines)


def render_failure(lang: str, sha: str, reason: str) -> str:
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}")
    return TEXT[lang]["failure"].format(sha=sha, reason=reason)
