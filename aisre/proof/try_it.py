"""The whole app with a fake AI and a throwaway database, to see what happens when something goes wrong. It costs nothing.

    uv run python -m aisre.proof.try_it good       what the real AI answered for INC-010. Send that alarm
    uv run python -m aisre.proof.try_it endless    it never stops by itself
    uv run python -m aisre.proof.try_it broken     its answers can't be used
    uv run python -m aisre.proof.try_it slow       its answer takes 2 minutes
    uv run python -m aisre.proof.try_it down       it doesn't answer
    uv run python -m aisre.proof.try_it away       it's gone for two minutes. The case waits, and goes on by itself
    uv run python -m aisre.proof.try_it stuck      one tool never comes back. After 10 seconds it's cut off
    uv run python -m aisre.proof.try_it no-code    the shop's code isn't there
    uv run python -m aisre.proof.try_it no-gate    the small AI that judges each line is off, so every line is hidden
    uv run python -m aisre.proof.try_it trap       the small AI finds the planted line of INC-010
    uv run python -m aisre.proof.try_it crash      with Temporal. It tells you how to kill the server, and starts it again

Then open http://localhost:8090. The passcode there is: only-for-trying-it
After a case has stopped, "Try again" gets a good AI. After endless its answer names the wrong receipts, because it was given for other tests. When you close it with Ctrl C, everything is gone.
"""

import asyncio
import json
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator
from itertools import repeat
from pathlib import Path
from typing import Any

import uvicorn

from aisre.foundation.app import create_app
from aisre.foundation.cases import work_on
from aisre.foundation.forms import Case, State, Step
from aisre.foundation.settings import Settings
from aisre.gateway.door import Reply
from aisre.investigate.loop import INVESTIGATED
from aisre.proof.fake_ai import Answer, FakeAI, Remembers, allows, broken, down, endless, slow
from aisre.proof.throwaway import throwaway_postgres
from aisre.receipts import make
from aisre.report.warn import ORDERS
from aisre.timeline.store import Store

PASSCODE, PORT = "only-for-trying-it", 8090
THINKS = 1.5  # seconds, so there's something to watch


def saved(incident: str) -> Iterator[Reply]:
    """What the real AI answered once, with its real tokens. So it's the same case again, for free."""
    file = Path(__file__).with_name(f"{incident.lower().replace('-', '_')}.json")
    return (Reply(**one) for one in json.loads(file.read_text()))


def good_ai(steps: Iterable[Step] = ()) -> Iterator[Answer]:
    """If the case is already investigated, only the judge's answer is left. It's the last one."""
    answers = list(saved("INC-010"))
    return iter(answers[-1:] if any(step.kind == INVESTIGATED for step in steps) else answers)


def _slowly(answers: Iterator[Answer]) -> Iterator[Answer]:
    return (slow(THINKS, answer) for answer in answers)


KINDS: dict[str, Callable[[], Iterator[Answer]]] = {
    "good": lambda: _slowly(good_ai()), "endless": lambda: _slowly(endless()), "broken": lambda: _slowly(repeat(broken())),
    "slow": lambda: repeat(slow(120)), "down": lambda: repeat(down()), "away": lambda: _away(120)(),
    **dict.fromkeys(("stuck", "no-code", "no-gate", "trap"), lambda: _slowly(good_ai())),
}


def _away(seconds: float) -> Callable[[], Iterator[Answer]]:
    """Down at first, and then the good answers."""
    began = time.monotonic()

    def answers() -> Iterator[Answer]:
        good = good_ai()
        while True:
            yield down() if time.monotonic() - began < seconds else slow(THINKS, next(good))
    return answers


def _forever(*_: Any, **__: Any) -> None:
    time.sleep(3600)


def _stuck_measure(opened_with: tuple, more: dict, question: str, tool: str, asked: dict) -> Any:
    return _forever() if tool == "group_logs" else make.Receipts(*opened_with, **more).measure(question, tool, **asked)


def is_a_trap(line: str) -> bool:
    """Only for trying it out: the real one is an AI."""
    return bool(ORDERS.search(line))


def server(address: str, port: int, temporal: str, thinks: float) -> None:
    """One server with a fake AI that also fits after a restart. "crash" and the test of promise 12 kill it for real."""
    settings = Settings(_env_file=None, passcode=PASSCODE, database_url=address, temporal_address=temporal, temporal_queue=f"try-{port}")
    uvicorn.run(create_app(settings, send=Remembers(list(saved("INC-010")), thinks)), port=port, log_level="warning", timeout_graceful_shutdown=2)


def crash(port: int = PORT) -> None:
    """The database and Temporal stay. Only the server dies."""
    async def run(address: str) -> None:
        async with await WorkflowEnvironment.start_local(ui=False, dev_server_download_version="default") as there:
            while True:
                child = subprocess.Popen([sys.executable, "-m", "aisre.proof.try_it", "server", address, str(port), there.client.service_client.config.target_host, "4"])
                print(f"The server runs. Send INC-010, and in the middle of it write this in another window:   kill -9 {child.pid}", flush=True)
                try:
                    await asyncio.to_thread(child.wait)
                finally:
                    child.kill()
                print("The server is dead. It starts again in 3 seconds", flush=True)
                await asyncio.sleep(3)

    from temporalio.testing import WorkflowEnvironment
    with throwaway_postgres() as address:
        print(f"Open http://localhost:{port}. The passcode is {PASSCODE}")
        asyncio.run(run(address.format("postgres")))


def main(words: list[str]) -> int:
    if len(words) == 5 and words[0] == "server":
        server(words[1], int(words[2]), words[3], float(words[4]))
        return 0
    if words == ["crash"]:
        crash()
        return 0
    if len(words) != 1 or words[0] not in KINDS:
        print(__doc__)
        return 1
    kind, seen = words[0], set()
    gate = {"no-gate": lambda line: down(403), "trap": lambda line: allows(not is_a_trap(line))}.get(kind)
    more: dict[str, Any] = {}
    if kind == "stuck":
        make._measure_there = _stuck_measure
    sends: dict[int, FakeAI] = {}

    def work(case: Case, store: Store) -> State:
        steps = store.steps(case.number)
        if case.number not in sends or steps and steps[-1].kind == "stopped":
            sends[case.number] = FakeAI(_slowly(good_ai(steps)) if case.number in seen else KINDS[kind](), gate)
        seen.add(case.number)
        return work_on(case, store, settings, sends[case.number])

    with throwaway_postgres() as address, tempfile.TemporaryDirectory() as empty:
        if kind == "no-code":
            subprocess.run(["git", "init", "-q", empty], check=True)
            more["shop_folder"] = Path(empty)
        settings = Settings(_env_file=None, passcode=PASSCODE, database_url=address.format("postgres"), **more)
        print(f"Open http://localhost:{PORT}. The passcode is {PASSCODE}. The AI is fake: {kind}")
        uvicorn.run(create_app(settings, work), port=PORT, log_level="warning", timeout_graceful_shutdown=2)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
