"""Put it side by side: for each change what it touched, next to what the errors are about. Written by code, for the judge and for the reader."""

from collections.abc import Callable

from aisre.changes.reach import CANNOT, UNSURE
from aisre.foundation.forms import NextTo, Receipt
from aisre.foundation.refused import Refused
from aisre.receipts.make import Receipts

MOST = 6  # ponytail: the newest changes and the blamed ones. With more, each one costs a second and nobody reads the list
ERRORS = "What do the errors say?"

Ask = Callable[..., Receipt | None]


def side_by_side(desk: Receipts, receipts: list[Receipt], ask: Ask, named: list[str] = []) -> list[NextTo]:  # noqa: B006 - it's never changed
    """ask: measures something, or gives the receipt that already did. named: the changes an answer names. They come first."""
    errors = next((one for one in receipts if one.question == ERRORS), None)
    rows, changes = [], []
    for change in [*named, *desk.changes()]:
        try:
            changes.append(desk.shop.version(change))
        except Refused:  # the checks say why a change can't be opened
            continue
    for full in list(dict.fromkeys(changes))[:MOST]:
        author, why = desk.shop.about(full)
        reach = ask(f"Can change {full[:8]} reach what fails?", "can_reach", change=full)
        touched = next((note for note in (reach.notes if reach else []) if note.startswith(("It touched", "What it touched"))), "Nobody could read what it touched")
        rows.append(NextTo(change=full, author=author, what=why.partition("\n")[0] or "It has no description", touched=touched,
                           errors=str(errors.value) if errors and errors.value else "Nobody could read what the errors say", way=UNSURE if reach is None or (reach.value == CANNOT and desk.database_in_trouble) else str(reach.value),
                           receipts=[reach.number, *([errors.number] if errors else [])] if reach else []))
    return rows


def left_out(desk: Receipts, rows: list[NextTo]) -> list[str]:
    """One sentence for the changes that aren't in the list, so nobody thinks they were looked at."""
    left = [change[:8] for change in desk.changes() if change not in {row.change for row in rows}]
    return [f"{len(left)} more change{'s' * (len(left) != 1)} went live before the alarm, and nobody looked at {'them' if len(left) != 1 else 'it'}: {', '.join(left)}"] if left else []
