"""The breaks that nearly broke version 1, once more on version 3. Real servers, a real kill, a throwaway database. The AI is a stand-in, so it costs nothing.

    uv run python -m aisre.proof.breaks            at real speed, as with version 1. It takes about 6 minutes
    uv run python -m aisre.proof.breaks --quick    the AI thinks 20 times faster. It shows that everything holds, and keeps no numbers

They run next to each other, each with a server of its own. The other two breaks need the real AI: see aisre/proof/breaks_real.py.
"""

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any

import psycopg
import uvicorn

from aisre.foundation.app import create_app
from aisre.foundation.settings import ENVIRONMENT, Settings
from aisre.gate.lines import INSTRUCTIONS as AT_THE_GATE
from aisre.gateway.door import Question, Reply
from aisre.gateway.gemini import problem
from aisre.judge.weigh import INSTRUCTIONS as AS_THE_JUDGE
from aisre.proof.fake_ai import FakeAI
from aisre.proof.run_all import now
from aisre.proof.scores import BREAKS as RESULTS
from aisre.proof.throwaway import throwaway_postgres
from aisre.proof.try_it import PASSCODE, saved
from aisre.receipts import make

TOOK = (12.1, 28.3, 20.3)  # seconds the real AI needed for the three questions of INC-010
PLAIN = (26, 38)  # a normal case of the storm: the investigation and the judge
BUSY = ("waiting", "working", "waiting for the AI")
SLOW = 40  # seconds for every look into the logs

# From docs/v2/break-report.md, on 29 December 2026, before version 2 was built
V1 = {
    "the AI is down": "Stopped after 19 s. It never went on by itself. A click, and then 49 s",
    "the AI hangs": "Stopped after 180 s, and no money was left. It never got an answer",
    "the server dies": "Stopped after the restart. A person had to notice. A click, and then 62 s",
    "it dies later": "Stopped after the restart. A person had to notice. A click, and then 21 s",
    "20 alarms at once": "The dead database (P1) waited 323 s behind small ones. The last one waited 1,229 s",
    "a slow tool": "The case took 181 s, and 180 are allowed",
    "a stuck tool": "Still \"working\" after 240 s. Everything stood still until somebody restarted the server",
}


# The server that gets broken. It runs in a process of its own

class StandIn:
    """Plays back the three real answers of INC-010 at their real speed. how: what goes wrong with it."""

    def __init__(self, how: str, pace: float, back: Path) -> None:
        self._how, self._pace, self._back, self._answers, self._gate = how, pace, back, list(saved("INC-010")), FakeAI([])
        self._hung = False

    def __call__(self, question: Question, seconds: float) -> Reply:
        if question.instructions == AT_THE_GATE:
            return self._gate(question, seconds)
        judge = question.instructions == AS_THE_JUDGE
        if self._how == "plain":
            return self._plain(judge)
        place = 2 if judge else min(question.text.count('{"asked the AI": '), 1)
        if place and self._how == "down" and not self._back.exists():
            raise problem(503)
        if place and self._how == "hangs" and not self._hung:
            self._hung = True
            time.sleep(600)
        with self._back.with_suffix(".asked").open("a") as file:
            file.write(f"{place}\n")
        time.sleep(TOOK[place] * self._pace)
        return self._answers[place]

    def _plain(self, judge: bool) -> Reply:
        """For a case whose answer doesn't matter: it only takes as long as a normal one."""
        time.sleep(PLAIN[judge] * self._pace)
        nothing = {"causes": [], "tie": False, "noticed": [], "happened": [], "how_bad": [], "how_we_know": [], "not_the_cause": [], "not_checked": [], "action": "call someone", "switch": None,
                   "vendor": None, "fault_in": None, "wrong_charges": False} if judge else {"favourite": None, "tests": [], "done": True, "sink_test": None}
        return Reply(json.dumps(nothing), "done", 10000 if judge else 6700, 0, 3000 if judge else 1800)


def _late_logs(opened_with: tuple, more: dict, question: str, tool: str, asked: dict) -> Any:
    if tool == "group_logs":
        time.sleep(SLOW)
    return make.Receipts(*opened_with, **more).measure(question, tool, **asked)


