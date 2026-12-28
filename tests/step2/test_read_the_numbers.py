import json

import pytest

from aisre.foundation.refused import Refused
from aisre.tools.numbers import read_number
from aisre.tools.records import Records
from tests.step2.practice import SETTINGS, alarm, at, records


def test_inc_010_before_and_after():
    before = read_number(records("INC-010"), "checkout", "errors", at("2026-11-12 13:30"), at("2026-11-12 14:01"))
    after = read_number(records("INC-010"), "checkout", "errors", at("2026-11-12 14:03"), at("2026-11-12 14:24"))
    assert before.value == 0 and "0 of 3,375 requests failed" in before.notes
    assert after.value == 978 and "978 of 2,418 requests failed" in after.notes


def test_a_share_comes_from_the_numbers():
    after = read_number(records("INC-010"), "checkout", "error_rate", at("2026-11-12 14:03"), at("2026-11-12 14:24"))
    assert after.value == pytest.approx(978 / 2418, abs=1e-4)


def test_every_minute_has_its_own_line_of_the_file():
    answer = read_number(records("INC-010"), "checkout", "errors", at("2026-11-12 14:02"), at("2026-11-12 14:03"))
    file = (SETTINGS.incidents_folder / "INC-010" / "metrics.csv").read_text().splitlines()
    assert [row["value"] for row in answer.rows] == [0, 31]
    for row, minute in zip(answer.rows, ("14:02", "14:03"), strict=True):
        assert file[row["line"] - 1].startswith(f"2026-11-12T{minute}:00Z,checkout")


def test_a_speed_is_the_highest_not_a_sum():
    answer = read_number(records("INC-010"), "checkout", "pool_in_use", at("2026-11-12 14:03"), at("2026-11-12 14:24"))
    assert answer.value == 5


def test_a_missing_minute_is_missing_never_zero(tmp_path):
    (tmp_path / "logs.jsonl").write_text(json.dumps({"ts": "2026-11-12T13:30:00Z", "service": "checkout", "level": "info", "msg": "x"}) + "\n")
    (tmp_path / "metrics.csv").write_text(
        "ts,service,requests,errors,error_rate\n2026-11-12T13:30:00Z,checkout,10,1,0.1\n"
        "2026-11-12T13:32:00Z,checkout,10,,\n2026-11-12T13:33:00Z,checkout,0,0,\n2026-11-12T13:34:00Z,checkout,10,2,0.2\n")
    small = Records(tmp_path, alarm("INC-010"), SETTINGS)
    errors = read_number(small, "checkout", "errors", small.first, small.last)
    assert [row["value"] for row in errors.rows] == [1, "missing", "missing", 0, 2]
    assert errors.value == 3 and "3 of 20 requests failed" in errors.notes  # never 3 of 30
    assert any("2 minutes are missing" in note and "13:31 to 13:32" in note for note in errors.notes)
    share = read_number(small, "checkout", "error_rate", small.first, small.last)
    assert [row["value"] for row in share.rows] == [0.1, "missing", "missing", "no requests", 0.2]


def test_an_unknown_number_gets_a_clear_no():
    with pytest.raises(Refused, match="error_rate"):
        read_number(records("INC-010"), "checkout", "happiness")


def test_a_number_this_service_does_not_have_is_not_zero():
    answer = read_number(records("INC-010"), "checkout", "queue_depth")
    assert answer.value is None and "nothing is recorded" in " ".join(answer.notes)
