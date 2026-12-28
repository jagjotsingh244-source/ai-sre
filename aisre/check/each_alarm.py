"""Does every alarm have its cause? A cause can't explain an alarm that went off long before the first sign of trouble at its place."""

from datetime import UTC, timedelta

from aisre.foundation.forms import Alert
from aisre.judge.split_storm import Problem
from aisre.receipts.make import Receipts

SOON = timedelta(minutes=5)  # my guess: monitoring needs a moment, and not every alarm counts its minutes in the same way


def _names(numbers: list[int]) -> str:
    return " and ".join(map(str, numbers))


def _minutes(gap: timedelta) -> int:
    return int(gap.total_seconds() // 60)


def _started(alert: Alert) -> str:
    return f"{alert.started_at.astimezone(UTC):%H:%M}"


def impossible(desk: Receipts, problem: Problem) -> str | None:
    """What can't be true about one problem and its alarms."""
    alerts = desk.alarm.alerts
    if wrong := [number for number in problem.alarms if number > len(alerts)]:
        return f"There's no alarm {_names(wrong)}. There are {len(alerts)}"
    sign = desk.first_sign(problem.fault_in) if problem.fault_in else None
    if sign is None or not problem.alarms:
        return None
    first = min(problem.alarms, key=lambda number: alerts[number - 1].started_at)
    early = sign - alerts[first - 1].started_at
    if early <= SOON:
        return None
    return (f"Alarm {first} ({alerts[first - 1].service}) went off at {_started(alerts[first - 1])}, {_minutes(early)} minutes before the first sign of trouble "
            f"at {problem.fault_in} at {sign.astimezone(UTC):%H:%M}. So this can't explain it, and there may be several separate problems")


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
