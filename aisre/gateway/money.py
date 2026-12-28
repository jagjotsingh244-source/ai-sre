"""Count calls and cost. Everything is added up from the saved steps, so a restart doesn't reset anything."""

from datetime import UTC, date, datetime
from typing import NamedTuple
from weakref import WeakKeyDictionary

from aisre.foundation.settings import Settings
from aisre.timeline.store import Store

NOT_ENOUGH = 0.001  # dollars. Less than this is as good as nothing


class Spent(NamedTuple):
    today: float
    project: float


# What a case cost on each day. As long as its total is the same, nobody has to read its steps again.
_days: WeakKeyDictionary[Store, dict[tuple[int, float], dict[date, float]]] = WeakKeyDictionary()


def spent(store: Store, settings: Settings) -> Spent:
    """The day is a day in UTC. The project starts with what was spent outside of the saved steps."""
    known, today = _days.setdefault(store, {}), datetime.now(UTC).date()
    cases = [case for case in store.cases() if case.usd]
    used_today = 0.0
    for case in cases:
        days = known.get((case.number, case.usd))
        if days is None:
            days = {}
            for step in store.steps(case.number):
                day = step.at.astimezone(UTC).date()
                days[day] = days.get(day, 0) + step.usd
            for old in [key for key in list(known) if key[0] == case.number]:
                known.pop(old, None)
            known[case.number, case.usd] = days
        used_today += days.get(today, 0)  # its own copy: the page and the running case ask at the same time
    return Spent(used_today, settings.usd_already_spent + settings.usd_spent_outside + sum(case.usd for case in cases))


def may_start(store: Store, settings: Settings) -> str | None:
    """Why no new case may start, or None if there's enough money for a whole one."""
    today, project = spent(store, settings)
    for used, limit, what in ((project, settings.usd_for_project, "the whole project"), (today, settings.usd_per_day, "today")):
        if limit - used < settings.usd_per_case:
            return f"The money for {what} is used up: ${used:.2f} of ${limit:g}. So no new case starts"
    return None


def warning(store: Store, settings: Settings) -> str | None:
    project = spent(store, settings).project
    if project < settings.usd_warn_at:
        return None
    return f"The whole project has used ${project:.2f} of the ${settings.usd_for_project:g} for the AI"
