"""A running shop keeps writing. A case about it reads nothing newer than its frozen time, so measuring again gives the same.

It uses the records of INC-002, copied into a throwaway shop as if that shop were running: first up to the alarm, then the rest comes in.
"""

import json
import shutil
from datetime import datetime, timedelta

import pytest

from aisre.foundation.forms import Alarm
from aisre.foundation.records import read_rows
from aisre.intake.clock import first_alarm, freeze
from aisre.intake.records import OUR_RECORDS, records_of
from aisre.investigate.first_look import first_look
from aisre.receipts.make import Receipts
from tests.step10.practice import copy_of_the_shop
from tests.step2.practice import SETTINGS

FILES = ("logs.jsonl", "metrics.csv", "deploys.jsonl", "traces.jsonl")


@pytest.fixture
def running():
    """The settings, the alarm, and what still comes in after it."""
    with copy_of_the_shop("9667caa3") as shop:
        there, old = shop / OUR_RECORDS / "INC-900", SETTINGS.incidents_folder / "INC-002"
        there.mkdir(parents=True)
        alarm = json.loads((old / "alert.json").read_text()) | {"incident": "INC-900"}
        alarm = Alarm.model_validate(alarm | {"alerts": alarm["alerts"][:1]})
        moment, later = first_alarm(alarm), {}
        for name in FILES[:2]:
            lines = (old / name).read_text().splitlines(keepends=True)
            when = [datetime.fromisoformat(json.loads(line)["ts"] if name != "metrics.csv" else line.split(",")[0]) if line[0] != "t" else moment - timedelta(days=1) for line in lines]
            (there / name).write_text("".join(line for line, at in zip(lines, when, strict=True) if at < moment))
            later[there / name] = "".join(line for line, at in zip(lines, when, strict=True) if at >= moment)
        for name in FILES[2:]:
            shutil.copy(old / name, there / name)
        yield SETTINGS.model_copy(update={"practice_shop": shop}), alarm, later


def _desk(settings, alarm):
    folder = records_of(alarm, settings)
    clock = freeze(alarm, folder)
    return Receipts(alarm, folder, clock.at, clock.live_version, settings)


def test_every_receipt_is_the_same_while_new_lines_keep_coming(running):
    settings, alarm, later = running
    desk = _desk(settings, alarm)
    receipts = [found.receipt for found in first_look(desk) if found.receipt]
    receipts += [desk.measure("How many?", "read_number", service=service, number=number) for service in ("payment", "checkout") for number in ("requests", "errors")]
    assert len(receipts) >= 8
    for half in range(2):  # it goes on writing between two measurements
        for file, text in later.items():
            with file.open("a") as records:
                records.write(text[:len(text) // 2] if half == 0 else text[len(text) // 2:])
        assert set(desk.all_again(receipts, None).values()) == {"same"}


def test_nothing_newer_than_the_alarm_is_read(running):
    settings, alarm, later = running
    for file, text in later.items():
        with file.open("a") as records:
            records.write(text)
    desk = _desk(settings, alarm)
    moment = first_alarm(alarm)
    assert desk.records.logs and all(row.at < moment for row in desk.records.logs)
    assert max(row.at for row in desk.records.numbers) == moment - timedelta(minutes=1)
    assert len(desk.records.logs) < len(read_rows(desk.folder, "logs.jsonl"))


def test_a_half_written_line_is_left_alone(running):
    settings, alarm, _ = running
    file = records_of(alarm, settings) / "logs.jsonl"
    before = read_rows(file.parent, "logs.jsonl", first_alarm(alarm))
    with file.open("a") as records:
        records.write('{"ts": "2026-09-16T13:32:5')
    assert read_rows(file.parent, "logs.jsonl", first_alarm(alarm)) == before


def test_the_recorded_incidents_are_still_read_whole():
    alarm = Alarm.model_validate(json.loads((SETTINGS.incidents_folder / "INC-002" / "alert.json").read_text()))
    desk = _desk(SETTINGS, alarm)
    assert desk.records.until is None and max(row.at for row in desk.records.logs) > first_alarm(alarm)
