"""Who needs whom in the shop. "Needs" means that it breaks if the other one breaks.

Written by hand, and a test holds it next to the shop's real code: every use there has to stand here, as one of the two.
A machine such as web-2 isn't on the list. So it needs nobody, and nobody needs it.
"""

NEEDS: dict[str, frozenset[str]] = {
    "catalog": frozenset({"postgres"}),
    "cart": frozenset({"postgres"}),
    "auth": frozenset({"postgres"}),
    "notifications": frozenset({"postgres"}),
    "payment": frozenset({"postgres"}),  # it doesn't read the database itself, but without it no checkout gets as far as paying
    "checkout": frozenset({"postgres", "cart", "payment"}),
    "edge": frozenset({"postgres", "catalog", "cart", "checkout", "payment", "auth"}),  # every page goes through it. Emails don't
}

# It uses the other one, but doesn't break with it
ONLY_USES: dict[tuple[str, str], str] = {
    ("checkout", "notifications"): "it only puts the email on a list and goes on",
    ("notifications", "checkout"): "it only reads finished orders from the database",
    ("notifications", "cart"): "it only reads what was in a finished order from the database",
}


def needs(one: str, other: str) -> bool:
    return other in NEEDS.get(one, ())
