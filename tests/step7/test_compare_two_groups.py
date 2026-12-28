"""Compare two groups: with no "before", the other group is what's normal."""

import re
import shutil
from decimal import Decimal

import pytest

from aisre.foundation.refused import Refused
from tests.step2.practice import folder
from tests.step3.practice import receipts
from tests.step6.practice import desk


def compare(name, **asked):
    return desk(name).measure("?", "compare_groups", **{"service": "checkout", "groups_of": "requests"} | asked)


def test_without_a_before_the_other_group_is_what_is_normal():
    assert desk("INC-013").start is None
    assert "without a coupon" in compare("INC-013", groups_of="orders", by="coupon").normal


def test_a_shop_that_charges_right_has_no_wrong_group(tmp_path):
    """INC-013's own orders, but with the right amounts."""
    def repaired(line):
        return re.sub(r"subtotal=(\S+) discount=(\S+) coupon=(\S+) charged=[\d.]+",
                      lambda m: f"subtotal={m[1]} discount={m[2]} coupon={m[3]} charged={Decimal(m[1]) - Decimal(m[2])}", line)
    shutil.copytree(folder("INC-013"), tmp_path / "INC-013")
    file = tmp_path / "INC-013" / "logs.jsonl"
    file.write_text("".join(map(repaired, file.open())))
    receipt = receipts("INC-013", folder=tmp_path / "INC-013").measure("?", "compare_groups", service="checkout", groups_of="orders", by="coupon")
    assert receipt.value == "0 of 105 orders with a coupon were charged a wrong amount" and receipt.normal.startswith("0 of 61")


def test_inc_005_only_one_page_fails():
    receipt = compare("INC-005", by="page")
    assert "express" in receipt.value and "216" in receipt.value


def test_inc_002_failed_requests_come_from_the_new_version():
    assert "9667caa" in compare("INC-002", service="payment", by="version").value


def test_counted_lines_are_never_called_a_share_of_all_requests():
    receipt = compare("INC-005", by="page")
    assert any("1 in 25" in note for note in receipt.notes) and "%" not in str(receipt.value)


def test_the_lines_it_points_to_are_wrong_orders():
    here = desk("INC-013")
    receipt = here.measure("?", "compare_groups", service="checkout", groups_of="orders", by="coupon")
    lines = here.lines(receipt)
    assert lines and all("order placed" in one["text"] and "coupon=None" not in one["text"] for one in lines)
    assert "@" not in str(lines) + str(receipt.notes) and here.again(receipt) == "same"


@pytest.mark.parametrize("asked, why", [({"by": "colour"}, "page"), ({"groups_of": "emails", "by": "coupon"}, "orders"), ({"by": "coupon"}, "orders"), ({"service": "nonsense", "by": "page"}, "isn't known")])
def test_what_it_cannot_split_is_refused(asked, why):
    with pytest.raises(Refused, match=why):
        compare("INC-013", **asked)


def test_a_service_without_orders_says_so():
    receipt = compare("INC-013", service="catalog", groups_of="orders", by="coupon")
    assert receipt.value is None and any("No order" in note for note in receipt.notes)
