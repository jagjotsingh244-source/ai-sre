"""Promise 5: measuring again gives the same number."""

from aisre.foundation.cases import open_desk
from tests.step5.practice import everything, run, verdict


def test_every_receipt_a_finished_case_uses_gives_the_same_number_again(store, settings):
    run(store, settings, verdict())
    report, receipts = store.reports(1)[0], {one.number: one for one in store.receipts(1)}
    used = {number for claim in everything(report) for number in claim.receipts} | {number for cause in store.causes(1) for number in (*cause.receipts_for, *cause.receipts_against)}
    desk = open_desk(store.case(1), settings)
    assert used and all(desk.again(receipts[number]) == "same" for number in used)


def test_one_changed_number_is_caught(store, settings):
    bad = verdict(how_bad=[{"text": "979 of 2,418 checkout requests failed.", "receipts": [2]}])
    run(store, settings, bad, bad)
    assert store.case(1).state == "checks failed" and "979 of 2,418" in str(store.reports(1)[0].crossed_out[0].text)
    assert "979" not in str(store.reports(1)[0].how_bad)
