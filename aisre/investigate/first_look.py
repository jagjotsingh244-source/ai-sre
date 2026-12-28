"""Same first look: every case starts with the same five measurements, before any AI picks something."""

import time
from collections.abc import Iterator, Set
from typing import NamedTuple

from aisre.foundation.forms import Receipt
from aisre.foundation.refused import Refused
from aisre.receipts.make import Receipts


class Measured(NamedTuple):
    question: str
    receipt: Receipt | None  # None: not checked
    reason: str | None  # why not
    seconds: float


def _questions(receipts: Receipts) -> list[tuple[str, str, dict]]:
    """Everything starts at the first bad minute. If there's none, all the minutes count."""
    start, records = receipts.start, receipts.records
    service = start.service if start else receipts.services[0]
    trouble = {"service": service, "start": (start.minute if start else records.first).isoformat(), "end": records.numbers_end.isoformat()}
    return [
        ("When did it start?", "find_start", {"services": receipts.services}),
        ("How many requests fail?", "read_number", {**trouble, "number": "errors"}),
        ("What do the errors say?", "group_logs", {**trouble, "end": records.last.isoformat()}),
        ("What changed before it started?", "list_changes", {}),
        ("Is anything missing?", "find_gaps", {**trouble, "start": records.first.isoformat()}),
    ]


def first_look(receipts: Receipts, already: Set[str] = frozenset()) -> Iterator[Measured]:
    """One after the other, so each can be shown as it happens. One that fails is "not checked", and the others go on."""
    for question, tool, asked in _questions(receipts):
        if question in already:
            continue
        began, receipt, reason = time.monotonic(), None, None
        try:
            receipt = receipts.measure(question, tool, **asked)
        except Refused as no:
            reason = str(no)
        except Exception as error:
            reason = type(error).__name__  # only the kind: its text could hold a customer's data
        yield Measured(question, receipt, reason, time.monotonic() - began)
