"""Split a storm: many alarms can be several problems. Each one is an answer of its own, with its own alarms, receipts and place."""

from typing import NamedTuple

from aisre.foundation.forms import Alarm
from aisre.judge.weigh import Verdict


class Problem(NamedTuple):
    place: int  # which cause of the verdict it is
    alarms: list[int]
    fault_in: str | None


def problems(verdict: Verdict, alarm: Alarm) -> list[Problem]:
    """The first cause, and each one that the judge calls separate. A single cause that names no alarms stands for all of them."""
    found = [Problem(place, list(dict.fromkeys(idea.alarms)), idea.fault_in or (verdict.fault_in or verdict.vendor if place == 0 else None))
             for place, idea in enumerate(verdict.causes) if place == 0 or idea.separate]
    if len(found) == 1 and not found[0].alarms:
        return [found[0]._replace(alarms=list(range(1, len(alarm.alerts) + 1)))]
    return found
