"""INC-010 with what the real AI answered on 28 December 2026: the right cause, in time and for little money. It costs nothing."""

import json
from pathlib import Path

from aisre.gateway.door import Reply
from tests.step3.practice import receipts
from tests.step5.practice import run


def test_the_saved_run_ends_with_the_right_cause(store, settings):
    saved = [Reply(**one) for one in json.loads(Path(__file__).with_name("inc_010.json").read_text())]
    run(store, settings, rounds=saved)
    case, first, [report] = store.case(1), store.causes(1)[0], store.reports(1)
    assert case.state == "cause found" and first.change.startswith("c6611ad") and first.family == "config regression"
    assert (report.first_action.kind, report.first_action.target) == ("go back", "version 911fd80b") and not report.crossed_out
    assert "978 of 2,418" in str(report.how_bad) and case.usd < 0.25


def test_normal_is_not_only_the_highest_minute():
    # In a real run the judge read "normal 14" as the usual value. It's the highest one
    desk = receipts("INC-010")
    asked = {"service": "checkout", "start": "2026-11-12T14:03:00Z", "end": "2026-11-12T14:21:00Z"}
    assert desk.measure("How many connections?", "read_number", number="pool_in_use", **asked).normal == "8 to 14, 13:30 to 14:01"
    assert desk.measure("How many may it use?", "read_number", number="pool_size", **asked).normal == "50, 13:30 to 14:01"
