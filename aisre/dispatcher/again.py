"""Check it all again, right before acting: the fix, its fingerprint, both yeses, the time and the shop's version. Any one of them wrong is a no."""

import tempfile
from datetime import datetime
from pathlib import Path

from aisre.approvals.approvals import Open
from aisre.approvals.rules import must_be_tested, standing
from aisre.foundation.forms import LONGEST_TEXT, Fix
from aisre.foundation.privacy import hide
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.lab.fingerprint import fingerprint
from aisre.lab.undo import Workshop


def check_again(found: Open, live: str, settings: Settings, now: datetime) -> None:
    """live: what the shop says it runs, asked a moment ago."""
    fix = found.fix
    if fix.shop != settings.name_of_practice_shop:
        raise Refused("This fix is for another shop")
    must_be_tested(fix, found.decisions)
    yeses = standing(found.decisions, found.number, fix.fingerprint, now)
    if not (yeses.first and yeses.second):
        raise Refused(yeses.why)
    if not live == fix.for_version == yeses.second.version:
        raise Refused(f"The shop runs version {live[:8]}, and the two yeses were for {fix.for_version[:8]}")
    _made_again(fix, settings.practice_shop)


def _made_again(fix: Fix, shop: Path) -> None:
    """git puts the fix together once more, in a copy of the history. So nobody has to trust what's written in the database."""
    with tempfile.TemporaryDirectory(prefix="aisre-again-") as own:
        work = Workshop(shop, Path(own) / "history")
        files = work.fixed(fix.for_version, fix.kind, fix.target)
        diff = work.diff(fix.for_version, files)
    if files != fix.result or hide(diff, LONGEST_TEXT).strip() != fix.diff.strip():
        raise Refused("The change that you saw isn't what git makes of this fix now")
    if fingerprint(fix.kind, diff, fix.for_version, fix.shop, fix.before, fix.after, fix.undoes) != fix.fingerprint:
        raise Refused("The fix has another fingerprint now")
