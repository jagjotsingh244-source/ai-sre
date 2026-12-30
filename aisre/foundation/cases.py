"""One whole case, from its alarm to its report. It only puts the boxes in their order."""

import json
import threading
import time
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Any

from aisre.check.all_checks import Outcome, check_all, named_in
from aisre.foundation.forms import Case, NextTo, Receipt, State, Step
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.gate.lines import Gate
from aisre.gateway.door import AIDown, Door, LimitReached, Send, Stop
from aisre.gateway.gemini import gemini
from aisre.gateway.money import may_start, warning
from aisre.intake.clock import freeze
from aisre.intake.records import records_of
from aisre.investigate.first_look import Measured, first_look, measure
from aisre.investigate.loop import INVESTIGATED, NOT_CHECKED, Investigation, this_run
from aisre.judge.side_by_side import left_out, side_by_side
from aisre.judge.weigh import JOB, Verdict, cant_tell, weigh
from aisre.memory.hint import HINT, NO_MEMORY, for_the_ai, hint_for, in_words
from aisre.receipts.make import Receipts
from aisre.report.warn import warnings
from aisre.report.write import write
from aisre.timeline.store import AGAIN, OPENED, WAITS, WENT_ON, Answered, DatabaseDown, Store

CHECKED, ONCE_MORE = "checked", "one more try"
NO_SECOND = "There was no second try"


def open_desk(case: Case, settings: Settings, **more: int) -> Receipts:
    """The records of a case that already has its clock. The database gives its times in the zone of the computer, so UTC comes back here."""
    if case.frozen_at is None:
        raise Refused("This case was never started")
    return Receipts(case.alarm, records_of(case.alarm, settings), case.frozen_at.astimezone(UTC), case.live_version, settings, case=case.number, **more)


def work_on(case: Case, store: Store, settings: Settings, send: Send | None = None) -> State:
    """The whole case, piece by piece. A case that was stopped goes on: what's already measured stays, and isn't measured again."""
    one = OneCase(case, store, settings, send)
    while (state := one.next()) is None:
        pass
    return state


def used(steps: list[Step]) -> float:
    """The seconds this run has used. Neither the time while the server was down counts, nor the waiting for the AI."""
    return sum((after.at - before.at).total_seconds() for before, after in pairwise(this_run(steps)) if not {before.kind, after.kind} & {WENT_ON} and before.kind != WAITS)


