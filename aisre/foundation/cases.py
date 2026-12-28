"""One whole case, from its alarm to its receipts. It only puts the boxes in their order."""

import time

from aisre.foundation.forms import Case, State
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.gateway.door import Door, Send, Stop
from aisre.gateway.gemini import gemini
from aisre.gateway.money import may_start, warning
from aisre.intake.clock import freeze
from aisre.intake.records import find_records
from aisre.investigate.first_look import first_look
from aisre.investigate.loop import INVESTIGATED, Investigation
from aisre.receipts.make import Receipts
from aisre.timeline.store import Store

OPENED, AGAIN = "case opened", "started again"


def work_on(case: Case, store: Store, settings: Settings, send: Send | None = None) -> State:
    """A case that was stopped goes on: what's already measured stays, and isn't measured again."""
    began = time.monotonic()
    if no := may_start(store, settings):
        store.add_step(case.number, "stopped", seconds=0, text=no)
        return "stopped"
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

    if told := warning(store, settings):
        store.add_step(case.number, "money", seconds=0, text=told)

    receipts = Receipts(case.alarm, folder, clock.at, clock.live_version, settings, case=case.number, run=runs + 1,
                        first_number=max((receipt.number for receipt in have), default=0) + 1)
    for found in first_look(receipts, already={receipt.question for receipt in have}):
        if found.receipt:
            store.add_measured(found.receipt, found.seconds)
        else:
            store.add_step(case.number, "not checked", found.seconds, text=f"{found.question} Not checked: {found.reason}")

    if any(step.kind == INVESTIGATED for step in store.steps(case.number)):
        store.add_step(case.number, "stopped", seconds=0, text="This case is already investigated. The part that names the cause isn't built yet")
        return "stopped"
    door = Door(case.number, store, settings, send or gemini(settings))
    try:
        Investigation(case, receipts, store, settings, door, began + settings.investigate_seconds).run()
    except Stop as stop:
        store.add_step(case.number, "stopped", seconds=0, text=str(stop))
    # Until step 5 nothing goes on from here. "Can't tell" would claim that somebody weighed the causes.
    return "stopped"
