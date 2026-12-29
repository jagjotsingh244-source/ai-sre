"""Is the time right, and can it be to blame? A blamed change must exist, must have been live in time, and must reach what fails.

Being the newest change proves nothing. No path through the code means no blame,
unless the shared database itself is in trouble: a change can slow it down for everybody, and the code doesn't show that.
If nobody can say when the trouble began, or if the code can't be followed, the check couldn't be done. That's not a yes.
"""

from datetime import UTC
from typing import NamedTuple

from aisre.changes.reach import CAN, CANNOT
from aisre.foundation.forms import CheckResult, Receipt
from aisre.receipts.make import Blamed, Receipts
from aisre.receipts.normal import too_late

LIVE, REACHES = "Was the change live before the trouble?", "Can the change reach what fails?"


class Cleared(NamedTuple):
    why: str


def in_time(desk: Receipts, blamed: Blamed) -> CheckResult:
    name = blamed.change[:8]
    if blamed.went_live is None:
        return CheckResult(name=LIVE, ending="passed", why=f"Change {name} was already live when these records begin")
    if desk.start and too_late(blamed.went_live, desk.start):
        return CheckResult(name=LIVE, ending="failed", why=f"Change {name} went live at {blamed.went_live:%H:%M:%S}, after the trouble had started at {desk.start.at:%H:%M:%S}")
    first = min(alert.started_at for alert in desk.alarm.alerts).astimezone(UTC)
    if desk.start is None and blamed.went_live > first:
        return CheckResult(name=LIVE, ending="couldn't be done", why=f"No minute stands out as the start, and change {name} went live after the first alarm had started at {first:%H:%M}")
    return CheckResult(name=LIVE, ending="passed", why=f"Change {name} went live at {blamed.went_live:%Y-%m-%d %H:%M:%S}, before it")


def reaches(desk: Receipts, blamed: Blamed, reach: Receipt | None) -> CheckResult:
    """reach: the receipt that asked if it can reach what fails."""
    name = blamed.change[:8]
    if reach is None:
        return CheckResult(name=REACHES, ending="couldn't be done", why=f"Nobody could measure if change {name} can reach what fails")
    if reach.value == CAN:
        return CheckResult(name=REACHES, ending="passed", why=f"There's a way through the code, see R{reach.number}")
    if reach.value == CANNOT and not desk.database_in_trouble:
        return CheckResult(name=REACHES, ending="failed", why=f"Change {name} can't reach what fails: there's no path to it, see R{reach.number}")
    if reach.value == CANNOT:
        return CheckResult(name=REACHES, ending="couldn't be done", why=f"There's no path from change {name}, but the shared database is in trouble, and the code doesn't show who slowed it down, see R{reach.number}")
    return CheckResult(name=REACHES, ending="couldn't be done", why=f"The code of change {name} can't be followed, see R{reach.number}")


def cleared(desk: Receipts, blamed: Blamed, reach: Receipt | None) -> Cleared | None:
    """Why this change can't be the cause, or None if code can't clear it."""
    return next((Cleared(one.why) for one in (in_time(desk, blamed), reaches(desk, blamed, reach)) if one.ending == "failed"), None)
