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


def measure(receipts: Receipts, question: str, tool: str, asked: dict, seconds: float | None = None) -> Measured:
    """A receipt, or the reason why there is none. seconds: what the case has left. No tool gets more than its own limit."""
    limit = receipts.settings.tool_seconds
    began, receipt, reason = time.monotonic(), None, None
    try:
        if limit is None:
            receipt = receipts.measure(question, tool, **asked)
        else:
            receipt = receipts.measure_apart(question, tool, asked, limit if seconds is None else max(1, min(limit, seconds)))
    except Refused as no:
        reason = str(no)
    except Exception as error:
        reason = type(error).__name__  # only the kind: its text could hold a customer's data
    return Measured(question, receipt, reason, time.monotonic() - began)


def _questions(receipts: Receipts) -> list[tuple[str, str, dict]]:
    """Everything starts at the first bad minute. If there's none, all the minutes count."""
    start, records = receipts.start, receipts.records
    service = start.service if start else receipts.services[0]
    try:
        first, last, end = records.first.isoformat(), records.last.isoformat(), records.numbers_end.isoformat()
    except Refused:  # a file is gone. Then each question that needs it says so itself, and the others still get their turn
        first = last = end = None
    trouble = {"service": service, "start": start.minute.isoformat() if start else first, "end": end}
    return [
        ("When did it start?", "find_start", {"services": receipts.services}),
        ("How many requests fail?", "read_number", {**trouble, "number": "errors"}),
        ("What do the errors say?", "group_logs", {**trouble, "end": last}),
        ("What changed before it started?", "list_changes", {}),
        ("Is anything missing?", "find_gaps", {**trouble, "start": first}),
    ]


def first_look(receipts: Receipts, already: Set[str] = frozenset()) -> Iterator[Measured]:
    """One after the other, so each can be shown as it happens. One that fails is "not checked", and the others go on."""
    for question, tool, asked in _questions(receipts):
        if question not in already:
            yield measure(receipts, question, tool, asked)
