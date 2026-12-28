import json

from aisre.changes.history import list_changes, read_change
from tests.step2.practice import NAMES, at, folder, frozen, records, shop


def changes(name):
    return list_changes(folder(name), frozen(name).at, shop(name))


def one(name, change):
    return read_change(folder(name), frozen(name).at, shop(name), change)


def test_inc_010_went_from_50_to_5():
    [version] = changes("INC-010").rows
    assert version["went_live"] == "2026-11-12T14:02:13Z" and version["by"] == "Daniel Okafor"
    assert version["settings"] == [{"setting": "db.pools.checkout", "from": 50, "to": 5}]
    assert version["changes"][0]["files"] == ["config/pinecart.toml"]


def test_the_newest_comes_first_and_the_one_from_two_days_ago_is_there():
    assert [v["version"][:7] for v in changes("INC-013").rows] == ["68541c1", "90854f3"]


def test_no_new_version_is_said_out_loud():
    for name in ("INC-003", "INC-008"):
        answer = changes(name)
        assert answer.total == 0 and any("No new version" in note for note in answer.notes)


def test_what_came_after_the_alarm_is_left_out(tmp_path):
    lines = (folder("INC-010") / "deploys.jsonl").read_text()
    later = json.loads(lines) | {"ts": "2026-11-12T14:58:00Z", "sha": "e190c81" + "0" * 33, "message": "undo it"}
    (tmp_path / "deploys.jsonl").write_text(json.dumps(later) + "\n" + lines)
    answer = list_changes(tmp_path, frozen("INC-010").at, shop("INC-010"))
    assert answer.total == 1 and "undo it" not in str(answer)


def test_a_version_that_cannot_be_opened_is_still_listed(tmp_path):
    strange = {"ts": "2026-11-12T13:00:00Z", "sha": "f" * 40, "previous_sha": "", "deployed_by": "Sam", "config_diff": [],
               "commits": [{"sha": "f" * 40, "author": "Sam", "message": "?"}]}
    (tmp_path / "deploys.jsonl").write_text(json.dumps(strange) + "\n")
    answer = list_changes(tmp_path, frozen("INC-010").at, shop("INC-010"))
    assert answer.total == 1 and "can't be opened" in str(answer.rows)


def test_inc_007_holds_two_changes_and_each_opens_alone():
    [version] = changes("INC-007").rows
    assert [(c["change"][:7], c["author"]) for c in version["changes"]] == [("cd8df66", "Marcus Lee"), ("1b1b994", "Sofia Marquez")]
    coupon, pictures = one("INC-007", "cd8df66"), one("INC-007", "1b1b994")
    assert coupon.fields == ["app/cart.py"] and pictures.fields == ["app/catalog.py"]
    assert "Marcus Lee" in str(coupon.notes) and "Sofia Marquez" in str(pictures.notes)
    assert any(row["sign"] == "+" and "percent_off" in row["data"] for row in coupon.rows)
    assert "percent_off" not in str(pictures.rows)
    assert "1b1b994" in str(coupon.notes)  # it went live together with this one


def test_a_changed_line_has_its_own_number_in_the_file():
    rows = one("INC-010", "c6611ad").rows
    assert [(r["sign"], r["data"]) for r in rows] == [("-", "checkout = 50"), ("+", "checkout = 5")]
    lines = shop("INC-010").read("c6611ad", "config/pinecart.toml").splitlines()
    assert lines[rows[1]["line"] - 1] == "checkout = 5"
    assert "db.pools.checkout went from 50 to 5" in one("INC-010", "c6611ad").notes


def test_never_more_than_30_lines():
    for name in NAMES:
        for version in changes(name).rows:
            for change in version["changes"]:
                answer = one(name, change["change"])
                assert len(answer.rows) <= 30 <= max(30, answer.total)


def test_an_older_change_can_be_opened_too():
    assert "older than these records" in str(one("INC-005", "24681d4").notes)


def test_the_times_fit_the_records():
    assert changes("INC-010").data_to == at("2026-11-12 14:09") and records("INC-010").first
