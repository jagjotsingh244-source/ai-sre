"""No code? Say so. Without the live version's code the case goes on, says so and blames no change."""

import subprocess

import pytest

from tests.step5.practice import idea, run, said
from tests.step6.practice import NOTHING_PICKED, answer


@pytest.fixture
def without_code(settings, tmp_path):
    """A shop that has another history, so it doesn't know the live version."""
    subprocess.run(["git", "init", "-q", tmp_path / "shop"], check=True)
    subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b.example", "commit", "-q", "--allow-empty", "-m", "Something else"], cwd=tmp_path / "shop", check=True)
    return settings.model_copy(update={"shop_folder": tmp_path / "shop"})


@pytest.mark.parametrize("name, change, action", [("INC-010", "c6611ad", "go back"), ("INC-004", "f9aa74f", "undo one change"), ("INC-005", "3a86831", "switch off")])
def test_it_ends_with_an_answer_and_blames_no_change(store, without_code, name, change, action):
    blames = answer(idea(f"Change {change} did it", change=change, receipts_for=[2, 3, 4]), action=action, switch="flags.express_checkout", fault_in="checkout")
    run(store, without_code, blames, blames, name=name, rounds=NOTHING_PICKED)
    [report], causes = store.reports(1), store.causes(1)
    assert store.case(1).state == "can't tell"
    assert all(cause.change is None and cause.certainty != "proven" for cause in causes)
    assert any("code" in one and "isn't there" in one for one in report.not_checked) and report.first_action.kind == "call someone"


def test_a_cause_without_a_change_can_still_be_found(store, without_code):
    """The card company can be down without anybody reading our code. But the new version isn't cleared, and that has to be said."""
    good = answer(idea("The card company doesn't answer", family="dependency down", change=None, receipts_for=[2, 3]), action="call someone", fault_in="CardProc",
                  how_bad=[said("The errors started after the alarm.", 1)])
    ai = run(store, without_code, good, good, name="INC-004", rounds=NOTHING_PICKED)
    assert store.case(1).state == "can't tell" and "f9aa74f" in " ".join(store.reports(1)[0].missing)
    assert "isn't there" in ai.questions[-1].text  # the judge knows it too
