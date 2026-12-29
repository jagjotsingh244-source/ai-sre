"""Go on where it stopped: Temporal remembers which case was being worked on, and gives it to the next process after a crash.

Every piece of a case is one activity. Its result stands in our own database, so a piece looks there first, and only a half-done one runs again.
Temporal notices within 8 seconds that nobody works on a piece any more. It never asks the AI again: that's only the door's job.

This is for the Mac. Start it once in a window of its own, and then the app with TEMPORAL_ADDRESS=localhost:7233 in its .env:

    uv run python -m aisre.run.temporal
"""

import asyncio
import contextvars
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

from temporalio import activity, workflow
from temporalio.client import Client
from temporalio.common import RetryPolicy, WorkflowIDConflictPolicy
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from aisre.foundation.cases import OneCase
from aisre.foundation.forms import Case, State
from aisre.foundation.settings import Settings
from aisre.gateway.door import Send
from aisre.timeline.store import DatabaseDown, Store

ALIVE, LONGEST_PIECE = timedelta(seconds=8), timedelta(minutes=10)
PORT = 7233


@workflow.defn
class WholeCase:
    @workflow.run
    async def run(self, number: int) -> str:
        """One piece after the other, until one says how the case ended, or that it waits for the AI."""
        while True:
            state = await workflow.execute_activity(
                "next_piece", number, result_type=str, start_to_close_timeout=LONGEST_PIECE, heartbeat_timeout=ALIVE,
                retry_policy=RetryPolicy(initial_interval=timedelta(seconds=1), maximum_interval=timedelta(seconds=10)))
            if state:
                return state


class Temporal:
    """The way to it. The rest of the app doesn't know that it's there."""

    def __init__(self, store: Store, settings: Settings, send: Send | None = None) -> None:
        self._store, self._settings, self._send = store, settings, send
        self._cases: dict[int, OneCase] = {}  # only so the records aren't opened again for each piece. After a crash they are
        self._opening = threading.Lock()
        self._loop = asyncio.new_event_loop()
        self._client: Client | None = None
        self._connecting = asyncio.Lock()
        threading.Thread(target=self._loop.run_forever, daemon=True, name="talks to Temporal").start()

    def work_on(self, case: Case, store: Store) -> State:
        try:
            return asyncio.run_coroutine_threadsafe(self._work_on(case.number), self._loop).result()
        except (RuntimeError, OSError):
            store.add_step(case.number, "stopped", seconds=0, text="Temporal doesn't answer, so the case can't start. Start it, and then try again")
            return "stopped"
        finally:
            self._cases.pop(case.number, None)

    async def _work_on(self, number: int) -> State:
        async with self._connecting:
            if self._client is None:
                client = await asyncio.wait_for(Client.connect(self._settings.temporal_address), 5)
                worker = Worker(client, task_queue=self._settings.temporal_queue, workflows=[WholeCase], activities=[self.next_piece],
                                activity_executor=ThreadPoolExecutor(self._settings.cases_at_once), max_concurrent_activities=self._settings.cases_at_once,
                                workflow_runner=UnsandboxedWorkflowRunner())
                self._running, self._client = asyncio.create_task(worker.run()), client
        # If this case is still running there from before a crash, this waits for the same one. So it never runs twice
        handle = await self._client.start_workflow(WholeCase.run, number, id=f"{self._settings.temporal_queue}-{number}", task_queue=self._settings.temporal_queue,
                                                   id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING)
        return await handle.result()

    @activity.defn(name="next_piece")
    def next_piece(self, number: int) -> str:
        """Empty if there's more to do. Meanwhile it tells Temporal every 2 seconds that it's alive."""
        done, here = threading.Event(), contextvars.copy_context()

        def alive() -> None:
            while not done.wait(2):
                here.run(activity.heartbeat)

        threading.Thread(target=alive, daemon=True, name="says it's alive").start()
        try:
            with self._opening:
                if number not in self._cases:
                    self._cases[number] = OneCase(self._store.case(number), self._store, self._settings, self._send)
                one = self._cases[number]
            return one.next() or ""
        except DatabaseDown:
            raise  # Temporal tries this piece again in a moment
        except Exception as error:  # only the kind: its text could hold a customer's data
            logging.getLogger(__name__).error("Case %s stopped: %s", number, type(error).__name__)
            self._store.stop_for_a_fault(number, error)
            return "stopped"
        finally:
            done.set()


async def _serve(port: int, file: Path) -> None:
    from temporalio.testing import WorkflowEnvironment
    file.parent.mkdir(exist_ok=True)
    async with await WorkflowEnvironment.start_local(port=port, ui=True, dev_server_download_version="default", dev_server_extra_args=["--db-filename", str(file)]):
        print(f"Temporal is there: localhost:{port}. Its own page: http://localhost:{port + 1000}. Ctrl C ends it, and it remembers everything", flush=True)
        await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(_serve(PORT, Path("tmp/temporal.db")))
    except KeyboardInterrupt:
        pass
