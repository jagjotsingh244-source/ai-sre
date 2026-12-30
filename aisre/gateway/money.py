"""Count calls and cost. Everything is added up from the saved steps, so a restart doesn't reset anything."""

from math import inf
from typing import NamedTuple

from aisre.foundation.settings import Settings
from aisre.timeline.store import Store

NOT_ENOUGH = 0.001  # dollars. Less than this is as good as nothing


class Spent(NamedTuple):
    today: float
    project: float


def spent(store: Store, settings: Settings) -> Spent:
    """The day is a day in UTC. The project starts with what was spent outside of the saved steps."""
    today, whole = store.spent()
    return Spent(today, settings.usd_already_spent + settings.usd_spent_outside + whole)


def left(store: Store, settings: Settings) -> float:
    """What the whole project may still cost."""
    return inf if settings.usd_for_project is None else settings.usd_for_project - spent(store, settings).project


def may_start(store: Store, settings: Settings) -> str | None:
    """Why no new case may start, or None if there's enough money for a whole one."""
    if left(store, settings) < settings.usd_per_case:
        return f"The money for the whole project is used up: ${spent(store, settings).project:.2f} of ${settings.usd_for_project:g}. So no new case starts"
    return None


def warning(store: Store, settings: Settings) -> str | None:
    project = spent(store, settings).project
    if settings.usd_for_project is None or project < settings.usd_warn_at:
        return None
    return f"The whole project has used ${project:.2f} of the ${settings.usd_for_project:g} for the AI"
