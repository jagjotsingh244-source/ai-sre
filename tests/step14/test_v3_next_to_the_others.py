"""Version 3 stands next to version 1 and 2, also where it has less to show. And an exam alarm gets no help from an old case."""

import json

from aisre.proof import fingerprint, scores
from aisre.proof.breaks_real import the_three

BREAK = lambda name, at, **says: {"at": at, "ai": says.pop("ai", "stand-in"), "breaks": [{"name": name, "v1": "before", "saw": {}} | says]}


def test_a_break_keeps_the_newest_of_each_version(tmp_path, monkeypatch):
    file = tmp_path / "breaks.jsonl"
    rows = [BREAK("the storm", "1", v2="old"), BREAK("the storm", "2", v2="second"), BREAK("a planted line", "3", v2="never", ai="real"), BREAK("the storm", "4", v3="third")]
    file.write_text("".join(json.dumps(row) + "\n" for row in rows))
    monkeypatch.setattr(scores, "BREAKS", file)
    assert scores.scores()["breaks"] == [{"name": "the storm", "v1": "before", "v2": "second", "v3": "third", "ai": "stand-in"}, {"name": "a planted line", "v1": "before", "v2": "never", "v3": None, "ai": "real"}]
    text = scores.as_text()
    assert "| Break | Version 1 | Version 2 | Version 3 |" in text and "| The storm | before | second | third |" in text
    assert "| A planted line, with the real AI | before | never | Not repeated |" in text


def test_version_3_counts_only_its_own_real_runs(tmp_path, monkeypatch):
    answer = lambda mark, seconds: {"incident": "INC-004", "mark": mark, "state": "cause found", "why": "It blamed a harmless change" if mark != "right" else None, "seconds": seconds, "usd": 0.1}
    row = lambda note="run", real=True, finished=True, *answers: {"note": note, "real": real, "finished": finished, "answers": list(answers)}
    file = tmp_path / "locked.jsonl"
    kept = [row("taken from saved real runs", True, True, answer("right", 1)), row("run", False, True, answer("right", 2)), row("run", True, False, answer("right", 3)), row("run", True, True, answer("right", 50), answer("wrong, but sure", 70))]
    file.write_text("".join(json.dumps(one) + "\n" for one in kept))
    monkeypatch.setattr(scores, "PASSES", file)
    said = scores.scores()
    assert (said["practice"]["v3"]["runs"], said["practice"]["v3"]["right"], said["practice"]["v3"]["wrong"], said["practice"]["v3"]["seconds"]) == (2, 1, 1, 60)
    assert ("agent", "INC-004", "It blamed a harmless change") in [(one["who"], one["incident"], one["why"]) for one in said["wrong"]]  # the bad ones too
    assert "version 3, only the four locked ones" in scores.as_text()


def test_scores_read_the_same_file_the_locked_set_writes():
    assert scores.PASSES == fingerprint.PASSES


def test_the_text_speaks_of_twenty_promises():
    text = scores.as_text()
    assert "The twenty promises" in text and "11 to 20" in text


def test_the_three_cases_of_the_storm_are_told_honestly():
    row = lambda alarms, state, sentence: {"alarms": alarms, "state": state, "causes": [["proven", sentence]] if sentence else []}
    good = [row(["notifications, P3"] * 4, "can't tell", None), row(["web-2, P4"] * 2, "cause found", "Logs filled the disk"), row(["postgres, P2", "checkout, P1"], "cause found", "db-1 stopped")]
    said = the_three(good)
    assert "None was sure and wrong" in said and "20 alarms" not in said and "the dead database, proven" in said
    good[1]["causes"] = [["proven", "db-1 stopped"]]
    assert the_three(good).startswith("Sure and wrong: ")
