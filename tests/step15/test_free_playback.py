"""Playing back saved answers costs nothing. So a limit for the whole project never stops it. A real run with such a limit does stop."""

import json

from aisre.proof import run_all


def test_saved_answers_play_with_no_money_left(monkeypatch, tmp_path):
    monkeypatch.setenv("USD_FOR_PROJECT", "20")
    monkeypatch.setenv("USD_SPENT_OUTSIDE", "20")
    assert run_all.main(["--only", "INC-010", "INC-003", "--results", str(tmp_path / "rows.jsonl")]) == 0
    rows = [json.loads(line) for line in (tmp_path / "rows.jsonl").read_text().splitlines()]
    assert [(row["mark"], row["usd_paid"]) for row in rows] == [("right", 0), ("right", 0)]


def test_a_real_run_with_a_limit_still_stops(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("USD_FOR_PROJECT", "20")
    monkeypatch.setenv("USD_SPENT_OUTSIDE", "20")
    monkeypatch.setattr(run_all, "gemini", lambda settings: 1 / 0)  # the real AI is never reached
    assert run_all.main(["--real", "--only", "INC-010", "--results", str(tmp_path / "rows.jsonl")]) == 1
    assert "Stopped before INC-010" in capsys.readouterr().out and not (tmp_path / "rows.jsonl").exists()
