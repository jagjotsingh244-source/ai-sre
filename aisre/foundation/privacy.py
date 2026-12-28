"""Hide personal data: emails and card digits, before anything is saved, sent or shown.

Every pattern has an upper length. Without one, a long row of stars could keep the server busy forever.
"""

import re
from typing import Any

EMAIL = re.compile(r"""[^\s@<>"'=,;:()\[\]{}/?&|]{1,64}(?:@|%40)[\w-]+(?:\.[\w-]+)+""", re.I)
# A whole card number. Not inside a word, a path or a longer number, such as /cart/4111...
WHOLE = re.compile(r"(?<![\w/.-])[2-6]\d{3}(?:[ -]?\d){9,15}(?![\w-])")
# The last four: after stars or x, or after words such as "card ending".
MASKED = re.compile(r"(?:(?:[*•][\s-]?){2,20}|\b(?:[xX][\s-]?){2,20})\d{4}(?!\d)")
LAST_FOUR = re.compile(
    r"\b((?:card|visa|mastercard|amex)(?:[\s:=#-]|\b(?:ending|ends|number|no|last|four|digits|in|with|is)\b){1,12}"
    r"|(?:ending|ends)\s+(?:in|with)\s+|last_?\s?(?:4|four)[\s:=]+)\d{4}(?![\d-])", re.I)


def _is_card(digits: str) -> bool:
    """The check that every real card number passes (Luhn), so other long numbers stay readable."""
    doubled = [int(d) * (1 + i % 2) for i, d in enumerate(reversed(digits))]
    return sum(d - 9 if d > 9 else d for d in doubled) % 10 == 0


def _hide_whole(found: re.Match) -> str:
    return "[card]" if _is_card(re.sub(r"\D", "", found[0])) else found[0]


def hide(value: Any) -> Any:
    """Takes a text, or anything made of lists and dicts, and gives it back with the personal data hidden."""
    if isinstance(value, dict):
        return {key: hide(inside) for key, inside in value.items()}
    if isinstance(value, list):
        return [hide(inside) for inside in value]
    if not isinstance(value, str):
        return value
    value = EMAIL.sub("[email]", value)
    value = WHOLE.sub(_hide_whole, value)
    value = MASKED.sub("[card]", value)
    return LAST_FOUR.sub(r"\1[card]", value)
