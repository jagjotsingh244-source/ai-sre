"""Finished cases to learn from: the saved real ones, and the two of our own practice shop."""

import json
from pathlib import Path

from aisre.foundation.forms import Case, Cause, Receipt, Report
from aisre.timeline.saved import Saved


class Shelf:
    """One finished case, as the Store would give it."""

    def __init__(self, body):
        self._body = body

    def case(self, number=None):
        return Case.model_validate(self._body["case"])

    def receipts(self, number=None):
        return [Receipt.model_validate(one) for one in self._body["receipts"]]

    def causes(self, number=None):
        return [Cause.model_validate(one) for one in self._body["causes"]]

    def reports(self, number=None):
        return [Report.model_validate(one) for one in self._body["reports"]]


def finished(name):
    if name == "INC-901":  # case 3 of the live link, on 29 December 2026
        return Shelf(json.loads(Path(__file__).with_name("inc_901.json").read_text()))
    return Shelf(json.loads(Saved().file(name).read_text()))


def put(store, name, state=None):
    """The same finished case, in the database. Gives its number there."""
    shelf = finished(name)
    case, _ = store.add_case(shelf.case().alarm)
    for receipt in shelf.receipts():
        store.add_receipt(receipt.model_copy(update={"case": case.number}))
    store.finish(case.number, shelf.causes(), shelf.reports()[-1], state or shelf.case().state)
    return case.number
