"""Read the numbers: one number for one service, minute by minute. A missing minute is missing, never zero."""

from datetime import datetime

from aisre.foundation.forms import Answer
from aisre.foundation.refused import Refused
from aisre.tools.records import Records, minutes_between, span_text, spans

COUNTS = ("requests", "errors", "client_errors")
HIGHEST = ("p50_ms", "p99_ms", "pool_size", "pool_in_use", "queue_depth", "cpu_pct")
NUMBERS = (*COUNTS, "error_rate", *HIGHEST)
MISSING = "missing"


def read_number(records: Records, service: str, number: str, start: datetime | None = None, end: datetime | None = None) -> Answer:
    """The value is the sum of a count, the share of all requests for error_rate, and the highest of everything else."""
    records.service(service)
    if number not in NUMBERS:
        raise Refused(f"There's no number called {number}. These exist: {', '.join(NUMBERS)}")
    start, end = records.minutes(start, end)
    notes = []
    if records.numbers_end < end:
        notes.append(f"The numbers end at {records.numbers_end:%H:%M}")
    here = dict(file="metrics.csv", sources=[service], fields=[number] if number not in ("errors", "error_rate") else ["errors", "requests"])
    question = f"{service} {number}"
    own = {row.at: row for row in records.numbers if row.row["service"] == service}
    if not any(row.row.get(number) for row in own.values()):
        return records.answer("read_number", question, start, end, rows=[], notes=[f"{service} is known, but nothing is recorded for {number}"], **here)

    rows, missing = [], []
    for minute in minutes_between(start, min(end, records.numbers_end)):
        row = own.get(minute)
        found = row.row.get(number) if row else None
        value: float | str = MISSING
        if found:
            value = int(found) if number in COUNTS else float(found)
        elif row and row.row.get("requests") == "0":
            value = "no requests"  # a share or a speed of nothing. The minute itself was measured
        else:
            missing.append(minute)
        rows.append({"minute": f"{minute:%Y-%m-%d %H:%M}", "value": value} | ({"line": row.line} if row else {}))
    if missing:
        notes.append(f"{len(missing)} minutes are missing, not zero: " + ", ".join(span_text(*span) for span in spans(missing)))

    values = [row["value"] for row in rows if not isinstance(row["value"], str)]
    result: float | None = None
    if number in ("errors", "error_rate"):
        both = [row.row for minute, row in own.items() if start <= minute <= end and row.row.get("errors") and row.row.get("requests")]
        failed, requests = (sum(int(row[name]) for row in both) for name in ("errors", "requests"))
        notes.insert(0, f"{failed:,} of {requests:,} requests failed")
        if both:
            result = failed if number == "errors" else round(failed / requests, 6) if requests else None
    elif values:
        result = sum(values) if number in COUNTS else max(values)
        notes.insert(0, f"The value is the {'sum' if number in COUNTS else 'highest'}. It went from {min(values):g} to {max(values):g}")
    return records.answer("read_number", question, start, end, rows=rows, notes=notes, value=result, **here)
