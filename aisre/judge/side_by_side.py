"""Put it side by side: for each change what it touched, next to what the errors are about. Written by code, for the judge and for the reader."""

from collections.abc import Callable

from aisre.foundation.forms import NextTo, Receipt
from aisre.foundation.refused import Refused
from aisre.receipts.make import Receipts

MOST = 6  # ponytail: the newest changes and the blamed ones. With more, each one costs a second and nobody reads the list
ERRORS = "What do the errors say?"

Ask = Callable[..., Receipt | None]


def side_by_side(desk: Receipts, receipts: list[Receipt], ask: Ask, named: list[str] = []) -> list[NextTo]:  # noqa: B006 - it's never changed
    """ask: measures something, or gives the receipt that already did. named: the changes an answer names. They come first."""
    errors = next((one for one in receipts if one.question == ERRORS), None)
    rows = []
    for change in list(dict.fromkeys([*named, *desk.changes()]))[:MOST]:
        try:
            full = desk.shop.version(change)
            author, why = desk.shop.about(full)
        except Refused:  # the checks say why a change can't be opened
            continue
        reach = ask(f"Can change {full[:8]} reach what fails?", "can_reach", change=full)
        if reach is None or full in {row.change for row in rows}:
            continue
        touched = next((note for note in reach.notes if note.startswith(("It touched", "What it touched"))), "Nobody could read what it touched")
        rows.append(NextTo(change=full, author=author, what=why.partition("\n")[0] or "It has no description", touched=touched,
                           errors=str(errors.value) if errors and errors.value else "Nobody could read what the errors say", way=str(reach.value),
                           receipts=[reach.number, *([errors.number] if errors else [])]))
    return rows
