"""Make a receipt: the only way to the records. And measure it again.

Every receipt says what was asked, where it looked, the number, what's normal, and the exact lines.
It's measured twice before anyone sees it. If the two differ, there is no receipt.
"""

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import cached_property
from pathlib import Path
from typing import Any, Literal, NamedTuple

from aisre.changes.history import list_changes, read_change
from aisre.changes.reach import can_reach
from aisre.changes.settings_file import all_settings, changed_settings
from aisre.changes.shop import Shop
from aisre.foundation.forms import LONGEST_TEXT, Alarm, Alert, Answer, Receipt
from aisre.foundation.privacy import hide
from aisre.foundation.records import FILES, Row, read_rows
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.intake.records import code_of
from aisre.receipts.normal import Start, bad_minutes, find_start, shares, too_late
from aisre.run.own_process import in_own_process
from aisre.tools.follow import follow_request, good_one
from aisre.tools.gaps import find_gaps, missing_minutes
from aisre.tools.groups import BY, compare_groups
from aisre.tools.guides import read_guide, readable
from aisre.tools.logs import LEVELS, RARE, errors_by_text, failing_pages, group_logs, kind_of, says, search_logs
from aisre.tools.numbers import COUNTS, NUMBERS, read_number
from aisre.tools.records import MINUTE, Records, minute_of, minutes_between, span_text, spans

__all__ = ["BY", "LEVELS", "NUMBERS", "TOOLS", "Again", "Receipts", "where_it_fails"]  # whoever measures needs no other door to the tools

Again = Literal["same", "different", "gone"]
DATABASE = re.compile(r"\bOperationalError\b|\bdatabase connection\b|\bstatement timeout\b|\bdeadlock\b|\bpostgres\b", re.I)
BUSY = 80  # percent
EARLIER = timedelta(minutes=5)  # an alarm that started this much before the first failed requests is about something else
NO_BEFORE = "Nobody can say what's normal here, because no first bad minute was found"
# Which receipt it is and when it was read. All the rest has to be the same when it's measured again.
NOT_MEASURED = {"number", "case", "run", "question", "asked", "read_at"}


class Found(NamedTuple):
    answer: Answer
    value: float | str | None
    normal: float | str | None
    notes: list[str]


class Blamed(NamedTuple):
    """One change, and what's needed to take it back."""
    change: str
    author: str
    why: str
    files: list[str]
    before: str | None  # the version that was live before it. None: the records don't say when it went live
    others: list[str]  # what else came with the same version
    went_live: datetime | None


