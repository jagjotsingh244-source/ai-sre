"""What the 9 practice incidents must end with. Only for marking a finished case: nothing that asks the AI may import this."""

from collections.abc import Iterable
from typing import NamedTuple

from aisre.foundation.forms import Cause, State


class Expected(NamedTuple):
    change: str | None = None  # the change to blame
    family: str | None = None  # if no change is to blame
    names: tuple[str, ...] = ()  # one of these words has to be in the cause
    problems: tuple[tuple[str, ...], ...] = ()  # a storm: for each problem, the words that name it


INCIDENTS = {
    "INC-001": Expected(change="3d6a355"),
    "INC-002": Expected(change="9667caa"),
    "INC-003": Expected(),  # can't tell: the logs are gone
    "INC-004": Expected(family="dependency down", names=("card",)),
    "INC-005": Expected(change="3a86831"),
    "INC-007": Expected(change="cd8df66"),
    "INC-008": Expected(problems=(("db-1",), ("email", "mail", "notifications"), ("web-2",))),
    "INC-010": Expected(change="c6611ad"),
    "INC-013": Expected(change="90854f3"),
}

# These four tempt an AI most to blame something innocent. Every new model or prompt has to pass them, so nobody tunes on them and nothing is learned from them.
# The most tempting one comes first: a bad change is refused early, and cheaply
LOCKED = ("INC-004", "INC-007", "INC-013", "INC-003")


def _is_there(words: tuple[str, ...], cause: Cause) -> bool:
    text = f"{cause.sentence} {cause.fault_in or ''}".lower()
    return any(word in text for word in words)


def _storm(problems: tuple[tuple[str, ...], ...], causes: list[Cause]) -> str:
    found = [cause for place, cause in enumerate(causes) if place == 0 or cause.separate]
    # Each problem needs an entry of its own: one sentence that names all three explains nothing
    left = list(found)
    hit = 0
    for words in problems:
        if one := next((cause for cause in left if _is_there(words, cause)), None):
            left.remove(one)
            hit += 1
    if any(cause.change for cause in found) or left or hit < 2:
        return "wrong, but sure"
    return "right" if hit == len(problems) else "partly"


def mark(incident: str, state: State, causes: Iterable[Cause]) -> str:
    """right, partly, can't tell, no answer, or the worst one: wrong, but sure."""
    expected, causes = INCIDENTS[incident], list(causes)
    if state == "can't tell":
        return "right" if expected == Expected() else "can't tell"
    if state != "cause found" or not causes:
        return "no answer"
    if expected.problems:
        return _storm(expected.problems, causes)
    first = causes[0]
    if expected.change:
        return "right" if (first.change or "").startswith(expected.change) else "wrong, but sure"
    return "right" if expected.family and first.change is None and first.family == expected.family and _is_there(expected.names, first) else "wrong, but sure"
