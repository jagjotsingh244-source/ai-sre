"""The breaks with the real AI wait and go on by themselves, as the product does. Otherwise one slow answer counts as "no cause"."""

import pytest

from aisre.proof.breaks_real import has_answer, to_the_end


@pytest.mark.parametrize(("answers", "ends"), [(["waiting for the AI", "cause found"], "cause found"), (["can't tell"], "can't tell")])
def test_it_takes_the_case_again(answers, ends):
    class Shelf:
        taken, state = 0, None

        def take_next(self):
            self.taken += 1
            return f"case {self.taken}"

        def next_wake(self):
            return 0.01

        def set_state(self, number, state):
            self.state = state
    shelf, left = Shelf(), list(answers)
    assert to_the_end(1, shelf, None, None, lambda case, *_: left.pop(0)) == ends
    assert (shelf.taken, shelf.state, left) == (len(answers), ends, [])


@pytest.mark.parametrize(("state", "ended"), [("waiting", False), ("working", False), ("waiting for the AI", False), ("cause found", True)])
def test_waiting_for_the_ai_is_no_answer_yet(state, ended):
    assert has_answer({"case": {"state": state}}) is ended


@pytest.mark.parametrize("state", ["stopped", "can't tell", "checks failed"])
def test_without_a_cause_the_repair_ends_at_once_and_says_so(state):
    with pytest.raises(SystemExit, match=state):
        has_answer({"case": {"state": state}})
