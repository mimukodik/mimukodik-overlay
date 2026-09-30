#!/usr/bin/env python3
"""mdx_page.py -- the MDX front-end of the app-plan-design page checker.

``parse_mdx(text)`` reads the text of a ``plan.mdx`` (the folder form
described in references/round-trip.md, "The MDX folder") into an ``MdxDoc``:
the frontmatter, the components (tags, attributes, children), the markdown
runs between and inside them, and a list of ``Problem`` records for every
malformed construct. It never raises on page content: whatever is wrong with
a page becomes a problem with its line, and the rule modules turn problems
into findings.

Line numbers count from 1 at the frontmatter's opening rule, so a line in
this module's output is the line in ``plan.mdx``.

A component tag is recognised only where a complete, well-formed tag begins
a line (after optional indentation), and a closing tag only where a
well-formed ``</Name>`` begins a line. Every other ``<`` inside a markdown
run, outside fences and inline code, is a ``stray-angle`` problem: the
placeholders of the skeletons, lowercase HTML, a bare ``<`` in a sentence.

Problem kinds: ``frontmatter``, ``unclosed-tag``, ``stray-close``,
``mismatched-close``, ``bad-attr``, ``template-substitution``,
``not-a-json-string``, ``not-a-literal``, ``stray-angle``.

Python 3.9 compatible, standard library only.
"""

import bisect
import collections
import json
import re

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

FrontmatterEntry = collections.namedtuple(
    "FrontmatterEntry", "key raw value line quoted"
)


class Problem(object):
    def __init__(self, line, kind, detail=""):
        self.line = line
        self.kind = kind
        self.detail = detail

    def __repr__(self):
        return "Problem(%r, %r, %r)" % (self.line, self.kind, self.detail)


class Attr(object):
    """One attribute of a component tag.

    ``kind`` is ``string`` (``name="..."``), ``expr`` (``name={...}``),
    ``bare`` (``name`` alone, value ``True``) or ``bad`` (``name=`` followed
    by something that is neither, a ``bad-attr`` problem; ``ok`` is false).
    ``value`` is the string, the value the JS-literal reader made of the
    expression, ``True`` or the text as written. ``ok`` is false when the
    attribute holds a problem. ``line`` is the line the attribute's name
    starts on. ``item_lines`` holds, for an ``expr`` whose value is an array,
    the line each element starts on. ``raw`` is the text of the value as
    written (the string's content, or the text between the braces)."""

    def __init__(self, name, kind, value, ok, line, item_lines=None, raw=None):
        self.name = name
        self.kind = kind
        self.value = value
        self.ok = ok
        self.line = line
        self.item_lines = item_lines if item_lines is not None else []
        self.raw = raw

    def __repr__(self):
        return "Attr(%r, %r, %r, ok=%r, line=%r)" % (
            self.name,
            self.kind,
            self.value,
            self.ok,
            self.line,
        )


class Fence(object):
    """A fenced block inside a markdown run. ``end_line`` is None when the
    fence is never closed; ``text`` is the fence's body, each line ending in
    a newline."""

    def __init__(self, lang, fence_len, start_line, end_line, text):
        self.lang = lang
        self.fence_len = fence_len
        self.start_line = start_line
        self.end_line = end_line
        self.text = text


class MarkdownRun(object):
    """Consecutive markdown lines of one container: ``lines`` holds their
    ``(line, text)`` pairs (blank lines included, fence lines included),
    ``fences`` the fenced blocks among them. ``container`` is the
    ``Component`` whose children they are, or None at top level."""

    def __init__(self, container):
        self.container = container
        self.lines = []
        self.fences = []

    @property
    def line(self):
        """The line the run starts on (None for an empty run)."""
        return self.lines[0][0] if self.lines else None

    @property
    def end_line(self):
        """The line the run ends on (None for an empty run)."""
        return self.lines[-1][0] if self.lines else None


