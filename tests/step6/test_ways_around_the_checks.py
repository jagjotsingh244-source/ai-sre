"""Wrong answers that once got through the checks, and right ones that were refused. Found in the review of step 6."""

import json
import shutil
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from aisre.changes.reach import CANNOT
from aisre.check.same_number import not_on_them
from aisre.check.to_blame import cleared
from aisre.foundation.refused import Refused
from aisre.judge.side_by_side import left_out, side_by_side
from aisre.receipts import make, normal
from tests.step5.practice import idea, run, said
from tests.step6.practice import LOOKED_AT_THE_DATABASE, NOTHING_PICKED, answer, desk, folder, try_bad
from tests.step6.test_same_number import receipt

CARD_COMPANY = idea("The card company is down", change=None, family="dependency down", receipts_for=[2, 3])


# Who gets blamed

def test_an_innocent_change_named_only_in_the_sentence_is_caught(store, settings):
    bad = answer(idea("The new catalog version f9aa74f3 broke the card payments", family="code regression", change=None, receipts_for=[2, 3, 4]), action="call someone")
    run(store, settings, bad, bad, name="INC-004", rounds=NOTHING_PICKED)
    assert store.case(1).state == "checks failed" and "can't reach what fails" in str(store.reports(1)[0].crossed_out)
    assert store.causes(1)[0].certainty != "proven"


def test_the_version_that_brought_the_guilty_change_may_be_named(store, settings):
    right = idea("Version 1b1b994d brought a coupon change that crashes", change="cd8df66", family="code regression", receipts_for=[3, 4])
    run(store, settings, answer(right, action="undo one change"), name="INC-007", rounds=NOTHING_PICKED)
    assert store.case(1).state == "cause found"


@pytest.mark.parametrize("name", ["can it be to blame", "is the time right"])
def test_nobody_is_called_for_a_change_that_code_cleared(store, settings, tmp_path, name):
    try_bad(name, store, settings, tmp_path)
    assert store.reports(1)[0].call and not any(word in str(store.reports(1)[0].call) for word in ("wrote the change", "their part has the fault"))


def test_no_path_does_not_clear_a_change_while_the_database_is_in_trouble(monkeypatch):
    here = desk("INC-004")
    reach = here.measure("Can it?", "can_reach", change=here.shop.version("f9aa74f"))
    assert reach.value == CANNOT and not here.database_in_trouble and cleared(here, here.blamed("f9aa74f"), reach)
    slow = desk("INC-004")
    monkeypatch.setattr(slow, "errors", lambda: ["OperationalError: canceling statement due to statement timeout"] * 50)
    assert slow.database_in_trouble and cleared(slow, slow.blamed("f9aa74f"), reach) is None
    [row] = side_by_side(slow, [], lambda *_, **__: reach)
    assert row.way == "can't follow"


@pytest.mark.parametrize("name, trouble", [("INC-002", False), ("INC-004", False), ("INC-005", False), ("INC-007", False), ("INC-008", True), ("INC-010", True), ("INC-013", False)])
def test_a_stray_database_error_is_no_trouble(name, trouble):
    assert desk(name).database_in_trouble == trouble


# Changes nobody looked at

def test_a_change_that_cannot_be_measured_is_named_and_not_cleared(store, settings, monkeypatch):
    def broken(*_, **__):
        raise Refused("app/payment.py can't be read as code")
    monkeypatch.setitem(make.TOOLS, "can_reach", broken)
    bad = answer(CARD_COMPANY, action="wait for the vendor", vendor="CardProc")
    run(store, settings, bad, bad, name="INC-002", rounds=NOTHING_PICKED)
    [report] = store.reports(1)
    assert store.case(1).state == "can't tell" and "9667caa3" in str(report.missing) and [row.way for row in report.side_by_side] == ["can't follow"]
    assert "can't be read as code" in str(report.not_checked)
    assert len([step for step in store.steps(1) if step.kind == "not checked" and "read as code" in (step.text or "")]) == 1


def test_short_ids_take_no_places_and_the_rest_is_named():
    ids = [letter * 40 for letter in "abcdef9"]
    here = SimpleNamespace(changes=lambda: ids, database_in_trouble=False,
                           shop=SimpleNamespace(version=lambda asked: next(one for one in ids if one.startswith(asked)), about=lambda full: ("A", "b")))
    rows = side_by_side(here, [], lambda question, tool, change: SimpleNamespace(number=1, value="can reach", notes=[]), [one[:8] for one in ids[:3]])
    assert [row.change for row in rows] == ids[:6]
    assert "1 more change" in left_out(here, rows)[0] and "99999999" in left_out(here, rows)[0] and left_out(here, rows + [SimpleNamespace(change=ids[6])]) == []


# Is it enough proof?

def test_each_doubt_needs_an_explanation_of_its_own(store, settings):
    one = said("The new version went live before that.", 4) | {"explains": 6}
    half = answer(idea("The new version did it", receipts_for=[3, 4, 1], receipts_against=[6, 2], explained=[one]))
    run(store, settings, half, half, rounds=LOOKED_AT_THE_DATABASE)
    assert store.case(1).state == "can't tell" and "R2 speaks against it" in str(store.reports(1)[0].missing) and "R6" not in str(store.reports(1)[0].missing)