def _no_logs(opened_with: tuple, more: dict, question: str, tool: str, asked: dict) -> Any:
    if tool == "group_logs":
        time.sleep(3600)
    return make.Receipts(*opened_with, **more).measure(question, tool, **asked)


def server(how: str, address: str, port: str, temporal: str, pace: str, back: str) -> None:
    if how in ("slow", "stuck"):
        make._measure_there = {"slow": _late_logs, "stuck": _no_logs}[how]
    quick = float(pace)
    more: dict[str, Any] = {} if quick == 1 else {"ai_waits_minutes": (0.05, 0.05, 0.05), "ai_waits_seconds": (0, 0)}
    if quick != 1:  # only where the break is about them. Everything else keeps its real limits
        more |= {"hangs": {"ai_call_seconds": 6}, "slow": {"tool_seconds": 5}, "stuck": {"tool_seconds": 5}}.get(how, {})
    settings = Settings(_env_file=None, passcode=PASSCODE, database_url=address, temporal_address=temporal, temporal_queue=f"breaks-{port}", **more)
    uvicorn.run(create_app(settings, send=StandIn(how, quick, Path(back))), port=int(port), log_level="error", timeout_graceful_shutdown=2)


# The person on call, who only sees what the page sees

class Person:
    def __init__(self, port: int) -> None:
        self._link = f"http://127.0.0.1:{port}"
        self._open = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar())).open
        until(lambda: self.ask("GET", "/api/hello"), 60)
        self.ask("POST", "/api/passcode", PASSCODE.encode())

    def ask(self, method: str, path: str, sent: bytes | None = None) -> Any:
        with self._open(urllib.request.Request(self._link + path, sent, method=method), timeout=20) as answer:
            text = answer.read()
        return json.loads(text) if text else None

    def send(self, alarm: dict[str, Any]) -> int:
        return self.ask("POST", "/api/cases", json.dumps(alarm).encode())["number"]

    def case(self, number: int) -> dict[str, Any]:
        return self.ask("GET", f"/api/cases/{number}")

    def end_of(self, number: int, most: float = 400) -> dict[str, Any]:
        until(lambda: self.case(number)["case"]["state"] not in BUSY, most)
        return self.case(number)


def until(it_is_so: Callable[[], Any], most: float) -> None:
    ends = time.monotonic() + most
    while True:
        try:
            if it_is_so():
                return
        except OSError:  # the server is still starting
            pass
        if time.monotonic() > ends:
            raise TimeoutError(f"Not within {most:.0f} seconds")
        time.sleep(0.2)


def alarm(incident: str) -> dict[str, Any]:
    return json.loads((ENVIRONMENT / "incidents" / incident / "alert.json").read_text())


class Place:
    """One break: its database, its port and its servers."""

    def __init__(self, name: str, address: str, temporal: str, pace: float, folder: Path) -> None:
        self.pace, self._temporal, self._processes = pace, temporal, []
        database = name.replace(" ", "_").lower()
        with psycopg.connect(address.format("postgres"), autocommit=True) as connection:
            connection.execute(f'create database "{database}"')
        self._address, self.back = address.format(database), folder / f"{database}.back"
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self._port = free.getsockname()[1]

    def start(self, how: str = "good") -> Person:
        self._processes.append(subprocess.Popen([sys.executable, "-m", "aisre.proof.breaks", "server", how, self._address, str(self._port), self._temporal, str(self.pace), str(self.back)]))
        return Person(self._port)

    def kill(self) -> None:
        self._processes[-1].send_signal(signal.SIGKILL)
        self._processes[-1].wait()

    def asked(self) -> int:
        """Questions that reached the AI."""
        file = self.back.with_suffix(".asked")
        return len(file.read_text().splitlines()) if file.exists() else 0

    def close(self) -> None:
        for one in self._processes:
            one.kill()
            one.wait()


