"""The start page: one sentence, one click, and a visitor watches it find a cause. No passcode, no database, no AI."""

import re
from pathlib import Path

from aisre.timeline.saved import Saved

HOME = Path("aisre/dashboard/src/home.jsx").read_text()


def test_every_case_it_shows_is_saved_and_has_the_answer_it_promises():
    shown = re.findall(r"\['(INC-\d{3})'", HOME)
    shelf = Saved()
    assert [shelf.case(shelf.number(name)).state for name in shown] == ["cause found", "cause found", "can't tell"]
    assert "f9aa74f" not in str([one.change for one in shelf.causes(4) if one.certainty == "proven"])  # the change that looked guilty


def test_a_visitor_needs_no_passcode_for_anything_on_it(client):
    for address in set(re.findall(r"fetch\('([^']+)'", HOME)):
        assert client.get(address).status_code == 200, address
    assert "/api/passcode" not in HOME
    receipt = client.get("/api/cases/INC-010/receipts/3").json()
    assert receipt["receipt"]["question"] == "What do the errors say?" and receipt["lines"]
