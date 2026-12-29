"""Two yeses. First: it's the right fix. Then the last look, and at least 60 seconds later: do it now. Each one needs your own code.

This only writes down what a person said. It can't change the shop.
"""

import hmac
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, NamedTuple

from aisre.approvals.rules import ENDED, GOING_ON, Standing, fix_number, must_be_tested, standing
from aisre.foundation.forms import Decision, Fix
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.lab.fingerprint import short
from aisre.timeline.store import Store

NOT_HERE = "Repairs only run on the owner's Mac"
NO_CODE = "There's no approval code yet. The owner picks one and puts it into .env as APPROVAL_CODE"


class WrongCode(Exception):
    def __init__(self) -> None:
        super().__init__("Wrong approval code. Nothing was approved")


class Open(NamedTuple):
    """The newest fix of a case, and everything that was decided in it."""
    fix: Fix
    number: str
    decisions: list[Decision]

    def own(self) -> list[Decision]:
        return [one for one in self.decisions if one.fix == self.number and one.fingerprint == self.fix.fingerprint]


def newest(store: Store, case: int) -> Open | None:
    """Fresh from the database, each time."""
    fixes, decisions = store.fixes(case), store.decisions(case)
    if not fixes or fixes[-1].fix is None:
        return None
    return Open(fixes[-1].fix, fix_number(case, len(fixes), fixes[-1].fix), decisions)


def _clock(at: datetime) -> str:
    return f"{at.astimezone(UTC):%H:%M:%S}"


def _after(fix: Fix) -> str:
    return {"go back": f"It goes to version {fix.target[:8]}", "undo one change": f"It gets a new version without change {fix.target[:8]}", "switch off": f"It gets a new version with {fix.target} switched off",
            "undo the fix": f"It goes back to version {fix.target[:8]}, as it was before the fix"}[fix.kind]