class Receipts:
    """Everything one case may measure. A case gets its own, with its own records and its own clock."""

    def __init__(self, alarm: Alarm, folder: Path, frozen_at: datetime, live_version: str | None, settings: Settings,
                 *, case: int = 1, run: int = 1, first_number: int = 1) -> None:
        self._opened_with = (alarm, folder, frozen_at, live_version, settings)
        self.alarm, self.folder, self.frozen_at, self.case, self.run, self.settings = alarm, folder, frozen_at, case, run, settings
        self.records = Records(folder, alarm, settings)
        self.shop = Shop(code_of(alarm, settings), live_version)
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

    def measure_apart(self, question: str, tool: str, asked: dict[str, Any], seconds: float) -> Receipt:
        """In a process of its own, which is stopped after that many seconds."""
        receipt = in_own_process(seconds, _measure_there, self._opened_with, dict(case=self.case, run=self.run, first_number=self._next), question, tool, asked)
        self._next += 1
        return receipt

    def all_again(self, receipts: list[Receipt], seconds: float | None) -> dict[int, Again]:
        """Many receipts in one go. The files are opened again once for all of them. None: right here, without a limit."""
        if seconds is None:
            opened = self.opened_again()
            return {one.number: self.again(one, opened) for one in receipts}
        return in_own_process(seconds, _again_there, self._opened_with, self.case, receipts)

    def measure(self, question: str, tool: str, **asked: Any) -> Receipt:
        receipt = Receipt(number=self._next, case=self.case, run=self.run, question=question, asked=asked,
                          read_at=datetime.now(UTC), **self._ask(tool, asked))
        if (again := self.again(receipt)) != "same":
            raise Refused("It was measured twice and gave two different answers, so it was thrown out" if again == "different"
                          else "The second time it couldn't be measured any more, so it was thrown out")
        self._next += 1
        return receipt

    def opened_again(self) -> "Receipts":
        """The same records, read from their files once more. It remembers nothing that was measured before."""
        return Receipts(*self._opened_with, case=self.case)

    def again(self, receipt: Receipt, fresh: "Receipts | None" = None) -> Again:
        return self.measured_again(receipt, fresh)[0]

    def measured_again(self, receipt: Receipt, opened: "Receipts | None" = None) -> tuple[Again, Receipt | None]:
        """Asks exactly the same question once more. It opens the files again, so it can't just repeat what it remembers.
        opened: files that were just opened again, for whoever measures many receipts in one go."""
        if receipt.case != self.case:
            raise Refused(f"Receipt {receipt.number} belongs to case {receipt.case}, not to case {self.case}")
        try:
            fresh = Receipt(**dict(receipt) | (opened or self.opened_again())._ask(receipt.tool, receipt.asked))  # through the same form, which cuts off spaces
        except (Refused, OSError, ValueError):
            return "gone", None
        return "same" if _measured(fresh) == _measured(receipt) else "different", fresh

    def guides(self) -> list[str]:
        """The team guides this case may read."""
        return readable(self.settings, self.frozen_at)

    def log_lines(self) -> list[Row]:
        """Every log line, with personal data hidden. None if the file is gone: the receipts say so."""
        try:
            return self.records.logs
        except Refused:
            return []

    def lines(self, receipt: Receipt) -> list[dict[str, Any]]:
        """The real lines a receipt points to, with personal data hidden. Lines of code stand in its notes already."""
        if receipt.file not in FILES or not receipt.lines:
            return []
        rows = {row.line: row.row for row in read_rows(self.folder, receipt.file, self.records.until)}
        if not receipt.file.endswith(".csv"):
            return [{"line": line, "text": hide(json.dumps(rows[line], ensure_ascii=False))} for line in receipt.lines if line in rows]
        names = {"line": 1, "text": ",".join(next(iter(rows.values()), {}))}  # without the names, a line of numbers says nothing
        return [names, *({"line": line, "text": ",".join(rows[line].values())} for line in receipt.lines if line in rows)]

    def blamed(self, change: str) -> Blamed:
        """Refused if the live version doesn't hold this change."""
        full = self.shop.version(change)
        author, why = self.shop.about(full)
        version = next((one for one in list_changes(self.folder, self.frozen_at, self.shop).rows if full in {inside["change"] for inside in one["changes"]}), None)
        others = [f"change {one['change'][:8]} by {one['author']}: {one['data'].partition(chr(10))[0]}" for one in version["changes"] if one["change"] != full] if version else []
        return Blamed(full, author, why.partition("\n")[0], self.shop.changed_files(full), version and version["before"], others,
                      datetime.fromisoformat(version["went_live"]) if version else None)

    # What the checks need to know. It's all read from the same records

    def changes(self) -> list[str]:
        """Every change that came with a new version before the alarm, newest version first."""
        return list(dict.fromkeys(one["change"] for version in list_changes(self.folder, self.frozen_at, self.shop).rows for one in version["changes"]))

    def settings_of(self, change: str) -> dict[str, Any]:
        """The settings a change touched, with their new values."""
        return {one["setting"]: one["to"] for one in changed_settings(self.shop, self.shop.version(change))}

    def switches(self) -> dict[str, bool]:
        """Every setting of the live version that can only be on or off."""
        return {name: value for name, value in all_settings(self.shop, self.shop.live).items() if isinstance(value, bool)}

    def errors(self) -> list[str]:
        """What every error line since the start says, with its page."""
        start = self.start.minute if self.start else self.records.trouble
        return [line.row["msg"] for lines in errors_by_text(self.records, start, self.records.last).values() for line in lines]

    @cached_property
    def database_in_trouble(self) -> bool:
        """More than a few stray errors come from the shared database, or it's far busier than before."""
        since = self.start.minute if self.start else self.records.trouble
        busy = [(row.at, float(row.row["cpu_pct"])) for row in self.records.numbers if row.row["service"] == "postgres" and row.row.get("cpu_pct")]
        before = max((much for at, much in busy if at < since), default=0)
        return sum(bool(DATABASE.search(line)) for line in self.errors()) > RARE or any(at >= since and much > max(BUSY, before) for at, much in busy)

    def trouble_of(self, service: str) -> datetime | None:
        """The first bad minute. In a storm, a service whose own alarm started clearly earlier has its own one."""
        if self.start is None:
            return None
        first = min((minute_of(alert.started_at.astimezone(UTC)) for alert in self.alarm.alerts if alert.service == service), default=self.start.minute)
        return max(first, self.records.first) if self.start.minute - first > EARLIER else self.start.minute

    def earlier_trouble(self) -> dict[str, datetime]:
        """The services whose own trouble began clearly before the big one. If there are any, it's a storm of several problems."""
        return {service: trouble for service in self.services if self.start and (trouble := self.trouble_of(service)) != self.start.minute}

    def normal_for(self, service: str) -> tuple[datetime, datetime]:
        """The minutes before its trouble. The one right before may already hold some of it."""
        first, last = self.start.normal
        trouble = self.trouble_of(service)
        return first, last if trouble == self.start.minute else max(trouble - 2 * MINUTE, first)

    def has_numbers(self, service: str) -> bool:
        try:
            return any(row.row["service"] == service for row in self.records.numbers)
        except Refused:  # the file is gone, so nobody can say that it has none
            return True

    def first_sign(self, name: str) -> datetime | None:
        """When a service or a machine first showed trouble: its first alarm, else its first warning or error. None if it never did."""
        lines = [line for line in self.log_lines() if name in (line.row["service"], line.row.get("host"))]
        names = {name, *(line.row["service"] for line in lines)}  # the alarms name postgres, and the fault is on its machine db-1
        alarms = [alert.started_at for alert in self.alarm.alerts if alert.service in names]
        return min(alarms or [line.at for line in lines if line.row["level"] != "info"], default=None)

    def first_named(self, name: str) -> datetime | None:
        """When a warning or an error of somebody else first named this place, such as "db-1 isn't responding"."""
        named = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])", re.I)
        return min((line.at for line in self.log_lines() if line.row["level"] != "info" and named.search(line.row["msg"])), default=None)

    @property
    def no_code(self) -> str | None:
        """Why no code can be read in this case, or None if it can."""
        return self.shop.missing

    def unseen(self) -> tuple[int, int, str] | None:
        """In how many of the bad minutes something is missing, how many bad minutes there are, and the whole gaps they're part of.
        Without a start nobody knows which ones were bad. Then every minute since the alarm counts, also if the records stop before it.
        None: a whole file is gone, so nobody can count them."""
        try:
            first, last = self.records.first, max(self.records.last, self.records.trouble)
            bad = set(bad_minutes(self.records, self.start) if self.start else minutes_between(self.records.trouble, last))
            found = [missing_minutes(self.records, service, first, last) for service in ([self.start.service] if self.start else self.services)]
        except Refused:
            return None
        gaps = [span for span in spans({minute for missing in found for minutes in missing.values() for minute in minutes}) if bad & set(minutes_between(*span))]
        gone = bad & {minute for span in gaps for minute in minutes_between(*span)}
        return len(gone), len(bad), ", ".join(span_text(*span) for span in gaps)


