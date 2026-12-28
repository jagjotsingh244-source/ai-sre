import json

from aisre.tools.gaps import find_gaps
from aisre.tools.records import Records
from tests.step2.practice import SETTINGS, alarm, records


def everything(name, service):
    return find_gaps(records(name), service, records(name).first, records(name).last)


def test_inc_003_lost_29_minutes_and_says_so():
    answer = everything("INC-003", "checkout")
    text = str(answer.rows)
    assert answer.value == 29
    assert "2026-09-23 03:12 to 03:40" in text and "dropped 41822 records" in text
    assert "line': 372" in text


def test_inc_010_has_no_gaps():
    answer = everything("INC-010", "checkout")
    assert answer.value == 0 and answer.rows == []
    assert any("No minute is missing" in note for note in answer.notes)


def test_numbers_that_stop_too_early_are_missing_too():
    answer = everything("INC-008", "checkout")
    assert "2026-10-28 09:41 to 09:47" in str([row for row in answer.rows if "no numbers" in row["what"]])


def test_failed_requests_without_a_line_mean_lost_lines(tmp_path):
    lines = [{"ts": f"2026-11-12T13:{minute}:00Z", "service": service, "level": "info", "msg": "x"}
             for minute, service in ((30, "checkout"), (31, "cart"), (32, "cart"))]
    (tmp_path / "logs.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    (tmp_path / "metrics.csv").write_text("ts,service,requests,errors\n" + "".join(
        f"2026-11-12T13:{minute}:00Z,checkout,10,{errors}\n" for minute, errors in ((30, 0), (31, 4), (32, 0))))
    small = Records(tmp_path, alarm("INC-010"), SETTINGS)
    answer = find_gaps(small, "checkout", small.first, small.last)
    assert answer.value == 1 and "13:31" in answer.rows[0]["minutes"]  # 13:32 was only quiet
