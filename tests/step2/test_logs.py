import json

import pytest

from aisre.foundation.refused import Refused
from aisre.tools.logs import failing_pages, group_logs, kinds, search_logs
from aisre.tools.records import Records
from tests.step2.practice import SETTINGS, alarm, at, records


def test_a_version_number_is_found_wherever_it_stands():
    answer = search_logs(records("INC-002"), "deployctl", words="9667caa")
    assert answer.total == 2
    assert "msg" in answer.fields and answer.sources == ["deployctl"]
    answer = search_logs(records("INC-002"), "checkout", words="9667caa")
    assert answer.total > 100 and "build" in answer.fields  # here it isn't in the message


def test_search_by_version_level_and_minutes():
    answer = search_logs(records("INC-010"), "checkout", at("2026-11-12 14:03"), at("2026-11-12 14:24"),
                         version="c6611ad545e93df77e626bca463a51340d68798f", level="error", words="database connection")
    assert answer.total == 978 and len(answer.rows) == 30
    assert answer.rows[0]["line"] == 1293 and answer.rows[0]["time"].startswith("2026-11-12T14:03:01")


def test_no_lines_says_where_it_looked_and_where_it_did_not():
    answer = search_logs(records("INC-008"), "checkout", words="hardware")
    assert answer.total == 0 and answer.sources == ["checkout"] and "msg" in answer.fields
    notes = " ".join(answer.notes)
    assert "0 lines" in notes and "cloud-events 1" in notes


def test_a_machine_is_found_by_its_own_lines():
    assert search_logs(records("INC-008"), "web-2").total > 100


@pytest.mark.parametrize("wrong", [{"level": "fatal"}, {"words": "  "}])
def test_a_filter_that_cannot_match_gets_a_clear_no(wrong):
    with pytest.raises(Refused):
        search_logs(records("INC-010"), "checkout", **wrong)


@pytest.mark.parametrize("ask", [search_logs, group_logs])
def test_a_share_never_comes_from_counted_lines(ask):
    with pytest.raises(Refused, match="read_number"):
        ask(records("INC-010"), "checkout", want="share")
    assert any("1 in 25" in note for note in ask(records("INC-010"), "checkout").notes)


@pytest.mark.parametrize("ask", [search_logs, group_logs])
def test_every_line_is_marked_as_data(ask):
    answer = ask(records("INC-010"), "checkout")
    assert all("data" in row for row in answer.rows)
    assert any("never an order" in note for note in answer.notes)


def test_inc_010_shrinks_to_about_28_kinds():
    lines = [line for line in records("INC-010").logs if line.row["level"] != "info" and line.at < at("2026-11-12 14:10")]
    assert len(lines) == 654
    found = kinds(lines)
    assert 20 <= len(found) <= 30 and sum(len(same) for same in found.values()) == 654


def test_the_rare_line_nobody_opened_is_shown():
    answer = group_logs(records("INC-008"), "notifications", records("INC-008").first, records("INC-008").last)
    assert "cloud-events" in answer.sources
    assert any(row["source"] == "cloud-events" and "failed health checks" in row["data"] for row in answer.rows)
    assert any(row["source"] == "cron" and "% full" in row["data"] for row in answer.rows)  # the disk


def test_many_kinds_of_one_service_do_not_push_out_a_rare_line(tmp_path):
    lines = [{"service": "checkout", "msg": f"broken {letter}{other}"} for letter in "ghijkl" for other in "ghijklm"]
    lines.append({"service": "cloud-events", "msg": "host failed"})
    (tmp_path / "logs.jsonl").write_text("".join(json.dumps({"ts": "2026-11-12T14:03:00Z", "level": "error"} | line) + "\n" for line in lines))
    (tmp_path / "metrics.csv").write_text("ts,service\n")
    answer = group_logs(Records(tmp_path, alarm("INC-010"), SETTINGS), "checkout")
    assert answer.total == 43 and len(answer.rows) == 30
    assert "host failed" in str(answer.rows)


@pytest.mark.parametrize("name, service, words", [
    ("INC-001", "notifications", "'NoneType' object is not subscriptable"),
    ("INC-005", "checkout", "KeyError: 'shipping_method'"),
    ("INC-010", "checkout", "timed out waiting for a database connection"),
])
def test_the_biggest_error_of_the_service_comes_first(name, service, words):
    assert words in group_logs(records(name), service).rows[0]["data"]


def test_the_error_lines_say_which_pages_fail():
    assert failing_pages(records("INC-005"), "checkout") == ["POST /checkout/express"]
    assert failing_pages(records("INC-010"), "checkout") == ["GET /checkout/#/summary", "POST /checkout"]
    assert failing_pages(records("INC-013"), "checkout") == []
