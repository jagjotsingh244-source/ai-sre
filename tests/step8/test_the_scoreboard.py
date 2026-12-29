"""The scoreboard: what the saved runs say, the bad ones first, and nothing typed in by hand."""

import json
from pathlib import Path
from statistics import median

import pytest

from aisre.proof import exam, promises, run_all, scores
from aisre.proof.practice import INCIDENTS

ROWS = lambda file: [json.loads(line) for line in file.read_text().splitlines()]


def test_every_kept_run_counts_the_bad_ones_too():
    said, rows = scores.scores(), [row for row in ROWS(run_all.RESULTS) if row["real"]]
    agent = said["practice"]["agent"]
    assert agent["runs"] == len(rows) and agent["right"] == sum(row["mark"] == "right" for row in rows)
    assert agent["seconds"] == median(row["seconds"] for row in rows) and agent["usd"] == median(row["usd"] for row in rows)
    assert [one["incident"] for one in said["incidents"]] == list(INCIDENTS)
    assert sum(len(one["agent"]) for one in said["incidents"]) == len(rows)
    bad = [row for row in rows + ROWS(run_all.RIVALS) if row["mark"] != "right"]
    assert len([one for one in said["wrong"] if not one["incident"].startswith("Exam")]) == len(bad) and all(one["why"] for one in said["wrong"]) and {"agent", "rival"} == {one["who"] for one in said["wrong"]}


def test_both_got_the_same_incidents():
    said = scores.scores()
    assert said["practice"]["rival"]["runs"] == 9 and all(one["agent"] and one["rival"] for one in said["incidents"])


@pytest.fixture
def scored(tmp_path, monkeypatch):
    marks = {"agent": ["right", "can't tell", "right", "right"], "rival": ["right", "wrong, but sure", "no answer", "partly"]}
    rows = [{"at": "2026-12-30T10:00:00+00:00", "version": "abc", "model": "m", "who": who, "state": "cause found", "seconds": 60 + n, "usd": 0.1, "expected": 3, "exam": n + 1, "mark": mark, "run": 2, "again": "the code was missing"}
            for who, all_of in marks.items() for n, mark in enumerate(all_of)]
    rows += [{**row, "run": 1, "again": None, "state": "stopped", "mark": "no answer"} for row in rows]
    file = tmp_path / "exam.jsonl"
    file.write_text("".join(json.dumps(row) + "\n" for row in rows))
    monkeypatch.setattr(exam, "SCORES", file)


def test_without_an_exam_it_says_so_and_shows_no_number(monkeypatch, tmp_path):
    monkeypatch.setattr(exam, "SCORES", tmp_path / "none.jsonl")
    monkeypatch.setattr(exam, "RUNS", tmp_path / "none.jsonl")
    assert scores.scores()["exam"] is None and "not run yet" in scores.as_text().lower()


def test_the_exam_is_there_with_its_failures_first(scored):
    said = scores.scores()
    assert said["exam"]["agent"]["right"] == 3 and said["exam"]["rival"]["wrong"] == 1 and said["exam"]["expected"] == 3
    assert [(one["who"], one["incident"], one["mark"]) for one in said["wrong"][:4]] == [
        ("agent", "Exam 2", "can't tell"), ("rival", "Exam 2", "wrong, but sure"), ("rival", "Exam 3", "no answer"), ("rival", "Exam 4", "partly")]
    assert "25 points" in scores.as_text()


def test_an_earlier_run_is_shown_and_does_not_count_twice(scored):
    said = scores.scores()["exam"]
    assert said["agent"]["runs"] == 4 and said["before"] == {"answered": 0, "why": "the code was missing"}
    assert "answered 0 of 4" in scores.as_text() and "the code was missing" in scores.as_text()


def test_only_a_run_on_the_live_link_counts_for_the_promises(monkeypatch, tmp_path):
    file = tmp_path / "promises.jsonl"
    monkeypatch.setattr(promises, "RESULTS", file)
    assert [one["kept"] for one in scores.scores()["promises"]["all"]] == [None] * 20
    row = {"at": "2026-12-30T10:00:00+00:00", "link": promises.LIVE_LINK, "cases": "saved", "promises": [{"number": n, "text": "x", "problems": ["no"] if n == 3 else []} for n in range(1, 11)]}
    file.write_text(json.dumps(row) + "\n")
    said = scores.scores()["promises"]
    assert [one["kept"] for one in said["all"]].count(True) == 9 and said["all"][2]["kept"] is False and said["at"] == row["at"]
    assert [one["kept"] for one in said["all"][10:]] == [None] * 10 and [one["number"] for one in said["all"] if one["mac"]] == list(range(11, 21))  # that run was older than they are


def test_the_page_gets_it_without_a_passcode_and_without_the_database(client, monkeypatch):
    def down(*_):
        raise AssertionError("it asked the database")
    monkeypatch.setattr("aisre.timeline.store.Store._database", down)
    assert client.get("/api/scores").json() == json.loads(json.dumps(scores.scores()))


def test_the_readme_says_what_the_saved_runs_say():
    """If this fails: uv run python -m aisre.proof.scores"""
    assert scores.between(Path("README.md").read_text()) == scores.as_text()
    if Path("docs/v3/results.md").exists():  # it stays on the owner's Mac. Those of version 1 and 2 stay as they were
        assert scores.between(Path("docs/v3/results.md").read_text()) == scores.as_text()


def test_the_command_writes_it_between_the_two_marks_only(tmp_path):
    file = tmp_path / "a.md"
    file.write_text(f"before\n{scores.BEGIN}\nold\n{scores.END}\nafter\n")
    scores.write(file)
    assert file.read_text() == f"before\n{scores.BEGIN}\n{scores.as_text()}\n{scores.END}\nafter\n"


def test_an_exam_that_ran_but_has_no_score_never_looks_like_a_result(monkeypatch, tmp_path):
    row = {"at": "2026-12-30T10:00:00+00:00", "version": "abc", "model": "m", "state": "cause found", "seconds": 60, "usd": 0.1, "expected": 4, "again": None, "run": 1}
    file = tmp_path / "runs.jsonl"
    file.write_text("".join(json.dumps(row | {"who": who, "exam": n, "mark": "no answer" if (who, n) == ("agent", 4) else "not marked", "state": {("agent", 4): "checks failed", ("rival", 4): "can't tell"}.get((who, n), "cause found")}) + "\n" for who in ("agent", "rival") for n in range(1, 5)))
    monkeypatch.setattr(exam, "SCORES", tmp_path / "none.jsonl")
    monkeypatch.setattr(exam, "RUNS", file)
    said = scores.scores()
    assert not said["exam"]["scored"] and said["exam"]["agent"]["named"] == said["exam"]["rival"]["named"] == 3 and said["exam"]["agent"]["right"] is None
    assert [(one["who"], one["incident"]) for one in said["wrong"] if one["incident"].startswith("Exam")] == [("agent", "Exam 4")]
    top = scores.as_text().split("**The 9 practice")[0]
    assert "not scored" in top and "Named a cause" in top and top.count("3 of 4") == 2 and "| Right |" not in top
