"""The same five measurements every time, compared with what docs/v0/catalog.md found by hand."""

import json
import shutil

import pytest

from aisre.foundation.evidence import main
from aisre.foundation.refused import Refused
from aisre.investigate.first_look import first_look
from aisre.receipts import make
from tests.step2.practice import NAMES, SETTINGS, folder
from tests.step3.practice import looked, receipts

QUESTIONS = ["When did it start?", "How many requests fail?", "What do the errors say?", "What changed before it started?", "Is anything missing?"]


def text(receipt):
    return " | ".join([str(receipt.value), str(receipt.normal), *receipt.notes])


def test_inc_010_gives_the_five_receipts_from_the_mock():
    start, numbers, logs, changes, gaps = (found.receipt for found in looked("INC-010"))
    assert start.value == "2026-11-12 14:03:01"
    assert "31 of 111 checkout requests failed" in text(start) and "logs.jsonl:1293" in text(start)
    assert numbers.value == "978 of 2,418 requests failed" and numbers.normal == "0 of 3,375 requests failed, 13:30 to 14:01"
    assert logs.value.startswith("978 of 979 errors say the same: timed out waiting for a database connection")
    assert logs.normal == "0 errors say this, 13:30 to 14:01" and logs.lines[0] == 1293 and len(logs.sources) == 11
    assert changes.value == "1 new version, at 2026-11-12 14:02:13"
    for words in ("c6611ad5", "Daniel Okafor", "48 seconds before it started", "db.pools.checkout: 50 to 5"):
        assert words in text(changes), words
    assert gaps.value == "No minute is missing" and gaps.lines == []


@pytest.mark.parametrize("name", NAMES)
def test_every_incident_gets_the_same_five_questions(name):
    found = looked(name)
    assert [one.question for one in found] == QUESTIONS
    assert [one.receipt.number for one in found] == [1, 2, 3, 4, 5]
    assert all(one.seconds > 0 and one.receipt.value and one.receipt.sources for one in found)


@pytest.mark.parametrize("name, number, words", [
    ("INC-002", 2, "of 6"), ("INC-003", 5, "2026-09-23 03:12 to 03:40"), ("INC-003", 5, "dropped 41822 records"),
    ("INC-003", 4, "No new version"), ("INC-004", 4, "f9aa74f"), ("INC-007", 4, "Marcus Lee"), ("INC-007", 4, "Sofia Marquez"),
    ("INC-008", 3, "cloud-events"), ("INC-013", 2, "0 of "), ("INC-013", 4, "2 new versions"), ("INC-013", 4, "43 hours before"),
])
def test_what_the_catalog_says(name, number, words):
    receipt = looked(name)[number - 1].receipt
    assert words in text(receipt) + " ".join(receipt.sources)


@pytest.mark.parametrize("name", NAMES)
def test_the_error_receipt_points_to_the_lines_it_counted(name):
    receipt = looked(name)[2].receipt
    file = (folder(name) / "logs.jsonl").read_text().splitlines()
    lines = [json.loads(file[number - 1]) for number in receipt.lines]
    assert lines and all(line["level"] == "error" for line in lines)
    assert lines[0]["msg"].rpartition("ms: ")[2][:60] in receipt.value


def test_few_errors_mean_little_when_the_logs_are_gone():
    receipt = looked("INC-003")[2].receipt
    assert receipt.value.startswith("1 error: ")
    assert "No log line at all from 2026-09-23 03:14 to 03:40, so errors may be missing" in receipt.notes
    assert not any("may be missing" in note for note in looked("INC-010")[2].receipt.notes)


@pytest.mark.parametrize("broken", ["find_start", "read_number", "group_logs", "list_changes", "find_gaps"])
def test_one_broken_tool_leaves_four_receipts_and_one_not_checked(broken, monkeypatch):
    def breaks(*_, **__):
        raise RuntimeError("sam@mail.example")

    monkeypatch.setitem(make.TOOLS, broken, breaks)
    found = list(first_look(receipts("INC-010")))
    missing = [one for one in found if one.receipt is None]
    assert len(found) == 5 and len(missing) == 1
    assert missing[0].reason == "RuntimeError"  # its text could hold a customer's data
    assert [one.receipt.number for one in found if one.receipt] == [1, 2, 3, 4]


def test_without_the_numbers_the_rest_still_gets_its_turn(tmp_path):
    copy = shutil.copytree(folder("INC-010"), tmp_path / "INC-010")
    (copy / "metrics.csv").unlink()
    found = list(first_look(receipts("INC-010", folder=copy)))
    assert [one.question for one in found] == QUESTIONS
    assert [one.question for one in found if one.receipt] == ["What changed before it started?"]
    assert all("There's no metrics.csv" in one.reason for one in found if not one.receipt)


def test_a_clear_no_keeps_its_reason(monkeypatch):
    def refuses(*_, **__):
        raise Refused("These records are empty")

    monkeypatch.setitem(make.TOOLS, "find_gaps", refuses)
    assert list(first_look(receipts("INC-010")))[-1].reason == "These records are empty"


def test_what_is_already_measured_is_not_measured_again():
    left = list(first_look(receipts("INC-010", first_number=4), already={QUESTIONS[0], QUESTIONS[1], QUESTIONS[3]}))
    assert [(one.question, one.receipt.number) for one in left] == [(QUESTIONS[2], 4), (QUESTIONS[4], 5)]


def test_the_terminal_shows_them(capsys):
    assert main(["INC-010", "receipts"], SETTINGS) == 0
    shown = capsys.readouterr().out
    for words in (*QUESTIONS, "R1", "R5", "978 of 2,418", "0 of 3,375", "metrics.csv:235", "deploys.jsonl:1", "Measured again: same"):
        assert words in shown, words


def test_the_terminal_catches_a_changed_number(capsys):
    assert main(["INC-010", "receipts", "--change", "2=900 of 2,418 requests failed"], SETTINGS) == 0
    shown = capsys.readouterr().out
    assert shown.count("Measured again: same") == 4 and shown.count("Measured again: different. Thrown out") == 1
