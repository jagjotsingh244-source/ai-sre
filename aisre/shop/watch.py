"""When our practice shop's alarm rings, a case opens by itself. The same alarm never opens a second one: the database decides that."""

import logging
import threading

from aisre.foundation.settings import Settings
from aisre.intake.check import AlarmRefused, check_alarm
from aisre.intake.worker import Worker
from aisre.shop.client import look
from aisre.timeline.store import DatabaseDown, Store


class Watch:
    def __init__(self, store: Store, worker: Worker, settings: Settings) -> None:
        self._store, self._worker, self._settings = store, worker, settings
        self._ended = threading.Event()
        self._sent: dict | None = None

    def start(self) -> None:
        threading.Thread(target=self._watch, daemon=True, name="hears the shop's alarm").start()

    def close(self) -> None:
        self._ended.set()

    def _watch(self) -> None:
        while not self._ended.wait(self._settings.look_at_shop_every):
            try:
                self.look_once()
            except DatabaseDown:
                pass  # it rings on, so the next look sends it
            except AlarmRefused as no:
                logging.getLogger(__name__).error("The practice shop's alarm was sent back: %s", no)
            except Exception as error:
                logging.getLogger(__name__).error("The practice shop couldn't be asked: %s", type(error).__name__)

    def look_once(self) -> int | None:
        """The number of the case, if the alarm is new."""
        alarm = look(self._settings).get("alarm")
        if alarm is None or alarm == self._sent:
            return None
        case, is_new = self._store.add_case(check_alarm(alarm, self._settings))
        self._sent = alarm
        if is_new:
            self._worker.ring()
        return case.number if is_new else None