def _saw(body: dict[str, Any]) -> dict[str, Any]:
    kinds = [step["kind"] for step in body["steps"]]
    questions = [one["question"] for one in body["receipts"]]
    return {"state": body["case"]["state"], "usd": round(body["case"]["usd"], 3), "clicks": kinds.count("started again"), "measured_twice": len(questions) - len(set(questions)),
            "went_on": kinds.count("went on"), "not_checked": kinds.count("not checked")}


def _clicks(saw: dict[str, Any]) -> str:
    return "Nobody clicked anything" if not saw["clicks"] else f"{saw['clicks']} clicks"


def _away(how: str) -> Callable[[Place], tuple[dict[str, Any], str]]:
    def broken(place: Place) -> tuple[dict[str, Any], str]:
        person, began = place.start(how), time.monotonic()
        number = person.send(alarm("INC-010"))
        until(lambda: person.case(number)["case"]["state"] == "waiting for the AI", 200)
        waited = time.monotonic() - began
        place.back.touch()  # now the AI works again
        back = time.monotonic()
        saw = _saw(person.end_of(number)) | {"seconds": round(waited, 1), "seconds_after": round(time.monotonic() - back, 1)}
        return saw, f"It waited after {waited:.0f} s, and went on by itself: {saw['state']} {saw['seconds_after']:.0f} s after the AI was back, ${saw['usd']:.2f}. {_clicks(saw)}"
    return broken


def _killed(until_when: Callable[[dict[str, Any]], bool]) -> Callable[[Place], tuple[dict[str, Any], str]]:
    def broken(place: Place) -> tuple[dict[str, Any], str]:
        person = place.start()
        number = person.send(alarm("INC-010"))
        until(lambda: until_when(person.case(number)), 200)
        out = place.asked()
        until(lambda: place.asked() > out or out and until_when(person.case(number)), 30)
        time.sleep(6 * place.pace)
        place.kill()  # kill -9, while the AI is thinking
        began, person = time.monotonic(), place.start()
        before = None
        until(lambda: (before := person.case(number)) and any(step["kind"] == "went on" for step in before["steps"]), 60)
        after = time.monotonic() - began
        body = person.end_of(number)
        saw = _saw(body) | {"seconds": round(after, 1), "seconds_after": round(time.monotonic() - began, 1), "asked": place.asked()}
        went = next(place for place, step in enumerate(body["steps"]) if step["kind"] == "went on")
        saw["saved_steps_kept"] = [step["number"] for step in body["steps"]] == list(range(1, len(body["steps"]) + 1)) and went >= 5
        return saw, f"It went on by itself {after:.0f} s after the restart: {saw['state']} after {saw['seconds_after']:.0f} s. {_clicks(saw)}, and {saw['measured_twice']} receipts were measured twice"
    return broken


def _storm(place: Place) -> tuple[dict[str, Any], str]:
    """The 20 alarms one by one, as monitoring sends them. The ones that belong together share a case."""
    person, whole, began, rank = place.start("plain"), alarm("INC-008"), time.time(), {}
    for alert in whole["alerts"]:
        number = person.send(whole | {"alerts": [alert]})
        rank[number] = min(alert["severity"], rank.get(number, "P9"))
    until(lambda: all(one["state"] not in BUSY for one in person.ask("GET", "/api/cases")), 2400)
    bodies = {number: person.case(number) for number in rank}
    started = {number: datetime.fromisoformat(body["steps"][0]["at"]).timestamp() - began for number, body in bodies.items()}
    states = [body["case"]["state"] for body in bodies.values()]
    listed = [one for body in bodies.values() for one in (body["alarms"] or {"alarms": [{"late": False}]})["alarms"]]
    urgent = [number for number in rank if rank[number] == "P1"]
    first = min(started[number] for number in urgent)
    small = [at for number, at in started.items() if number not in urgent]
    saw = {"cases": len(rank), "ended": sum(state not in BUSY for state in states), "alarms": len(listed), "not_looked_at": sum(one["late"] for one in listed), "first_p1_waited": round(first, 1),
           "small_between": sum(first < at < max(started[number] for number in urgent) for at in small), "last_waited": round(max(started.values()), 1),
           "started_before_first_p1": sum(at < first for at in small), "p1": len(urgent), "states": sorted(set(states))}
    return saw, (f"{saw['alarms']} alarms, {saw['cases']} cases. The P1 waited {first:.0f} s, and the last case {saw['last_waited']:.0f} s. {saw['ended']} of {saw['cases']} ended. "
                 f"{saw['not_looked_at']} alarms came after the work on their case had begun, so they are only listed")


