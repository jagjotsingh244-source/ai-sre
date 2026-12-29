"""One whole case, from its alarm to its report. It only puts the boxes in their order."""

import json
import time
from collections.abc import Iterable
from datetime import UTC
from typing import Any, NamedTuple

from aisre.check.all_checks import Outcome, check_all, named_in
from aisre.foundation.forms import Case, NextTo, Receipt, State
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.gateway.door import Door, LimitReached, Send, Stop
from aisre.gateway.gemini import gemini
from aisre.gateway.money import may_start, warning
from aisre.intake.clock import freeze
from aisre.intake.records import find_records
from aisre.investigate.first_look import first_look, measure
from aisre.investigate.loop import INVESTIGATED, NOT_CHECKED, Investigation
from aisre.judge.side_by_side import left_out, side_by_side
from aisre.judge.weigh import Verdict, cant_tell, weigh
from aisre.receipts.make import Receipts
from aisre.report.warn import warnings
from aisre.report.write import write
from aisre.timeline.store import Store

OPENED, AGAIN = "case opened", "started again"


class Ready(NamedTuple):
    """An investigated case. Now it can be judged."""
    desk: Receipts
    began: float


def open_desk(case: Case, settings: Settings, **more: int) -> Receipts:
    """The records of a case that already has its clock. The database gives its times in the zone of the computer, so UTC comes back here."""
    if case.frozen_at is None:
        raise Refused("This case was never started")
    return Receipts(case.alarm, find_records(case.alarm, settings.incidents_folder), case.frozen_at.astimezone(UTC), case.live_version, settings, case=case.number, **more)


def work_on(case: Case, store: Store, settings: Settings, send: Send | None = None) -> State:
    """A case that was stopped goes on: what's already measured stays, and isn't measured again."""
    ready = look_into(case, store, settings, send)
    if ready is None:
        return "stopped"
    try:
        return judge(case, ready, store, settings, send)
    except Stop as stop:
        text = str(stop) if not isinstance(stop, LimitReached) else f"Stopped at a limit before there was an answer: {stop}. What's measured is saved"
        store.add_step(case.number, "stopped", seconds=0, text=text)
        return "stopped"


def look_into(case: Case, store: Store, settings: Settings, send: Send | None = None) -> Ready | None:
    """The first look, and then the tests the AI picks. None if it had to stop."""
    began = time.monotonic()
    if no := may_start(store, settings):
        store.add_step(case.number, "stopped", seconds=0, text=no)
        return None
    runs = sum(step.kind in (OPENED, AGAIN) for step in store.steps(case.number))
    have = store.receipts(case.number)
    try:
        folder = find_records(case.alarm, settings.incidents_folder)
        clock = freeze(case.alarm, folder)
    except Refused as no:
        store.add_step(case.number, "stopped", seconds=0, text=str(no))
        return None
    store.set_clock(case.number, clock.at, clock.live_version)
    live = f"Version {clock.live_version[:8]} was live then" if clock.live_version else "Nobody wrote down which version was live"
    store.add_step(case.number, AGAIN if runs else OPENED, seconds=0, text=(
        f"Started again. {len(have)} receipts are already there, and it goes on after them" if runs
        else f"Case opened. Clock frozen at {clock.at:%H:%M}. {live}"))

    if told := warning(store, settings):
        store.add_step(case.number, "money", seconds=0, text=told)

    receipts = Receipts(case.alarm, folder, clock.at, clock.live_version, settings, case=case.number, run=runs + 1,
                        first_number=max((receipt.number for receipt in have), default=0) + 1)
    for found in first_look(receipts, already={receipt.question for receipt in have}):
        if found.receipt:
            store.add_measured(found.receipt, found.seconds)
        else:
            store.add_step(case.number, "not checked", found.seconds, text=f"{found.question} Not checked: {found.reason}")

    if any(step.kind == INVESTIGATED for step in store.steps(case.number)):
        return Ready(receipts, began)
    # Some calls and some money stay back, so there's always a judge
    kept = settings.model_copy(update={"ai_calls_per_case": settings.ai_calls_per_case - settings.judge_calls, "usd_per_case": settings.usd_per_case - settings.judge_usd})
    door = Door(case.number, store, kept, send or gemini(settings))
    try:
        Investigation(case, receipts, store, settings, door, began + settings.investigate_seconds).run()
    except Stop as stop:
        store.add_step(case.number, "stopped", seconds=0, text=str(stop))
        return None
    return Ready(receipts, began)


