"""Freeze the clock: when the first alert fired, and which version was live then. Newer code doesn't exist for the case."""

from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from aisre.foundation.forms import Alarm
from aisre.foundation.records import read_rows


class Frozen(NamedTuple):
    at: datetime
    live_version: str | None  # None: nobody wrote it down, so no code can be read


def first_alarm(alarm: Alarm) -> datetime:
    return min(alert.fired_at or alert.started_at for alert in alarm.alerts).astimezone(UTC)


def freeze(alarm: Alarm, folder: Path) -> Frozen:
    at = first_alarm(alarm)
    versions = [(row.at, row.row["sha"]) for row in read_rows(folder, "deploys.jsonl") if row.at <= at]
    if not versions:  # no new version in the records, so the last log lines say what was running
        versions = [(row.at, row.row["build"]) for row in read_rows(folder, "logs.jsonl") if row.at <= at and row.row.get("build")]
    return Frozen(at, max(versions)[1] if versions else None)
