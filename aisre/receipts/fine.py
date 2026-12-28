"""Checked and fine. "It's fine" and "there is none" need a receipt that could show it. Without one, it's "not checked".

- "There is none" needs a search that looked in every source.
- "It's fine" needs something that was really measured.
"""

import re
from collections.abc import Iterable

from aisre.foundation.forms import Receipt
from aisre.tools.logs import NOWHERE_ELSE

FINE = re.compile(r"\b(?:fine|healthy|ok|okay|normal|unaffected|as usual|no problems?|nothing wrong|work(?:s|ed) well)\b", re.I)
SAYS_NOTHING_ABOUT_HEALTH = {"find_gaps", "list_changes", "read_change", "list_alarms", "read_guide"}


def why_not(receipt: Receipt) -> str | None:
    """Why this receipt can't show that there is none of something. None: it can."""
    if receipt.value is None:
        return f"R{receipt.number} measured nothing"
    if receipt.tool == "search_logs" and receipt.value == "0 lines" and NOWHERE_ELSE not in receipt.notes:
        return f"R{receipt.number} looked only at the lines of {', '.join(receipt.sources)}"
    return None


def not_checked(text: str, receipts: Iterable[Receipt]) -> str | None:
    """Why a sentence isn't checked, or None if one of its receipts can show it."""
    receipts = list(receipts)
    reasons = [why_not(one) for one in receipts]
    if receipts and all(reasons):
        return " and ".join(reasons)
    if FINE.search(text) and all(why or one.tool in SAYS_NOTHING_ABOUT_HEALTH for one, why in zip(receipts, reasons, strict=True)):
        return f"{' and '.join(f'R{one.number}' for one in receipts)} didn't measure if it's fine"
    return None
