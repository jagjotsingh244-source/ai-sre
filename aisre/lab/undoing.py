"""Undoing a fix is a new fix: another number, another fingerprint and two new yeses. Nothing is carried out here.

It isn't tried on a copy again. The copy already showed both sides when the fix was tried, so they stand here the other way round.
"""

import tempfile
from datetime import UTC, datetime
from pathlib import Path

from aisre.approvals.rules import ENDED, fix_number
from aisre.foundation.forms import Fix, Tried
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.lab.fingerprint import fingerprint
from aisre.lab.undo import Workshop
from aisre.timeline.store import Store


def undo(store: Store, settings: Settings, case: int) -> None:
    """A person asked for it. Now they see exactly what it would change, and can say yes twice."""
    decisions, fixes = store.decisions(case), store.fixes(case)
    done = next((one for one in reversed(decisions) if one.what in ENDED), None)
    if done is None:
        raise Refused("No change was made in this case, so there's nothing to undo")
    if done.fix not in {one.fix for one in store.recoveries(case)}:
        raise Refused("The good minutes are still being counted. Wait for the answer first")
    numbered = [(fix_number(case, place, one.fix), one.fix) for place, one in enumerate(fixes, 1) if one.fix]
    last, newest = numbered[-1]
    if last != done.fix and not any(one.fix == last and one.what == "no" for one in decisions):
        raise Refused("There's a new fix already. Look at it first")
    made = next(fix for number, fix in numbered if number == done.fix)
    store.add_fix(case, Tried(fix=_other_way_round(made, done.fix, done.version or "", settings), not_offered=[], at=datetime.now(UTC), seconds=0))


def _other_way_round(made: Fix, number: str, live: str, settings: Settings) -> Fix:
    if settings.practice_shop is None:
        raise Refused("Repairs only run on the owner's Mac")
    with tempfile.TemporaryDirectory(prefix="aisre-undo-") as own:
        work = Workshop(settings.practice_shop, Path(own) / "history")
        files = work.fixed(live, "undo the fix", made.for_version)
        diff = work.diff(live, files)
    return Fix(kind="undo the fix", undoes=number, target=made.for_version, diff=diff, for_version=live, result=files, shop=made.shop, goes_back=[],
               how_to_undo=f"Go to version {live[:8]} again. That's a new fix, and it needs two new yeses.", before=made.after, after=made.before, rush=made.rush,
               fingerprint=fingerprint("undo the fix", diff, live, made.shop, made.after, made.before, number))
