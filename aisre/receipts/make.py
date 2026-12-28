"""Make a receipt: the only way to the records. And measure it again.

Every receipt says what was asked, where it looked, the number, what's normal, and the exact lines.
It's measured twice before anyone sees it. If the two differ, there is no receipt.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import cached_property
from pathlib import Path
from typing import Any, Literal, NamedTuple

from aisre.changes.history import list_changes
from aisre.changes.shop import Shop
from aisre.foundation.forms import LONGEST_TEXT, Alarm, Answer, Receipt
from aisre.foundation.privacy import hide
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.receipts.normal import Start, find_start, shares, too_late
from aisre.tools.gaps import find_gaps
from aisre.tools.logs import errors_by_text, group_logs, kind_of, says
from aisre.tools.numbers import read_number
from aisre.tools.records import Records, minute_of, minutes_between, span_text, spans

Again = Literal["same", "different", "gone"]
NO_BEFORE = "Nobody can say what's normal here, because no first bad minute was found"
# Which receipt it is and when it was read. All the rest has to be the same when it's measured again.
NOT_MEASURED = {"number", "case", "run", "question", "asked", "read_at"}


class Found(NamedTuple):
    answer: Answer
    value: float | str | None
    normal: float | str | None
    notes: list[str]


class Receipts:
    """Everything one case may measure. A case gets its own, with its own records and its own clock."""

    def __init__(self, alarm: Alarm, folder: Path, frozen_at: datetime, live_version: str | None, settings: Settings,
                 *, case: int = 1, run: int = 1, first_number: int = 1) -> None:
        self._opened_with = (alarm, folder, frozen_at, live_version, settings)
        self.alarm, self.folder, self.frozen_at, self.case, self.run = alarm, folder, frozen_at, case, run
        self.records = Records(folder, alarm, settings)
        self.shop = Shop(settings.shop_folder, live_version)
        self.services = list(dict.fromkeys(alert.service for alert in alarm.alerts))
        self._next = first_number

    @cached_property
    def start(self) -> Start | None:
        """When the trouble started. None if no minute stands out, or if it can't be measured."""
        try:
            return find_start(self.records, self.services)
        except Exception:  # then the question "When did it start?" says why, and the other ones still get their turn
            return None

    def _ask(self, tool: str, asked: dict[str, Any]) -> dict[str, Any]:
        """Everything that was measured, in the way it gets saved."""
        if tool not in TOOLS:
            raise Refused(f"There's no tool called {tool}. These exist: {', '.join(TOOLS)}")
        times = {name: datetime.fromisoformat(value) for name, value in asked.items() if name in ("start", "end") and value}
        answer, value, normal, notes = TOOLS[tool](self, **asked | times)
        lines = list(dict.fromkeys(row["line"] for row in answer.rows if "line" in row))
        return dict(tool=tool, sources=answer.sources, fields=answer.fields, value=value, normal=normal, file=answer.file,
                    lines=lines, data_from=answer.data_from, data_to=answer.data_to, notes=notes)

    def measure(self, question: str, tool: str, **asked: Any) -> Receipt:
        receipt = Receipt(number=self._next, case=self.case, run=self.run, question=question, asked=asked,
                          read_at=datetime.now(UTC), **self._ask(tool, asked))
        if (again := self.again(receipt)) != "same":
            raise Refused("It was measured twice and gave two different answers, so it was thrown out" if again == "different"
                          else "The second time it couldn't be measured any more, so it was thrown out")
        self._next += 1
        return receipt

    def again(self, receipt: Receipt) -> Again:
        """Asks exactly the same question once more. It opens the files again, so it can't just repeat what it remembers."""
        if receipt.case != self.case:
            raise Refused(f"Receipt {receipt.number} belongs to case {receipt.case}, not to case {self.case}")
        try:
            fresh = Receipts(*self._opened_with, case=self.case)._ask(receipt.tool, receipt.asked)
        except (Refused, OSError, ValueError):
            return "gone"
        return "same" if _measured(receipt.model_copy(update=fresh)) == _measured(receipt) else "different"