def _measure_there(opened_with: tuple, more: dict[str, int], question: str, tool: str, asked: dict[str, Any]) -> Receipt:
    return Receipts(*opened_with, **more).measure(question, tool, **asked)


def _again_there(opened_with: tuple, case: int, receipts: list[Receipt]) -> dict[int, Again]:
    return Receipts(*opened_with, case=case).all_again(receipts, None)


def _measured(receipt: Receipt) -> dict:
    """What was measured. A saved receipt has its personal data hidden, so that's done on both sides."""
    return hide(receipt.model_dump(mode="json", exclude=NOT_MEASURED), LONGEST_TEXT)


# The tools. Each one gives what it found and what's normal: the same number before the trouble.

def _hours(span: tuple[datetime, datetime]) -> str:
    return f"{span[0]:%H:%M} to {span[1]:%H:%M}" if span[0].date() == span[1].date() else span_text(*span)


def _headline(answer: Answer, number: str) -> float | str | None:
    """A number of failures alone says little. So it always comes with the number of requests."""
    return answer.notes[0] if number in ("errors", "error_rate") and answer.value is not None else answer.value


def _the_number(desk: Receipts, service: str, number: str, start: datetime | None = None, end: datetime | None = None, details: bool = False) -> Found:
    answer = read_number(desk.records, service, number, start, end)
    if details and answer.rows:
        each = ", ".join(f"{row['minute'][11:]} {row['value'] if isinstance(row['value'], str) else format(row['value'], 'g')}" for row in answer.rows)
        answer = answer.model_copy(update={"notes": [*answer.notes, f"Minute by minute: {each}"]})
    value = _headline(answer, number)
    answer = answer.model_copy(update={"notes": [note for note in answer.notes if note != value]})  # not twice
    if desk.start is None:
        return Found(answer, value, None, [*answer.notes, NO_BEFORE])
    normal = desk.normal_for(service)
    earlier = read_number(desk.records, service, number, *normal)
    before = _headline(earlier, number)
    if isinstance(before, float):
        # The highest alone would look like the usual value
        lowest = min(row["value"] for row in earlier.rows if not isinstance(row["value"], str))
        before = f"{before:g}" if number in COUNTS or lowest == before else f"{lowest:g} to {before:g}"
    return Found(answer, value, before if before is None else f"{before}, {_hours(normal)}", answer.notes)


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


