"""The simple rival: one big prompt, the same incidents, the same rules. We show what it gets, whatever that is."""

import json
from pathlib import Path

import pytest

from aisre.foundation.privacy import hide
from aisre.proof import run_all, simple_rival
from aisre.proof.fake_ai import FakeAI, down, good
from aisre.proof.practice import INCIDENTS, mark
from aisre.proof.simple_rival import ask_once, causes_of
from tests.step2.practice import alarm


def said(cause="Change c6611ad5 lowered the connections", change="c6611ad5", cant_tell=False):
    return {"cause": cause, "blamed_change": change, "cant_tell": cant_tell, "proof_for": [], "proof_against": [], "ruled_out": [], "first_action": "go back a version", "not_checked": []}


def one(store, settings, answer, name="INC-010"):
    ai = FakeAI([good(answer) if isinstance(answer, dict) else answer] * 3)
    store.add_case(alarm(name))
    state = ask_once(store.take_next(), store, settings, ai)
    store.set_state(1, state)
    return state, ai


def test_it_asks_once_with_everything_in_one_text(store, settings):
    state, ai = one(store, settings, said())
    [asked] = ai.questions
    assert state == "cause found" and mark("INC-010", state, store.causes(1)) == "right"
    for part in ("ALARM", "NEW VERSIONS", "CHANGE c6611ad", "NUMBERS PER MINUTE", "LOG LINES", "timed out waiting for a database connection"):
        assert part in asked.text
    assert store.case(1).ai_calls == 1 and store.case(1).usd > 0


@pytest.mark.parametrize("answer, state, marked", [
    (said(change="f9aa74f3"), "cause found", "wrong, but sure"),
    (said(cant_tell=True), "can't tell", "can't tell"),
    (down(), "stopped", "no answer"),
])
def test_the_same_rules_mark_it(store, settings, monkeypatch, answer, state, marked):
    monkeypatch.setattr("aisre.gateway.door.wait", lambda _: None)
    got, _ = one(store, settings, answer)
    assert got == state and mark("INC-010", got, store.causes(1)) == marked


def test_no_personal_data_goes_to_it_either(store, settings):
    _, ai = one(store, settings, said(), "INC-013")
    assert hide(ai.questions[0].text) == ai.questions[0].text and "[email]" in ai.questions[0].text


def test_it_sees_no_version_from_after_the_alarm(store, settings):
    """The time rule holds for the rival too."""
    _, ai = one(store, settings, said(), "INC-004")
    after = [row for row in map(json.loads, (settings.incidents_folder / "INC-004" / "deploys.jsonl").read_text().splitlines()) if row["ts"] > alarm("INC-004").alerts[0].fired_at.isoformat().replace("+00:00", "Z")]
    versions = ai.questions[0].text.split("NUMBERS PER MINUTE")[0]
    assert all(row["sha"][:8] not in versions for row in after)


def test_all_nine_are_kept_and_marked_by_the_same_rules():
    rows = [json.loads(line) for line in run_all.RIVALS.read_text().splitlines()]
    assert sorted(row["incident"] for row in rows if row["real"]) == sorted(INCIDENTS)
    for row in rows:
        assert row["mark"] == mark(row["incident"], row["state"], [simple_rival.Cause.model_validate({"receipts_for": [], "receipts_against": [], "link_only_in_code": None} | cause) for cause in row["causes"]])
        assert row["seconds"] > 0 and 0 < row["usd"] <= 0.25


def test_one_command_runs_it(tmp_path, capsys):
    assert run_all.main(["--rival", "--only", "INC-010", "--results", str(tmp_path / "r.jsonl")]) == 0
    [row] = map(json.loads, (tmp_path / "r.jsonl").read_text().splitlines())
    assert row["mark"] == "no answer" and not row["real"] and row["usd_paid"] == 0  # the everyday AI has nothing saved for it


def test_nothing_it_knows_comes_from_the_marking():
    assert "practice" not in Path(simple_rival.__file__).read_text().replace("practice incidents", "")
    assert causes_of(simple_rival.OneAnswer(**said(change="")))[0].change is None
