"""The AI picks the next test from what the last one showed. The only place where it chooses its own steps.

Around it is plain code: it counts the tests and the time, refuses the same test twice, and doesn't let the AI finish
before one test could have proven its favourite cause wrong. Everything is read back from the saved steps,
so a case that was stopped goes on exactly where it was.
"""

import time
from itertools import pairwise

from aisre.foundation.forms import Case, Step
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.gateway.door import Door, LimitReached
from aisre.investigate.desk import INSTRUCTIONS, Pick, Round, as_written, desk_text, exactly, question
from aisre.investigate.first_look import measure
from aisre.receipts.make import Receipts
from aisre.timeline.store import Store

PICKED, SINKING, REFUSED, NOT_CHECKED, SENT_BACK, INVESTIGATED = "picked", "tries to sink it", "refused", "not checked", "sent back", "investigated"
WHAT_IT_DID = {"asked the AI", PICKED, SINKING, REFUSED, NOT_CHECKED, SENT_BACK}
NEVER_TRIED = "No test tried to prove its favourite cause wrong"


def picked(steps: list[Step]) -> int:
    return sum(step.kind in (PICKED, SINKING) for step in steps)


def could_sink(steps: list[Step]) -> set[int]:
    """The receipts of tests that were said to be able to sink the favourite cause, before they ran."""
    return {after.receipt for before, after in pairwise(steps) if before.kind == SINKING and after.receipt}


def _says(answer: Round) -> str:
    tests = f"It wants to run {len(answer.tests)} test{'s' * (len(answer.tests) != 1)}" if answer.tests else "It says that it's done"
    return f"{tests}. Its favourite cause right now: {answer.favourite}" if answer.favourite else f"{tests}. It has no favourite cause yet"


class Investigation:
    def __init__(self, case: Case, desk: Receipts, store: Store, settings: Settings, door: Door, ends: float) -> None:
        self._case, self._desk, self._store, self._settings, self._door, self._ends = case, desk, store, settings, door, ends
        self._failed: list[tuple[str, dict]] = []  # only in memory: after a restart, a second try is fine

    def run(self) -> None:
        """Ends with "investigated", also at a limit. If the AI or the money is gone, the door's Stop goes on to whoever called."""
        try:
            why = self._rounds()
        except LimitReached as limit:
            why = self._cut(str(limit))
        steps = self._store.steps(self._case.number)
        self._note(INVESTIGATED, f"{why}. The AI picked {picked(steps)} test{'s' * (picked(steps) != 1)}, and there are "
                                 f"{len(self._store.receipts(self._case.number))} receipts. The part that names the cause from them isn't built yet")

    def _note(self, kind: str, text: str) -> None:
        self._store.add_step(self._case.number, kind, seconds=0, text=text)

    def _left(self) -> float:
        return self._ends - time.monotonic()

    def _limit(self) -> str | None:
        """Why no test may run any more."""
        if picked(self._store.steps(self._case.number)) >= self._settings.picked_tests_per_case:
            return f"all {self._settings.picked_tests_per_case} picked tests are used up"
        return "the time is up" if self._left() <= 0 else None

    def _cut(self, limit: str) -> str:
        if not could_sink(self._store.steps(self._case.number)):
            self._note(NOT_CHECKED, NEVER_TRIED)
        return f"Stopped at a limit: {limit}"

    def _rounds(self) -> str:
        while not (limit := self._limit()):
            answer = self._ask()
            if answer.tests:
                self._run(answer.tests)
                continue
            steps = self._store.steps(self._case.number)
            if answer.favourite is None or answer.sink_test in could_sink(steps):
                return "Done investigating"
            if any(step.kind == SENT_BACK for step in steps):
                self._note(NOT_CHECKED, NEVER_TRIED)
                return "Done investigating"
            able = ", ".join(f"R{number}" for number in sorted(could_sink(steps)))
            self._note(SENT_BACK, "Not done yet. First, one test must be one that could prove the favourite cause wrong, and sink_test must name its receipt. "
                       + (f"These were such tests: {able}" if able else "There was no such test so far"))
        return self._cut(limit)

    def _ask(self) -> Round:
        steps, limits = self._store.steps(self._case.number), self._settings
        text = desk_text(self._case.alarm, self._desk, self._store.receipts(self._case.number), [step for step in steps if step.kind in WHAT_IT_DID],
                         limits.known_services, limits.picked_tests_per_case - picked(steps), self._left())
        return self._door.ask("investigate", INSTRUCTIONS, text, Round, _says, self._left())

    def _run(self, tests: list[Pick]) -> None:
        for pick in tests:
            try:
                asked, reason = exactly(pick, self._desk), None
                words = question(pick.tool, asked)
            except Refused as no:
                asked, reason = as_written(pick), str(no)
                words = f"{pick.tool} with {', '.join(f'{name} {value}' for name, value in asked.items()) or 'nothing filled in'}."
            if limit := self._limit():
                self._note(NOT_CHECKED, f"{words} Not checked: {limit}")
                continue
            twin = next((one for one in self._store.receipts(self._case.number) if (one.tool, one.asked) == (pick.tool, asked)), None)
            if twin:
                self._note(REFUSED, f"{words} Refused: that's already measured, see R{twin.number}")
                continue
            if (pick.tool, asked) in self._failed:
                self._note(REFUSED, f"{words} Refused: the same test already failed. {reason or 'It would fail again'}")
                continue
            sinks = f". It would prove the favourite wrong if: {pick.would_sink.rstrip('.')}" if pick.would_sink else ""
            self._note(SINKING if sinks else PICKED, f"{words} It could show: {pick.could_show.rstrip('.')}{sinks}")
            if reason is None:
                found = measure(self._desk, words, pick.tool, asked)
                if found.receipt:
                    self._store.add_measured(found.receipt, found.seconds)
                    continue
                reason = found.reason
            self._failed.append((pick.tool, asked))
            self._note(NOT_CHECKED, f"{words} Not checked: {reason}")
