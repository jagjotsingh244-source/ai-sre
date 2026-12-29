"""Hide personal data: emails and card digits, before anything is saved, sent or shown.

Every pattern has an upper length. Without one, a long row of stars could keep the server busy forever.
"""

import re
from functools import lru_cache
from typing import Any

EMAIL = re.compile(r"""(?:[^\s@<>"'=,;:()\[\]{}/?&|]|(?<=[a-z])'(?=[a-z])){1,64}(?:@|%40)[\w-]+(?:\.[\w-]+)+""", re.I)
# A whole card number, also after a name such as card_ or with dots between its groups.
# Not inside a word, a path or a longer number, such as /cart/4111...
WHOLE = re.compile(
    r"(?<![^\W_])(?<![/.])(?<!\d[_-])"
    r"(?:[2-6]\d{3}(?:[ -]?\d){9,15}|[2-6]\d{3}(?:\.\d{4}){3}|3\d{3}\.\d{6}\.\d{5})(?![\w-])")
# The last four: after stars or x, or after words such as "card ending" or "last 4 digits".
MASKED = re.compile(r"(?:(?:[*•][\s-]?){2,20}|\b(?:[xX][\s-]?){2,20})\d{4}(?!\d)")
LAST_FOUR = re.compile(
    r"\b((?:card|visa|mastercard|amex)(?:'s)?(?:[\s:=#(,.-]|\b(?:ending|ends|number|no|last|four|digits|in|with|is)\b){1,12}"
    r"|\b(?:ending|ends)\s+(?:(?:in|with)\s+)?|last_?\s?(?:4|four)(?:\s+digits)?(?:\s+(?:are|is))?[\s:=]+)\d{4}(?![\d-])", re.I)

FOUR_DIGITS = re.compile(r"\d{4}")


def _is_card(digits: str) -> bool:
    """The check that every real card number passes (Luhn), so other long numbers stay readable."""
    doubled = [int(d) * (1 + i % 2) for i, d in enumerate(reversed(digits))]
    return sum(d - 9 if d > 9 else d for d in doubled) % 10 == 0


def _hide_whole(found: re.Match) -> str:
    return "[card]" if _is_card(re.sub(r"\D", "", found[0])) else found[0]


def _hide_text(value: str) -> str:
    # Most texts hold neither an @ nor four digits in a row, and without them no pattern can fit. That saves half the time of a case
    if "@" in value or "%40" in value:
        value = EMAIL.sub("[email]", value)
    if not FOUR_DIGITS.search(value):
        return value
    value = WHOLE.sub(_hide_whole, value)
    value = MASKED.sub("[card]", value)
    return LAST_FOUR.sub(r"\1[card]", value)


# For the lines of the records, which are read again for each receipt. Never for an alarm: what somebody sends us isn't kept anywhere unhidden
_known_line = lru_cache(maxsize=50_000)(_hide_text)


def hide_row(row: Any) -> Any:
    """The same as hide(), for one line of the records."""
    if isinstance(row, dict):
        return {key: hide_row(inside) for key, inside in row.items()}
    if isinstance(row, list):
        return [hide_row(inside) for inside in row]
    return _known_line(row) if isinstance(row, str) else row


def hide(value: Any, longest: int | None = None) -> Any:
    """Takes a text, or anything made of lists and dicts, and gives it back with the personal data hidden.

    "[card]" is longer than four digits. So whoever has a limit passes it on, and each text is cut to it afterwards.
    """
    if isinstance(value, dict):
        return {key: hide(inside, longest) for key, inside in value.items()}
    if isinstance(value, list):
        return [hide(inside, longest) for inside in value]
    return _hide_text(value)[:longest] if isinstance(value, str) else value