class OneCase:
    """One case, cut into pieces. Each piece saves what it did and starts from what's saved.
    So it can go on in another process after any of them, and nothing that's saved is measured or paid twice."""

    def __init__(self, case: Case, store: Store, settings: Settings, send: Send | None = None) -> None:
        steps = store.steps(case.number)
        self._goes_on = bool(steps) and steps[-1].kind in (WAITS, WENT_ON)  # else it's opened, or somebody pressed "Try again"
        store.close_left_over(case.number)
        self.case, self.store, self.settings, self._send = case, store, settings, send or gemini(settings)
        self.began = time.monotonic() - (used(steps) if self._goes_on else 0)
        self._desk: Receipts | None = None
        self._one_at_a_time = threading.Lock()

    @property
    def steps(self) -> list[Step]:
        return self.store.steps(self.case.number)

    @property
    def investigated(self) -> bool:
        return any(step.kind == INVESTIGATED for step in self.steps)

    def next(self) -> State | None:
        """The next piece. None if there's more to do, else how the case ended or why it waits."""
        with self._one_at_a_time:
            if (now := self.store.case(self.case.number).state) != "working":
                return now
            try:
                return self._piece()
            except AIDown as down:
                return self._wait(down)
            except Stop as stop:
                return self._stop(str(stop) if not isinstance(stop, LimitReached) else f"Stopped at a limit before there was an answer: {stop}. What's measured is saved")

    def _stop(self, why: str) -> State:
        self.store.add_step(self.case.number, "stopped", seconds=0, text=why)
        return "stopped"

    def _waited(self) -> list[Step]:
        """What happened since the AI last answered."""
        steps = this_run(self.steps)
        return steps[max((place for place, step in enumerate(steps) if step.kind in ("asked the AI", "unusable answer")), default=0):]

    def _wait(self, down: AIDown) -> State:
        """Only the door asks again. This puts the whole case to sleep, and then the door gets one try."""
        since, pauses = self._waited(), self.settings.ai_waits_minutes
        waits, tries = sum(step.kind == WAITS for step in since), sum(step.kind == "no answer" for step in since)
        so_far = f"{tries} time{'s' * (tries != 1)}"
        if not down.again or not pauses:
            return self._stop(str(down))
        if waits == len(pauses):
            return self._stop(f"The AI didn't answer {so_far}, also not after waiting {_and(pauses)} minutes. So there's no cause. What's measured is saved")
        later = f", then after {_and(pauses[waits + 1:])} more" if pauses[waits + 1:] else ". That's the last time"
        self.store.wait_for_ai(self.case.number, f"The AI didn't answer {so_far}. The case tries again by itself in {pauses[waits]:g} minute{'s' * (pauses[waits] != 1)}{later}. "
                               "Everything measured so far is saved. The waiting isn't part of the 3 minutes", datetime.now(UTC) + timedelta(minutes=pauses[waits]))
        return "waiting for the AI"

    def _piece(self) -> State | None:
        if self._desk is None:
            if no := self._open():
                return no
            if not self._goes_on:
                return None
        for door in (self._door, self._judges_door):
            door.tries = 1 if any(step.kind == WAITS for step in self._waited()) else self.settings.ai_tries
        failed = {(step.text or "").partition(" Not checked: ")[0] for step in this_run(self.steps) if step.kind == NOT_CHECKED}
        for found in first_look(self._desk, already={one.question for one in self.store.receipts(self.case.number)} | failed):
            self._save(found)
            return None
        if not self.investigated:
            Investigation(self.case, self._desk, self.store, self.settings, self._door, self.began + self.settings.investigate_seconds, self._hint()).next()
            return None
        return self._judge()

    def _hint(self) -> list[str]:
        """What an old case that began in the same way says to measure first. It's looked for once, after the first five measurements and before the first question."""
        number, kinds = self.case.number, {step.kind for step in self.steps}
        try:
            if HINT in kinds or "asked the AI" in kinds:
                hint = self.store.hint(number)
            elif hint := hint_for(self.store.past_cases(self._desk.frozen_at), self.store.receipts(number)):
                self.store.add_hint(number, HINT, hint, in_words(hint))
        except DatabaseDown:
            raise
        except Exception:  # whatever is wrong with the memory, a case never needs it
            if HINT not in kinds:
                self.store.add_step(number, HINT, seconds=0, text=NO_MEMORY)
            return []
        return for_the_ai(hint) if hint else []

    def _open(self) -> State | None:
        """Why it can't start, or None. The desk is ready then."""
        case, store, settings, steps = self.case, self.store, self.settings, self.steps
        if not self._goes_on and (no := may_start(store, settings)):
            return self._stop(no)
        runs, have = sum(step.kind in (OPENED, AGAIN) for step in steps), store.receipts(case.number)
        try:
            folder = records_of(case.alarm, settings)
            clock = freeze(case.alarm, folder)
        except Refused as no:
            return self._stop(str(no))
        if not self._goes_on:
            store.set_clock(case.number, clock.at, clock.live_version)
            live = f"Version {clock.live_version[:8]} was live then" if clock.live_version else "Nobody wrote down which version was live"
            store.add_step(case.number, AGAIN if runs else OPENED, seconds=0, text=(
                f"Started again. {len(have)} receipts are already there, and it goes on after them" if runs
                else f"Case opened. Clock frozen at {clock.at:%H:%M}. {live}"))
            if told := warning(store, settings):
                store.add_step(case.number, "money", seconds=0, text=told)
        self._desk = Receipts(case.alarm, folder, clock.at, clock.live_version, settings, case=case.number, run=runs + (not self._goes_on),
                              first_number=max((receipt.number for receipt in have), default=0) + 1)
        # Some calls and some money stay back, so there's always a judge
        kept = settings.model_copy(update={"ai_calls_per_case": settings.ai_calls_per_case - settings.judge_calls, "usd_per_case": settings.usd_per_case - settings.judge_usd})
        gate = Gate(self._desk, store, settings)
        self._door, self._judges_door = (Door(case.number, store, limits, self._send, gate.clean) for limits in (kept, settings))
        return None

    def _save(self, found: Measured) -> None:
        if found.receipt:
            self.store.add_measured(found.receipt, found.seconds)
        else:
            self.store.add_step(self.case.number, NOT_CHECKED, found.seconds, text=f"{found.question} Not checked: {found.reason}")

    def _judge(self) -> State:
        return judge(self.case, self._desk, self.began, self.store, self.settings, self._judges_door)