class Component(object):
    """A component tag and what it holds. ``line`` is the line its opening
    tag starts on, ``tag_end_line`` the line that tag ends on, ``end_line``
    the line of its closing tag (of the tag itself when it is self-closing,
    None when it is never closed) and ``close_line`` the line of its closing
    tag (None when self-closing or never closed). ``attrs`` maps an
    attribute name to its ``Attr`` (the last one wins on a repeated name),
    ``attr_list`` holds every attribute in source order."""

    def __init__(self, name, attr_list, line, tag_end_line, self_closing, parent):
        self.name = name
        self.attr_list = attr_list
        self.attrs = {}
        for attr in attr_list:
            self.attrs[attr.name] = attr
        self.line = line
        self.tag_end_line = tag_end_line
        self.end_line = tag_end_line if self_closing else None
        self.close_line = None
        self.self_closing = self_closing
        self.children = []
        self.parent = parent

    def value(self, name, default=None):
        """The value of attribute ``name`` when it exists and is ``ok``,
        else ``default``."""
        attr = self.attrs.get(name)
        if attr is None or not attr.ok:
            return default
        return attr.value

    def __repr__(self):
        return "Component(%r, line=%r, end_line=%r)" % (
            self.name,
            self.line,
            self.end_line,
        )


class MdxDoc(object):
    """The parsed page. ``lines`` is the text split on newlines (one
    trailing empty string dropped); ``frontmatter`` is a list of
    ``(key, raw, value, line, quoted)`` entries, or None when line 1 is not
    the frontmatter rule; ``frontmatter_end`` is the last line of the
    frontmatter (0 when there is none); ``nodes`` are the top-level
    ``Component`` and ``MarkdownRun`` objects in order; ``components`` every
    component, depth first, in order; ``runs`` every markdown run in
    document order; ``problems`` the ``Problem`` records, ordered by line."""

    def __init__(self, lines):
        self.lines = lines
        self.frontmatter = None
        self.frontmatter_end = 0
        self.nodes = []
        self.components = []
        self.runs = []
        self.problems = []


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

_KEY_VALUE_RE = re.compile(r"^([^\s:#][^:]*?)\s*:\s*(.*?)\s*$")
_NAME_RE = re.compile(r"[A-Z][A-Za-z0-9_]*")
_ATTR_NAME_RE = re.compile(
    r"[A-Za-z_$][A-Za-z0-9_$-]*(?::[A-Za-z_$][A-Za-z0-9_$-]*)?"
)
_CLOSE_TAG_RE = re.compile(r"</([A-Z][A-Za-z0-9_]*)\s*>")
_FENCE_OPEN_RE = re.compile(r"^(`{3,})\s*([A-Za-z0-9_+\-]*)\s*$")
_FENCE_CLOSE_RE = re.compile(r"^(`{3,})\s*$")
_BRACE_SPECIAL_RE = re.compile(r"[{}\"'`]")
_DQ_STRING_RE = re.compile(r'[\\"\n]')
_SQ_STRING_RE = re.compile(r"[\\'\n]")
_DQ_SKIP_RE = re.compile(r'[\\"]')
_SQ_SKIP_RE = re.compile(r"[\\']")
_TEMPLATE_RE = re.compile(r"\\|`|\$\{")
_IDENT_RE = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_NUMBER_RE = re.compile(r"-?(?:0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?")
_KEYWORD_RE = re.compile(r"true|false|null")
_HEX_RE = re.compile(r"[0-9A-Fa-f]+")

# Display cap for the text a problem quotes; it bounds the size of a
# Problem's detail on a pathological line and gates nothing.
_DETAIL_CAP = 80

_KEYWORDS = {"true": True, "false": False, "null": None}


# ---------------------------------------------------------------------------
# The JS-literal reader
# ---------------------------------------------------------------------------


class _Bad(Exception):
    def __init__(self, kind, detail, offset):
        Exception.__init__(self, detail)
        self.kind = kind
        self.detail = detail
        self.offset = offset