def _tool(how: str) -> Callable[[Place], tuple[dict[str, Any], str]]:
    def broken(place: Place) -> tuple[dict[str, Any], str]:
        person, began = place.start(how), time.monotonic()
        first, following = person.send(alarm("INC-010")), person.send(alarm("INC-007"))
        body = person.end_of(first)
        took = time.monotonic() - began
        saw = _saw(body) | {"seconds": round(took, 1), "next_state": person.end_of(following)["case"]["state"], "cut_off": next(step["seconds"] for step in body["steps"] if step["kind"] == "not checked")}
        return saw, f"The tool was cut off after {saw['cut_off']:.0f} s and counts as \"not checked\". The case ended after {took:.0f} s, and the next one ended too"
    return broken


def _receipts(body: dict[str, Any]) -> bool:
    return len(body["receipts"]) >= 5


def _with_the_judge(body: dict[str, Any]) -> bool:
    return any(step["kind"] == "investigated" for step in body["steps"])


BREAKS: dict[str, Callable[[Place], tuple[dict[str, Any], str]]] = {
    "the AI is down": _away("down"), "the AI hangs": _away("hangs"), "the server dies": _killed(_receipts), "it dies later": _killed(_with_the_judge),
    "20 alarms at once": _storm, "a slow tool": _tool("slow"), "a stuck tool": _tool("stuck"),
}


@contextmanager
def _temporal() -> Iterator[str]:
    code = ("import asyncio; from temporalio.testing import WorkflowEnvironment\n"
            "async def run():\n async with await WorkflowEnvironment.start_local(ui=False, dev_server_download_version='default') as one:\n"
            "  print(one.client.service_client.config.target_host, flush=True); await asyncio.Event().wait()\nasyncio.run(run())")
    process = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    try:
        yield process.stdout.readline().strip()
    finally:
        os.killpg(process.pid, signal.SIGKILL)  # it and the Temporal it started
        process.wait(10)


def run(pace: float, only: str | None = None) -> list[dict[str, Any]]:
    """All of them next to each other. A break that can't be finished says why."""
    with throwaway_postgres() as address, _temporal() as temporal, tempfile.TemporaryDirectory() as folder:
        def one(name: str) -> dict[str, Any]:
            place = Place(name, address, temporal, pace, Path(folder))
            try:
                saw, said = BREAKS[name](place)
            except (TimeoutError, StopIteration) as no:
                saw, said = {"state": "not finished"}, f"It didn't finish. {no}"
            finally:
                place.close()
            return {"name": name, "v1": V1[name], "v3": said, "saw": saw}
        names = [name for name in BREAKS if only in (None, name)]
        with ThreadPoolExecutor(len(names)) as together:
            return list(together.map(one, names))


def main(words: list[str]) -> int:
    if words[:1] == ["server"]:
        server(*words[1:])
        return 0
    parser = argparse.ArgumentParser(prog="breaks", description="Breaks version 3 the way version 1 was broken.")
    parser.add_argument("--quick", action="store_true", help="the AI thinks 20 times faster, and nothing is kept")
    parser.add_argument("--only", choices=BREAKS, help="one break alone. Nothing is kept")
    asked = parser.parse_args(words)
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # so the servers and the database are closed too, whoever ends this
    rows = run(0.05 if asked.quick else 1, asked.only)
    for row in rows:
        print(f"{row['name']}\n  Version 1: {row['v1']}\n  Version 3: {row['v3']}\n")
    if not asked.quick and not asked.only:
        with RESULTS.open("a") as file:
            file.write(json.dumps({"at": now(), "ai": "stand-in", "breaks": rows}, ensure_ascii=False) + "\n")
        print(f"Kept in {RESULTS}")
    return 1 if any(row["saw"].get("state") == "not finished" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