def _and(minutes: Sequence[float]) -> str:
    *first, last = [f"{one:g}" for one in minutes]
    return f"{', '.join(first)} and {last}" if first else last


def judge(case: Case, desk: Receipts, began: float, store: Store, settings: Settings, door: Door) -> State:
    """From the receipts to the report. The judge never sees the steps that hold the first AI's opinion.
    After a crash all of it runs once more, but what's saved is only read: receipts, and what the judge already answered."""
    team, steps = json.loads(settings.team_file.read_text()), store.steps(case.number)
    not_checked = [step.text for step in steps if step.kind == NOT_CHECKED and step.text]
    limit = next((step.text.partition(". The AI picked")[0] for step in steps if step.kind == INVESTIGATED and step.text.startswith("Stopped at a limit")), None)
    if limit:
        not_checked.append(limit)
    if desk.no_code:
        not_checked.append(f"{desk.no_code}. So no change could be checked, and none is blamed")
    failed = {(step.text or "").partition(" Not checked: ")[0] for step in this_run(steps) if step.kind == NOT_CHECKED}

    def ask(question: str, tool: str, **asked: Any) -> Receipt | None:
        """What the checks need goes on a receipt too. What's already measured isn't measured twice."""
        for one in store.receipts(case.number):
            if (one.tool, one.asked) == (tool, asked):
                return one
        if question in failed:
            return None
        found = measure(desk, question, tool, asked, began + settings.case_seconds - time.monotonic())
        if found.receipt:
            store.add_measured(found.receipt, found.seconds)
        else:
            failed.add(question)
            not_checked.append(f"{question} Not checked: {found.reason}")
            store.add_step(case.number, NOT_CHECKED, found.seconds, text=not_checked[-1])
        return found.receipt

    def alarms() -> None:
        """If several services raised an alarm, it can be several problems. The judge needs to see which alarm started when."""
        if len(desk.services) == 1:
            return
        ask("Which alarms went off, and when?", "list_alarms", rang=True)
        for service in desk.services:
            if not desk.has_numbers(service):
                ask(f"What did the alarms of {service} measure?", "read_alarms", service=service, rang=True)
        for service, trouble in desk.earlier_trouble().items():
            if desk.has_numbers(service):  # its errors stand in the logs. Being slow stands only in the numbers
                ask(f"How slow was {service}, from its own first alarm on?", "read_number", service=service, number="p50_ms", start=trouble.isoformat())

    def saved(kind: str, since: int) -> bool:
        return any(step.kind == kind and step.number > since for step in store.steps(case.number))

    over = max((step.number for step in steps if step.kind == "report ready"), default=0)

    def said() -> list[Answered]:
        """What the judge already answered, unless a report was made of it."""
        return [one for one in store.answers(case.number, JOB) if one.step > over]

    def one_try(before: Verdict | None = None, problems: Iterable[str] = ()) -> tuple[Verdict, Outcome, list[NextTo]]:
        side = side_by_side(desk, store.receipts(case.number), ask)
        alarms()
        place = 0 if before is None else 1
        if len(said()) <= place:
            weigh(door, store.receipts(case.number), [*not_checked, *left_out(desk, side)], team["vendors"], began + settings.case_seconds - time.monotonic(), side, before, problems,
                  settings.ai_less_thinking if desk.earlier_trouble() else None)
        answer = said()[place]
        verdict = Verdict.model_validate(answer.form)
        checking, named = time.monotonic(), [change for idea in verdict.causes for change in (idea.change, *named_in(idea.sentence, desk)) if change]
        side = side_by_side(desk, store.receipts(case.number), ask, named)
        outcome = check_all(verdict, desk, store.receipts(case.number), store.steps(case.number), side, team)
        wrong, fell = len(outcome.crossed_out), len(outcome.struck)
        if saved(CHECKED, answer.step):
            return verdict, outcome, side
        store.add_step(case.number, CHECKED, time.monotonic() - checking, text=(
            f"Checks failed: {wrong} thing{'s' * (wrong != 1)} in the answer can't be trusted. {' '.join(f'{problem}.' for problem in outcome.problems)}" if wrong
            else f"Not enough proof. {' '.join(f'{problem}.' for problem in outcome.problems)}" if outcome.missing
            else f"{fell} sentence{'s have' if fell != 1 else ' has'} a real number next to the wrong minutes or name. All else holds. {' '.join(f'{problem}.' for problem in outcome.problems)}" if fell
            else f"All {len(verdict.causes) + sum(map(len, outcome.claims.values()))} causes and claims hold: their receipts are real and gave the same numbers again"))
        return verdict, outcome, side

    if (desk.unseen() or [0])[0]:  # then a receipt shows the whole gap, not only the part in the bad minutes
        ask("Is anything missing in all the records?", "find_gaps", service=desk.start.service if desk.start else desk.services[0], start=desk.records.first.isoformat(), end=desk.records.last.isoformat())
    verdict, outcome, side = one_try()
    if not outcome.holds or outcome.struck:
        first = said()[0].step
        if not saved(ONCE_MORE, first):
            store.add_step(case.number, ONCE_MORE, seconds=0, text="The judge hears what the checks found, and gets one more try")
        try:
            if not any(step.kind == NOT_CHECKED and (step.text or "").startswith(NO_SECOND) for step in store.steps(case.number)):
                second = one_try(verdict, outcome.problems)
                if outcome.holds and second[1].crossed_out:  # a cause that holds isn't lost over one sentence
                    store.add_step(case.number, CHECKED, seconds=0, text="The second answer failed the checks, so the first one stays, without its wrong sentence")
                else:
                    verdict, outcome, side = second
        except Stop as stop:  # no time, calls or money left, or the AI is down. Then the first try stays, with what's wrong in it
            store.add_step(case.number, NOT_CHECKED, seconds=0, text=f"{NO_SECOND}: {stop}")

    sure = not cant_tell(verdict) and not outcome.missing
    alerts = case.alarm.alerts
    separate = [(one.place + 1, change.files if change else [], [*([one.fault_in] if one.fault_in else []), *(alerts[number - 1].service for number in one.alarms if number <= len(alerts))])
                for one, change in outcome.separate]
    report = write(verdict, outcome.claims, outcome.crossed_out, outcome.missing, sure, outcome.blamed, side, [*not_checked, *outcome.not_checked, *left_out(desk, side)],
                   case.alarm, desk.frozen_at.date(), team, settings.known_services, separate)
    blamed = [outcome.blamed] if outcome.blamed and sure and not outcome.crossed_out else []
    hidden = {one.where for one in store.judged(case.number) if not one.allowed}
    report = report.model_copy(update={"crossed_out": [*report.crossed_out, *outcome.struck], "checks": outcome.checks, "warnings": warnings(desk, team, blamed, report.first_action, hidden)})
    store.finish(case.number, outcome.causes, report, outcome.state)
    return outcome.state