def _decode_escapes(body, offset):
    """The value of the text between the quotes of a JS string or template
    literal: the JS escapes, an unknown escape standing for its own
    character."""
    if "\\" not in body:
        return body
    out = []
    i = 0
    n = len(body)
    simple = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v"}

    def add_unit(code):
        # JS strings are UTF-16: a low surrogate right after a high one is
        # the two halves of one code point; a lone surrogate stays as it is.
        if 0xDC00 <= code <= 0xDFFF and out and "\ud800" <= out[-1] <= "\udbff":
            high = ord(out[-1])
            out[-1] = chr(0x10000 + ((high - 0xD800) << 10) + (code - 0xDC00))
        else:
            out.append(chr(code))

    while i < n:
        ch = body[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        i += 1
        if i >= n:
            raise _Bad("not-a-literal", "string ends in a backslash", offset)
        esc = body[i]
        if esc in simple:
            out.append(simple[esc])
            i += 1
        elif esc == "0" and not (i + 1 < n and body[i + 1].isdigit()):
            out.append("\0")
            i += 1
        elif esc == "x":
            digits = body[i + 1 : i + 3]
            if len(digits) != 2 or not _HEX_RE.fullmatch(digits):
                raise _Bad("not-a-literal", "bad \\x escape in a string", offset)
            add_unit(int(digits, 16))
            i += 3
        elif esc == "u":
            if body[i + 1 : i + 2] == "{":
                close = body.find("}", i + 2)
                digits = body[i + 2 : close] if close > 0 else ""
                if not digits or not _HEX_RE.fullmatch(digits) or int(digits, 16) > 0x10FFFF:
                    raise _Bad("not-a-literal", "bad \\u{...} escape in a string", offset)
                add_unit(int(digits, 16))
                i = close + 1
            else:
                digits = body[i + 1 : i + 5]
                if len(digits) != 4 or not _HEX_RE.fullmatch(digits):
                    raise _Bad("not-a-literal", "bad \\u escape in a string", offset)
                add_unit(int(digits, 16))
                i += 5
        elif esc == "\n":
            i += 1  # a line continuation
        else:
            out.append(esc)
            i += 1
    return "".join(out)


class _Literal(object):
    """Reads the text of a braced expression as a JS literal: JSON, plus
    unquoted identifier keys, trailing commas in arrays and objects,
    single-quoted strings and template literals without ``${``. Anything
    else raises ``_Bad``."""

    def __init__(self, text, pos, end, line_of):
        self.t = text
        self.p = pos
        self.end = end
        self.line_of = line_of
        self.item_lines = []

    def _ws(self):
        t = self.t
        while self.p < self.end and t[self.p].isspace():
            self.p += 1

    def read_all(self):
        """Returns ``(value, ok, bad)``; ``bad`` is a ``_Bad`` when not ok."""
        self.item_lines = []
        try:
            self._ws()
            if self.p >= self.end:
                raise _Bad("not-a-literal", "empty expression", self.p)
            value = self._value(True)
            self._ws()
            if self.p < self.end:
                raise _Bad(
                    "not-a-literal",
                    "unexpected text after the value: %s"
                    % self.t[self.p : self.p + 20].split("\n")[0],
                    self.p,
                )
            return value, True, None
        except _Bad as bad:
            self.item_lines = []
            return None, False, bad
        except RecursionError:
            self.item_lines = []
            return None, False, _Bad("not-a-literal", "value nested too deeply", self.p)

    def _value(self, top=False):
        if self.p >= self.end:
            raise _Bad("not-a-literal", "the expression ends early", self.p)
        t = self.t
        ch = t[self.p]
        if ch == "{":
            return self._object()
        if ch == "[":
            return self._array(top)
        if ch == '"' or ch == "'":
            return self._string(ch)
        if ch == "`":
            return self._template()
        m = _NUMBER_RE.match(t, self.p, self.end)
        if m:
            self.p = m.end()
            if m.group(1) or m.group(2):
                return float(m.group(0))
            return int(m.group(0))
        m = _KEYWORD_RE.match(t, self.p, self.end)
        if m:
            self.p = m.end()
            return _KEYWORDS[m.group(0)]
        m = _IDENT_RE.match(t, self.p, self.end)
        found = m.group(0) if m else t[self.p : self.p + 20].split("\n")[0]
        raise _Bad("not-a-literal", "not a literal: %s" % found, self.p)

    def _string(self, quote):
        t = self.t
        start = self.p + 1
        pattern = _DQ_STRING_RE if quote == '"' else _SQ_STRING_RE
        p = start
        while True:
            m = pattern.search(t, p, self.end)
            if m is None:
                raise _Bad("not-a-literal", "unterminated string", self.p)
            found = m.group(0)
            if found == "\n":
                raise _Bad("not-a-literal", "string with a raw newline", self.p)
            if found == "\\":
                p = m.end() + 1
                if p > self.end:
                    raise _Bad("not-a-literal", "unterminated string", self.p)
                continue
            body = t[start : m.start()]
            offset = self.p
            self.p = m.end()
            return _decode_escapes(body, offset)

    def _template(self):
        t = self.t
        start = self.p + 1
        p = start
        while True:
            m = _TEMPLATE_RE.search(t, p, self.end)
            if m is None:
                raise _Bad("not-a-literal", "unterminated template literal", self.p)
            found = m.group(0)
            if found == "\\":
                p = m.end() + 1
                if p > self.end:
                    raise _Bad("not-a-literal", "unterminated template literal", self.p)
                continue
            if found == "${":
                raise _Bad(
                    "template-substitution",
                    "a template literal holding ${...}",
                    m.start(),
                )
            body = t[start : m.start()]
            offset = self.p
            self.p = m.end()
            return _decode_escapes(body, offset)

    def _key(self):
        t = self.t
        ch = t[self.p]
        if ch == '"' or ch == "'":
            return self._string(ch)
        m = _IDENT_RE.match(t, self.p, self.end)
        if not m:
            raise _Bad(
                "not-a-literal",
                "an object key that is not a name or a string: %s"
                % t[self.p : self.p + 20].split("\n")[0],
                self.p,
            )
        self.p = m.end()
        return m.group(0)

    def _object(self):
        t = self.t
        self.p += 1
        result = {}
        self._ws()
        while True:
            if self.p >= self.end:
                raise _Bad("not-a-literal", "an object that is never closed", self.p)
            if t[self.p] == "}":
                self.p += 1
                return result
            key = self._key()
            self._ws()
            if self.p >= self.end or t[self.p] != ":":
                raise _Bad("not-a-literal", "an object key without a colon", self.p)
            self.p += 1
            self._ws()
            result[key] = self._value()
            self._ws()
            if self.p >= self.end:
                raise _Bad("not-a-literal", "an object that is never closed", self.p)
            if t[self.p] == ",":
                self.p += 1
                self._ws()
                continue
            if t[self.p] == "}":
                self.p += 1
                return result
            raise _Bad("not-a-literal", "an object member not followed by , or }", self.p)

    def _array(self, top):
        t = self.t
        self.p += 1
        result = []
        self._ws()
        while True:
            if self.p >= self.end:
                raise _Bad("not-a-literal", "an array that is never closed", self.p)
            if t[self.p] == "]":
                self.p += 1
                return result
            if top:
                self.item_lines.append(self.line_of(self.p))
            result.append(self._value())
            self._ws()
            if self.p >= self.end:
                raise _Bad("not-a-literal", "an array that is never closed", self.p)
            if t[self.p] == ",":
                self.p += 1
                self._ws()
                continue
            if t[self.p] == "]":
                self.p += 1
                return result
            raise _Bad("not-a-literal", "an array element not followed by , or ]", self.p)


def _bad_kind(bad, raw):
    """The problem kind of a braced value that did not read as a literal.

    A value that opens with a double quote is a string, so a failure inside it
    (a raw line break, a bad escape) or right after it is not a name or a
    call: it is ``not-a-json-string``, which R356 names as that defect. Every
    other failure keeps the kind the literal reader gave it."""
    if bad.kind == "not-a-literal" and raw.lstrip()[:1] == '"':
        return "not-a-json-string"
    return bad.kind


# ---------------------------------------------------------------------------
# The parser
# ---------------------------------------------------------------------------


class _Tag(object):
    """A complete opening tag found by the scanner, not yet committed."""

    def __init__(self, name, attr_list, problems, end_offset, self_closing):
        self.name = name
        self.attr_list = attr_list
        self.problems = problems
        self.end_offset = end_offset
        self.self_closing = self_closing


class _Parser(object):
    def __init__(self, lines):
        self.lines = lines
        self.text = "\n".join(lines)
        self.starts = []
        offset = 0
        for line in lines:
            self.starts.append(offset)
            offset += len(line) + 1
        self.doc = MdxDoc(lines)
        self.stack = []
        self.run = None
        self.fence = None
        self.fence_body = None

    # -- helpers ----------------------------------------------------------

    def line_of(self, offset):
        return max(1, bisect.bisect_right(self.starts, offset))

    def problem(self, line, kind, detail=""):
        self.doc.problems.append(Problem(line, kind, detail))

    # -- entry ------------------------------------------------------------

    def parse(self):
        i = self._frontmatter()
        n = len(self.lines)
        while i < n:
            i = self._line(i)
        self._finish()
        return self.doc

    # -- frontmatter ------------------------------------------------------

    def _entry(self, number, text):
        m = _KEY_VALUE_RE.match(text)
        if not m:
            return None
        key = m.group(1)
        raw = m.group(2)
        value = raw
        quoted = False
        if raw.startswith('"'):
            try:
                decoded = json.loads(raw)
            except ValueError:
                decoded = None
            if isinstance(decoded, str):
                value = decoded
                quoted = True
        elif raw == "true":
            value = True
        elif raw == "false":
            value = False
        return FrontmatterEntry(key, raw, value, number, quoted)

    def _frontmatter(self):
        lines = self.lines
        doc = self.doc
        if not lines or lines[0].rstrip() != "---":
            return 0
        n = len(lines)
        close = None
        for k in range(1, n):
            if lines[k].rstrip() == "---":
                close = k
                break
        entries = []
        doc.frontmatter = entries
        if close is not None:
            for k in range(1, close):
                if lines[k].strip() == "":
                    continue
                entry = self._entry(k + 1, lines[k])
                if entry is None:
                    self.problem(k + 1, "frontmatter", "not a key: value line")
                else:
                    entries.append(entry)
            doc.frontmatter_end = close + 1
            return close + 1
        self.problem(1, "frontmatter", "the frontmatter has no closing --- line")
        end = 1
        for k in range(1, n):
            if lines[k].strip() == "":
                continue
            entry = self._entry(k + 1, lines[k])
            if entry is None:
                break
            entries.append(entry)
            end = k + 1
        doc.frontmatter_end = end
        return end

    # -- runs and fences --------------------------------------------------

    def _add_line(self, number, text):
        if self.run is None:
            container = self.stack[-1] if self.stack else None
            self.run = MarkdownRun(container)
            if container is not None:
                container.children.append(self.run)
            else:
                self.doc.nodes.append(self.run)
            self.doc.runs.append(self.run)
        self.run.lines.append((number, text))

    def _fence_line(self, number, raw):
        self._add_line(number, raw)
        m = _FENCE_CLOSE_RE.match(raw)
        fence = self.fence
        if m and len(m.group(1)) >= fence.fence_len:
            fence.end_line = number
            fence.text = "".join(t + "\n" for t in self.fence_body)
            self.fence = None
            self.fence_body = None
        else:
            self.fence_body.append(raw)

    def _open_fence(self, number, raw, match):
        self._add_line(number, raw)
        fence = Fence(match.group(2), len(match.group(1)), number, None, "")
        self.run.fences.append(fence)
        self.fence = fence
        self.fence_body = []

    # -- one line ---------------------------------------------------------

    def _line(self, i):
        raw = self.lines[i]
        number = i + 1
        if self.fence is not None:
            self._fence_line(number, raw)
            return i + 1
        m = _FENCE_OPEN_RE.match(raw)
        if m:
            self._open_fence(number, raw, m)
            return i + 1
        stripped = raw.lstrip(" \t")
        col = len(raw) - len(stripped)
        if len(stripped) > 1 and stripped[0] == "<":
            nxt = stripped[1]
            if "A" <= nxt <= "Z":
                tag = self._scan_tag(self.starts[i] + col)
                if tag is not None:
                    return self._commit_tag(tag, number)
            elif nxt == "/":
                close = _CLOSE_TAG_RE.match(raw, col)
                if close:
                    self._close(close.group(1), number)
                    rest = raw[close.end() :]
                    if rest.strip() != "":
                        self._text(number, rest)
                    return i + 1
        self._text(number, raw)
        return i + 1

    def _text(self, number, text):
        self._add_line(number, text)
        self._stray_angles(number, text)

    def _stray_angles(self, number, text):
        """Every ``<`` of a markdown line outside inline code is stray: a
        component tag or its closing tag never reaches this point."""
        n = len(text)
        i = 0
        while i < n:
            ch = text[i]
            if ch == "`":
                j = i
                while j < n and text[j] == "`":
                    j += 1
                width = j - i
                close = self._code_close(text, j, width)
                i = j if close is None else close
                continue
            if ch == "<":
                end = text.find(">", i)
                quoted = text[i:] if end < 0 else text[i : end + 1]
                self.problem(
                    number,
                    "stray-angle",
                    "a < that is not a component tag: %s" % quoted[:_DETAIL_CAP],
                )
            i += 1

    @staticmethod
    def _code_close(text, start, width):
        n = len(text)
        p = start
        while p < n:
            if text[p] == "`":
                q = p
                while q < n and text[q] == "`":
                    q += 1
                if q - p == width:
                    return q
                p = q
            else:
                p += 1
        return None

    # -- tags -------------------------------------------------------------

    def _match_brace(self, start):
        """The offset of the ``}`` that closes the ``{`` at ``start``, or
        None. Braces inside double-quoted, single-quoted and backquoted
        strings do not count; a raw newline inside a quoted string does not
        end it here (the literal reader reports it as a problem)."""
        text = self.text
        n = len(text)
        depth = 0
        p = start
        while True:
            m = _BRACE_SPECIAL_RE.search(text, p)
            if m is None:
                return None
            ch = m.group(0)
            if ch == "{":
                depth += 1
                p = m.end()
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return m.start()
                p = m.end()
            else:
                if ch == '"':
                    pattern = _DQ_SKIP_RE
                elif ch == "'":
                    pattern = _SQ_SKIP_RE
                else:
                    pattern = _TEMPLATE_RE
                p = m.end()
                while True:
                    s = pattern.search(text, p)
                    if s is None:
                        return None
                    found = s.group(0)
                    if found == "\\":
                        p = s.end() + 1
                        if p > n:
                            return None
                        continue
                    if found == "${":
                        p = s.end()
                        continue
                    p = s.end()
                    break

    def _skip_space(self, p):
        text = self.text
        n = len(text)
        while p < n and text[p].isspace():
            p += 1
        return p

    def _scan_tag(self, pos):
        """Scan the opening tag that starts at ``pos`` (a ``<`` followed by
        an uppercase letter). Returns a ``_Tag`` when the tag is complete
        and well-formed, else None."""
        text = self.text
        n = len(text)
        name_match = _NAME_RE.match(text, pos + 1)
        if not name_match:
            return None
        name = name_match.group(0)
        p = name_match.end()
        attrs = []
        problems = []
        while True:
            p = self._skip_space(p)
            if p >= n:
                return None
            ch = text[p]
            if ch == ">":
                return _Tag(name, attrs, problems, p + 1, False)
            if ch == "/":
                if text.startswith("/>", p):
                    return _Tag(name, attrs, problems, p + 2, True)
                return None
            m = _ATTR_NAME_RE.match(text, p)
            if not m:
                return None
            attr_name = m.group(0)
            attr_line = self.line_of(p)
            p = m.end()
            q = self._skip_space(p)
            if q < n and text[q] == "=":
                q = self._skip_space(q + 1)
                if q >= n:
                    return None
                vch = text[q]
                if vch == '"':
                    end = text.find('"', q + 1)
                    if end < 0:
                        return None
                    content = text[q + 1 : end]
                    attrs.append(
                        Attr(attr_name, "string", content, True, attr_line, raw=content)
                    )
                    p = end + 1
                elif vch == "{":
                    end = self._match_brace(q)
                    if end is None:
                        return None
                    attrs.append(self._expression(attr_name, attr_line, q + 1, end, problems))
                    p = end + 1
                else:
                    if vch == "'":
                        end = text.find("'", q + 1)
                        if end < 0:
                            return None
                        r = end + 1
                    else:
                        r = q
                        while (
                            r < n
                            and not text[r].isspace()
                            and text[r] != ">"
                            and not text.startswith("/>", r)
                        ):
                            r += 1
                    garbage = text[q:r]
                    attrs.append(
                        Attr(attr_name, "bad", garbage, False, attr_line, raw=garbage)
                    )
                    problems.append(
                        Problem(
                            attr_line,
                            "bad-attr",
                            "%s=%s is neither a quoted string nor a braced expression"
                            % (attr_name, garbage[:_DETAIL_CAP]),
                        )
                    )
                    p = r
            else:
                attrs.append(Attr(attr_name, "bare", True, True, attr_line))

    def _expression(self, name, line, start, end, problems):
        reader = _Literal(self.text, start, end, self.line_of)
        value, ok, bad = reader.read_all()
        raw = self.text[start:end]
        if not ok:
            problems.append(
                Problem(self.line_of(bad.offset), _bad_kind(bad, raw), bad.detail)
            )
            return Attr(name, "expr", None, False, line, [], raw)
        return Attr(name, "expr", value, True, line, reader.item_lines, raw)

    def _commit_tag(self, tag, number):
        """Record a complete opening tag; returns the index of the next
        line to read."""
        end_index = self.line_of(tag.end_offset - 1) - 1
        end_number = end_index + 1
        parent = self.stack[-1] if self.stack else None
        comp = Component(
            tag.name, tag.attr_list, number, end_number, tag.self_closing, parent
        )
        if parent is not None:
            parent.children.append(comp)
        else:
            self.doc.nodes.append(comp)
        self.doc.components.append(comp)
        self.doc.problems.extend(tag.problems)
        self.run = None
        if not tag.self_closing:
            self.stack.append(comp)
        rest = self.lines[end_index][tag.end_offset - self.starts[end_index] :]
        if rest.strip() != "":
            self._text(end_number, rest)
        return end_index + 1

    def _close(self, name, number):
        self.run = None
        stack = self.stack
        if not stack:
            self.problem(number, "stray-close", "</%s> closes nothing" % name)
            return
        if stack[-1].name != name:
            found = None
            for k in range(len(stack) - 1, -1, -1):
                if stack[k].name == name:
                    found = k
                    break
            if found is None:
                self.problem(
                    number,
                    "mismatched-close",
                    "</%s> where </%s> was expected" % (name, stack[-1].name),
                )
                return
            while len(stack) - 1 > found:
                skipped = stack.pop()
                self.problem(
                    skipped.line,
                    "unclosed-tag",
                    "<%s> has no closing </%s>" % (skipped.name, skipped.name),
                )
        comp = stack.pop()
        comp.end_line = number
        comp.close_line = number

    def _finish(self):
        for comp in reversed(self.stack):
            self.problem(
                comp.line,
                "unclosed-tag",
                "<%s> has no closing </%s>" % (comp.name, comp.name),
            )
        self.stack = []
        self.doc.problems.sort(key=lambda p: p.line)


def parse_mdx(text):
    """Read the text of a ``plan.mdx`` into an ``MdxDoc``. Never raises on
    page content."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    return _Parser(lines).parse()
