"""Is the time right, and can it be to blame? A blamed change must exist, must have been live in time, and must reach what fails.

Being the newest change proves nothing. No path through the code means no blame,
unless the shared database itself is in trouble: a change can slow it down for everybody, and the code doesn't show that.
"""

from typing import NamedTuple

from aisre.changes.reach import CANNOT
from aisre.foundation.forms import Receipt
from aisre.receipts.make import Blamed, Receipts
from aisre.receipts.normal import too_late


class Cleared(NamedTuple):
    why: str


def cleared(desk: Receipts, blamed: Blamed, reach: Receipt | None) -> Cleared | None:
    """Why this change can't be the cause, or None if code can't clear it. reach: the receipt that asked if it can reach what fails."""
    if desk.start and blamed.went_live and too_late(blamed.went_live, desk.start):
        return Cleared(f"Change {blamed.change[:8]} went live at {blamed.went_live:%H:%M:%S}, after the trouble had started at {desk.start.at:%H:%M:%S}")
    if reach and reach.value == CANNOT and not desk.database_in_trouble:
        return Cleared(f"Change {blamed.change[:8]} can't reach what fails: there's no path to it, see R{reach.number}")
    return None
