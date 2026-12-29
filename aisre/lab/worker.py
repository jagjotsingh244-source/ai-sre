"""As soon as a case of our practice shop has found its cause, the lab tries a fix for it. Nobody has to ask, and nothing is carried out."""

import logging
import threading
from datetime import UTC, datetime

from aisre.foundation.cases import open_desk
from aisre.foundation.forms import Case, NotOffered, Tried
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.lab.lab import Room, find_fix
from aisre.lab.room import DockerOff, in_a_room
from aisre.timeline.store import DatabaseDown, Store

TRYING = "The fix is being tried on a copy of the shop. That takes about a minute"


class Lab:
    def __init__(self, store: Store, settings: Settings, room: Room = in_a_room) -> None:
        self._store, self._settings, self._room = store, settings, room
        self._ended = threading.Event()
        self._off: str | None = None  # why it can't work right now

    def start(self) -> None:
        threading.Thread(target=self._work, daemon=True, name="fix lab").start()

    def close(self) -> None:
        self._ended.set()

    def doing(self, case: Case) -> str | None:
        """What the page says until there's a result. None: this case gets no fix."""
        if self._settings.practice_shop is None or not case.alarm.of_our_shop or case.state != "cause found":
            return None
        return self._off or TRYING

    def _work(self) -> None:
        while not self._ended.wait(self._settings.look_at_shop_every):
            try:
                for case in self._store.without_a_fix():
                    self.try_one(case)
            except DatabaseDown:
                pass
            except Exception as error:
                logging.getLogger(__name__).error("The lab goes on after: %s", type(error).__name__)

    def try_one(self, case: Case) -> None:
        try:
            tried = self._tried(case)
        except DockerOff as off:
            self._off = f"No fix was tried yet. {off}"
            return
        except Refused as no:
            tried = self._nothing("A copy of the shop", str(no), case)
        except DatabaseDown:
            raise
        except Exception as error:
            logging.getLogger(__name__).error("The lab couldn't try case %s: %s", case.number, type(error).__name__)
            tried = self._nothing("A copy of the shop", "Something went wrong in the lab", case)
        self._off = None
        self._store.add_fix(case.number, tried)

    def _nothing(self, what: str, why: str, case: Case) -> Tried:
        return Tried(fix=None, not_offered=[NotOffered(what=what, why=why)], call=self._store.reports(case.number)[-1].call, at=datetime.now(UTC), seconds=0)

    def _tried(self, case: Case) -> Tried:
        blamed = next((cause.change for cause in self._store.causes(case.number)), None)
        if blamed is None:
            return self._nothing("Taking something back", "No change of the shop is to blame, so there's nothing to take back", case)
        said_no = {one.fingerprint for one in self._store.decisions(case.number) if one.what == "no"}
        refused = frozenset(tried.fix.result for tried in self._store.fixes(case.number) if tried.fix and tried.fix.fingerprint in said_no)
        return find_fix(open_desk(case, self._settings), blamed, self._settings.practice_shop, self._settings.name_of_practice_shop, self._settings, self._room, refused)
