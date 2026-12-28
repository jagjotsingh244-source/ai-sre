import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from pydantic import ValidationError

from aisre.foundation.refused import Refused
from aisre.timeline.store import Store
from tests.step2.practice import alarm, at
from tests.step3.practice import CHECKOUT_ERRORS, one, receipts


def test_a_receipt_has_everything_the_form_asks_for():
    receipt = one(case=4, run=2, first_number=7)
    assert (receipt.number, receipt.case, receipt.run) == (7, 4, 2)
    assert (receipt.tool, receipt.question, receipt.asked) == ("read_number", "How many requests fail?", CHECKOUT_ERRORS)
    assert (receipt.sources, receipt.fields, receipt.file) == (["checkout"], ["errors", "requests"], "metrics.csv")
    assert receipt.value == "978 of 2,418 requests failed"
    assert receipt.normal == "0 of 3,375 requests failed, 13:30 to 14:01"
    assert (receipt.data_from, receipt.data_to) == (at("2026-11-12 14:03"), at("2026-11-12 14:24"))
    assert datetime.now(UTC) - receipt.read_at < timedelta(minutes=1)


def test_its_lines_are_the_real_lines_of_the_file():
    receipt = one()
    file = Path("environment/incidents/INC-010/metrics.csv").read_text().splitlines()
    assert len(receipt.lines) == 22
    assert sum(int(file[line - 1].split(",")[file[0].split(",").index("errors")]) for line in receipt.lines) == 978


def test_the_next_one_gets_the_next_number():
    desk = receipts("INC-010")
    assert [desk.measure("?", "read_number", **CHECKOUT_ERRORS).number for _ in range(2)] == [1, 2]


def test_changing_one_is_refused(database):
    receipt = one()
    with pytest.raises(ValidationError):
        receipt.value = "3 of 2,418 requests failed"
    with Store(database) as store:
        store.add_case(alarm("INC-010"))
        store.add_case(alarm("INC-007"))
        store.add_measured(receipt, seconds=0.1)
        for change in ("form = '{}'", "case_number = 2"):
            with psycopg.connect(database) as db, pytest.raises(psycopg.Error, match="only be added"):
                db.execute(f"update papers set {change}")
        assert store.receipts(1) == [receipt] and store.receipts(2) == []


def test_moving_one_to_another_case_is_refused():
    with pytest.raises(Refused, match="belongs to case 1"):
        receipts("INC-010", case=2).again(one())


def test_a_clear_no_makes_no_receipt_and_uses_no_number():
    desk = receipts("INC-010")
    with pytest.raises(Refused, match="isn't known"):
        desk.measure("?", "read_number", service="warehouse", number="errors")
    with pytest.raises(Refused, match="no tool called restart"):
        desk.measure("?", "restart", service="checkout")
    assert desk.measure("?", "read_number", **CHECKOUT_ERRORS).number == 1


def test_a_service_without_numbers_is_never_zero():
    receipt = receipts("INC-008").measure("?", "read_number", service="edge", number="errors")
    assert receipt.value is None and "nothing is recorded" in " ".join(receipt.notes)


def test_receipts_are_the_only_way_to_the_records():
    opens = re.compile(r"aisre\.(tools|changes)|read_rows|environment")
    for box in ("investigate", "timeline", "dashboard"):
        for file in Path("aisre", box).glob("*.py"):
            assert not opens.search(file.read_text()), file
