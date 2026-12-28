"""One whole case, from its alarm to its receipts. It only puts the boxes in their order."""

from aisre.foundation.forms import Case, State
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.intake.clock import freeze
from aisre.intake.records import find_records
from aisre.investigate.first_look import first_look
from aisre.receipts.make import Receipts
from aisre.timeline.store import Store

OPENED, AGAIN = "case opened", "started again"


def work_on(case: Case, store: Store, settings: Settings) -> State:
    """A case that was stopped goes on: what's already measured stays, and isn't measured again."""
    runs = sum(step.kind in (OPENED, AGAIN) for step in store.steps(case.number))
    have = store.receipts(case.number)
    try:
        folder = find_records(case.alarm, settings.incidents_folder)
        clock = freeze(case.alarm, folder)
    except Refused as no:
        store.add_step(case.number, "stopped", seconds=0, text=str(no))
        return "stopped"
    store.set_clock(case.number, clock.at, clock.live_version)
    live = f"Version {clock.live_version[:8]} was live then" if clock.live_version else "Nobody wrote down which version was live"
    store.add_step(case.number, AGAIN if runs else OPENED, seconds=0, text=(
        f"Started again. {len(have)} receipts are already there, and it goes on after them" if runs
        else f"Case opened. Clock frozen at {clock.at:%H:%M}. {live}"))

    receipts = Receipts(case.alarm, folder, clock.at, clock.live_version, settings, case=case.number, run=runs + 1,
                        first_number=max((receipt.number for receipt in have), default=0) + 1)
    for found in first_look(receipts, already={receipt.question for receipt in have}):
        if found.receipt:
            store.add_measured(found.receipt, found.seconds)
        else:
            store.add_step(case.number, "not checked", found.seconds, text=f"{found.question} Not checked: {found.reason}")
    # Until step 4 nothing goes on from here. "Can't tell" would claim that somebody weighed the causes.
    store.add_step(case.number, "stopped", seconds=0, text="That's all for now. The AI that looks for the cause isn't built yet")
    return "stopped"
