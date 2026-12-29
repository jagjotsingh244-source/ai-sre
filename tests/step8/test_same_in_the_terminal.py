"""One command sends an alarm, one watches the case. Both show the same as the page, word for word."""

import json
import os
import re
import socket
import subprocess
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest
import uvicorn

from aisre.dashboard import terminal
from aisre.foundation.app import create_app
from aisre.foundation.cases import OneCase, work_on
from aisre.lab.words import in_words
from aisre.lab.worker import TRYING
from aisre.proof.fake_ai import FakeAI, allows, down
from aisre.proof.run_all import said_once
from aisre.timeline import live
from aisre.timeline.saved import Saved, whole
from tests.conftest import PASSCODE
from tests.step1 import examples
from tests.step1.test_worker import until
from tests.step10.test_lab import Room, _never, _try
from tests.step2.practice import alarm as practice_alarm
from tests.step5.practice import run, verdict
from tests.step6.practice import try_bad


@contextmanager
def serving(app):
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error", timeout_graceful_shutdown=1))
    thread = threading.Thread(target=server.run)
    thread.start()
    until(lambda: server.started)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(10)


@pytest.fixture
def link(settings, monkeypatch):
    monkeypatch.setattr(live, "SHORTEST", 0)
    monkeypatch.setattr(live, "LONGEST", 0)
    monkeypatch.setattr(terminal, "TRY_AGAIN_AFTER", 0)
    monkeypatch.setattr(terminal, "load_settings", lambda: settings)
    with serving(create_app(settings, lambda case, store: "can't tell")) as link:
        yield link


@pytest.fixture
def alarm(tmp_path):
    file = tmp_path / "alarm.json"
    file.write_text(json.dumps(examples.ALARM))
    return file


