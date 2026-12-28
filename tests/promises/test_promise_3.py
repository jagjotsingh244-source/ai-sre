"""Promise 3: it finds a failure that shows no error, by comparing orders with and without a coupon."""

from tests.step5.practice import run
from tests.step6.practice import desk
from tests.step7.practice import COMPARED_THE_ORDERS, double_discount


def test_inc_013_every_order_with_a_coupon_is_wrong_and_no_other():
    receipt = desk("INC-013").measure("?", "compare_groups", service="checkout", groups_of="orders", by="coupon")
    assert receipt.value == "105 of 105 orders with a coupon were charged a wrong amount"
    assert receipt.normal == "0 of 61 orders without a coupon were charged a wrong amount"
    assert any("61 of 61 orders without a coupon were charged the right amount" in note for note in receipt.notes)
    assert any("In 105 of the 105 wrong orders the discount was taken off 2 times" in note for note in receipt.notes)


def test_inc_013_ends_right_although_nothing_fails(store, settings):
    run(store, settings, double_discount(), name="INC-013", rounds=COMPARED_THE_ORDERS)
    [cause], [report] = store.causes(1), store.reports(1)
    assert store.case(1).state == "cause found" and cause.certainty == "proven" and cause.change.startswith("90854f3")
    assert report.first_action.kind == "undo one change" and [one.split(":")[0] for one in report.call] == ["Daniel Okafor", "Priya Nair", "Finance"]
