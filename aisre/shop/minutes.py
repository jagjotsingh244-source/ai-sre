"""Count every minute, and ring the alarm. Nothing here talks to the shop: it only counts what it's told.

A minute without customers is missing, never 0.
"""

import statistics
import threading
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

MINUTE = timedelta(minutes=1)
RULES = (("Critical", 0.5, 2), ("High", 0.05, 6))  # over 50% for 2 minutes in a row, or over 5% for 6. One bad minute doesn't ring
COLUMNS = "ts,service,requests,errors,client_errors,error_rate,p50_ms,p99_ms,pool_size,pool_in_use,queue_depth,cpu_pct"
ORDER = ("catalog", "cart", "checkout", "auth", "payment", "notifications")
ABOUT = {"payment": ("P1", "payments", "payment-errors"), "checkout": ("P1", "payments", "checkout-errors"), "cart": ("P2", "storefront", "observability"),
         "catalog": ("P2", "storefront", "observability"), "notifications": ("P3", "growth", "notifications")}


def iso(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def whole_minute(at: datetime) -> datetime:
    return at.replace(second=0, microsecond=0)


class Tally:
    """service, minute: every answer. status: 5xx and "no answer" are failures, 4xx is the customer's own."""

    def __init__(self) -> None:
        self._seen: dict[datetime, dict[str, list[tuple[int, int | None]]]] = defaultdict(lambda: defaultdict(list))
        self._paid: dict[datetime, list[tuple[bool, int]]] = defaultdict(list)
        self._lock = threading.Lock()

    def add(self, at: datetime, service: str, status: int, ms: int | None) -> None:
        with self._lock:
            self._seen[whole_minute(at)][service].append((status, ms))

    def add_checkout(self, at: datetime, worked: bool, ms: int) -> None:
        with self._lock:
            self._paid[whole_minute(at)].append((worked, ms))

    def close(self, minute: datetime) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
        """What this minute had, once it's over: for each service, and the checkouts for the page. What had nothing isn't in it."""
        with self._lock:
            seen, paid = self._seen.pop(minute, {}), self._paid.pop(minute, [])
        services = {}
        for service, answers in seen.items():
            failed, ms = sum(status == 0 or status >= 500 for status, _ in answers), sorted(one for _, one in answers if one is not None)
            services[service] = {"requests": len(answers), "errors": failed, "client_errors": sum(400 <= status < 500 for status, _ in answers), "error_rate": round(failed / len(answers), 4),
                                 "p50_ms": int(statistics.median(ms)) if ms else None, "p99_ms": ms[min(len(ms) - 1, int(len(ms) * 0.99))] if ms else None}
        checkouts = {"checkouts": len(paid), "failures": sum(not worked for worked, _ in paid), "middle_ms": int(statistics.median(ms for _, ms in paid))} if paid else {}
        return services, checkouts


def as_line(minute: datetime, service: str, row: dict[str, Any], pool: int | None, queue: int | None) -> str:
    cells = [iso(minute), service, row["requests"], row["errors"], row["client_errors"], row["error_rate"], row["p50_ms"], row["p99_ms"], pool, None, queue, None]
    return ",".join("" if cell is None else str(cell) for cell in cells)


def rings(shares: dict[tuple[datetime, str], float], minute: datetime, incident: str) -> dict[str, Any] | None:
    """The alarm, in the same form as Pinecart's own, or None. shares: minute and service, and how much of it failed. A missing minute breaks a row."""
    alerts, ends = [], iso(minute + MINUTE)
    for service, (severity, team, runbook) in ABOUT.items():
        for name, limit, need in RULES:
            row = [shares.get((minute - back * MINUTE, service)) for back in range(need)]
            if all(one is not None and one > limit for one in row):
                mail = service == "notifications"
                alerts.append({
                    "alert_id": f"ALR-{incident[4:]}-{len(alerts) + 1:02}", "rule": f"{service.title()}{'JobFailureRate' if mail else 'ErrorRate'}{name}", "source": "our practice shop", "service": service,
                    "symptom": f"{'email job failure rate' if mail else '5xx error rate'} above {limit:.0%} for {need} minutes", "metric": "error_rate", "threshold": limit, "for": f"{need}m",
                    "value": row[0], "started_at": iso(minute - (need - 1) * MINUTE), "fired_at": ends, "severity": severity, "team": team, "environment": "practice", "runbook": f"runbooks/{runbook}.md"})
    return {"incident": incident, "received_at": ends, "alerts": alerts} if alerts else None
