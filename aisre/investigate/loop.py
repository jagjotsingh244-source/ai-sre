"""The AI picks the next test from what the last one showed. The only place where it chooses its own steps.

Around it is plain code: it counts the tests and the time, refuses the same test twice, and doesn't let the AI finish
before one test could have proven its favourite cause wrong. Everything is read back from the saved steps,
so a case that was stopped goes on exactly where it was.
"""

import time
from collections.abc import Iterable
from itertools import pairwise

from aisre.foundation.forms import Case, Step
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.gateway.door import Door, LimitReached
from aisre.investigate.desk import INSTRUCTIONS, Pick, Round, as_written, desk_text, exactly, question
from aisre.investigate.first_look import measure
from aisre.receipts.make import Receipts
from aisre.timeline.store import AGAIN, OPENED, WENT_ON, Store

PICKED, SINKING, REFUSED, NOT_CHECKED, SENT_BACK, INVESTIGATED = "picked", "tries to sink it", "refused", "not checked", "sent back", "investigated"
WHAT_IT_DID = {"asked the AI", PICKED, SINKING, REFUSED, NOT_CHECKED, SENT_BACK}
JOB = "investigate"
NEVER_TRIED = "No test tried to prove its favourite cause wrong"


def picked(steps: list[Step]) -> int:
    return sum(step.kind in (PICKED, SINKING) for step in steps)


def this_run(steps: list[Step]) -> list[Step]:
    """The steps since the case was opened, or since somebody last pressed "Try again"."""
    return steps[max((place for place, step in enumerate(steps) if step.kind in (OPENED, AGAIN)), default=0):]


def could_sink(steps: list[Step]) -> set[int]:
    """The receipts of tests that were said to be able to sink the favourite cause, before they ran."""
    steps = [step for step in steps if step.kind not in (WENT_ON, "no answer")]  # a crash between the two changes nothing
    return {after.receipt for before, after in pairwise(steps) if before.kind == SINKING and after.receipt}


def _says(answer: Round) -> str:
    tests = f"It wants to run {len(answer.tests)} test{'s' * (len(answer.tests) != 1)}" if answer.tests else "It says that it's done"
    return f"{tests}. Its favourite cause right now: {answer.favourite}" if answer.favourite else f"{tests}. It has no favourite cause yet"


class Investigation:
    """One piece at a time: a question to the AI, or one of the tests it picked. Each piece starts from what's saved, never from memory."""

    def __init__(self, case: Case, desk: Receipts, store: Store, settings: Settings, door: Door, ends: float, hint: Iterable[str] = ()) -> None:
        self._hint = list(hint)
        self._case, self._desk, self._store, self._settings, self._door, self._ends = case, desk, store, settings, door, ends

    def next(self) -> None:
        """Ends with "investigated", also at a limit. If the AI or the money is gone, the door's Stop goes on to whoever called."""
        try:
            why = self._piece()
        except LimitReached as limit:
            why = self._cut(str(limit))
        if why is None:
            return
        steps = self._steps()
        self._note(INVESTIGATED, f"{why}. The AI picked {picked(steps)} test{'s' * (picked(steps) != 1)}, and there are "
                                 f"{len(self._store.receipts(self._case.number))} receipts")

    def _steps(self) -> list[Step]:
        return self._store.steps(self._case.number)

    def _note(self, kind: str, text: str) -> None:
        self._store.add_step(self._case.number, kind, seconds=0, text=text)

    def _left(self) -> float:
        return self._ends - time.monotonic()

    def _limit(self) -> str | None:
        """Why no test may run any more."""
        if picked(self._steps()) >= self._settings.picked_tests_per_case:
            return f"all {self._settings.picked_tests_per_case} picked tests are used up"
        return "the time is up" if self._left() <= 0 else None

    def _cut(self, limit: str) -> str:
        if not could_sink(self._steps()):
            self._note(NOT_CHECKED, NEVER_TRIED)
        return f"Stopped at a limit: {limit}"

    def _piece(self) -> str | None:
        """Why the investigation is over, or None if there's more to do."""
        steps, answers = self._steps(), self._store.answers(self._case.number, JOB)
        if answers:
            answer, since = Round.model_validate(answers[-1].form), [step for step in steps if step.number > answers[-1].step]
            for pick in answer.tests:
                if self._run(pick, since):
                    return None
            if not answer.tests and not any(step.kind == SENT_BACK for step in since):
                return self._done(answer, steps)
        if limit := self._limit():
            return self._cut(limit)
        self._ask()
        return None

    def _done(self, answer: Round, steps: list[Step]) -> str | None:
        """It says that it's done. That only counts if one test could have proven its favourite wrong."""
        if answer.favourite is None or answer.sink_test in could_sink(steps):
            return "Done investigating"
        if any(step.kind == SENT_BACK for step in steps):
            self._note(NOT_CHECKED, NEVER_TRIED)
            return "Done investigating"
        able = ", ".join(f"R{number}" for number in sorted(could_sink(steps)))
        self._note(SENT_BACK, "Not done yet. First, one test must be one that could prove the favourite cause wrong, and sink_test must name its receipt. "
                   + (f"These were such tests: {able}" if able else "There was no such test so far"))
        return None

    def _ask(self) -> Round:
        steps, limits = self._steps(), self._settings
        text = desk_text(self._case.alarm, self._desk, self._store.receipts(self._case.number), [step for step in steps if step.kind in WHAT_IT_DID],
                         limits.known_services, limits.picked_tests_per_case - picked(steps), self._left(), self._hint)
        return self._door.ask(JOB, INSTRUCTIONS, text, Round, _says, self._left())

    def _run(self, pick: Pick, since: list[Step]) -> bool:
        """One picked test. False if it's done already. since: the steps after the answer that picked it."""
        try:
            asked, reason = exactly(pick, self._desk), None
            words = question(pick.tool, asked)
        except Refused as no:
            asked, reason = as_written(pick), str(no)
            words = f"{pick.tool} with {', '.join(f'{name} {value}' for name, value in asked.items()) or 'nothing filled in'}."
        about = [step.kind for step in since if (step.text or "").startswith(f"{words} ")]
        twin = next((one for one in self._store.receipts(self._case.number) if (one.tool, one.asked) == (pick.tool, asked)), None)
        started = PICKED in about or SINKING in about
        if REFUSED in about or NOT_CHECKED in about or (started and twin):
            return False
        if not started:
            if limit := self._limit():
                self._note(NOT_CHECKED, f"{words} Not checked: {limit}")
                return True
            if twin:
                self._note(REFUSED, f"{words} Refused: that's already measured, see R{twin.number}")
                return True
            if any(step.kind == NOT_CHECKED and (step.text or "").startswith(f"{words} Not checked: ") for step in this_run(self._steps())):  # in another run, a second try is fine
                self._note(REFUSED, f"{words} Refused: the same test already failed. {reason or 'It would fail again'}")
                return True
            sinks = f". It would prove the favourite wrong if: {pick.would_sink.rstrip('.')}" if pick.would_sink else ""
            self._note(SINKING if sinks else PICKED, f"{words} It could show: {pick.could_show.rstrip('.')}{sinks}")
        if reason is None:
            found = measure(self._desk, words, pick.tool, asked, self._left())
            if found.receipt:
                self._store.add_measured(found.receipt, found.seconds)
                return True
            reason = found.reason
        self._note(NOT_CHECKED, f"{words} Not checked: {reason}")
        return True