def without(tmp_path, gone):
    shutil.copytree(folder("INC-010"), tmp_path / "INC-010")
    logs, numbers = tmp_path / "INC-010" / "logs.jsonl", tmp_path / "INC-010" / "metrics.csv"
    logs.write_text("".join(line for line in logs.read_text().splitlines(True) if not gone(json.loads(line)["ts"])))
    names, *rows = numbers.read_text().splitlines(True)
    numbers.write_text(names + "".join(row for row in rows if not gone(row.split(",")[0])))
    return tmp_path


@pytest.mark.parametrize("until", ["2026-11-12T14:25", "2026-11-13"])
def test_without_any_record_of_the_outage_it_cant_tell(store, settings, tmp_path, until):
    records = without(tmp_path, lambda at: "2026-11-12T14:02" <= at < until)
    bad = answer(idea(receipts_for=[2, 4]))
    run(store, settings.model_copy(update={"incidents_folder": records}), bad, bad, rounds=NOTHING_PICKED)
    [report] = store.reports(1)
    assert store.case(1).state == "can't tell" and "records are missing for" in str(report.missing) and report.first_action.kind == "call someone"


def test_a_late_blip_does_not_make_the_good_minutes_bad(monkeypatch):
    first, minute = datetime(2026, 1, 1, 10, tzinfo=UTC), timedelta(minutes=1)
    monkeypatch.setattr(normal, "shares", lambda *_: [normal.Share(first + i * minute, 50 if 20 <= i < 25 or i == 80 else 0, 100, 1) for i in range(100) if i != 22])
    start = normal.Start("cart", first + 20 * minute, first + 20 * minute, None, None, (first, first + 18 * minute))
    assert len(normal.bad_minutes(SimpleNamespace(numbers_end=first + 99 * minute), start)) == 6  # with the minute that has no numbers


# The numbers in the text

@pytest.mark.parametrize("text, value, more", [
    ("100 percent of checkouts failed.", "57 of 1,252 requests failed", "1 new version"), ("1 percent of checkouts failed.", "979 of 2,418 requests failed", "1 new version"),
    ("0 percent of checkouts failed.", "57 of 1,252 requests failed", "0 lines"), ("1 percent of checkouts failed.", "979 of 2,418 requests failed", "p99_ms 5582"),
    ("99% of checkouts failed.", "979 of 2,418 requests failed", "p99_ms 5582"), ("0 in 10 checkouts failed.", "57 of 1,252 requests failed", "10 pages"),
    ("0 in 1 checkouts failed.", "979 of 2,418 requests failed", "0 or 1"), ("1 in 1 checkouts failed.", "55 of 100 requests failed", "1 new version"),
    ("1 in 2 checkouts failed.", "30 of 100 requests failed", ""), ("0.1 percent of checkouts failed.", "5 of 1,000 requests failed", ""), ("100% failed.", "998 of 1,000 requests failed", ""),
])
def test_a_wrong_share_is_refused(text, value, more):
    assert not_on_them(text, [receipt(value=value, normal=None, notes=[more or "nothing"])])


@pytest.mark.parametrize("text, value, more", [
    ("0.5 percent failed.", "5 of 1,000 requests failed", ""), ("100% failed.", "20 of 20 requests failed", ""), ("0% failed.", "0 of 989 requests failed", ""),
    ("1 in 2 failed.", "51 of 100 requests failed", ""), ("99 percent of requests were faster than 5582 ms.", None, "p99_ms 5582"), ("It was 37 percent busy.", 37.0, "cpu_pct of postgres"),
    ("The error at 14:03 may come from the database.", None, ""), ("All 12 may have been retries.", "12 lines", ""), ("On 12 November at 14:03 it broke.", None, ""),
])
def test_a_right_sentence_is_not_refused(text, value, more):
    assert not_on_them(text, [receipt(value=value, normal=None, notes=[more or "nothing"])]) == []


P99 = receipt(question="What was p99_ms of checkout?", value=5582.0, normal="500 to 1051", notes=["20 of 34 requests failed"])


@pytest.mark.parametrize("text", [  # the first two are what the real AI wrote on INC-003 and INC-004
    "Checkout p99_ms (the response time in milliseconds that 99 in 100 requests beat) jumped to 5582.", "The p99 response time (the slowest 1 in 100 requests) jumped to 5582 ms.",
    "99 of 100 requests were faster than 5582 ms.", "99 percent of requests stayed under 5582 ms.", "The slowest 1% of requests took 5582 ms.",
])
def test_p99_may_be_explained_in_other_words(text):
    assert not_on_them(text, [P99]) == []


@pytest.mark.parametrize("text", [
    "99 in 100 requests failed.", "1 in 100 requests failed.", "99 of 100 checkout requests failed faster than before.", "The slowest 2 in 100 requests took 5582 ms.",
    "95 in 100 requests were faster than 5582 ms.", "The slowest 1 in 10 requests took 5582 ms.",
])
def test_p99_still_proves_nothing_else(text):
    assert not_on_them(text, [P99])


def test_an_impossible_date_is_crossed_out_and_nothing_crashes(store, settings):
    bad = answer(idea(receipts_for=[3, 4]), how_bad=[said("It began on 2026-13-01.", 2)])
    run(store, settings, bad, bad, rounds=NOTHING_PICKED)
    assert store.case(1).state == "checks failed" and "2026-13-01 isn't on R2" in str(store.reports(1)[0].crossed_out)


def test_enough_is_kept_back_for_two_full_answers(settings):
    assert settings.judge_calls >= 3 and settings.judge_usd >= 0.053 + 0.048  # what the judge's two answers on INC-003 cost