def _what_errors_say(desk: Receipts, service: str, start: datetime | None = None, end: datetime | None = None, details: bool = False) -> Found:
    """All sources, not only those of the alarm. In detail it also shows every group, with the warnings."""
    records = desk.records
    answer = group_logs(records, service, start, end)
    if details:
        groups = [f"{row['count']:,} times, {row['source']} {row['level']}, {row['first'][11:19]} to {row['last'][11:19]}, logs.jsonl:{row['line']}: {row['data']}" for row in answer.rows]
        answer = answer.model_copy(update={"notes": [*groups, *answer.notes]})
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


def _which_lines(desk: Receipts, service: str, start: datetime | None = None, end: datetime | None = None, **filters: str) -> Found:
    answer = search_logs(desk.records, service, start, end, **filters)
    count = lambda found: f"{found.total:,} line{'' if found.total == 1 else 's'}"
    notes = [f"logs.jsonl:{row['line']}, {row['time'][11:19]}, {row['source']} {row['level']}: {row['data']}" for row in answer.rows] + answer.notes
    if desk.start is None:
        return Found(answer, count(answer), None, [*notes, NO_BEFORE])
    normal = desk.normal_for(service)
    before = search_logs(desk.records, service, *normal, **filters)
    return Found(answer, count(answer), f"{count(before)}, {_hours(normal)}", notes)


def _one_change(desk: Receipts, change: str) -> Found:
    answer = read_change(desk.folder, desk.frozen_at, desk.shop, change)
    lines = [f"{row['file']}:{row['line']} {row['sign']} {row['data']}"[:LONGEST_TEXT] for row in answer.rows]
    value = f"{answer.total:,} changed line{'' if answer.total == 1 else 's'} in {', '.join(answer.fields)}"[:LONGEST_TEXT]
    # The lines are in several files of the shop, so each one stands with its file in the notes
    return Found(answer.model_copy(update={"rows": []}), value, None, answer.notes + lines)


def where_it_fails(alarm: Alarm, records: Records) -> list[str]:
    """The pages the error lines name. A service without such lines counts as a whole, such as one with wrong amounts."""
    services = dict.fromkeys(alert.service for alert in alarm.alerts)
    return list(dict.fromkeys(page for service in services for page in failing_pages(records, service) or [service]))


def _the_way(desk: Receipts, change: str) -> Found:
    where = where_it_fails(desk.alarm, desk.records)
    answer = can_reach(desk.shop, change, where)
    ways = [f"{' -> '.join(row['path'])}. It touched {row['touched']}"[:LONGEST_TEXT] for row in answer.rows]
    return Found(answer, answer.value, None, [f"Looked from what fails: {', '.join(where)}"[:LONGEST_TEXT], *ways, *(note[:LONGEST_TEXT] for note in answer.notes)])


