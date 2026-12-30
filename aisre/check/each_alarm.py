"""Does every alarm have its cause? A cause can't explain an alarm that went off long before the first sign of trouble at its place.

If nobody can say when the trouble began there, the check couldn't be done. That's not a yes: the first version took it for one, and was sure and wrong.
"""

from datetime import UTC, timedelta

from aisre.foundation.forms import Alert, CheckResult
from aisre.judge.split_storm import Problem
from aisre.receipts.make import Receipts

CAME_FIRST = "Did the fault come before the alarm?"
SOON = timedelta(minutes=5)  # my guess: monitoring needs a moment, and not every alarm counts its minutes in the same way


def _names(numbers: list[int]) -> str:
    return " and ".join(map(str, numbers))


def _minutes(gap: timedelta) -> int:
    return int(gap.total_seconds() // 60)


def _started(alert: Alert) -> str:
    return f"{alert.started_at.astimezone(UTC):%H:%M}"


def came_first(desk: Receipts, problem: Problem, change: str | None) -> CheckResult:
    """For one problem and its alarms. change: the change it blames, if any. That one has a check of its own for the time."""
    alerts, place = desk.alarm.alerts, problem.fault_in
    ends = lambda ending, why: CheckResult(name=CAME_FIRST, ending=ending, why=why)
    if wrong := [number for number in problem.alarms if number > len(alerts)]:
        return ends("failed", f"There's no alarm {_names(wrong)}. There are {len(alerts)}")
    # These two rules say before the check runs that it doesn't fit. Whatever else has no result couldn't be done
    if len(desk.services) == 1 and place == desk.services[0]:
        return ends("doesn't fit this case", f"All alarms come from {place}, and nothing else is blamed")
    sign = desk.first_sign(place) if place else None
    if sign is None and change:
        return ends("doesn't fit this case", "A change is blamed, and another check looks at its time")
    if not problem.alarms:
        return ends("couldn't be done", "The answer doesn't say which alarms this explains")
    if place is None:
        return ends("couldn't be done", "The answer doesn't say where the fault is")
    first = min(problem.alarms, key=lambda number: alerts[number - 1].started_at)
    alarm = f"The trouble behind alarm {first} ({alerts[first - 1].service}) began at {_started(alerts[first - 1])}"
    if sign is None:
        # Others may write about a place that wrote no warning itself. If they did so in time, that's a yes. If only later, it's no proof of anything
        named = desk.first_named(place)
        if named and named - alerts[first - 1].started_at <= SOON:
            return ends("passed", f"{place} wrote no warning itself, but another one names it at {named.astimezone(UTC):%H:%M:%S}. {alarm}")
        return ends("couldn't be done", f"{alarm}, and {place} wrote no warning itself, so nobody can say when its trouble began"
                    + (f". Others name it only from {named.astimezone(UTC):%H:%M} on" if named else ""))
    early = sign - alerts[first - 1].started_at
    if early <= SOON:
        return ends("passed", f"The first sign of trouble at {place} is from {sign.astimezone(UTC):%H:%M:%S}. {alarm}")
    return ends("failed", f"{alarm}, {_minutes(early)} minutes before the first sign of trouble "
                f"at {place} at {sign.astimezone(UTC):%H:%M}. So this can't explain it, and there may be several separate problems")


def unexplained(desk: Receipts, problems: list[Problem]) -> list[str]:
    """What nobody explained yet. If only one service raised an alarm, there's nothing to split."""
    alerts, missing = desk.alarm.alerts, []
    if len(desk.services) == 1:
        return []
    left = [number for number in range(1, len(alerts) + 1) if not any(number in one.alarms for one in problems)]
    by_service: dict[str, list[int]] = {}
    for number in left:
        by_service.setdefault(alerts[number - 1].service, []).append(number)
    missing += [f"No problem explains alarm {_names(numbers)} ({service})" for service, numbers in by_service.items()]
    for one in problems:
        firsts = {}
        for number in one.alarms:
            if number <= len(alerts):
                alert = alerts[number - 1]
                firsts[alert.service] = min(firsts.get(alert.service, alert.started_at), alert.started_at)
        if firsts and max(firsts.values()) - min(firsts.values()) > SOON and (one.fault_in is None or desk.first_sign(one.fault_in) is None):
            missing.append("Its alarms started at very different times, and the answer doesn't say where the fault is by a name that stands in the records")
    return missing
