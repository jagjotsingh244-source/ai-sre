"""Answer at once: the case number goes out right away, and this works on the cases in the background, one at a time."""

import logging
import threading
from collections.abc import Callable

from aisre.foundation.forms import Case, State
from aisre.timeline.store import DatabaseDown, Store

Work = Callable[[Case, Store], State]
RETRY_SECONDS = 5


def only_open(case: Case, store: Store) -> State:
    """Until step 3 there's nothing that measures. So the case is saved, and then says that it stopped."""
    store.add_step(case.number, "case opened", seconds=0)
    return "stopped"


class Worker(threading.Thread):
    def __init__(self, store: Store, work: Work) -> None:
        super().__init__(daemon=True, name="worker")
        self._store, self._work = store, work
        self._bell = threading.Event()  # rings when there may be a new case, so nobody asks the database all day
        self._closing = threading.Event()

    def ring(self) -> None:
        self._bell.set()

    def close(self) -> None:
        self._closing.set()
        self._bell.set()
        self.join(timeout=2)

    def run(self) -> None:
        look_for_cut_off = True
        self.ring()  # cases may be waiting from before a restart
        while True:
            self._bell.wait()
            self._bell.clear()
            try:
                if look_for_cut_off and not self._closing.is_set():
                    self._store.stop_cut_off()
                    look_for_cut_off = False
                while not self._closing.is_set() and (case := self._store.take_next()):
                    self._store.set_state(case.number, self._try(case))
            except Exception as error:
                # Whatever happens, the worker stays. The case it had in hand gets stopped, and it goes on.
                if not isinstance(error, DatabaseDown):
                    logging.getLogger(__name__).error("The worker goes on after: %s", type(error).__name__)
                look_for_cut_off = True
                self._closing.wait(RETRY_SECONDS)
                self.ring()
            if self._closing.is_set():
                return

    def _try(self, case: Case) -> State:
        try:
            return self._work(case, self._store)
        except DatabaseDown:
            raise
        except Exception as error:
            # Only the kind of error: its text could hold a customer's data.
            logging.getLogger(__name__).error("Case %s stopped: %s", case.number, type(error).__name__)
            return "stopped"
