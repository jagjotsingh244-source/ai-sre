"""Follow one request: one customer's request from start to end, through every service, with its trace if there is one."""

from datetime import datetime, timedelta
from typing import Any, NamedTuple

from aisre.foundation.forms import Answer
from aisre.foundation.records import Row
from aisre.foundation.refused import Refused
from aisre.tools.logs import LONGEST_LINE, kind_of
from aisre.tools.records import Records, minute_of


class Followed(NamedTuple):
    answer: Answer
    page: str | None  # which page it asked for


def _failed(row: dict[str, Any]) -> bool:
    return int(row.get("status") or 0) >= 500


def _pick(records: Records, service: str, start: datetime, end: datetime, traces: dict[str, Row]) -> tuple[str, list[str]]:
    """The first failed request of this service. One with a trace is better, because a trace shows more."""
    own = [line for line in records.logs if service in (line.row["service"], line.row.get("host")) and line.row.get("request_id") and start <= minute_of(line.at) <= end]
    if not own:
        raise Refused(f"No log line of {service} in these minutes names a request")
    failed = [line for line in own if _failed(line.row)]
    if not failed:
        slowest = max(own, key=lambda line: int(line.row.get("latency_ms") or 0))
        return slowest.row["request_id"], [f"No logged request of {service} failed in these minutes. This is the slowest one, and it didn't fail"]
    traced = [line for line in failed if line.row["request_id"] in traces]
    return (traced or failed)[0].row["request_id"], [f"It's the first failed request of {service} in these minutes{' that has a trace' if traced else ''}"]


def _spans(trace: Row) -> list[str]:
    begin = datetime.fromisoformat(trace.row["start"])
    notes = []
    for span in trace.row["spans"]:
        after = (datetime.fromisoformat(span["start"]) - begin) / timedelta(milliseconds=1)
        more = "".join(f", {name.rpartition('.')[2]} {value}" for name, value in span.get("attributes", {}).items())
        notes.append(f"traces.jsonl:{trace.line}, {after:.0f} ms after its start, {span['service']}: {span['name']}{more}. It took {span['duration_ms']:g} ms: {span['status']}")
    return notes


def _took(row: dict[str, Any], took: Any) -> str:
    page, status = row.get("route") or "The request", row.get("status")
    return f"{page} {'failed' if _failed(row) else 'was answered'} with {status} after {took} ms"


def follow_request(records: Records, service: str, request: str | None = None, start: datetime | None = None, end: datetime | None = None) -> Followed:
    records.service(service)
    start, end = records.minutes(start, end)
    traces = {trace.row["request_id"]: trace for trace in records.traces}
    chosen, notes = (request, []) if request else _pick(records, service, start, end, traces)
    lines = [line for line in records.logs if chosen in (line.row.get("request_id"), line.row.get("trace_id"))]
    if not lines:
        raise Refused(f"No log line names the request {chosen[:60]}")
    trace = traces.get(lines[0].row["request_id"])
    page = next((line.row for line in reversed(lines) if line.row.get("route")), lines[-1].row)
    notes += [f"logs.jsonl:{line.line}, {line.row['ts'][11:23]}, {line.row['service']} {line.row['level']}: {line.row['msg'][:LONGEST_LINE]}" for line in lines]
    notes += _spans(trace) if trace else ["No trace was recorded for it, so only its log lines show the way"]
    value = _took(trace.row, trace.row["duration_ms"]) if trace else _took(page, page.get("latency_ms", "?"))
    sources = sorted({line.row["service"] for line in lines} | {span["service"] for span in (trace.row["spans"] if trace else [])})
    at = [minute_of(line.at) for line in lines]
    return Followed(records.answer("follow_request", f"request {lines[0].row['request_id']}", min(at), max(at), file="logs.jsonl", sources=sources,
                                   fields=["request_id", "service", "status", "latency_ms", "msg"], rows=[{"line": line.line} for line in lines], value=value, notes=notes),
                    kind_of(page["route"]) if page.get("route") else None)


def good_one(records: Records, page: str | None, before: datetime) -> tuple[str, list[str]] | None:
    """A good request to the same page from before the trouble, to compare with."""
    for trace in records.traces:
        if page and kind_of(trace.row["route"]) == page and int(trace.row["status"]) < 400 and minute_of(trace.at) <= before:
            return f"{trace.row['route']} took {trace.row['duration_ms']} ms, at {trace.at:%H:%M:%S}", [f"Normal, {note}" for note in _spans(trace)]
    return None
