"""The shape of a decision comment, for the tests that guard it.

A comment or docstring that records a decision names who decided and when, with no issue key, decision number or
session-internal id: the head is ``DECISION (the owner, 2026-10-20`` or ``DECISION (Claude, 2026-10-21``, optionally with a plain-words
qualifier between the two (``DECISION (Claude, while the owner was away, 2026-10-21``). A time, a topic after a semicolon and
a quote may follow in the same parentheses, and a colon closes them: ``DECISION (the owner, 2026-10-20; quiet time): ...``.

The leading underscore keeps this module out of host discovery and out of pytest collection.
"""

from __future__ import annotations

import re

# The head of a decision comment: who decided, then the date.
DECISION_HEAD = re.compile(r"DECISION \((?:the owner|Claude)(?:, [^,;()]+)?, \d{4}-\d{2}-\d{2}\b")

# The same as a line comment: the head after a hash sign, at the start of the line or after code.
DECISION_LINE = re.compile(r"# " + DECISION_HEAD.pattern)
