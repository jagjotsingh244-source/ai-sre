import json

import pytest

from aisre.receipts.make import _hours
from aisre.receipts.normal import find_start, too_late
from aisre.tools.records import Records
from tests.step2.practice import NAMES, SETTINGS, alarm, at, folder, records
from tests.step3.practice import receipts


def start(name):
    return find_start(records(name), list(dict.fromkeys(alert.service for alert in alarm(name).alerts)))


def deploys(name):
    return [json.loads(line) for line in (folder(name) / "deploys.jsonl").read_text().splitlines() if line.strip()]


@pytest.mark.parametrize("name, service, minute, second", [
    ("INC-001", "notifications", "2026-09-08 10:21", "10:21:04"),
    ("INC-002", "payment", "2026-09-16 13:30", "13:30:43"),
    ("INC-003", "checkout", "2026-09-23 03:14", "03:15:00"),  # its logs are gone, so the end of the minute counts
    ("INC-004", "payment", "2026-09-30 18:18", "18:18:01"),
    ("INC-005", "checkout", "2026-10-07 11:02", "11:02:36"),
    ("INC-007", "cart", "2026-10-21 10:00", "10:00:39"),
    ("INC-010", "checkout", "2026-11-12 14:03", "14:03:01"),
])
def test_when_it_started(name, service, minute, second):
    found = start(name)
    assert (found.service, found.minute, f"{found.at:%H:%M:%S}") == (service, at(minute), second)
    assert (found.line is None) == (name == "INC-003")


@pytest.mark.parametrize("name", ["INC-002", "INC-005", "INC-010"])
def test_the_guilty_change_counts_as_before_the_start(name):
    went_live = max(row["ts"] for row in deploys(name))
    found = start(name)
    assert not too_late(at(went_live.removesuffix("Z")), found)
    assert too_late(found.at.replace(second=59), found)


def test_inc_013_has_no_bad_minute_and_says_so():
    assert start("INC-013") is None
    receipt = receipts("INC-013").measure("When did it start?", "find_start", services=["checkout"])
    assert receipt.value == "No bad minute" and receipt.normal is None
    assert "highest was 0%" in " ".join(receipt.notes)


def test_inc_008_says_that_the_alarm_came_first():
    services = list(dict.fromkeys(alert.service for alert in alarm("INC-008").alerts))
    receipt = receipts("INC-008").measure("When did it start?", "find_start", services=services)
    assert receipt.value.startswith("2026-10-28 09:14") and "came before this" in " ".join(receipt.notes)


def small(tmp_path, shares, lines=()):
    """Made-up records: minute by minute, how many of 100 requests failed. None: that minute is missing."""
    rows = [f"2026-11-12T13:{30 + i}:00Z,checkout,100,{failed}" for i, failed in enumerate(shares) if failed is not None]
    (tmp_path / "metrics.csv").write_text("\n".join(["ts,service,requests,errors", *rows]) + "\n")
    logs = [("13:30:00", "info", "hello"), *lines]
    (tmp_path / "logs.jsonl").write_text("".join(json.dumps({"ts": f"2026-11-12T{when}Z", "service": "checkout", "level": level, "msg": text}) + "\n" for when, level, text in logs))
    return find_start(Records(tmp_path, alarm("INC-010"), SETTINGS), ["checkout"])


def test_a_missing_minute_is_not_a_zero(tmp_path):
    # 5, missing, 12: with a zero for the missing one, 12 would be new trouble. It's less than 3 times 5
    assert small(tmp_path, [5, 5, None, 12, 12, 12]) is None
    assert small(tmp_path, [5, 5, None, 16, 16]).minute == at("2026-11-12 13:33")
    assert small(tmp_path, [0, 0, 30, None, 30]).minute == at("2026-11-12 13:32")


def test_one_odd_minute_is_not_a_start(tmp_path):
    assert small(tmp_path, [0, 0, 4, 0, 0, 0, 40, 40]).minute == at("2026-11-12 13:36")
    assert small(tmp_path, [0, 0, 0, 0, 40]) is None  # the last minute alone can't show that it goes on
    assert small(tmp_path, [40, 40, 40]) is None  # broken from the first minute on: no "before", so no start
    assert small(tmp_path, [2, 2, 2]) is None  # exactly 2% isn't over 2%


def test_a_share_of_lines_is_not_a_share_of_requests(tmp_path):
    many = [("13:32:10", "error", "broken") for _ in range(50)]
    assert small(tmp_path, [0, 0, 1, 1], many) is None


def test_only_a_new_kind_of_error_gives_the_second(tmp_path):
    old = [("13:30:05", "error", "old trouble 1"), ("13:33:01", "error", "old trouble 2")]
    stray = [("13:32:01", "error", "a stray one")]  # one alone would make an innocent start look too early
    new = [(f"13:33:{s}", "error", f"broken {s}") for s in (20, 21, 22, 23)]
    shares = [0, 0, 0, 30, 30]
    assert f"{small(tmp_path, shares, old + stray + new).at:%H:%M:%S}" == "13:33:20"
    assert f"{small(tmp_path, shares, old + stray).at:%H:%M:%S}" == "13:34:00"
    early = [(f"13:32:5{s}", "error", f"broken {s}") for s in (6, 7, 8, 9)]
    assert f"{small(tmp_path, shares, early + new).at:%H:%M:%S}" == "13:32:56"


@pytest.mark.parametrize("name", NAMES)
def test_normal_ends_before_the_trouble(name):
    if found := start(name):
        first, last = found.normal
        assert first == records(name).first and (found.minute - last).seconds == 120


def test_a_normal_time_over_midnight_says_the_days():
    assert _hours((at("2026-11-12 13:30"), at("2026-11-12 14:01"))) == "13:30 to 14:01"
    assert _hours((at("2026-11-11 23:30"), at("2026-11-12 00:10"))) == "2026-11-11 23:30 to 2026-11-12 00:10"
