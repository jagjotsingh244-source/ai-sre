"""Keeps our practice shop running: the shop, its card company, its email worker, its customers, its minutes and its alarm.

Only this program changes the practice shop. Two clicks may ask for it, "Break it" and "Put it back", and the Dispatcher after two yeses.
The clicks have one key and the Dispatcher another. Both are made fresh at every start. The AI and its tools never get one.
"""

import json
import random
import re
import secrets
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import tomllib
import urllib.request
from collections import deque
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from aisre.changes.settings_file import SETTINGS
from aisre.foundation.refused import Refused
from aisre.intake.records import OUR_RECORDS
from aisre.shop.customers import Crowd
from aisre.shop.failures import FAILURES, GOOD, version_of
from aisre.shop.fixing import fixed_version, known_fixes, note
from aisre.shop.folder import git, known_version, only_ours
from aisre.shop.minutes import COLUMNS, MINUTE, ORDER, Tally, as_line, iso, rings, whole_minute

KEY = "var/run/key"  # for the two clicks
FIX_KEY = "var/run/fix-key"  # only the Dispatcher takes this one
SLOWER = 2  # seconds after a minute ends. Then the last lines of it have arrived
NORMAL, BUSY = 100, 1500  # customers a minute
GOOD_MINUTES = 4  # so a case knows what's normal
KEPT_LINES = 0.04  # Pinecart keeps all warnings and errors, and so many of the others
SHOWN = 45  # minutes on the page


