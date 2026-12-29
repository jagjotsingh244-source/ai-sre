"""Small answers only: known services, the incident's own minutes, and at most 30 lines plus the total."""

from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta
from functools import cached_property
from pathlib import Path
from typing import Any

from aisre.foundation.forms import Alarm, Answer
from aisre.foundation.records import Row, read_rows
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.intake.clock import first_alarm

MINUTE = timedelta(minutes=1)


def minute_of(at: datetime) -> datetime:
    return at.replace(second=0, microsecond=0)


def minutes_between(start: datetime, end: datetime) -> Iterator[datetime]:
    while start <= end:
        yield start
        start += MINUTE


def spans(minutes: Iterable[datetime]) -> list[tuple[datetime, datetime]]:
    """Minutes in a row become one span: 03:12 to 03:40."""
    found: list[tuple[datetime, datetime]] = []
    for minute in sorted(minutes):
        if found and minute - found[-1][1] == MINUTE:
            found[-1] = (found[-1][0], minute)
        else:
            found.append((minute, minute))
    return found


def span_text(start: datetime, end: datetime) -> str:
    text = f"{start:%Y-%m-%d %H:%M}"
    if start == end:
        return text
    return f"{text} to {end:%H:%M}" if start.date() == end.date() else f"{text} to {end:%Y-%m-%d %H:%M}"


class Records:
    """One incident's own logs and numbers. A case gets exactly one of these."""

    def __init__(self, folder: Path, alarm: Alarm, settings: Settings) -> None:
        self._folder, self._settings = folder, settings
        self.most = settings.lines_per_answer
        self.until = first_alarm(alarm) if alarm.of_our_shop else None
        self.trouble = minute_of(min(alert.started_at for alert in alarm.alerts))

    @cached_property
    def logs(self) -> list[Row]:
        return read_rows(self._folder, "logs.jsonl", self.until)

    @cached_property
    def numbers(self) -> list[Row]:
        return read_rows(self._folder, "metrics.csv", self.until)

    @cached_property
    def traces(self) -> list[Row]:
        """Only some incidents have traces. Without the file there are none."""
        try:
            return read_rows(self._folder, "traces.jsonl")
        except Refused:
            return []

    @cached_property
    def sources(self) -> list[str]:
        return sorted({line.row["service"] for line in self.logs})

    @cached_property
    def _minutes(self) -> tuple[datetime, datetime]:
        times = [row.at for row in self.logs + self.numbers]
        if not times:
            raise Refused("These records are empty")
        return minute_of(min(times)), minute_of(max(times))

    @property
    def first(self) -> datetime:
        return self._minutes[0]

    @property
    def last(self) -> datetime:
        return self._minutes[1]

    @cached_property
    def numbers_end(self) -> datetime:
        """The last minute that should have numbers. The logs may run into one more, which was never finished."""
        stops = max((row.at for row in self.numbers), default=self.last)
        return stops if self.last - stops <= MINUTE else self.last

    def service(self, name: str) -> str:
        known = self._settings.known_services | set(self.sources) | {row.row["service"] for row in self.numbers}
        if name not in known:
            raise Refused(f"The service {name} isn't known. These are: {', '.join(sorted(known))}")
        return name

    def time(self, text: str) -> datetime:
        """HH:MM is on the day of the trouble. Everything is UTC."""
        try:
            at = datetime.fromisoformat(text if "-" in text else f"{self.trouble:%Y-%m-%d} {text}")
        except ValueError:
            raise Refused(f"I can't read the time {text}. Write HH:MM, or YYYY-MM-DD HH:MM, in UTC") from None
        return at.astimezone(UTC) if at.tzinfo else at.replace(tzinfo=UTC)

    def minutes(self, start: datetime | None, end: datetime | None) -> tuple[datetime, datetime]:
        """Both minutes count. If none are named, it starts 30 minutes before the trouble."""
        if start is None:
            start = min(max(self.first, self.trouble - self._settings.minutes_before * MINUTE), self.last)
        start, end = minute_of(start), minute_of(end or self.last)
        if end < start:
            raise Refused("The end is before the start")
        if start < self.first or end > self.last:
            raise Refused(f"That's outside this incident. Its records go from {self.first:%Y-%m-%d %H:%M} to {self.last:%Y-%m-%d %H:%M} UTC")
        return start, end

    def answer(self, tool: str, question: str, start: datetime, end: datetime, *, rows: list[dict[str, Any]], notes: list[str], **rest: Any) -> Answer:
        most, total = self.most, len(rows)
        if total > most:
            notes = [*notes, f"Shown are {most} of {total:,}. Ask for fewer minutes to see the others"]
            if tool == "read_number":  # the minutes around the start say more than the quiet ones long before it
                skip = sum(row["minute"] < f"{self.trouble - 10 * MINUTE:%Y-%m-%d %H:%M}" for row in rows)
                rows = rows[min(skip, total - most):]
        return Answer(tool=tool, question=f"{question}, {span_text(start, end)}", data_from=start, data_to=end,
                      total=total, rows=rows[:most], notes=notes, **rest)
