"""One command runs the practice incidents and keeps every result, the bad ones too."""

import json

import pytest

from aisre.foundation.forms import Cause
from aisre.proof import run_all
from aisre.proof.practice import INCIDENTS, mark

NAMES = ["INC-001", "INC-002", "INC-003", "INC-004", "INC-005", "INC-007", "INC-008", "INC-010", "INC-013"]


def cause(**more):
    return Cause(**{"sentence": "It broke", "family": "config regression", "change": None, "receipts_for": [1], "receipts_against": [], "certainty": "proven", "link_only_in_code": None} | more)


def test_it_knows_the_nine_and_never_the_exam():
    assert list(INCIDENTS) == NAMES


@pytest.mark.parametrize("name, state, causes, what", [
    ("INC-010", "cause found", [cause(change="c6611ad5" + "0" * 32)], "right"),
    ("INC-010", "cause found", [cause(change="1b1b9941")], "wrong, but sure"),
    ("INC-010", "can't tell", [], "can't tell"),
    ("INC-010", "checks failed", [cause(change="1b1b9941")], "no answer"),
    ("INC-010", "stopped", [], "no answer"),
    ("INC-003", "can't tell", [], "right"),
    ("INC-003", "cause found", [cause()], "wrong, but sure"),
    ("INC-004", "cause found", [cause(family="dependency down", sentence="The card company is down")], "right"),
    ("INC-004", "cause found", [cause(change="f9aa74f3")], "wrong, but sure"),
    ("INC-004", "cause found", [cause(family="degradation", sentence="The database is full")], "wrong, but sure"),
    ("INC-008", "cause found", [cause(fault_in="db-1", alarms=[6]), cause(fault_in="notifications", separate=True, alarms=[1]), cause(fault_in="web-2", separate=True, alarms=[4])], "right"),
    ("INC-008", "cause found", [cause(fault_in="db-1", alarms=[6]), cause(fault_in="notifications", separate=True, alarms=[1])], "partly"),
    ("INC-008", "cause found", [cause(fault_in="db-1")], "wrong, but sure"),
])
def test_the_marks(name, state, causes, what):
    assert mark(name, state, causes) == what


def test_a_run_with_the_fake_ai_costs_nothing_and_keeps_every_result(tmp_path, capsys):
    kept = tmp_path / "results.jsonl"
    assert run_all.main(["--only", "INC-010", "INC-003", "--results", str(kept)]) == 0
    assert run_all.main(["--only", "INC-010", "--results", str(kept)]) == 0
    lines = [json.loads(line) for line in kept.read_text().splitlines()]
    assert [one["incident"] for one in lines] == ["INC-010", "INC-003", "INC-010"]  # it only adds
    for one in lines:
        assert one["real"] is False and one["usd_paid"] == 0 and one["at"][:4].isdigit() and one["version"] and one["model"] == "gemini-4-hydrogen"
    assert lines[0]["mark"] == "right" and "INC-010" in capsys.readouterr().out


def test_an_incident_outside_the_nine_is_refused(tmp_path):
    with pytest.raises(SystemExit):
        run_all.main(["--only", "INC-999", "--results", str(tmp_path / "r.jsonl")])


def test_the_days_money_counts_what_earlier_runs_paid(tmp_path):
    """All nine cost about a dollar of the day's two."""
    kept = tmp_path / "results.jsonl"
    today = run_all.now()
    kept.write_text("".join(json.dumps({"at": at, "real": real, "usd_paid": usd}) + "\n" for at, real, usd in
                            ((today, True, 0.5), (today, True, 0.25), (today, False, 0), ("2026-01-01T00:00:00+00:00", True, 1.5))))
    assert run_all.paid_today(kept) == 0.75
    assert run_all.paid_today(tmp_path / "nothing.jsonl") == 0


def test_the_storm_plays_back_for_free_and_ends_right(tmp_path):
    """What the real AI said about INC-008 once. If the code changes so that it no longer fits, this shows it."""
    results = tmp_path / "results.jsonl"
    assert run_all.main(["--only", "INC-008", "--results", str(results)]) == 0
    row = json.loads(results.read_text())
    assert (row["mark"], len(row["causes"]), row["usd_paid"]) == ("right", 3, 0)