def test_the_page_and_the_terminal_say_the_same_word_for_word(store, settings, tmp_path):
    """All nine saved cases, one whose checks failed and one that stopped. The page's own test compares both ways."""
    shelf, cases = Saved(), {}
    for name in [*shelf.names(), *shelf.repairs()]:
        cases[name] = whole(shelf, shelf.number(name)) | shelf.repair(name)
    try_bad("can it be to blame", store, settings, tmp_path)
    cases["checks failed"] = whole(store, 1)
    run(store, settings, name="INC-010")  # the judge doesn't answer
    cases["stopped"] = whole(store, 2)
    # Step 9: one that went on after a restart with a hidden line, and one that waits for the AI
    store.add_case(practice_alarm("INC-013"))
    trap = lambda line: allows(" 500 " not in line)
    for _ in range(2):
        OneCase(store.take_next(), store, settings, FakeAI(said_once("INC-013"), trap)).next()
        store.cut_off(goes_on=3)
    store.set_state(3, work_on(store.take_next(), store, settings, FakeAI(said_once("INC-013"), trap)))
    cases["went on"] = whole(store, 3)
    store.add_case(practice_alarm("INC-007"))
    patient = settings.model_copy(update={"ai_waits_minutes": (1, 3, 10), "ai_waits_seconds": (0, 0)})
    work_on(store.take_next(), store, patient, FakeAI([down()] * 3))
    cases["waits"] = whole(store, 4)
    # Step 10: a fix, no fix, and one that's still being tried
    fixed = in_words(_try("INC-002", "9667caa", Room("INC-002", _never)))
    cases["a fix"] = cases["INC-002"] | {"fix": fixed}
    cases["no fix"] = cases["INC-002"] | {"fix": in_words(_try("INC-002", "9667caa", Room("INC-002", _never, tests=False)))}
    cases["trying a fix"] = cases["INC-002"] | {"fix": None, "lab": TRYING}
    # Step 11: the yeses, before the first one, in the last look, with one that ran out, and when it's done
    from tests.step11.practice import CODE, Clock, a_case, a_fix, desk, say, tried
    ours, clock, fix = settings.model_copy(update={"approval_code": CODE, "practice_shop": tmp_path / "pinecart-live"}), Clock(), a_fix()
    number, yeses = a_case(store, fix), desk(store, ours, clock)
    slip = lambda name: cases.update({name: cases["a fix"] | {"approval": yeses.status(number)}})
    slip("first yes")
    say(yeses, number, 1, fix)
    slip("last look")
    clock.later(minutes=31)
    slip("ran out")
    assert [cases[name]["approval"]["ask"] for name in ("first yes", "last look", "ran out")] == [1, 2, 1]
    yeses.no(number, fix.fingerprint)
    slip("a no")
    # Step 12: did it help? While it counts, and with each of the three answers. And an undo
    from aisre.recovery.count import judge
    from aisre.recovery.watch import in_words as helped
    from tests.step12.practice import CHANGED, GOOD, after, row, seen
    for name, minutes in {"counting": [0, 0], "fixed": [0] * 5, "not fixed": [57] * 10, "too few": [None] * 10}.items():
        cases[name] = cases["a fix"] | {"recovery": helped(judge(seen(row(*minutes)), CHANGED, GOOD, after(len(minutes))))}
    cases["an undo"] = cases["a fix"] | {"fix": in_words(tried(fix.model_copy(update={"kind": "undo the fix", "undoes": "1-1-aaaaaaaa", "before": fix.after, "after": fix.before})))}
    # Step 13: a case that started with a hint
    hint = cases["INC-010"]["steps"][5] | {"number": 99, "kind": "hint", "receipt": None, "text": "A hint, not proof: case 4 began in the same way. If that doesn't fit, it goes on as always"}
    cases["a hint"] = cases["INC-010"] | {"steps": [*cases["INC-010"]["steps"], hint]}
    # Step 14: a case that other alarms joined
    from aisre.intake.storm import in_words as together
    from tests.step14.practice import made_up, take
    joined = take(store, made_up("payment", incident="INC-950")).case.number
    take(store, made_up("checkout", 30, incident="INC-950"))
    store.set_state(joined, "stopped")
    take(store, made_up("payment", 600, incident="INC-950"))
    cases["joined alarms"] = cases["INC-010"] | {"alarms": together(store.case(joined), store.joined(joined))}
    assert fixed["fix"] and cases["no fix"]["fix"]["fix"] is None
    assert cases["went on"]["hidden"] and cases["went on"]["reports"] and cases["waits"]["case"]["state"] == "waiting for the AI"
    assert [cases[name]["case"]["state"] for name in ("checks failed", "stopped")] == ["checks failed", "stopped"]
    receipts = {name: {one["number"]: one for one in body["receipts"]} for name, body in cases.items()}
    said = {name: {"body": body, "answer": [line for line in terminal.answer_lines(body) if line],
                   "steps": [[*terminal.step_lines(step, receipts[name].get(step["receipt"])), terminal.took(step["seconds"]), terminal.usd(step["usd"])] for step in body["steps"]]}
            for name, body in cases.items()}
    file = tmp_path / "said.json"
    file.write_text(json.dumps(said))
    page = subprocess.run(["npx", "vitest", "run", "src/same.test.jsx"], cwd="aisre/dashboard", env=os.environ | {"SAID": str(file)}, capture_output=True, text=True, timeout=60)
    assert page.returncode == 0 and "skipped" not in page.stdout, page.stdout[-4000:] + page.stderr[-6000:]


def test_watch_shows_every_step_and_the_answer(link, capsys):
    assert terminal.main(["watch", "INC-010", "--at", link]) == 0
    shown = capsys.readouterr().out
    assert shown.index("Case opened. Clock frozen at 14:09") < shown.index("Report ready") < shown.index("FIRST ACTION") < shown.index("Go back to version 911fd80b")
    for number in range(1, 9):
        assert re.search(rf"^  R{number}  ", shown, re.M)
    assert "A replay of a real run on 2026-12-28" in shown and f"{link}/#/cases/INC-010" in shown and "\033" not in shown


