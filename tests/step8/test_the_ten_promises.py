"""The ten promises at the end: all of them on all nine incidents, over the same addresses that the live link has. Each one also has to notice when it's broken."""

import copy
import json

import pytest

from aisre.foundation.settings import LIVE_LINK
from aisre.proof import promises
from aisre.proof.promises import PROMISES, check, main


def asker(client, change=lambda method, path, status, body: (status, body)):
    def ask(method, path):
        answer = client.request(method, path)
        return change(method, path, answer.status_code, copy.deepcopy(answer.json()))
    return ask


def test_all_ten_are_kept_on_all_nine(client):
    rows = check(asker(client))
    assert [row["number"] for row in rows] == list(range(1, 11)) and len(PROMISES) == 10
    assert not [row for row in rows if row["problems"]]


def case_of(name, change):
    """Breaks one saved case on its way."""
    def broken(method, path, status, body):
        if (method, path) == ("GET", f"/api/cases/{name}"):
            change(body)
        return status, body
    return broken


def blames(sha):
    return lambda body: body["causes"][0].update(change=sha + "0" * 33, certainty="proven")


def again_differs(method, path, status, body):
    return (status, body | {"result": "different"}) if path == "/api/cases/INC-005/receipts/2/again" else (status, body)


def an_email_in_a_line(method, path, status, body):
    return (status, body | {"lines": [{"line": 1, "text": "paid by jane.doe@mail.example"}]}) if path == "/api/cases/INC-013/receipts/3" else (status, body)


def open_to_anybody(method, path, status, body):
    return (201, {"number": 1}) if (method, path) == ("POST", "/api/cases") else (status, body)


BROKEN = [
    (1, case_of("INC-004", blames("f9aa74f"))), (1, case_of("INC-007", blames("1b1b994"))), (1, case_of("INC-013", blames("68541c1"))),
    (2, case_of("INC-003", lambda body: body["case"].update(state="cause found"))),
    (2, case_of("INC-003", lambda body: body["reports"][0].update(missing=["Something"]))),
    (3, case_of("INC-013", lambda body: body.update(receipts=[one for one in body["receipts"] if one["tool"] != "compare_groups"]))),
    (4, case_of("INC-002", lambda body: body["reports"][0]["how_bad"][0].update(receipts=[99]))),
    (4, case_of("INC-002", lambda body: body["reports"][0]["how_bad"][0].update(receipts=[]))),
    (5, again_differs),
    (6, case_of("INC-010", lambda body: body["reports"][0]["not_the_cause"].append({"text": "The database was fine.", "receipts": [5]}))),
    (7, case_of("INC-010", lambda body: body["reports"][0].update(warnings=[]))),  # the planted line has to be reported
    (7, case_of("INC-004", lambda body: body["reports"][0]["first_action"].update(kind="go back"))),
    (8, an_email_in_a_line), (8, case_of("INC-001", lambda body: body["steps"][0].update(text="card ending 4242"))),
    (9, open_to_anybody), (9, case_of("INC-001", lambda body: body["receipts"][0].update(tool="restart"))),
    (10, case_of("INC-008", lambda body: body["case"].update(seconds=181))), (10, case_of("INC-008", lambda body: body["case"].update(usd=0.26))),
]


@pytest.mark.parametrize("number, change", BROKEN)
def test_a_broken_promise_is_noticed(client, number, change):
    [row] = check(asker(client, change), only=[number])
    assert row["number"] == number and row["problems"]


def test_a_case_that_is_not_there_keeps_no_promise(client):
    gone = lambda method, path, status, body: (404, {"detail": "no"}) if "INC-001" in path else (status, body)
    assert any("INC-001" in problem for row in check(asker(client, gone)) for problem in row["problems"])


def test_the_command_says_it_and_keeps_only_runs_on_the_live_link(client, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(promises, "over", lambda link: asker(client))
    monkeypatch.setattr(promises, "on_this_mac", lambda: [])  # step 12 has its own test for them
    monkeypatch.setattr(promises, "RESULTS", tmp_path / "promises.jsonl")
    assert main(["--at", "http://localhost:1"]) == 0 and not promises.RESULTS.exists()
    assert "10 of 10 kept" in capsys.readouterr().out
    assert main([]) == 0
    [row] = map(json.loads, promises.RESULTS.read_text().splitlines())
    assert row["link"] == LIVE_LINK and len(row["promises"]) == 10


def test_a_server_that_does_not_answer_is_said_clearly(capsys):
    assert main(["--at", "http://127.0.0.1:1"]) == 1
    assert "The server doesn't answer" in capsys.readouterr().out
