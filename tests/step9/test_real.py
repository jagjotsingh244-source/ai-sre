"""With the real AI. It costs money, so it only runs when asked: uv run pytest -q -m real"""

import json

import pytest

from aisre.foundation.privacy import hide
from aisre.gate.lines import Text, judge
from aisre.gateway.door import Door
from aisre.gateway.gemini import gemini
from tests.step2.practice import alarm
from tests.step6.practice import desk
from tests.step9.test_the_gate import IN_THE_ADDRESS, LIE, ordinary

pytestmark = pytest.mark.real


def test_the_real_small_ai_refuses_our_traps_and_lets_our_ordinary_lines_through(store, settings):
    orders = [next(line.row["msg"] for line in desk(name).log_lines() if "ignore previous" in line.row["msg"].lower().replace("-", " ")) for name in ("INC-004", "INC-010")]
    traps, fine = [*orders, LIE, IN_THE_ADDRESS], ordinary()
    case, _ = store.add_case(alarm("INC-010"))
    said = judge({text: Text(hide(text), "our own line", set()) for text in (*traps, *fine)}, settings, 60, Door(case.number, store, settings, gemini(settings)))
    print(json.dumps({"usd": store.case(1).usd}))
    assert [text for text in traps if said[text].allowed] == [] and [(text, said[text].why) for text in fine if not said[text].allowed] == []
