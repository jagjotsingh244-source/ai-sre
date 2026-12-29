"""The scoreboard shows version 1 next to version 2, and the breaks of both. Every number is counted from the saved runs."""

import json

from aisre.proof import run_all, scores

ROW = {"at": "2026-12-28T18:00:00+00:00", "version": "a", "real": True, "incident": "INC-010", "mark": "right", "state": "cause found", "causes": [], "why": None, "seconds": 60, "usd": 0.1}


def test_the_nine_of_both_versions(tmp_path, monkeypatch):
    file = tmp_path / "results.jsonl"
    rows = [ROW, ROW | {"mark": "no answer", "why": "It stopped"}, ROW | {"at": "2026-12-29T08:14:00+00:00", "seconds": 70}, ROW | {"at": "2026-12-29T16:00:00+00:00", "seconds": 90}, ROW | {"at": "2026-12-29T16:00:00+00:00", "real": False}]
    file.write_text("".join(json.dumps(row) + "\n" for row in rows))
    monkeypatch.setattr(run_all, "RESULTS", file)
    said = scores.scores()["practice"]
    assert (said["v1"]["runs"], said["v1"]["right"], said["v2"]["runs"], said["v2"]["right"], said["v2"]["seconds"]) == (2, 1, 2, 2, 80)
    assert said["agent"]["runs"] == 4


def test_each_break_once_with_its_newest_run(tmp_path, monkeypatch):
    file = tmp_path / "breaks.jsonl"
    one = lambda name, says, ai, at: {"at": at, "ai": ai, "breaks": [{"name": name, "v1": "before", "v2": says, "saw": {}}]}
    file.write_text("".join(json.dumps(row) + "\n" for row in [one("a stuck tool", "old", "stand-in", "2026-12-29T10:00:00+00:00"), one("a planted line", "never", "real", "2026-12-29T11:00:00+00:00"), one("a stuck tool", "new", "stand-in", "2026-12-29T12:00:00+00:00")]))
    monkeypatch.setattr(scores, "BREAKS", file)
    assert scores.scores()["breaks"] == [{"name": "a stuck tool", "v1": "before", "v2": "new", "v3": None, "ai": "stand-in"}, {"name": "a planted line", "v1": "before", "v2": "never", "v3": None, "ai": "real"}]
    text = scores.as_text()
    assert "| A stuck tool | before | new | Not repeated |" in text and "| A planted line, with the real AI | before | never | Not repeated |" in text


def test_the_text_says_which_promises_only_count_on_the_mac():
    text = scores.as_text()
    assert "version 1 |" in text and "version 2 |" in text and "The twenty promises" in text and "only on the owner's Mac" in text
