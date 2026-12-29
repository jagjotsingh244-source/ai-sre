"""The only way to open an incident's files. Personal data is hidden before anyone gets a line."""

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from aisre.foundation.privacy import hide_row
from aisre.foundation.refused import Refused

FILES = ("logs.jsonl", "metrics.csv", "deploys.jsonl", "traces.jsonl")


class Row(NamedTuple):
    line: int  # its line in the file, so anyone can look it up
    at: datetime
    row: dict


def read_rows(folder: Path, name: str) -> list[Row]:
    if name not in FILES:
        raise Refused(f"Only these files can be opened: {', '.join(FILES)}")
    file = folder / name
    if not file.is_file() or file.is_symlink():
        raise Refused(f"There's no {name} in these records")
    with file.open(encoding="utf-8", newline="") as lines:
        if name.endswith(".csv"):
            found = list(enumerate(csv.DictReader(lines), 2))  # line 1 holds the names
        else:
            found = [(number, json.loads(line)) for number, line in enumerate(lines, 1) if line.strip()]
    return [Row(number, datetime.fromisoformat(row["start"] if name == "traces.jsonl" else row["ts"]), hide_row(row)) for number, row in found]
