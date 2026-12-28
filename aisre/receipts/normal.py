"""What's normal, and when it started. Everything else in a case is compared with this.

The numbers only know the minute. So the first new error line gives the second. Without one, the end of that minute counts.
"""

from datetime import datetime
from typing import NamedTuple

from aisre.tools.logs import RARE, own_errors
from aisre.tools.records import MINUTE, Records, minute_of, minutes_between

OVER = 0.02  # a bad minute has more than 2% errors
TIMES = 3  # and more than 3 times the worst normal minute
LOOK_AT = 3  # one odd minute isn't trouble: 2 of these 3 minutes have to be bad


class Share(NamedTuple):
    minute: datetime
    failed: int
    requests: int
    line: int

    @property
    def share(self) -> float:
        return self.failed / self.requests


class Start(NamedTuple):
    service: str
    minute: datetime  # the first bad minute
    at: datetime  # the same, as exact as the records allow
    line: int | None  # the first new error line, if there is one
    text: str | None  # what it says
    normal: tuple[datetime, datetime]  # the minutes before the trouble


def shares(records: Records, service: str) -> list[Share]:
    """The measured minutes of a service. A missing minute isn't in here, because missing isn't zero."""
    return [Share(row.at, int(row.row["errors"]), int(row.row["requests"]), row.line) for row in records.numbers
            if row.row["service"] == service and row.row.get("errors") and row.row.get("requests") not in (None, "", "0")]


def _first_bad(measured: list[Share]) -> datetime | None:
    # ponytail: trouble that grows slowly, less than 3 times a minute, counts as normal here. The AI still sees all numbers
    if not measured:
        return None
    worst = measured[0].share  # the first minute has nothing before it, so it can't be called bad
    for i, one in enumerate(measured[1:], 1):
        limit = max(OVER, TIMES * worst)
        if one.share > limit and sum(later.share > limit for later in measured[i:i + LOOK_AT]) >= 2:
            return one.minute
        worst = max(worst, one.share)
    return None


def _start_of(records: Records, service: str) -> Start | None:
    minute = _first_bad(shares(records, service))
    if minute is None:
        return None
    # The minute right before may already hold some of the trouble, so it isn't called normal.
    normal = records.first, max(minute - 2 * MINUTE, records.first)
    known = own_errors(records, service, *normal)
    # A new error that shows up only a few times could be a stray one. It would make the start look too early,
    # and then the guilty change would look too late.
    new = [lines[0] for text, lines in own_errors(records, service, minute - MINUTE, records.last).items()
           if text not in known and len(lines) > RARE and minute_of(lines[0].at) <= minute]
    if not new:
        return Start(service, minute, minute + MINUTE, None, None, normal)
    first = min(new, key=lambda line: line.at)
    return Start(service, minute, first.at, first.line, first.row["msg"], normal)


def find_start(records: Records, services: list[str]) -> Start | None:
    """Where the trouble showed first, among the services the alarm names. None if no minute stands out."""
    found = [start for service in services if (start := _start_of(records, service))]
    return min(found, key=lambda start: (start.minute, start.at), default=None)


def bad_minutes(records: Records, start: Start) -> list[datetime]:
    """The bad minutes, and the ones without numbers between them or right after: nobody saw it get better. A good minute in between isn't bad."""
    measured = {one.minute: one.share for one in shares(records, start.service)}
    limit = max(OVER, TIMES * max((share for minute, share in measured.items() if start.normal[0] <= minute <= start.normal[1]), default=0))
    last = max((minute for minute, share in measured.items() if minute >= start.minute and share > limit), default=start.minute)
    while last < records.numbers_end and last + MINUTE not in measured:
        last += MINUTE
    return [minute for minute in minutes_between(start.minute, last) if minute == start.minute or minute not in measured or measured[minute] > limit]


def too_late(went_live: datetime, start: Start) -> bool:
    """A change that went live after the trouble started can't be guilty."""
    return went_live > start.at
