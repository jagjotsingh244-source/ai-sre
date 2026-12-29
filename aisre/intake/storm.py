"""Group a storm: 20 people who call about the same fire are still one fire.

An alarm belongs to a case if one part needs the other and both began within 2 minutes, or if it's the same part within 30.
In doubt it gets a case of its own: joining two different problems is worse than not joining them.
Two different problems in parts that need each other, in the same minute, do get joined. Then the judge has to split them.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple

from aisre.changes.needs import needs
from aisre.foundation.forms import Alert, Case, Joined

NEAR, SAME_PART = timedelta(minutes=2), timedelta(minutes=30)
FIRST, TOGETHER = "The first one. It opened the case", "It came in the same message as the first one"
MIND = "Two problems that begin in the same minute, in parts that need each other, get joined too. Then the judge has to split them"


class Reason(NamedTuple):
    """The smaller, the better it fits: the same part first, then the shorter time."""
    another_part: bool
    apart: timedelta
    text: str


def why_together(new: Alert, there: Sequence[Alert]) -> Reason | None:
    """Why this alarm belongs to a case with those ones. None: it doesn't."""
    apart = lambda one: abs(new.started_at - one.started_at)
    same = [apart(one) for one in there if one.service == new.service]
    if same and max(same) <= SAME_PART:  # from all of them, or a chain of alarms would go on forever
        return Reason(False, min(same), f"The same part, and {_began(new.started_at, min(same))}")
    found = []
    for one in there:
        for part, other in ((new.service, one.service), (one.service, new.service)):
            if needs(part, other) and apart(one) <= NEAR:
                found.append(Reason(True, apart(one), f"{part[0].upper()}{part[1:]} needs {other}, and {_began(new.started_at, apart(one))}"))
    return min(found, key=lambda one: one.apart, default=None)


def _began(at: datetime, apart: timedelta) -> str:
    seconds = int(apart.total_seconds())
    if seconds == 0:
        return f"both began at {at.astimezone(UTC):%H:%M}"
    return f"they began {seconds} seconds apart" if seconds < 120 else f"they began {seconds // 60} minutes apart"


def in_words(case: Case, joined: Sequence[Joined]) -> dict[str, Any] | None:
    """What the page and the terminal show. None if nothing was joined: then the case is just its alarm."""
    if not joined:
        return None
    alerts = case.alarm.alerts
    opened = alerts[:len(alerts) - sum(not one.late for one in joined)]
    rows = [_row(alert, TOGETHER if place else FIRST) for place, alert in enumerate(opened)]
    rows += [_row(one.alert, one.why, one) for one in sorted(joined, key=lambda one: (one.late, one.number))]
    here = sum(row["own_case"] is None for row in rows)
    return {"title": f"{here} alarm{'s' * (here != 1)}, one case", "alarms": rows, "mind": f"{MIND}."}


def _row(alert: Alert, why: str, joined: Joined | None = None) -> dict[str, Any]:
    late, own = bool(joined and joined.late), joined and joined.own_case
    says = [f"{why}."]
    if late:
        says.append("It came later, when the work had already begun. So nobody looked at it here.")
    if own:
        says.append(f"It was looked at here, and now it has its own case: {own}.")
    return {"number": joined.number if joined and not own else None, "alarm": f"{alert.service}, {alert.severity}: {alert.symptom}",
            "rang": f"{(alert.fired_at or alert.started_at).astimezone(UTC):%H:%M}", "why": " ".join(says), "late": late, "own_case": own}
