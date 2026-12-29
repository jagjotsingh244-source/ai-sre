"""Answer at once: the case number goes out right away, and this works on the cases in the background.

The line of waiting cases stands in the database. At most so many cases run at once, each in a place of its own.
So a case that takes long doesn't stop the next one. The most urgent goes first.
"""

import logging
import threading
from collections.abc import Callable

from aisre.foundation.forms import Case, State
from aisre.timeline.store import DatabaseDown, Store

Work = Callable[[Case, Store], State]
RETRY_SECONDS = 5


class Worker:
    def __init__(self, store: Store, work: Work, at_once: int = 1, goes_on: int = 0) -> None:
        """goes_on: how often a case that a crash cut off may go on by itself. 0: it's stopped."""
        self._store, self._work, self._goes_on = store, work, goes_on
        self._bells = [threading.Event() for _ in range(at_once)]  # they ring when there may be a new case, so nobody asks the database all day
        self._places = [threading.Thread(target=self._place, args=(bell,), daemon=True, name=f"works on cases {number}") for number, bell in enumerate(self._bells, 1)]
        self._closing, self._looking, self._looked = threading.Event(), threading.Lock(), False

    def start(self) -> None:
        self.ring()  # cases may be waiting from before a restart
        for place in self._places:
            place.start()

    def ring(self) -> None:
        for bell in self._bells:
            bell.set()

    def close(self) -> None:
        self._closing.set()
        self.ring()
        for place in self._places:
            place.join(timeout=2)

    def _cut_off(self) -> None:
        """Once, before anybody takes a case: what still says "working" is from before the restart."""
        with self._looking:
            if not self._looked:
                self._store.cut_off(self._goes_on)
                self._looked = True

    def _place(self, bell: threading.Event) -> None:
        in_hand, pause = None, None
        while True:
            bell.wait(pause)
            bell.clear()
            if self._closing.is_set():
                return
            try:
                self._cut_off()
                if in_hand:  # the database was gone, so nobody knows how far it got. Only this one: the other places go on
                    self._store.cut_off(self._goes_on, only=in_hand)
                    in_hand = None
                while not self._closing.is_set() and (case := self._store.take_next()):
                    in_hand = case.number
                    if (state := self._try(case)) != "waiting for the AI":  # that's saved already, and somebody may have woken it up by now
                        self._store.set_state(case.number, state)
                    in_hand = None
                    if state == "waiting for the AI":
                        self.ring()  # so every place knows when to look again
                pause = self._store.next_wake()
            except Exception as error:
                # Whatever happens, the place stays, and it goes on.
                if not isinstance(error, DatabaseDown):
                    logging.getLogger(__name__).error("The worker goes on after: %s", type(error).__name__)
                pause = RETRY_SECONDS

    def _try(self, case: Case) -> State:
        try:
            return self._work(case, self._store)
        except DatabaseDown:
            raise
        except Exception as error:
            # Only the kind of error: its text could hold a customer's data.
            logging.getLogger(__name__).error("Case %s stopped: %s", case.number, type(error).__name__)
            self._store.stop_for_a_fault(case.number, error)
            return "stopped"