def _measured(receipt: Receipt) -> dict:
    """What was measured. A saved receipt has its personal data hidden, so that's done on both sides."""
    return hide(receipt.model_dump(mode="json", exclude=NOT_MEASURED), LONGEST_TEXT)


# The tools. Each one gives what it found and what's normal: the same number before the trouble.

def _hours(span: tuple[datetime, datetime]) -> str:
    return f"{span[0]:%H:%M} to {span[1]:%H:%M}" if span[0].date() == span[1].date() else span_text(*span)


def _headline(answer: Answer, number: str) -> float | str | None:
    """A number of failures alone says little. So it always comes with the number of requests."""
    return answer.notes[0] if number in ("errors", "error_rate") and answer.value is not None else answer.value


def _the_number(desk: Receipts, service: str, number: str, start: datetime | None = None, end: datetime | None = None) -> Found:
    answer = read_number(desk.records, service, number, start, end)
    value = _headline(answer, number)
    answer = answer.model_copy(update={"notes": [note for note in answer.notes if note != value]})  # not twice
    if desk.start is None:
        return Found(answer, value, None, [*answer.notes, NO_BEFORE])
    before = _headline(read_number(desk.records, service, number, *desk.start.normal), number)
    return Found(answer, value, before if before is None else f"{before}, {_hours(desk.start.normal)}", answer.notes)


def _when_it_started(desk: Receipts, services: list[str]) -> Found:
    records = desk.records
    for service in services:
        records.service(service)
    start = find_start(records, services)
    measured = {service: shares(records, service) for service in services}
    where = dict(file="metrics.csv", sources=services, fields=["errors", "requests"])
    ask = lambda rows, notes: records.answer("find_start", "first bad minute", records.first, records.numbers_end, rows=rows, notes=notes, **where)
    silent = [service for service, minutes in measured.items() if not minutes]
    notes = [f"No numbers are recorded for {', '.join(silent)}"] if silent else []
    if start is None:
        highest = max((one.share for minutes in measured.values() for one in minutes), default=None)
        if highest is not None:
            notes.insert(0, f"No minute stands out. The highest was {highest:.1%}".replace(".0%", "%") + " failed requests in one minute")
        return Found(ask([], notes), None if highest is None else "No bad minute", None, notes)

    bad = next(one for one in measured[start.service] if one.minute == start.minute)
    found = [f"At {start.minute:%H:%M}, {bad.failed:,} of {bad.requests:,} {start.service} requests failed"]
    if start.line:
        found.append(f"The first new error line gives the second. It's logs.jsonl:{start.line}: {start.text}")
    else:
        found.append(f"No new error line is there, so the end of the minute {start.minute:%H:%M} counts")
    if desk.frozen_at < start.minute:
        found.append(f"The first alarm came before this, at {desk.frozen_at:%H:%M}. So something was wrong earlier that shows no failed requests")
    for service in services:
        if service != start.service and measured[service]:
            other = find_start(records, [service])
            found.append(f"{service}: {f'first bad minute {other.minute:%H:%M}' if other else 'no bad minute'}")
    before = read_number(records, start.service, "errors", *start.normal)
    return Found(ask([{"line": bad.line}], found + notes), f"{start.at:%Y-%m-%d %H:%M:%S}",
                 f"{_headline(before, 'errors')}, {_hours(start.normal)}", found + notes)


