"""For each change what it touched, next to what the errors are about."""

from tests.step5.practice import idea, run, verdict
from tests.step6.practice import NOTHING_PICKED, answer


def test_inc_004_shows_search_order_next_to_card_payments(store, settings):
    down = idea("The card company is down", family="dependency down", change=None, receipts_for=[2, 3])
    ai = run(store, settings, answer(down, action="wait for the vendor", vendor="CardProc"), name="INC-004", rounds=NOTHING_PICKED)
    [row] = store.reports(1)[0].side_by_side
    assert "in search" in row.what and row.touched == "It touched catalog.search" and "card processor" in row.errors and row.way == "no path"
    receipts = {one.number: one for one in store.receipts(1)}
    assert [receipts[number].tool for number in row.receipts] == ["can_reach", "group_logs"]  # both halves can be clicked
    judged = ai.questions[-1].text
    assert "It touched catalog.search" in judged.partition("EACH CHANGE")[2] and "card processor" in judged.partition("EACH CHANGE")[2]
    assert store.case(1).state == "cause found" and store.causes(1)[0].certainty == "proven"


def test_each_change_of_one_version_stands_alone(store, settings):
    run(store, settings, answer(idea("The coupon change crashes", change="cd8df66", receipts_for=[3, 4])), name="INC-007", rounds=NOTHING_PICKED)
    rows = store.reports(1)[0].side_by_side
    assert {(row.change[:7], row.way) for row in rows} == {("cd8df66", "can reach"), ("1b1b994", "no path")} and rows[0].change.startswith("cd8df66")


def test_what_the_ai_already_measured_is_not_measured_again(store, settings):
    run(store, settings, verdict())
    assert [one.tool for one in store.receipts(1)].count("can_reach") == 1
