"""Live, with catch-up: over a real connection that really gets cut."""

import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from aisre.foundation.app import create_app
from tests.conftest import PASSCODE
from tests.step1 import examples
from tests.step1.test_worker import until


class Slow:
    """Makes ten steps, one each time the test says so."""

    def __init__(self):
        self.go = threading.Semaphore(0)

    def __call__(self, case, store):
        for number in range(1, 11):
            self.go.acquire(timeout=10)
            store.add_step(case.number, "measured", seconds=0.1, text=f"step {number}")
        return "can't tell"


@pytest.fixture
def live(settings):
    """A real server on this Mac, with one case that waits for the test."""
    work = Slow()
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(settings, work), port=port, log_level="error", timeout_graceful_shutdown=2))
    thread = threading.Thread(target=server.run)
    thread.start()
    until(lambda: server.started)
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10) as client:
        client.post("/api/passcode", content=PASSCODE)
        client.post("/api/cases", json=examples.ALARM)
        yield client, work
    work.go.release(20)
    server.should_exit = True
    thread.join(10)
    assert not thread.is_alive()


def events(client, after=0):
    """What the page gets, one event at a time."""
    with client.stream("GET", f"/api/cases/1/live?after={after}") as answer:
        assert answer.headers["content-type"].startswith("text/event-stream")
        name = None
        for line in answer.iter_lines():
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
            elif line.startswith("data: "):
                yield name, json.loads(line.removeprefix("data: "))


def steps(client, after=0, until_step=10):
    found = []
    for name, data in events(client, after):
        if name == "step":
            found.append(data["step"]["number"])
            if found[-1] == until_step:
                break  # cuts the connection
    return found


def test_a_page_that_comes_back_misses_nothing_and_gets_nothing_twice(live):
    client, work = live
    work.go.release(4)
    first = steps(client, until_step=4)
    work.go.release(3)  # these happen while nobody watches
    until(lambda: len(client.get("/api/cases/1").json()["steps"]) == 7)
    work.go.release(3)
    assert first + steps(client, after=first[-1]) == list(range(1, 11))


def test_a_step_arrives_when_it_happens(live):
    client, work = live
    came = {}

    def watch():
        for name, data in events(client):
            if name == "step":
                came[data["step"]["number"]] = time.monotonic()

    watcher = threading.Thread(target=watch)
    watcher.start()
    for number in range(1, 11):
        assert number not in came
        sent = time.monotonic()
        work.go.release()
        until(lambda: number in came)
        assert came[number] - sent < 1
    watcher.join(5)
    assert not watcher.is_alive()  # it ends by itself when the case is done


def test_the_last_thing_it_says_is_how_the_case_ended(live):
    client, work = live
    work.go.release(10)
    got = list(events(client))
    assert [name for name, _ in got if name != "case"] == ["step"] * 10 + ["end"]
    assert [data["state"] for name, data in got if name == "case"][-1] == "can't tell"


def test_the_case_goes_on_when_nobody_watches(live):
    client, work = live
    work.go.release(2)
    assert steps(client, until_step=2) == [1, 2]
    work.go.release(8)
    until(lambda: client.get("/api/cases/1").json()["case"]["state"] == "can't tell")


def test_many_watchers_do_not_block_the_page(live):
    client, work = live
    watchers = [threading.Thread(target=lambda: list(events(client))) for _ in range(60)]
    for watcher in watchers:
        watcher.start()
    time.sleep(0.5)
    began = time.monotonic()
    assert client.get("/api/hello").status_code == 200 and time.monotonic() - began < 2
    work.go.release(10)
    for watcher in watchers:
        watcher.join(10)
        assert not watcher.is_alive()


def test_an_unknown_case_and_a_strange_number(live):
    client, _ = live
    assert client.get("/api/cases/99/live").status_code == 404
    assert client.get("/api/cases/1/live?after=-1").status_code == 422


def test_watching_starts_nothing_and_needs_no_passcode(live):
    client, work = live
    work.go.release(10)
    until(lambda: client.get("/api/cases/1").json()["case"]["state"] == "can't tell")
    client.cookies.clear()
    assert steps(client) == list(range(1, 11))
    assert len(client.get("/api/cases/1").json()["steps"]) == 10