class Approvals:
    def __init__(self, store: Store, settings: Settings, live_version: Callable[[], str], clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        """live_version: asks the practice shop what it runs right now. Raises Refused if it doesn't answer."""
        self._store, self._settings, self._live_version, self._clock = store, settings, live_version, clock
        self._one_at_a_time = threading.Lock()

    def _possible(self, fix: Fix, decisions: list[Decision]) -> None:
        if self._settings.practice_shop is None:
            raise Refused(NOT_HERE)
        if self._settings.approval_code is None:
            raise Refused(NO_CODE)
        if fix.shop != self._settings.name_of_practice_shop:
            raise Refused("This fix is for another shop")
        must_be_tested(fix, decisions)

    def _open(self, case: int, fingerprint: str) -> Open:
        found = newest(self._store, case)
        if found is None:
            raise Refused("This case has no fix")
        if not hmac.compare_digest(found.fix.fingerprint.encode(), fingerprint.encode()):
            raise Refused("The fix changed in the meantime. Look at the new one first")
        whats = {one.what for one in found.own()}
        if "no" in whats:
            raise Refused("You said no to this fix")
        if whats & set(ENDED):
            raise Refused("This fix is done already")
        return found

    def standing(self, case: int) -> Standing:
        found = newest(self._store, case)
        return standing(found.decisions, found.number, found.fix.fingerprint, self._clock())

    def yes(self, case: int, which: Literal[1, 2], code: str, fingerprint: str, version: str) -> None:
        """version: the one that the page showed in the last look."""
        with self._one_at_a_time:
            found = self._open(case, fingerprint)
            fix = found.fix
            self._possible(fix, found.decisions)
            if not hmac.compare_digest(code.encode(), self._settings.approval_code.get_secret_value().encode()):
                raise WrongCode
            now, live = self._clock(), self._live_version()
            stands = standing(found.decisions, found.number, fix.fingerprint, now)
            if stands.second or (own := found.own()) and own[-1].what in ("sent", "unknown"):
                raise Refused("Both yeses are there already")
            if live != fix.for_version:
                raise Refused(self._other_version(fix, live))
            if which == 1 and stands.first:
                raise Refused("The first yes is there already")
            if which == 2:
                if stands.first is None:
                    raise Refused(f"There's no first yes that counts. {stands.why}")
                if self._wait(stands.first, now) > 0:
                    raise Refused(f"The second yes comes at least {self._settings.seconds_between_yeses} seconds after the first one. Take the last look first")
                if version != live:
                    raise Refused("The last look showed another version. Look again first")
            self._add(case, found, "first yes" if which == 1 else "second yes", now, version=live)

    def no(self, case: int, fingerprint: str) -> None:
        """It counts at once and needs no code. The case goes back to the lab, which looks for another way."""
        with self._one_at_a_time:
            found = self._open(case, fingerprint)
            if (own := found.own()) and own[-1].what in ("sent", "unknown"):
                raise Refused("It's too late for a no: the change is on its way already")
            self._add(case, found, "no", self._clock())

    def _add(self, case: int, found: Open, what: str, now: datetime, version: str | None = None) -> None:
        until = now + timedelta(minutes=self._settings.yes_minutes) if what.endswith("yes") else None
        self._store.add_decision(case, Decision(what=what, who=self._settings.approver, at=now, until=until, fix=found.number, fingerprint=found.fix.fingerprint, target=found.fix.shop, version=version))

    def _wait(self, first: Decision, now: datetime) -> int:
        """Whole seconds until the second yes opens."""
        return max(0, -int(-(self._settings.seconds_between_yeses - (now - first.at).total_seconds()) // 1))

    @staticmethod
    def _other_version(fix: Fix, live: str) -> str:
        return f"The shop runs version {live[:8]} now, and this fix is only for version {fix.for_version[:8]}. So no yes counts for it"

    # In the words that the page and the terminal both show

    def status(self, case: int) -> dict[str, Any] | None:
        """ask: which yes is next. None: there's nothing to say yes to."""
        found = newest(self._store, case)
        if found is None:
            return None
        fix, now, own = found.fix, self._clock(), found.own()
        stands = standing(found.decisions, found.number, fix.fingerprint, now)
        last, live, look, says, ask = own[-1] if own else None, None, None, [], None
        stopped = [f"{last.why}. Both yeses are gone."] if last and last.what == "refused" else []
        if last and last.what == "no":
            stage, title, says = ("kept", "You said no", ["The fix stays. Nothing was changed."]) if fix.undoes else ("no", "You said no", ["The lab looks for another way. Nothing was changed."])
        elif last and last.what in ENDED:
            stage, title, says = "done", "The change is done", [last.why or f"Our practice shop runs version {(last.version or '')[:8]} now.", "It happened once, and it can't happen again."]
        elif last and last.what == "unknown":
            stage, title, says = "unknown", "Nobody knows yet whether it's done", ["The shop didn't answer. The Dispatcher looks at the shop first, before it does anything else."]
        elif last and last.what in GOING_ON and (last.what == "sent" or stands.second):
            stage, title, says = "sent", "Both yeses are there", ["The Dispatcher checks everything again, and then it makes the one change."]
        else:
            try:
                self._possible(fix, found.decisions)
                live = self._live_version()
            except Refused as no:
                stage, title, says = "closed", "Nobody can say yes right now", [*stopped, f"{no}."]
            else:
                if live != fix.for_version:
                    stage, title, says = "void", self._other_version(fix, live), stopped or ["Nothing was changed by this fix."]
                elif stands.first:
                    stage, title, ask = "second", "2. Do it now?", 2
                    look = [f"Our practice shop runs version {live[:8]} right now.", f"{_after(fix)}. Nothing else changes.", f"To undo it: {fix.how_to_undo}"]
                    says = [f"The first yes runs out at {_clock(stands.first.until)} UTC."]
                else:
                    stage, title, ask = "first", "1. Undo the fix?" if fix.undoes else "1. Is it the right fix?", 1
                    says = [f"A yes counts for this exact fix only, and lasts {self._settings.yes_minutes} minutes."]
                    if stopped:
                        title, says = "The Dispatcher stopped", [*stopped, *says]
                    elif not fix.undoes and found.decisions and not own and found.decisions[-1].what != "no":
                        title = "The fix changed, so the old yeses don't count any more"
                    elif last:
                        title = "The yes ran out. Is it still the right fix?"
        counted = [one for one in (stands.first, stands.second) if one]
        done = stage in ("done", "sent", "unknown")
        return {
            "stage": stage, "title": title, "says": says, "ask": ask, "wait": self._wait(stands.first, now) if ask == 2 else 0, "look": look, "version": live,
            "fingerprint": fix.fingerprint, "code": f"Fix {short(fix.fingerprint)}", "cause": None if fix.undoes else next((one.sentence for one in self._store.causes(case)), None),
            "warnings": [] if fix.undoes else next((one.warnings for one in reversed(self._store.reports(case))), []),
            "signed": [{"what": one.what.capitalize(), "who": one.who, "at": f"{_clock(one.at)} UTC", "counts": done or one in counted} for one in found.decisions if one.what.endswith("yes")],
        }
