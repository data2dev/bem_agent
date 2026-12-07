"""Check that every number in an agent answer comes from a tool result.

The system prompt tells the model to quote numbers, never compute them. This is the
check in code: each number in the final answer must match a number in the tool
results or the question (at the answer's precision), or it is reported as unverified.

Limit: a number is matched against every number in the results, not against the
quantity it is attached to, so a wrong number that happens to equal another value
(e.g. "3 tons" when a 3.1% difference exists) passes. It catches invented or computed
numbers, not misplaced ones.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

# A number not glued to letters, digits, underscores or dots on its left, so
# "m2", "run_3f9a" and the "5" in "1.5" are not read as standalone numbers.
_NUMBER = re.compile(r"(?<![\w.])[-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")

# Small whole numbers ("3-story", "2 systems", list items) are only checked when a
# unit or a percent sign follows, since then they are results, not counts.
_SMALL_INT_MAX = 10
_RESULT_SUFFIX = re.compile(r"\s?(%|percent|t\b|tons?\b|kw\b|kbtu|w/m|kwh)", re.IGNORECASE)

FT2_TO_M2 = 0.09290304


def _value(token: str) -> float:
    return float(token.replace(",", "").replace("−", "-"))


def _decimals(token: str) -> int:
    return len(token.split(".")[1]) if "." in token else 0


def numbers_in(text: str) -> list[float]:
    return [_value(m.group()) for m in _NUMBER.finditer(text)]


def unverified_numbers(answer: str, sources: Iterable[str]) -> list[str]:
    """Numbers in ``answer`` that no source contains, as written in the answer.

    A number matches when a source number rounds to it at the answer's precision
    (165.53 matches "165.5", -4.04 matches "4%"); signs are ignored because answers
    say "4% smaller" for -4%. Numbers in the question also count, with ft2 <-> m2
    conversions, since the model is allowed to convert the user's inputs.
    """
    known: set[float] = set()
    for text in sources:
        for v in numbers_in(text):
            known.add(abs(v))
    flagged: list[str] = []
    for m in _NUMBER.finditer(answer):
        token = m.group()
        value = abs(_value(token))
        small = value <= _SMALL_INT_MAX and "." not in token
        if small and not _RESULT_SUFFIX.match(answer, m.end()):
            continue
        if 1900 <= value <= 2100 and "." not in token:  # years
            continue
        d = _decimals(token)
        tol = 0.5 * 10**-d + 1e-9
        if not any(abs(k - value) <= tol for k in known) and token not in flagged:
            flagged.append(token)
    return flagged


def question_sources(question: str) -> list[str]:
    """The question itself plus ft2 <-> m2 conversions of its numbers."""
    extra = []
    for v in numbers_in(question):
        extra += [f"{v * FT2_TO_M2:.3f}", f"{v / FT2_TO_M2:.3f}"]
    return [question, " ".join(extra)]


def unverified_note(flagged: list[str]) -> str:
    return (
        "[number check: not found in any tool result, so treat as unverified: "
        + ", ".join(flagged)
        + "]"
    )
