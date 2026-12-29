"""Which yeses count right now. The page asks this, and right before acting the Dispatcher asks it again.

Every yes, every no and everything that was done stands in one list in the database, in its order, and can only be added.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import NamedTuple

from aisre.foundation.forms import Decision, Fix
from aisre.foundation.refused import Refused

ENDED = ("done", "was done already")
GOING_ON = ("second yes", "sent", "unknown")


class Standing(NamedTuple):
    first: Decision | None
    second: Decision | None
    why: str  # why it isn't two yeses. Empty if it is


def fix_number(case: int, place: int, fix: Fix) -> str:
    """Every fix has one number, and no other fix ever gets it."""
    return f"{case}-{place}-{fix.fingerprint[:8]}"


def standing(decisions: Iterable[Decision], number: str, fingerprint: str, now: datetime) -> Standing:
    """A yes counts for this number and this fingerprint only, and until its time is up. A no or a refusal cancels both."""
    first = second = None
    why = "It has no first yes"
    for one in decisions:
        if one.fix != number or one.fingerprint != fingerprint:
            why = "The fix changed, so the yeses for the old one don't count any more"
        elif one.what in ("no", "refused"):
            first = second = None
            why = "You said no to this fix" if one.what == "no" else "It was refused, and that cancelled both yeses"
        elif one.what == "first yes":
            first, second, why = one, None, "It has no second yes"
        elif one.what == "second yes" and first:
            second, why = one, ""
    if first and not first.at <= now < first.until:
        return Standing(None, None, "The first yes ran out. It lasts 30 minutes")
    if second and not second.at <= now < second.until:
        return Standing(first, None, "The second yes ran out. It lasts 30 minutes")
    return Standing(first, second, why)


def must_be_tested(fix: Fix, decisions: Iterable[Decision] = ()) -> None:
    """Undoing a fix brings the old failure back, so it can't pass a test. It's allowed only for a change that was really made, back to exactly where it came from."""
    if fix.kind == "undo the fix" or fix.undoes:
        made = [one for one in decisions if one.fix == fix.undoes and one.target == fix.shop]
        if not (fix.kind == "undo the fix" and any(one.what in ENDED and one.version == fix.for_version for one in made) and any(one.what == "second yes" and one.version == fix.target for one in made)):
            raise Refused("No change with this number was made, so there's nothing to undo")
        return
    if not fix.before.failed:
        raise Refused("Without this fix the copy never failed, so nobody knows whether it helps")
    if fix.after.failed or not fix.after.tests or not fix.after.tests_passed:
        raise Refused("This fix didn't work on the copy")