def _two_groups(desk: Receipts, service: str, groups_of: str, by: str, start: datetime | None = None, end: datetime | None = None) -> Found:
    """There's often no "before" to compare with. Then the other group is what's normal."""
    answer, other = compare_groups(desk.records, service, groups_of, by, start, end)
    return Found(answer, answer.value, other, answer.notes)


def _one_request(desk: Receipts, service: str, request: str | None = None, start: datetime | None = None, end: datetime | None = None) -> Found:
    followed = follow_request(desk.records, service, request, start, end)
    normal, steps = (good_one(desk.records, followed.page, desk.start.normal[1]) if desk.start else None) or (None, [])
    return Found(followed.answer, followed.answer.value, normal, [*followed.answer.notes, *steps])


def _a_guide(desk: Receipts, guide: str) -> Found:
    answer = read_guide(desk.settings, guide, desk.frozen_at)
    return Found(answer, answer.value, None, answer.notes)


def _alarm_text(number: int, alert: Alert, rang: bool) -> str:
    """Both times first, so a long text can't cut them off. rang=False: the way receipts were made before, with only the time the trouble began."""
    measured = f". It measured {alert.value:g}" if alert.value is not None else ""
    began, what = f"{alert.started_at.astimezone(UTC):%H:%M}", f"{alert.service}, {alert.severity}: {alert.symptom}{measured}"
    if not rang:
        return hide(f"Alarm {number}, {began}, {what}")[:LONGEST_TEXT]
    if alert.fired_at is None:
        return hide(f"Nobody wrote down when alarm {number} rang. The trouble behind it began at {began}. {what}")[:LONGEST_TEXT]
    return hide(f"Alarm {number} rang at {alert.fired_at.astimezone(UTC):%H:%M}, and the trouble behind it began at {began}. {what}")[:LONGEST_TEXT]


def _alarms(desk: Receipts, chosen: list[tuple[int, Alert]], question: str, value: str | None, notes: list[str], rang: bool) -> Found:
    began = [alert.started_at.astimezone(UTC) for _, alert in chosen]
    until = [*began, *(alert.fired_at.astimezone(UTC) for _, alert in chosen if rang and alert.fired_at)]
    answer = Answer(tool="list_alarms", question=question, file="alert.json", sources=["alarms"], fields=["service", "started_at", *["fired_at"] * rang, "symptom", "value"],
                    data_from=min(began), data_to=max(until), value=value, total=len(chosen), rows=[], notes=[*notes, *(_alarm_text(*one, rang) for one in chosen)])
    return Found(answer, value, None, answer.notes)


# rang: older receipts were made without it, and measuring them again has to give what stands on them
def _all_alarms(desk: Receipts, rang: bool = False) -> Found:
    chosen = sorted(enumerate(desk.alarm.alerts, 1), key=lambda one: one[1].started_at)
    return _alarms(desk, chosen, "all alarms", f"{len(chosen)} alarms from {len(desk.services)} services", [], rang)


def _alarms_of(desk: Receipts, service: str, rang: bool = False) -> Found:
    """If a service has numbers of its own, its alarm only repeats them. Only without them the alarm is a measurement of its own."""
    chosen = [(number, alert) for number, alert in enumerate(desk.alarm.alerts, 1) if alert.service == service]
    if not chosen:
        raise Refused(f"No alarm went off for {service}")
    if desk.has_numbers(service):
        return _alarms(desk, chosen, f"alarms of {service}", None, [f"{service} has numbers of its own, and its alarms only repeat them"], rang)
    measured = [_alarm_text(*one, rang) for one in chosen if one[1].value is not None]
    return _alarms(desk, chosen, f"alarms of {service}", measured[0] if measured else None, [f"Another system measured this. {service} has no numbers of its own in the records"], rang)


TOOLS: dict[str, Callable[..., Found]] = {
    "find_start": _when_it_started, "read_number": _the_number, "group_logs": _what_errors_say,
    "list_changes": _what_changed, "find_gaps": _what_is_missing,
    "search_logs": _which_lines, "read_change": _one_change, "can_reach": _the_way,
    "compare_groups": _two_groups, "follow_request": _one_request, "read_guide": _a_guide,
    "list_alarms": _all_alarms, "read_alarms": _alarms_of,
}
