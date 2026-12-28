"""INC-010 with what the real AI answered on 28 December 2026. It costs nothing."""

from aisre.proof.fake_ai import FakeAI
from aisre.proof.try_it import saved
from tests.step4.practice import kinds, run


def test_the_saved_run_gives_the_same_receipts_again(store, settings):
    run(store, settings, FakeAI(saved("INC-010")))
    assert [one.tool for one in store.receipts(1)[5:]] == ["can_reach", "read_change", "read_number"]
    reach, change, pool = store.receipts(1)[5:]
    assert reach.value == "can reach" and any("50 to 5" in note for note in change.notes)
    assert any("Minute by minute" in note for note in pool.notes)
    assert kinds(store).count("tries to sink it") == 2 and kinds(store)[-1] == "investigated"
    case = store.case(1)
    assert case.ai_calls == 2 and 0.03 < case.usd < 0.04
