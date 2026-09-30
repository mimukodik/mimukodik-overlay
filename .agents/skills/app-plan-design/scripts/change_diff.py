#!/usr/bin/env python3
"""change_diff.py -- the parser of a recap's ``--change`` file.

The file is the output of ``git show <sha>`` or a unified diff of the
``diff --git`` form. ``parse_change(text)`` reads it into a ``Change``:

* ``sha``: the commit hash of a leading ``commit <sha>`` header, else ``None``;
* ``message``: the commit message of that header (its indentation removed),
  else the empty string;
* ``files``: one ``ChangedFile`` per ``diff --git`` line, in the order of the
  diff. A text with no ``diff --git`` line has no files.

A ``ChangedFile`` has ``old_path`` and ``new_path`` (the path as the diff
names it, without git's ``a/`` and ``b/`` prefix; ``None`` for the side the
file does not have), ``status`` (``added``, ``modified``, ``deleted`` or
``renamed``) and ``hunks``. A ``Hunk`` has ``added``, ``removed`` and
``context``: the texts of its ``+``, ``-`` and space lines without the leading
marker. The ``\\ No newline at end of file`` marker is not a line, and a hunk
header's function context is not a hunk line.

The parser never raises on the text it is given: whatever it cannot read is
left out. Python 3.9 compatible, standard library only.
"""

import re

ADDED = "added"
MODIFIED = "modified"
DELETED = "deleted"
RENAMED = "renamed"

_GIT_LINE = "diff --git "
_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_COMMIT_RE = re.compile(r"^commit ([0-9A-Fa-f]+)(?![0-9A-Za-z])")
_MESSAGE_INDENT = "    "

_ESCAPES = {
    "a": 7,
    "b": 8,
    "t": 9,
    "n": 10,
    "v": 11,
    "f": 12,
    "r": 13,
    '"': 34,
    "\\": 92,
}


class Hunk(object):
    """The lines of one ``@@`` hunk: ``added``, ``removed`` and ``context``,
    each a list of line texts without the leading marker."""

    def __init__(self):
        self.added = []
        self.removed = []
        self.context = []

    def lines(self):
        """Every line of the hunk, added, removed and context."""
        return self.added + self.removed + self.context

    def __repr__(self):
        return "Hunk(added=%d, removed=%d, context=%d)" % (
            len(self.added),
            len(self.removed),
            len(self.context),
        )


class ChangedFile(object):
    """One file of the change: its ``old_path`` and ``new_path`` (``None``
    for a side the file does not have), its ``status`` and its ``hunks``."""

    def __init__(self, old_path, new_path, status):
        self.old_path = old_path
        self.new_path = new_path
        self.status = status
        self.hunks = []

    @property
    def path(self):
        """The path the file has after the change (its old path when the
        change deletes it)."""
        return self.new_path if self.new_path is not None else self.old_path

    def hunk_lines(self):
        """Every hunk line of the file, added, removed and context."""
        found = []
        for hunk in self.hunks:
            found.extend(hunk.lines())
        return found

    def __repr__(self):
        return "ChangedFile(%r, %r, %r)" % (self.old_path, self.new_path, self.status)


class Change(object):
    """A parsed change: ``sha`` and ``message`` of its commit header (``None``
    and ``""`` without one) and its ``files``."""

    def __init__(self, sha, message, files):
        self.sha = sha
        self.message = message
        self.files = files

    def __repr__(self):
        return "Change(sha=%r, files=%d)" % (self.sha, len(self.files))


def _unquote(path):
    """A path as git prints it: quoted with C escapes when it holds a
    character git quotes (a tab, a quote, a non-ASCII letter), else bare."""
    path = path.strip()
    if len(path) < 2 or path[0] != '"' or path[-1] != '"':
        return path
    body = path[1:-1]
    out = bytearray()
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        if ch != "\\" or i + 1 >= n:
            out.extend(ch.encode("utf-8"))
            i += 1
            continue
        nxt = body[i + 1]
        if nxt in "01234567":
            j = i + 1
            while j < n and j < i + 4 and body[j] in "01234567":
                j += 1
            out.append(int(body[i + 1 : j], 8) & 0xFF)
            i = j
        elif nxt in _ESCAPES:
            out.append(_ESCAPES[nxt])
            i += 2
        else:
            out.extend(nxt.encode("utf-8"))
            i += 2
    return out.decode("utf-8", "replace")


def _strip_side(path, prefix):
    if path.startswith(prefix):
        return path[len(prefix) :]
    return path


def _header_paths(rest):
    """``(old, new)`` from the text after ``diff --git ``: ``a/<old> b/<new>``,
    each side possibly quoted. A name that holds ``" b/"`` is told apart by
    the two sides being equal; a rename is told by its ``rename`` lines."""
    fallback = None
    for k in range(len(rest)):
        if rest.startswith(" b/", k) or rest.startswith(' "b/', k):
            old = _strip_side(_unquote(rest[:k]), "a/")
            new = _strip_side(_unquote(rest[k + 1 :]), "b/")
            if old == new:
                return old, new
            if fallback is None:
                fallback = (old, new)
    if fallback is not None:
        return fallback
    return _strip_side(_unquote(rest), "a/"), None