def test_after_a_lost_connection_it_gets_only_what_it_missed(link, monkeypatch, capsys):
    server, asked = terminal.Server(link), []
    real = server._open

    def breaks(request, timeout):
        address = request if isinstance(request, str) else request.full_url
        answer = real(request, timeout=timeout)
        if "/live" not in address:
            return answer
        asked.append(address)
        if len(asked) > 1:
            return answer

        class Cut:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                answer.close()

            def __iter__(self):
                for count, line in enumerate(answer):
                    if count > 30:
                        raise OSError
                    yield line
        return Cut()
    monkeypatch.setattr(server, "_open", breaks)
    assert terminal.watch(server, "INC-010") == 0
    shown = capsys.readouterr().out
    assert len(asked) == 2 and "after=0" in asked[0] and "after=0" not in asked[1] and "Lost the connection" in shown
    assert len(re.findall(r"^  R\d+  ", shown, re.M)) == 8


def test_send_then_the_same_one_again(link, alarm, capsys):
    assert terminal.main(["send", str(alarm), "--at", link]) == 0
    assert "Case 1 is open" in capsys.readouterr().out
    assert terminal.main(["send", str(alarm), "--at", link]) == 0
    assert "You already sent this one. It's still case 1. Nothing new was started." in capsys.readouterr().out


def test_an_alarm_without_a_service_is_sent_back(link, tmp_path, capsys):
    file = tmp_path / "half.json"
    file.write_text(json.dumps({**examples.ALARM, "alerts": [{key: value for key, value in examples.ALARM["alerts"][0].items() if key != "service"}]}))
    assert terminal.main(["send", str(file), "--at", link]) == 1
    shown = capsys.readouterr().out
    assert "Sent back" in shown and "the service is missing" in shown and "Nothing was started" in shown


def test_each_outage_has_a_clear_message(link, alarm, settings, monkeypatch, capsys):
    monkeypatch.setattr(terminal, "load_settings", lambda: settings.model_copy(update={"passcode": type(settings.passcode)("another-passcode")}))
    assert terminal.main(["send", str(alarm), "--at", link]) == 1
    shown = capsys.readouterr().out
    assert "Wrong passcode" in shown and "another-passcode" not in shown and PASSCODE not in shown
    assert terminal.main(["watch", "INC-010", "--at", "http://127.0.0.1:1"]) == 1
    assert "The server doesn't answer." in capsys.readouterr().out
    assert terminal.main(["send", "nothing-here.json", "--at", link]) == 1
    assert "There's no file" in capsys.readouterr().out
    assert terminal.main(["watch", "99", "--at", link]) == 1
    assert "There's no case 99" in capsys.readouterr().out


def test_the_database_is_down_but_the_saved_cases_still_play(settings, monkeypatch, alarm, capsys):
    monkeypatch.setattr(live, "SHORTEST", 0)
    monkeypatch.setattr(live, "LONGEST", 0)
    monkeypatch.setattr(terminal, "load_settings", lambda: settings)
    with serving(create_app(settings.model_copy(update={"database_url": type(settings.database_url)("postgresql://nobody@127.0.0.1:1/none")}), database_wait=0.2)) as link:
        assert terminal.main(["watch", "INC-003", "--at", link]) == 0
        assert "Can't tell." in capsys.readouterr().out
        assert terminal.main(["send", str(alarm), "--at", link]) == 1
        assert "The database doesn't answer." in capsys.readouterr().out


def test_a_log_line_cannot_change_what_the_terminal_shows(capsys):
    terminal._print("before\x1b[2Jafter\x07")
    assert capsys.readouterr().out == "before[2Jafter\n"


def test_the_command_exists():
    assert Path("pyproject.toml").read_text().count('aisre = "aisre.dashboard.terminal:main"') == 1
    assert "send" in subprocess.run(["uv", "run", "aisre", "--help"], capture_output=True, text=True, check=True).stdout
