"""List every change, newest first, and open one change at a time."""

from datetime import datetime
from pathlib import Path

from aisre.changes.settings_file import changed_settings
from aisre.changes.shop import Shop
from aisre.foundation.forms import Answer
from aisre.foundation.records import Row, read_rows
from aisre.foundation.refused import Refused

MOST_LINES = 30
LONGEST_WHY = 1000


def _went_live(folder: Path, frozen_at: datetime) -> list[Row]:
    """The new versions that existed when the first alert fired, newest first."""
    return sorted((row for row in read_rows(folder, "deploys.jsonl") if row.at <= frozen_at), key=lambda row: row.at, reverse=True)


def _files(shop: Shop, change: str) -> list[str]:
    try:
        return shop.changed_files(change)
    except Refused as no:
        return [f"can't be opened: {no}"]


def list_changes(folder: Path, frozen_at: datetime, shop: Shop) -> Answer:
    versions = _went_live(folder, frozen_at)
    rows = [{
        "line": line, "went_live": row["ts"], "version": row["sha"], "before": row["previous_sha"], "by": row["deployed_by"],
        "changes": [{"change": one["sha"], "author": one["author"], "data": one["message"], "files": _files(shop, one["sha"])} for one in row["commits"]],
        "settings": [{"setting": one["key"], "from": one["from"], "to": one["to"]} for one in row["config_diff"]],
    } for line, _, row in versions]
    notes = [f"New versions before the alarm: {len(rows)}, newest first" if rows else "No new version is in the records before the alarm"]
    if len(rows) > MOST_LINES:
        notes.append(f"Shown are {MOST_LINES} of {len(rows):,}")
    return Answer(tool="list_changes", question="Every new version before the alarm", file="deploys.jsonl", sources=["deploys.jsonl"],
                  fields=["ts", "sha", "deployed_by", "commits", "config_diff"], data_from=min((row.at for row in versions), default=frozen_at),
                  data_to=frozen_at, total=len(rows), rows=rows[:MOST_LINES], notes=notes)


def read_change(folder: Path, frozen_at: datetime, shop: Shop, change: str) -> Answer:
    """One change alone: who, why, which files and which lines."""
    full = shop.version(change)
    who, why = shop.about(full)
    notes = [f"By {who}: {why[:LONGEST_WHY]}"]
    try:
        notes += [f"{one['setting']} went from {one['from']} to {one['to']}" for one in changed_settings(shop, full)][:MOST_LINES]
    except Refused as no:
        notes.append(str(no))
    versions = _went_live(folder, frozen_at)
    with_it = next((row for row in versions if full in {one["sha"] for one in row.row["commits"]}), None)
    if with_it:
        notes.append(f"Went live at {with_it.row['ts']} in version {with_it.row['sha'][:7]}")
        others = [f"{one['sha'][:7]} by {one['author']}" for one in with_it.row["commits"] if one["sha"] != full]
        if others:
            notes.append(f"The same version also holds {', '.join(others)}. Open each one alone")
    else:
        notes.append("It's older than these records, so they don't say when it went live")
    lines = sorted(shop.changed_lines(full), key=lambda line: not line["file"].startswith(("app/", "config/", "migrations/")))
    if len(lines) > MOST_LINES:
        notes.append(f"Shown are {MOST_LINES} of {len(lines):,} changed lines")
    return Answer(tool="read_change", question=f"What did change {full[:7]} touch?", file=f"shop {full}", sources=["the shop's code"],
                  fields=shop.changed_files(full), data_from=min(with_it.at, frozen_at) if with_it else frozen_at, data_to=frozen_at,
                  total=len(lines), rows=lines[:MOST_LINES], notes=notes)
