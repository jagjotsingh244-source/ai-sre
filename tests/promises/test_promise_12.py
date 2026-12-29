"""Promise 12: after a crash it goes on, and nothing that was saved is done or paid twice.

A real server is really killed (kill -9) after step 3, and another one is started. Temporal and the database stay.
"""

import os
import signal
import subprocess
import sys

import pytest

from tests.step1.test_worker import until
from tests.step2.practice import alarm

THINKS = "0.8"


@pytest.fixture(scope="module")
def temporal():
    """Temporal itself, in a process of its own."""
    code = ("import asyncio; from temporalio.testing import WorkflowEnvironment\n"
            "async def run():\n async with await WorkflowEnvironment.start_local(ui=False, dev_server_download_version='default') as one:\n"
            "  print(one.client.service_client.config.target_host, flush=True); await asyncio.Event().wait()\nasyncio.run(run())")
    process = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    yield process.stdout.readline().strip()
    os.killpg(process.pid, signal.SIGKILL)  # it and the Temporal it started. Nothing in there is needed any more
    process.wait(10)


@pytest.fixture
def server(database, temporal, unused_port):
    running = []

    def start():
        running.append(subprocess.Popen([sys.executable, "-m", "aisre.proof.try_it", "server", database, str(unused_port), temporal, THINKS]))
        return running[-1]
    yield start
    for one in running:
        one.kill()


@pytest.fixture
def unused_port():
    import socket
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        return free.getsockname()[1]


@pytest.mark.parametrize("after", [3, 9])
def test_killed_halfway_it_goes_on_at_the_next_step(store, server, after):
    store.add_case(alarm("INC-010"))
    first = server()
    until(lambda: len(store.steps(1)) >= after, seconds=30)
    first.kill()  # kill -9
    first.wait()
    before = store.steps(1)
    assert store.case(1).state == "working"
    server()
    until(lambda: store.case(1).state not in ("working", "waiting"), seconds=60)
    steps, place = store.steps(1), len(before)
    assert steps[:place] == before and store.case(1).state == "cause found"
    assert steps[place].kind == "went on" and f"Went on at step {place + 1} after a restart" in steps[place].text and f"1 to {place} were saved" in steps[place].text
    kinds = [step.kind for step in steps]
    assert kinds.count("went on") == 1 and kinds.count("case opened") == 1 and kinds.count("report ready") == 1 and "started again" not in kinds
    questions = [one.question for one in store.receipts(1)]
    assert len(questions) == len(set(questions)) == kinds.count("measured")
    answers = [step.text for step in steps if step.kind == "asked the AI"]
    assert len(answers) == len(set(answers)) == 3 and len(store.causes(1)) >= 1 and len(store.reports(1)) == 1
