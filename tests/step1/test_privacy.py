import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from aisre.foundation import privacy
from aisre.foundation.privacy import hide


@pytest.mark.parametrize("text, hidden", [
    ("email=ana.b+x@shop.example card=**** 4242 total=82", "email=[email] card=[card] total=82"),
    ("Write to <Sam@Mail.Example>.", "Write to <[email]>."),
    ("/reset?user=sam%40mail.example&x=1", "/reset?user=[email]&x=1"),
    ("my card ending 4417 was charged $80.00", "my card ending [card] was charged $80.00"),
    ("card ending in 4417, thanks", "card ending in [card], thanks"),
    ("card number: 4111 1111 1111 1111", "card number: [card]"),
    ("paid with 4111-1111-1111-1111.", "paid with [card]."),
    ("pan=378282246310005", "pan=[card]"),
    ("last4=0005", "last4=[card]"),
    ("Visa xxxx-1234", "Visa [card]"),
    ("my card, ending 4417, was charged twice", "my card, ending [card], was charged twice"),
    ("my card (ending 4417)", "my card (ending [card])"),
    ("the one ending 4417", "the one ending [card]"),
    ("last 4 digits 4417", "last 4 digits [card]"),
    ("the last four digits are 4417", "the last four digits are [card]"),
    ("my card's last digits: 4417", "my card's last digits: [card]"),
    ("card no. 4417", "card no. [card]"),
    ("paid with 4111.1111.1111.1111.", "paid with [card]."),
    ("amex 3782.822463.10005", "amex [card]"),
    ("card_4111111111111111", "card_[card]"),
    ("visa-4111-1111-1111-1111", "visa-[card]"),
    ("Write to o'brien@mail.example", "Write to [email]"),
    ("{'reporter':'sam@mail.example'}", "{'reporter':'[email]'}"),
])
def test_emails_and_card_digits_are_hidden(text, hidden):
    assert hide(text) == hidden


@pytest.mark.parametrize("text", [
    "card processor request timed out after 300 ms (attempt 2)",
    "card declined: do_not_honor in 1014ms",
    "GET /cart/4111111111111111 200 14ms",  # a cart's number, not a card
    "order PC-2026-554542 at 2026-11-27T11:42:10Z",
    "commit 4111111111111111abcdef", "order_id=552314", "@app.route('/pay')",
    "the card, 3 of 4 tries failed", "took 1234.5678 ms", "from 10.0.4.17 port 4417", "the hour ending 2026-11-12",
])
def test_everything_else_stays_readable(text):
    assert hide(text) == text


def test_it_looks_into_every_corner():
    assert hide({"a": ["x@y.example", 1, None], "b": {"c": "card=**** 1111"}}) == {
        "a": ["[email]", 1, None], "b": {"c": "card=[card]"}}


def test_a_real_complaint():
    alarm = json.loads(Path("environment/incidents/INC-013/alert.json").read_text())
    hidden = json.dumps(hide(alarm))
    assert "maya.rios" not in hidden and "4417" not in hidden
    assert "[email]" in hidden and "[card]" in hidden
    assert "$120.00" in hidden and "PC-2026-554542" in hidden


@pytest.mark.parametrize("piece", ["*", "* ", "xx ", "card ", "4 ", "4", "a.", "a@b.", "card number is ", "last4 ", "a'", "card, ", "last 4 digits ", "4111.", "card.", "ending "])
def test_a_nasty_text_cannot_freeze_the_server(piece):
    # In its own process, so a slow pattern fails the test instead of hanging it.
    code = f"from aisre.foundation.privacy import hide; hide({piece!r} * 2000)"
    subprocess.run([sys.executable, "-c", code], check=True, timeout=2)


def test_skipping_a_pattern_that_cannot_fit_changes_nothing():
    def with_every_pattern(text):
        text = privacy.WHOLE.sub(privacy._hide_whole, privacy.EMAIL.sub("[email]", text))
        return privacy.LAST_FOUR.sub(r"\1[card]", privacy.MASKED.sub("[card]", text))
    pieces = ["a", "sam", "@", "%40", "mail.example", ".", " ", "-", "*", "xx", "card ", "ending in ", "last4=", "4111", "1111", "42", "٤٤٤٤", "4111111111111111", "'", ":"]
    dice = random.Random(6)
    texts = ["".join(dice.choices(pieces, k=dice.randint(1, 9))) for _ in range(20_000)]
    texts += [str(value) for name in ("INC-010", "INC-013") for line in Path(f"environment/incidents/{name}/logs.jsonl").read_text().splitlines()[:3000] for value in json.loads(line).values()]
    assert [text for text in texts if hide(text) != with_every_pattern(text)] == []