def judge(case: Case, ready: Ready, store: Store, settings: Settings, send: Send | None = None) -> State:
    """From the receipts to the report. The judge never sees the steps that hold the first AI's opinion."""
    desk, team, steps = ready.desk, json.loads(settings.team_file.read_text()), store.steps(case.number)
    not_checked = [step.text for step in steps if step.kind == NOT_CHECKED and step.text]
    limit = next((step.text.partition(". The AI picked")[0] for step in steps if step.kind == INVESTIGATED and step.text.startswith("Stopped at a limit")), None)
    if limit:
        not_checked.append(limit)
    if desk.no_code:
        not_checked.append(f"{desk.no_code}. So no change could be checked, and none is blamed")
    door = Door(case.number, store, settings, send or gemini(settings))
    failed = []

    def ask(question: str, tool: str, **asked: Any) -> Receipt | None:
        """What the checks need goes on a receipt too. What's already measured isn't measured twice."""
        for one in store.receipts(case.number):
            if (one.tool, one.asked) == (tool, asked):
                return one
        if (tool, asked) in failed:
            return None
        found = measure(desk, question, tool, asked)
        if found.receipt:
            store.add_measured(found.receipt, found.seconds)
        else:
            failed.append((tool, asked))
            not_checked.append(f"{question} Not checked: {found.reason}")
            store.add_step(case.number, "not checked", found.seconds, text=not_checked[-1])
        return found.receipt

    def alarms() -> None:
        """If several services raised an alarm, it can be several problems. The judge needs to see which alarm started when."""
        if len(desk.services) == 1:
            return
        ask("Which alarms went off, and when?", "list_alarms")
        for service in desk.services:
            if not desk.has_numbers(service):
                ask(f"What did the alarms of {service} measure?", "read_alarms", service=service)
        for service, trouble in desk.earlier_trouble().items():
            if desk.has_numbers(service):  # its errors stand in the logs. Being slow stands only in the numbers
                ask(f"How slow was {service}, from its own first alarm on?", "read_number", service=service, number="p50_ms", start=trouble.isoformat())

    def one_try(before: Verdict | None = None, problems: Iterable[str] = ()) -> tuple[Verdict, Outcome, list[NextTo]]:
        side = side_by_side(desk, store.receipts(case.number), ask)
        alarms()
        verdict = weigh(door, store.receipts(case.number), [*not_checked, *left_out(desk, side)], team["vendors"], ready.began + settings.case_seconds - time.monotonic(), side, before, problems,
                        settings.ai_less_thinking if desk.earlier_trouble() else None)
        began, named = time.monotonic(), [change for idea in verdict.causes for change in (idea.change, *named_in(idea.sentence, desk)) if change]
        side = side_by_side(desk, store.receipts(case.number), ask, named)
        outcome = check_all(verdict, desk, store.receipts(case.number), store.steps(case.number), side, team)
        wrong = len(outcome.crossed_out)
        store.add_step(case.number, "checked", time.monotonic() - began, text=(
            f"Checks failed: {wrong} thing{'s' * (wrong != 1)} in the answer can't be trusted. {' '.join(f'{problem}.' for problem in outcome.problems)}" if wrong
            else f"Not enough proof. {' '.join(f'{problem}.' for problem in outcome.missing)}" if outcome.missing
            else f"All {len(verdict.causes) + sum(map(len, outcome.claims.values()))} causes and claims hold: their receipts are real and gave the same numbers again"))
        return verdict, outcome, side

    if (desk.unseen() or [0])[0]:  # then a receipt shows the whole gap, not only the part in the bad minutes
        ask("Is anything missing in all the records?", "find_gaps", service=desk.start.service if desk.start else desk.services[0], start=desk.records.first.isoformat(), end=desk.records.last.isoformat())
    verdict, outcome, side = one_try()
    if outcome.crossed_out or (outcome.missing and not cant_tell(verdict)):
        store.add_step(case.number, "one more try", seconds=0, text="The judge hears what the checks found, and gets one more try")
        try:
            verdict, outcome, side = one_try(verdict, outcome.problems)
        except Stop as stop:  # no time, calls or money left, or the AI is down. Then the first try stays, with what's wrong in it
            store.add_step(case.number, NOT_CHECKED, seconds=0, text=f"There was no second try: {stop}")

    for cause in outcome.causes:
        store.add_cause(case.number, cause)
    sure = not cant_tell(verdict) and not outcome.missing
    alerts = case.alarm.alerts
    separate = [(one.place + 1, change.files if change else [], [*([one.fault_in] if one.fault_in else []), *(alerts[number - 1].service for number in one.alarms if number <= len(alerts))])
                for one, change in outcome.separate]
    report = write(verdict, outcome.claims, outcome.crossed_out, outcome.missing, sure, outcome.blamed, side, [*not_checked, *outcome.not_checked, *left_out(desk, side)],
                   case.alarm, desk.frozen_at.date(), team, settings.known_services, separate)
    blamed = [outcome.blamed] if outcome.blamed and sure and not outcome.crossed_out else []
    store.add_report(case.number, report.model_copy(update={"checks": outcome.checks, "warnings": warnings(desk, team, blamed, report.first_action)}))
    store.add_step(case.number, "report ready", seconds=0, text="Report ready")
    return outcome.state
