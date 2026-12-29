"""Watches after every change until there's an answer, and saves it. It only looks at the shop, and has no key for it.

Everything it needs stands in the database and in the shop's own minutes. So after a restart it simply counts again.
"""

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple

from aisre.approvals.rules import ENDED
from aisre.foundation.forms import Case, Decision, Recovery
from aisre.foundation.settings import Settings
from aisre.recovery.count import IN_A_ROW, judge
from aisre.shop.minutes import MINUTE
from aisre.timeline.store import DatabaseDown, Store

TITLES = {"fixed": "Fixed", "not fixed": "Not fixed", "too few to tell": "Too few customers to tell"}
RULE = "Under 1% of the real checkouts may fail, at normal speed, for 5 minutes in a row. The shop's own \"I'm healthy\" doesn't count."
GONE = timedelta(minutes=40)  # the shop keeps its last 45 minutes


class Made(NamedTuple):
    """The last change of a case."""
    case: Case
    done: Decision


class Recoveries:
    def __init__(self, store: Store, settings: Settings, look: Callable[[], dict[str, Any]], clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        """look: asks the practice shop how it's doing. It's never told anything."""
        self._store, self._settings, self._look, self._clock = store, settings, look, clock
        self._ended = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._work, daemon=True, name="did it help").start()

    def close(self) -> None:
        self._ended.set()

    def _work(self) -> None:
        while not self._ended.wait(self._settings.look_at_shop_every):
            try:
                self.look_once()
            except DatabaseDown:
                pass
            except Exception as error:
                logging.getLogger(__name__).error("The recovery check goes on after: %s", type(error).__name__)

    def look_once(self) -> None:
        for number in self._store.not_judged_yet():
            made = self._last_change(number)
            if made and not self._too_old(made) and (said := self._count(made)).answer:
                self._store.add_recovery(number, said)

    def _last_change(self, number: int) -> Made | None:
        done = next((one for one in reversed(self._store.decisions(number)) if one.what in ENDED), None)
        return Made(self._store.case(number), done) if done else None

    def _too_old(self, made: Made) -> bool:
        return self._clock() - made.done.at > GONE

    def _count(self, made: Made) -> Recovery:
        shop, done = self._look(), made.done
        fixed = shop.get("fixed") or {}
        since = datetime.fromisoformat(fixed["at"]) if fixed.get("number") == done.fix else done.at  # the shop knows best when it was
        alarm = made.case.alarm.model_dump(mode="json")
        return judge(shop | {"alarm": alarm}, since, done.version or "", self._clock()).model_copy(update={"fix": done.fix})

    # In the words that the page and the terminal both show

    def status(self, number: int) -> dict[str, Any] | None:
        """None: no change was made in this case."""
        made = self._last_change(number)
        if made is None:
            return None
        kept = next((one for one in reversed(self._store.recoveries(number)) if one.fix == made.done.fix), None)
        if kept is None and self._too_old(made):
            return _words(None, ["The app was off after the change, and the shop's minutes from then are gone."], "Nobody watched this one")
        said = kept or self._count(made)
        return in_words(said, self._took(made, said))

    def _took(self, made: Made, said: Recovery) -> list[str]:
        """From the alarm to "fixed", and how much of it was waiting for a person."""
        alarm, tried = made.case.alarm, next((one for one in reversed(self._store.fixes(made.case.number)) if one.fix and one.fix.fingerprint == made.done.fingerprint), None)
        rang = alarm.received_at or alarm.alerts[0].fired_at
        yes = next((one for one in reversed(self._store.decisions(made.case.number)) if one.fix == made.done.fix and one.what == "second yes"), None)
        if said.answer != "fixed" or rang is None or tried is None or yes is None or tried.fix.undoes:
            return []
        return [f"From the alarm to here: {minutes(said.minutes[-1].at + MINUTE - rang)}. It waited {minutes(yes.at - tried.at)} of that for the two yeses."]


def minutes(time: timedelta) -> str:
    whole = round(time / MINUTE)
    return f"{whole} minute{'s' * (whole != 1)}"


def _words(said: Recovery | None, says: list[str], title: str) -> dict[str, Any]:
    minutes = [{"minute": one.at.astimezone(UTC).isoformat(), "checkouts": one.checkouts or None, "failures": one.failed} for one in said.minutes] if said else []
    answer = said.answer if said else None
    return {"title": title, "answer": answer, "says": says, "good": min(said.good, IN_A_ROW) if said else 0, "of": IN_A_ROW, "watching": said is not None and answer is None, "minutes": minutes, "undo": answer is not None}


def in_words(said: Recovery, took: list[str] = ()) -> dict[str, Any]:
    if said.answer is None:
        return _words(said, [RULE], f"{min(said.good, IN_A_ROW)} of {IN_A_ROW} good minutes")
    says = [f"{said.why}.", *took]
    if said.answer == "not fixed":
        says.append("The case is back with you. Undoing the fix is a new fix, and it needs two new yeses.")
    if said.answer == "too few to tell":
        says.append('So this isn\'t "fixed", and nobody should call it that.')
    return _words(said, says, TITLES[said.answer])
