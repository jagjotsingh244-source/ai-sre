import os
import subprocess
import time
from pathlib import Path

import pytest

from aisre.dashboard import doors
from tests.conftest import PASSCODE

DASHBOARD = Path("aisre/dashboard")
START = "/api/background-test"


@pytest.mark.parametrize("wrong", ["", "wrong", PASSCODE + "x", PASSCODE[:-1], '{"a": 1}', "pässcode"])
def test_a_wrong_passcode_gets_wrong_passcode_and_nothing_else(client, wrong):
    answer = client.post("/api/passcode", content=wrong.encode())
    assert answer.status_code == 401
    assert answer.text == "Wrong passcode"
    assert "set-cookie" not in answer.headers
    assert client.get("/api/passcode").json() is False


def test_the_right_passcode_opens_the_door(client):
    answer = client.post("/api/passcode", content=PASSCODE)
    assert answer.status_code == 204
    cookie = answer.headers["set-cookie"]
    assert PASSCODE not in cookie
    for rule in ("HttpOnly", "Secure", "SameSite=strict"):
        assert rule in cookie
    assert client.get("/api/passcode").json() is True


def test_a_visitor_can_read_but_not_start(client):
    assert client.get(START).status_code == 200
    answer = client.post(START)
    assert (answer.status_code, answer.json()) == (401, {"detail": "This needs the passcode"})
    assert client.get(START).json() == "not started"


def test_a_made_up_or_old_pass_is_refused(client, settings, monkeypatch):
    good = doors.make_pass(settings)
    until, seal = good.split(".")
    for bad in ("", "x", "1.2", f"{int(until) + 1}.{seal}", f"{until}.", "é.é"):
        assert not doors.is_valid(settings, bad)
    assert doors.is_valid(settings, good)
    now = time.time()
    monkeypatch.setattr(doors.time, "time", lambda: now + doors.PASS_SECONDS + 1)
    assert not doors.is_valid(settings, good)


def test_work_goes_on_after_the_answer(client):
    client.post("/api/passcode", content=PASSCODE)
    before = time.monotonic()
    answer = client.post(START, params={"seconds": 1})
    assert answer.status_code == 202
    assert time.monotonic() - before < 0.5
    assert client.get(START).json() == "working"
    time.sleep(1.2)
    assert client.get(START).json() == "finished"


def test_what_the_browser_downloads_holds_no_key(tmp_path, settings):
    keys = {"PASSCODE": PASSCODE, "DATABASE_URL": settings.database_url.get_secret_value()}
    subprocess.run(
        ["npm", "run", "build", "--", "--outDir", str(tmp_path), "--emptyOutDir"],
        cwd=DASHBOARD, env=os.environ | keys, check=True, capture_output=True,
    )
    files = [f for f in tmp_path.rglob("*") if f.is_file()]
    assert any(f.suffix == ".js" for f in files)
    for file in files:
        for value in keys.values():
            assert value.encode() not in file.read_bytes(), file.name
