import json

import pytest

from aisre.intake.clock import freeze
from tests.step2.practice import alarm, at, frozen

RIGHT = {
    "INC-001": ("2026-09-08 10:27", "3d6a355"),
    "INC-002": ("2026-09-16 13:33", "9667caa"),
    "INC-003": ("2026-09-23 03:20", "8a6b8b35"),  # no new version in the records, so the log lines say it
    "INC-004": ("2026-09-30 18:20", "f9aa74f"),
    "INC-005": ("2026-10-07 11:09", "3a86831"),
    "INC-007": ("2026-10-21 10:07", "1b1b994"),
    "INC-008": ("2026-10-28 09:03", "38fde0c4"),
    "INC-010": ("2026-11-12 14:09", "c6611ad"),
    "INC-013": ("2026-11-27 11:42:10", "68541c1"),
}


@pytest.mark.parametrize("name", RIGHT)
def test_the_clock_stops_at_the_first_alert_with_the_version_that_was_live(name):
    when, version = RIGHT[name]
    assert frozen(name).at == at(when)
    assert frozen(name).live_version.startswith(version)


def write(folder, name, *rows):
    (folder / name).write_text("".join(json.dumps(row) + "\n" for row in rows))


def test_a_version_that_came_after_the_alarm_was_not_live(tmp_path):
    write(tmp_path, "logs.jsonl")
    write(tmp_path, "deploys.jsonl", {"ts": "2026-11-12T14:30:00Z", "sha": "b" * 40}, {"ts": "2026-11-12T13:00:00Z", "sha": "a" * 40})
    assert freeze(alarm("INC-010"), tmp_path).live_version == "a" * 40


def test_without_any_trace_of_a_version_it_says_so(tmp_path):
    write(tmp_path, "logs.jsonl", {"ts": "2026-11-12T14:30:00Z", "build": "bbbbbbbb"})
    write(tmp_path, "deploys.jsonl")
    assert freeze(alarm("INC-010"), tmp_path).live_version is None
