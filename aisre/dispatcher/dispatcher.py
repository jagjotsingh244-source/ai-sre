"""Do it once. After two yeses this makes the one change to our practice shop, and nothing else in the AI SRE can.

Before it acts it always looks at the shop: is this fix's number done already? Silence never means "failed". It's "unknown",
and then it looks again. The list in the database says how far it got, so it goes on after a restart.
"""

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime

from aisre.approvals.approvals import Open, newest
from aisre.approvals.rules import GOING_ON
from aisre.dispatcher.again import check_again
from aisre.foundation.forms import Decision
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.shop.client import Silent, ask
from aisre.shop.folder import only_ours
from aisre.shop.keeper import FIX_KEY
from aisre.timeline.store import DatabaseDown, Store

ME = "The Dispatcher"


class Dispatcher:
    def __init__(self, store: Store, settings: Settings, clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._store, self._settings, self._clock = store, settings, clock
        self._ended, self._one_at_a_time = threading.Event(), threading.Lock()

    def start(self) -> None:
        threading.Thread(target=self._work, daemon=True, name="Dispatcher").start()

    def close(self) -> None:
        self._ended.set()

    def _work(self) -> None:
        while not self._ended.wait(self._settings.look_at_shop_every):
            try:
                self.look_once()
            except DatabaseDown:
                pass  # everything stands in the database, so the next look goes on
            except Exception as error:
                logging.getLogger(__name__).error("The Dispatcher goes on after: %s", type(error).__name__)

    def look_once(self) -> None:
        for case in self._store.with_something_to_do():
            self.carry_out(case)

    def carry_out(self, case: int) -> None:
        with self._one_at_a_time:
            found = newest(self._store, case)
            if found is None or not found.decisions:
                return
            last = found.decisions[-1]
            if last.what in ("done", "was done already", "no", "refused"):
                return
            sent_before = last.what in GOING_ON and last.what != "second yes"
            try:
                shop = ask(self._settings, "/state")
            except Silent as off:
                if not sent_before:
                    self._note(case, found, "refused", f"{off}. Nothing was changed")
                elif last.what != "unknown":
                    self._note(case, found, "unknown", "The shop doesn't answer")
                return
            if found.number in shop["fixes"]:
                self._is_there(case, found, shop)
            elif shop["doing"] and sent_before:
                return  # it may be this very change. The next look knows more
            else:
                self._act(case, found, shop["version"])

    def _is_there(self, case: int, found: Open, shop: dict) -> None:
        if (version := shop["fixes"][found.number]) is not None:
            self._note(case, found, "was done already", f"The shop says that this fix is done. It put version {version[:8]} live", version)
        elif not shop["doing"]:
            self._note(case, found, "refused", f"The shop began this change and never finished it. It runs version {shop['version'][:8]}. A person has to look at it")

    def _act(self, case: int, found: Open, live: str) -> None:
        try:
            check_again(found, live, self._settings, self._clock())
            key = self._key()
        except Refused as no:
            return self._note(case, found, "refused", f"{no}. Nothing was changed")
        fix = found.fix
        self._note(case, found, "sent", version=live)  # before it acts, so a crash can't hide it
        try:
            answer = ask(self._settings, "/fix", key, {"number": found.number, "kind": fix.kind, "target": fix.target, "version": fix.for_version, "result": fix.result})
        except Silent:
            self._note(case, found, "unknown", "The shop didn't answer")
        except Refused as no:
            self._note(case, found, "refused", str(no))
        else:
            self._note(case, found, answer["done"], version=answer["version"])

    def _key(self) -> str:
        """Its own key. It's made fresh each time the shop starts, and opens only the one door for a fix."""
        try:
            return (only_ours(self._settings.practice_shop) / FIX_KEY).read_text()
        except OSError:
            raise Refused("There's no key for our practice shop") from None

    def _note(self, case: int, found: Open, what: str, why: str | None = None, version: str | None = None) -> None:
        self._store.add_decision(case, Decision(what=what, who=ME, at=self._clock(), fix=found.number, fingerprint=found.fix.fingerprint, target=found.fix.shop, version=version, why=why))
