"""Find what's missing: minutes without logs or numbers, and lines that say records were lost."""

import re
from datetime import datetime

from aisre.foundation.forms import Answer
from aisre.tools.records import Records, minute_of, minutes_between, span_text, spans

LOST = re.compile(r"\bdropped\b.*\brecords?\b|\bbuffer full\b|\b(?:logs?|records?|lines?) (?:were |was )?lost\b", re.I)


def find_gaps(records: Records, service: str, start: datetime | None = None, end: datetime | None = None) -> Answer:
    """The value is the number of minutes in which something is missing."""
    records.service(service)
    start, end = records.minutes(start, end)
    minutes = list(minutes_between(start, end))
    any_line = {minute_of(line.at) for line in records.logs}
    own_line = {minute_of(line.at) for line in records.logs if service in (line.row["service"], line.row.get("host"))}
    own = {row.at: row.row for row in records.numbers if row.row["service"] == service}
    notes = []

    silent = [minute for minute in minutes if minute not in any_line]
    # A quiet minute is normal for a small service. But every failed request leaves a line, so failures without one mean lost lines.
    lost = [minute for minute in minutes if minute not in own_line and minute in any_line
            and any(int(own.get(minute, {}).get(name) or 0) for name in ("errors", "client_errors"))] if own_line else []
    blind = [minute for minute in minutes if minute <= records.numbers_end and minute not in own] if own else []
    if not own_line and not own:
        notes.append(f"{service} is known, but nothing is recorded under its name, neither logs nor numbers")

    rows = [{"minutes": span_text(*span), "what": what}
            for found, what in ((silent, "no log line from any source"), (lost, f"{service} had failed requests, but no log line"),
                                (blind, f"no numbers for {service}")) for span in spans(found)]
    rows += [{"line": line.line, "time": line.row["ts"], "source": line.row["service"], "what": "a line says that records were lost",
              "data": line.row["msg"][:300]} for line in records.logs if start <= minute_of(line.at) <= end and LOST.search(line.row["msg"])]
    missing = {*silent, *lost, *blind}
    notes.insert(0, f"{len(missing)} of {len(minutes)} minutes have something missing" if missing else "No minute is missing")
    return records.answer("find_gaps", f"what's missing for {service}", start, end, file="logs.jsonl, metrics.csv", sources=records.sources,
                          fields=["ts", "service", "msg", "errors", "client_errors"], rows=rows, notes=notes,
                          value=len(missing) if own_line or own else None)
