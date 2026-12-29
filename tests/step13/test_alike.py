"""When are two cases alike? The same part broke first, and most of its errors are of the same kind. Plain code, no AI."""

from itertools import combinations

import pytest

from aisre.memory.past import alike, kinds_of, part_of, remember
from aisre.proof.practice import INCIDENTS
from tests.step13.past import finished


def looks(name):
    receipts = finished(name).receipts()
    return part_of(receipts), kinds_of(receipts)


@pytest.mark.parametrize("one, other", combinations(INCIDENTS, 2))
def test_no_two_of_the_nine_are_alike(one, other):
    assert not alike(*looks(one), *looks(other))


@pytest.mark.parametrize("ours, same", [("INC-901", "INC-002"), ("INC-902", "INC-010")])
def test_our_own_broken_shop_is_like_the_incident_with_the_same_cause_and_no_other(ours, same):
    assert [name for name in INCIDENTS if alike(*looks(ours), *looks(name))] == [same]


def test_the_page_and_the_numbers_do_not_count():
    line = "1 of 1 errors say the same: "
    receipt = next(one for one in finished("INC-901").receipts() if one.tool == "group_logs")
    kinds = lambda text: kinds_of([receipt.model_copy(update={"value": line + text, "notes": []})])
    assert kinds("POST /checkout/pay 503 8001ms: timed out after 300 ms") == kinds("timed out after 3000 ms")


@pytest.mark.parametrize("count, same", [(9, False), (10, True)])
def test_a_few_errors_are_too_few(count, same):
    assert alike("payment", {"x": count}, "payment", {"x": 500}) == same


@pytest.mark.parametrize("others, same", [(49, True), (51, False)])
def test_two_thirds_have_to_be_the_same(others, same):
    assert alike("payment", {"x": 100}, "payment", {"x": 100, "y": others}) == same


def test_another_part_or_an_unknown_one_is_never_alike():
    assert not alike("payment", {"x": 50}, "checkout", {"x": 50}) and not alike(None, {"x": 50}, None, {"x": 50})


def test_a_case_without_a_failing_start_has_nothing_to_compare():
    shelf = finished("INC-013")
    assert remember(shelf.case(), shelf.receipts(), shelf.causes()[0].sentence, shelf.causes()[0], shelf.case().created_at) is None
