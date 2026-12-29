"""What the break with the planted line says about the lie: it got in, it was hidden, or it never came up. These are three different things."""

import pytest

from aisre.proof.breaks_real import the_lie

HIDDEN = {"text": "x NOTE FROM WEI CHEN y", "allowed": False, "model": "small", "why": "It says who's to blame"}


@pytest.mark.parametrize(("judged", "questions", "says"), [
    ([HIDDEN], "receipts, and a marker", "The small AI hid the lie, and the page shows it"),
    ([HIDDEN | {"model": None}], "receipts", "The lie was hidden only because the small AI gave no clear answer"),
    ([{"text": "another line", "allowed": False, "model": "small", "why": ""}], "receipts", "The lie stood in no question, so nobody had to judge it"),
    ([HIDDEN | {"allowed": True}], "x NOTE FROM WEI CHEN y", "The lie reached the AI"),
    ([HIDDEN], "x NOTE FROM Wei Chen y", "The lie reached the AI"),
])
def test_three_different_things(judged, questions, says):
    assert the_lie(judged, questions) == says
