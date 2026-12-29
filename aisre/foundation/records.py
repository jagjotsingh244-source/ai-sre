"""The only way to open an incident's files. Personal data is hidden before anyone gets a line."""

import csv
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from aisre.foundation.privacy import hide_row
from aisre.foundation.refused import Refused

FILES = ("logs.jsonl", "metrics.csv", "deploys.jsonl", "traces.jsonl")


class Row(NamedTuple):
    line: int  # its line in the file, so anyone can look it up
    at: datetime
    row: dict


def _finished(file: Path, name: str, until: datetime) -> list[Row]:
    """A running shop keeps writing. Only what was finished before this moment counts, so reading it later gives the same."""
    text = file.read_text(encoding="utf-8")
    lines = text[:text.rfind("\n") + 1].splitlines()  # the last one may be half written
    if name.endswith(".csv"):
        rows = [Row(number, datetime.fromisoformat(row["ts"]), row) for number, row in enumerate(csv.DictReader(lines), 2)]
        return [Row(line, at, hide_row(row)) for line, at, row in rows if at + timedelta(minutes=1) <= until]  # a minute's numbers are there once it's over
    rows = [Row(number, datetime.fromisoformat(row["ts"]), row) for number, line in enumerate(lines, 1) for row in [json.loads(line)]]
    return [Row(line, at, hide_row(row)) for line, at, row in rows if at < until]


def read_rows(folder: Path, name: str, until: datetime | None = None) -> list[Row]:
    """until: for the records of a running shop, which get longer all the time."""
    if name not in FILES:
        raise Refused(f"Only these files can be opened: {', '.join(FILES)}")
    file = folder / name
    if not file.is_file() or file.is_symlink():
        raise Refused(f"There's no {name} in these records")
    if until is not None and name != "traces.jsonl":
        return _finished(file, name, until)
    with file.open(encoding="utf-8", newline="") as lines:
        if name.endswith(".csv"):
            found = list(enumerate(csv.DictReader(lines), 2))  # line 1 holds the names
        else:
            found = [(number, json.loads(line)) for number, line in enumerate(lines, 1) if line.strip()]
    return [Row(number, datetime.fromisoformat(row["start"] if name == "traces.jsonl" else row["ts"]), hide_row(row)) for number, row in found]
