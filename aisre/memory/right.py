"""Was it right? On a finished case the owner says right, or wrong with the real cause. Without that, nothing is remembered.

Finished isn't the same as right. The newest answer counts, and older ones stay in the list.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from aisre.foundation.forms import AboutACase, Case
from aisre.foundation.refused import Refused
from aisre.memory.past import for_people, remember
from aisre.proof.practice import INCIDENTS, LOCKED
from aisre.timeline.store import Store

FINISHED = ("cause found", "can't tell", "checks failed")


def why_not(case: Case) -> str | None:
    """Why nothing can be learned from this case, or None."""
    if case.state not in FINISHED:
        return "Only a finished case has an answer to judge"
    if case.alarm.incident in LOCKED:
        return f"{case.alarm.incident} is one of the four locked incidents. They test every new version, so nothing is learned from them"
    if not case.alarm.of_our_shop and case.alarm.incident not in INCIDENTS:
        return "This isn't a practice incident. It could be one of the exam, so nothing is learned from it"
    return None


def say(store: Store, number: int, right: bool, cause: str | None = None, clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
    case, cause = store.case(number), (cause or "").strip()
    if case is None:
        raise Refused(f"There's no case {number}")
    if no := why_not(case):
        raise Refused(no)
    if not right and not cause:
        raise Refused("Say what the real cause was. Else there's nothing to learn from it")
    now, causes = clock(), store.causes(number)
    found = causes[0] if right and causes and case.state == "cause found" else None
    past = remember(case, store.receipts(number), found.sentence if found else cause, found, now) if found or not right else None
    store.add_answer(AboutACase(case=number, right=right, cause=None if right else cause, at=now), past)


def status(store: Store, case: Case) -> dict[str, Any]:
    """What the page shows. Everybody can read it, and only the owner can answer."""
    no, answers = why_not(case), store.answers_about(case.number)
    said = answers[-1] if answers else None
    return {"ask": no is None, "why_not": no, "said": said and ("right" if said.right else "wrong"), "cause": said and said.cause, "remembers": _remembers(store, case.number) if said else []}


def _remembers(store: Store, number: int) -> list[str]:
    if (past := store.past_case(number)) is None:
        return ["Nothing: there's no cause, or no failing start that a new case could be compared with"]
    most = max(past.errors, key=past.errors.__getitem__)
    return [f"{past.part} broke first, with the error \"{most}\"", f"The cause: {past.cause}",
            f"What found it: {for_people(past.tests)}" if past.tests else "No test found it, because the answer was wrong"]