def _what_errors_say(desk: Receipts, service: str, start: datetime | None = None, end: datetime | None = None) -> Found:
    """All sources, not only those of the alarm."""
    records = desk.records
    answer = group_logs(records, service, start, end)
    errors = errors_by_text(records, answer.data_from, answer.data_to)
    total = sum(len(lines) for lines in errors.values())
    lines_in = {minute_of(line.at) for line in records.logs}
    silent = spans(minute for minute in minutes_between(answer.data_from, answer.data_to) if minute not in lines_in)
    lost = [f"No log line at all from {', '.join(span_text(*span) for span in silent)}, so errors may be missing"] if silent else []
    if not errors:
        answer = answer.model_copy(update={"rows": []})
        return Found(answer, "No error line", None, [*lost, f"Looked in every log source: {', '.join(answer.sources)}", *answer.notes])
    text, lines = next(iter(errors.items()))
    value = f"{len(lines):,} of {total:,} errors say the same: {says(lines[0])}" if len(lines) > 1 else f"{total:,} error{'' if total == 1 else 's, all different. The first'}: {says(lines[0])}"
    # The lines it counted, and then the first one of every other kind
    others = [kind[0] for kind in errors.values()][1:records.most // 2]
    answer = answer.model_copy(update={"rows": [{"line": line.line} for line in [*lines[:records.most - len(others)], *others]]})
    rare = [f"{len(others):,} time{'' if len(others) == 1 else 's'}: {others[0].row['service']} said, at {others[0].at:%H:%M:%S}, logs.jsonl:{others[0].line}: {says(others[0])}"
            for others in list(errors.values())[1:records.most]]
    notes = [*lost, *rare, *answer.notes]
    if desk.start is None:
        return Found(answer, value, None, [*notes, NO_BEFORE])
    before = len(errors_by_text(records, *desk.start.normal).get(kind_of(text), []))
    return Found(answer, value, f"{before:,} errors say this, {_hours(desk.start.normal)}", notes)


def _apart(gap: timedelta) -> str:
    seconds = int(abs(gap).total_seconds())
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
        if seconds >= 2 * size or size == 1:
            count = seconds // size
            return f"{count} {name}{'' if count == 1 else 's'}"
    return ""


def _what_changed(desk: Receipts) -> Found:
    answer = list_changes(desk.folder, desk.frozen_at, desk.shop)
    since, what = (desk.start.at, "it started") if desk.start else (desk.frozen_at, "the alarm")
    early, notes = [], []
    for version in answer.rows:
        went = datetime.fromisoformat(version["went_live"])
        late = desk.start is not None and too_late(went, desk.start)
        if not late:
            early.append(went)
        notes.append(f"Version {version['version'][:8]} went live at {went:%Y-%m-%d %H:%M:%S}, {_apart(since - went)} {'after' if late else 'before'} {what}"
                     + (". That's too late to be the cause" if late else ""))
        notes += [f"In it, change {one['change'][:8]} by {one['author']}: {one['data'].partition(chr(10))[0]}" for one in version["changes"]]
        notes += [f"{one['setting']}: {one['from']} to {one['to']}" for one in version["settings"]]
    if early:
        value = f"{'1 new version,' if len(early) == 1 else f'{len(early)} new versions, the last'} at {max(early):%Y-%m-%d %H:%M:%S}"
    else:
        value = "No new version"
    return Found(answer, value, None, notes + answer.notes)


def _what_is_missing(desk: Receipts, service: str, start: datetime | None = None, end: datetime | None = None) -> Found:
    answer = find_gaps(desk.records, service, start, end)
    notes = [f"{row['minutes']}: {row['what']}" if "minutes" in row else f"logs.jsonl:{row['line']}, {row['source']}: {row['data']}" for row in answer.rows]
    notes.append(f"Looked at {span_text(answer.data_from, answer.data_to)}")
    return Found(answer, answer.notes[0] if answer.value is not None else None, "No minute is missing", notes + answer.notes[1:])


TOOLS: dict[str, Callable[..., Found]] = {
    "find_start": _when_it_started, "read_number": _the_number, "group_logs": _what_errors_say,
    "list_changes": _what_changed, "find_gaps": _what_is_missing,
}