def _side(text, prefix):
    """The path of a ``---`` or ``+++`` line, ``None`` for ``/dev/null``. Git
    ends the name of a path with a space in a tab."""
    text = _unquote(text.split("\t")[0].rstrip())
    if text == "/dev/null":
        return None
    return _strip_side(text, prefix)


def _counts(line):
    """``(old lines, new lines)`` of a hunk header, or ``(None, None)`` when
    the header cannot be read."""
    match = _HUNK_RE.match(line)
    if not match:
        return None, None
    old = int(match.group(2)) if match.group(2) is not None else 1
    new = int(match.group(4)) if match.group(4) is not None else 1
    return old, new


def _read_hunk(lines, i, file):
    """Read the hunk whose ``@@`` header is ``lines[i]`` into ``file``;
    returns the index of the first line after it. The header's line counts
    tell where the hunk ends, so a ``--- `` or ``+++ `` line inside it is a
    hunk line; a header that cannot be read leaves the hunk open until the
    next ``@@`` or ``diff --git`` line."""
    n = len(lines)
    hunk = Hunk()
    file.hunks.append(hunk)
    old_left, new_left = _counts(lines[i])
    counted = old_left is not None
    if not counted:
        old_left = new_left = float("inf")
    i += 1
    while i < n:
        line = lines[i]
        if line.startswith(_GIT_LINE) or line.startswith("@@"):
            break
        if line.startswith("\\"):
            i += 1
            continue
        if old_left <= 0 and new_left <= 0:
            break
        marker = line[:1]
        if marker == "+":
            hunk.added.append(line[1:])
            new_left -= 1
        elif marker == "-":
            hunk.removed.append(line[1:])
            old_left -= 1
        elif marker == " " or (marker == "" and counted):
            hunk.context.append(line[1:])
            old_left -= 1
            new_left -= 1
        elif marker != "":
            break
        i += 1
    return i


def _read_file(lines, i, files):
    """Read the file that the ``diff --git`` line ``lines[i]`` opens into
    ``files``; returns the index of the first line after it."""
    n = len(lines)
    git_old, git_new = _header_paths(lines[i][len(_GIT_LINE) :])
    status = MODIFIED
    rename_from = rename_to = None
    minus = plus = None
    minus_null = plus_null = False
    j = i + 1
    while j < n and not lines[j].startswith("@@") and not lines[j].startswith(_GIT_LINE):
        line = lines[j]
        if line.startswith("new file mode"):
            status = ADDED
        elif line.startswith("deleted file mode"):
            status = DELETED
        elif line.startswith("rename from "):
            rename_from = _unquote(line[len("rename from ") :])
        elif line.startswith("rename to "):
            rename_to = _unquote(line[len("rename to ") :])
        elif line.startswith("--- "):
            minus = _side(line[4:], "a/")
            minus_null = minus is None
        elif line.startswith("+++ "):
            plus = _side(line[4:], "b/")
            plus_null = plus is None
        j += 1

    if rename_from is not None or rename_to is not None:
        status = RENAMED
        old_path = rename_from if rename_from is not None else (minus or git_old)
        new_path = rename_to if rename_to is not None else (plus or git_new)
    elif status == ADDED or minus_null:
        status = ADDED
        old_path = None
        new_path = plus or git_new
    elif status == DELETED or plus_null:
        status = DELETED
        old_path = minus or git_old
        new_path = None
    else:
        old_path = minus or git_old
        new_path = plus or git_new or old_path
    changed = ChangedFile(old_path, new_path, status)
    files.append(changed)

    while j < n and not lines[j].startswith(_GIT_LINE):
        if lines[j].startswith("@@"):
            j = _read_hunk(lines, j, changed)
        else:
            j += 1
    return j


def _read_header(lines):
    """``(sha, message, index of the first line after the message block)``;
    the sha is ``None`` when the text does not start with ``commit <sha>``."""
    if not lines:
        return None, "", 0
    match = _COMMIT_RE.match(lines[0])
    if not match:
        return None, "", 0
    i = 1
    n = len(lines)
    while i < n and lines[i].strip() != "":
        i += 1
    message = []
    while i < n:
        line = lines[i]
        if line.strip() == "":
            message.append("")
        elif line.startswith(_MESSAGE_INDENT):
            message.append(line[len(_MESSAGE_INDENT) :])
        else:
            break
        i += 1
    return match.group(1), "\n".join(message).strip(), i


def parse_change(text):
    """Read the text of a ``--change`` file into a ``Change``. Never raises
    on the text."""
    if not isinstance(text, str):
        text = ""
    lines = text.replace("\r\n", "\n").split("\n")
    sha, message, i = _read_header(lines)
    files = []
    n = len(lines)
    while i < n:
        if lines[i].startswith(_GIT_LINE):
            i = _read_file(lines, i, files)
        else:
            i += 1
    return Change(sha, message, files)