class Keeper:
    def __init__(self, folder: Path, port: int = 8071, customers_a_minute: float = NORMAL) -> None:
        self.shop = only_ours(folder)
        self.port, self._run, self.records = port, self.shop / "var" / "run", self.shop / OUR_RECORDS
        self._customers_a_minute = customers_a_minute
        self._running: dict[str, subprocess.Popen] = {}
        self._lock, self._writing, self._ended = threading.Lock(), threading.Lock(), threading.Event()
        self._tally, self._mail = Tally(), Tally()
        self._crowd = Crowd(f"http://127.0.0.1:{port}", customers_a_minute, self._customer_noted)
        self._shares: dict[tuple[datetime, str], float] = {}
        self._minutes: deque[dict[str, Any]] = deque(maxlen=SHOWN)
        self._before: list[dict[str, Any]] = []  # the minutes before the last alarm. Whoever checks a fix needs to know what was normal
        self._period: Path | None = None
        self._since: datetime | None = None  # the first whole minute of this period
        self._alarm: dict | None = None
        self._rang, self._failure, self._broken_at, self._doing, self._trouble = 0, None, None, "", ""
        self.version, self.key, self.fix_key = "", "", ""
        self._fixes = known_fixes(self.records)
        self._fixed: dict[str, str] | None = None

    # Start and stop

    def start(self) -> None:
        known_version(self.shop)
        shutil.rmtree(self._run, ignore_errors=True)  # its own database and list, from last time
        self._run.mkdir(parents=True)
        self.records.mkdir(parents=True, exist_ok=True)
        self.key, self.fix_key = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        for name, one in ((KEY, self.key), (FIX_KEY, self.fix_key)):
            key = self.shop / name
            key.touch(0o600)
            key.write_text(one)
        self._start("the card company", "tools/fake_processor.py", "--port", str(self.port + 1), "--latency-ms", "400")
        self._put_live(GOOD)
        self._new_period(whole_minute(datetime.now(UTC)) + MINUTE)
        self._crowd.start()
        threading.Thread(target=self._count, daemon=True, name="minutes").start()

    def close(self) -> None:
        """Everything it started is ended, and the good version stands there again."""
        self._ended.set()
        self._crowd.go_home()
        with self._lock:
            self._stop(*self._running)
            if git(self.shop, "rev-parse", "HEAD") != GOOD:
                git(self.shop, "checkout", "-q", "--detach", GOOD)
        shutil.rmtree(self._run, ignore_errors=True)

    def _start(self, name: str, *command: str) -> None:
        env = {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "PINECART_CONFIG": str(self._run / "pinecart.toml"), "PINECART_DB": str(self._run / "pinecart.db"),
               "PINECART_PROCESSOR_URL": f"http://127.0.0.1:{self.port + 1}/v2"}  # nothing else, so no key of this Mac gets in
        one = subprocess.Popen([sys.executable, "-u", *command], cwd=self.shop, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
        self._running[name] = one
        threading.Thread(target=self._listen, args=(one, self.version[:8]), daemon=True, name=f"listens to {name}").start()

    def _stop(self, *names: str) -> None:
        for one in (ended := [self._running.pop(name) for name in list(names) if name in self._running]):
            one.terminate()
        for one in ended:
            try:
                one.wait(5)
            except subprocess.TimeoutExpired:
                one.kill()
                one.wait()

    def _put_live(self, version: str) -> None:
        """Customers wait outside for that moment, so a change of version alone never makes one of them fail."""
        self._crowd.wait_outside()
        self._stop("the shop", "the email worker")
        git(self.shop, "checkout", "-q", "--detach", version)
        # Its own settings, with three things that only fit this Mac: the port, and that every request is told, so all can be counted
        text = re.sub(r"(?m)^port = \d+", f"port = {self.port}", (self.shop / SETTINGS).read_text())
        (self._run / "pinecart.toml").write_text(re.sub(r"(?m)^log_sample_rate = .*", "log_sample_rate = 1.0", text))
        self.version = version
        self._start("the shop", "-m", "app.server")
        for _ in range(100):
            if self._running["the shop"].poll() is not None:
                break
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=1).close()
                self._start("the email worker", "-m", "app.worker")
                self._crowd.come_in()
                return
            except OSError:
                time.sleep(0.1)
        raise Refused(f"The shop doesn't start. Maybe something else uses port {self.port}")

    # What it hears

    def _listen(self, one: subprocess.Popen, build: str) -> None:
        for text in one.stdout:
            if text.startswith("Subject: "):  # the worker prints the emails. Only that there was one is kept
                self._mail.add(datetime.now(UTC), "notifications", 200, None)
            elif text.startswith("{"):
                try:
                    line = json.loads(text)
                    at, ms = datetime.fromisoformat(line["ts"]), line.get("latency_ms")
                except (ValueError, KeyError):
                    continue
                if line["service"] == "notifications" and line["level"] == "error":
                    self._mail.add(at, "notifications", 500, None)
                elif line.get("status"):
                    self._tally.add(at, line["service"], line["status"], ms)
                if self._since and at >= self._since and (line["level"] != "info" or random.random() < KEPT_LINES):
                    with self._writing:
                        self._append("logs.jsonl", json.dumps(line | {"host": "our-mac", "build": build}))

    def _customer_noted(self, seen: dict[str, Any]) -> None:
        at = datetime.fromisoformat(seen["at"])
        if seen["status"] == 0:  # the shop didn't answer at all, so it can't have told it either
            self._tally.add(at, seen["service"], 0, seen["ms"])
        if seen["what"].startswith("paid"):
            self._tally.add_checkout(at, seen["status"] == 201, seen["ms"])

    def _append(self, name: str, line: str) -> None:
        with (self._period / name).open("a", encoding="utf-8") as file:
            file.write(line + "\n")

    # Its minutes and its alarm

    def _new_period(self, since: datetime) -> None:
        """The records of one stretch, in a folder like the ones of the recorded incidents. A new one begins once the good version is back,
        so the old failure doesn't count as normal. A stretch without an alarm belongs to no case, so its folder is used again."""
        taken = sorted(int(one.name[4:]) for one in self.records.glob("INC-9[0-9][0-9]"))
        number = taken[-1] if taken and not (self.records / f"INC-{taken[-1]}" / "alert.json").exists() else (taken[-1] + 1 if taken else 900)
        if number > 999:
            raise Refused("There are 100 alarms in var/records. Move the old ones away first")
        with self._writing:
            self._period, self._since, self._alarm, self._rang = self.records / f"INC-{number}", since, None, 0
            shutil.rmtree(self._period, ignore_errors=True)
            self._period.mkdir()
            for name in ("logs.jsonl", "deploys.jsonl", "traces.jsonl"):
                (self._period / name).touch()
            self._append("metrics.csv", COLUMNS)
            self._shares.clear()

    def _waiting_emails(self) -> int | None:
        try:
            with sqlite3.connect(f"file:{self._run / 'pinecart.db'}?mode=ro", uri=True, timeout=1) as db:
                return db.execute("select count(*) from email_outbox where status = 'queued'").fetchone()[0]
        except sqlite3.Error:
            return None

    def _count(self) -> None:
        minute = whole_minute(datetime.now(UTC))
        while not self._ended.wait(max(0.05, (minute + MINUTE - datetime.now(UTC)).total_seconds() + SLOWER)):
            if datetime.now(UTC) < minute + MINUTE + timedelta(seconds=SLOWER):
                continue
            try:
                self._close(minute)
            except Exception as error:  # one odd minute is missing then, and the next ones go on
                self._trouble = f"A minute couldn't be counted: {type(error).__name__}"
            minute += MINUTE

    def _close(self, minute: datetime) -> None:
        services, checkouts = self._tally.close(minute)
        services |= self._mail.close(minute)[0]
        mail, queue = services.get("notifications", {}), self._waiting_emails()
        with (self.shop / SETTINGS).open("rb") as file:
            pools = tomllib.load(file)["db"]["pools"]
        with self._writing:
            if self._since is None or minute < self._since:
                return
            for service in ORDER:
                if service in services:
                    self._append("metrics.csv", as_line(minute, service, services[service], pools.get(service), queue if service == "notifications" else None))
                    self._shares[minute, service] = services[service]["error_rate"]
            self._minutes.append({"minute": iso(minute), "version": self.version, "failure": self._failure, **checkouts,
                                  "emails": mail.get("requests"), "emails_failed": mail.get("errors")})
            if alarm := rings(self._shares, minute, self._period.name):
                self._rang += 1
                if self._alarm is None:  # it may ring on, but it's the same alarm
                    (self._period / "alert.json").write_text(json.dumps(alarm, indent=1))
                    self._alarm = alarm
                    first = min(one["started_at"] for one in alarm["alerts"])
                    self._before = [one for one in self._minutes if iso(self._since) <= one["minute"] < first]

    def _good_minutes(self) -> int:
        with self._writing:
            return len({minute for minute, _ in self._shares}) if self._alarm is None else 0

    # The two clicks

    def allowed(self, key: str, a_fix: bool = False) -> bool:
        right = self.fix_key if a_fix else self.key
        return bool(right) and secrets.compare_digest(key.encode(), right.encode())

    def why_not(self) -> str | None:
        """Why nothing can be broken right now."""
        if self._doing:
            return self._doing
        if self._failure:
            return "One failure at a time. Put the good version back first"
        if self._fixed:
            return "A fix is in place. Put the good version back first, then a new stretch begins"
        if self._alarm:
            return "The alarm rings, and nobody broke anything here. Put the good version back first"
        if (missing := GOOD_MINUTES - self._good_minutes()) > 0:
            return f"It first counts {GOOD_MINUTES} good minutes, so a case knows what's normal. {missing} to go"
        return None

    def break_it(self, name: str) -> None:
        with self._lock:
            if name not in FAILURES:
                raise Refused("There's no such failure")
            if no := self.why_not():
                raise Refused(no)
            self._doing = "The good version is being swapped for the broken one"
            self._failure = name
        threading.Thread(target=self._break, args=(name,), daemon=True, name="breaks the shop").start()

    def put_back(self) -> None:
        with self._lock:
            if self._doing and not self._doing.startswith("More customers"):
                raise Refused(self._doing)
            if self._failure is None and self._alarm is None and self._fixed is None:
                raise Refused("The good version is live already")
            self._doing = "The good version is being put back"
        threading.Thread(target=self._back, daemon=True, name="puts it back").start()

    # The one change after two yeses

    def fix(self, order: dict[str, Any]) -> dict[str, str]:
        """It answers once it's done. The customers stay as they are, so everybody can see whether it helped."""
        fields = ("number", "kind", "target", "version", "result")
        if not all(isinstance(order.get(field), str) for field in fields) or not re.fullmatch(r"[0-9]+-[0-9]+-[0-9a-f]{8}", order["number"]):
            raise Refused("This isn't a whole fix")
        number = order["number"]
        with self._lock:
            if number in self._fixes:
                if (version := self._fixes[number]) is None:
                    raise Refused(f"This change began once and never finished. The shop runs version {self.version[:8]}")
                return {"done": "was done already", "version": version}
            if self._doing:
                raise Refused(f"{self._doing}. Nothing was changed")
            if self.version != order["version"]:
                raise Refused(f"The shop runs version {self.version[:8]}, and this fix is for {order['version'][:8]}. Nothing was changed")
            version = fixed_version(self.shop, order)
            self._doing = "A fix is being put in"
            try:
                note(self.records, number, None)  # before it changes anything
                self._deploy(version, by=f"AI SRE, fix {number}")
                note(self.records, number, version)
                self._fixes[number] = version
            except Exception as error:
                self._fixes[number] = None
                self._broke_down(error)
                raise Refused(f"The change began, and then something went wrong. {self._trouble}") from error
            self._failure, self._doing = None, ""
            self._fixed = {"number": number, "at": iso(datetime.now(UTC)), "version": version}
            return {"done": "done", "version": version}

    def _break(self, name: str) -> None:
        mine = lambda: self._failure == name and not self._doing.startswith("The good version is being put")
        try:
            if FAILURES[name].busy:
                with self._lock:
                    self._doing = "More customers come first. Then the broken version goes live"
                self._crowd.a_minute, self._crowd.in_a_hurry = BUSY / NORMAL * self._customers_a_minute, True
                full = whole_minute(datetime.now(UTC)) + 2 * MINUTE  # a whole busy minute with the good version, so it's clear that many customers alone do no harm
                while datetime.now(UTC) < full:
                    if self._ended.wait(0.2) or not mine():
                        return
            with self._lock:
                if not mine():
                    return
                self._deploy(version_of(self.shop, name))
                self._broken_at, self._doing = iso(datetime.now(UTC)), ""
        except Exception as error:
            self._broke_down(error)

    def _back(self) -> None:
        try:
            with self._lock:
                self._crowd.a_minute, self._crowd.in_a_hurry = self._customers_a_minute, False
                if self.version != GOOD:
                    self._deploy(GOOD)
                self._new_period(whole_minute(datetime.now(UTC)) + MINUTE)
                self._failure = self._broken_at = self._fixed = None
                self._doing = ""
        except Exception as error:
            self._broke_down(error)

    def _broke_down(self, error: Exception) -> None:
        self._trouble, self._doing = str(error) if isinstance(error, Refused) else f"Something went wrong: {type(error).__name__}", ""

    def _deploy(self, version: str, by: str | None = None) -> None:
        old = self.version
        author, _, message = git(self.shop, "show", "-s", "--format=%an%n%s", version).partition("\n")
        self._put_live(version)
        at = datetime.now(UTC)
        changed = [{"key": key, "from": before, "to": after} for key, before, after in self._settings_between(old, version)]
        with self._writing:
            self._append("deploys.jsonl", json.dumps({
                "deploy_id": f"dep-{at:%Y%m%d-%H%M}", "ts": iso(at), "service": "pinecart-web", "environment": "practice", "sha": version, "previous_sha": old, "deployed_by": by or author, "author": author,
                "message": message, "commits": [{"sha": version, "author": author, "message": message}], "config_diff": changed, "migrations_run": []}))

    def _settings_between(self, old: str, new: str) -> list[tuple[str, Any, Any]]:
        def flat(settings: dict, before: str = "") -> dict[str, Any]:
            return {key: value for name, one in settings.items() for key, value in (flat(one, f"{before}{name}.") if isinstance(one, dict) else {before + name: one}).items()}
        was, now = (flat(tomllib.loads(git(self.shop, "show", f"{version}:{SETTINGS}"))) for version in (old, new))
        return [(key, was.get(key), now.get(key)) for key in sorted(was | now) if was.get(key) != now.get(key)]

    # What the page may see

    def state(self) -> dict[str, Any]:
        with self._writing:
            minutes, alarm, rang = list(self._minutes), self._alarm, self._rang
        first = minutes[0]["minute"] if minutes else None
        known = {one["minute"]: one for one in minutes}
        if first:  # a minute that nobody counted, such as while the Mac slept, is shown as missing
            at, end = datetime.fromisoformat(first), datetime.fromisoformat(minutes[-1]["minute"])
            minutes = [known.get(iso(at + place * MINUTE), {"minute": iso(at + place * MINUTE)}) for place in range(int((end - at) / MINUTE) + 1)][-SHOWN:]
        broken = [name for name, one in self._running.items() if one.poll() is not None]
        return {"version": self.version, "good_version": GOOD, "good": self.version == GOOD, "failure": self._failure, "broken_at": self._broken_at, "fixed": self._fixed, "fixes": dict(self._fixes), "doing": self._doing or None, "why_not": self.why_not(),
                "trouble": self._trouble or (f"{' and '.join(broken)} stopped by itself" if broken else None), "minutes": minutes, "before": list(self._before), "alarm": alarm, "rang": rang}


def run(folder: Path, port: int, door_port: int) -> None:
    """In the foreground, until Ctrl C."""
    from aisre.shop.door import open_door
    keeper = Keeper(folder, port)
    door = open_door(keeper, door_port)  # first, so a second keeper is refused before it touches anything
    ended = threading.Event()
    for sign in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sign, lambda *_: ended.set())
    try:
        keeper.start()
        print(f"The practice shop runs, with version {GOOD[:8]} and about {NORMAL} customers a minute. Ctrl C stops it.", flush=True)
        ended.wait()
    finally:
        print("\nStopping. The good version is put back.", flush=True)
        door.shutdown()
        keeper.close()
