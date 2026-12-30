"""The sealed exam's two commands, tried with a made-up exam: copies of practice incidents under names that don't exist."""

import fcntl
import json
import shutil
from pathlib import Path

import pytest

from aisre.gateway.door import Reply
from aisre.proof import exam, scores
from aisre.proof.fake_ai import FakeAI, good
from aisre.timeline.store import Store
from tests.step2.practice import folder

NAMES = {"INC-801": "INC-010", "INC-802": "INC-003", "INC-803": "INC-010", "INC-804": "INC-010"}
HERE = Path(exam.__file__).parent


@pytest.fixture(autouse=True)
def money_of_its_own(monkeypatch):
    """What the project really spent is no business of these tests. Else they fail as soon as the $20 are nearly used up."""
    monkeypatch.setenv("USD_SPENT_OUTSIDE", "0")


@pytest.fixture
def made_up(tmp_path, monkeypatch):
    """A folder with four incidents and, as in the real one, one that isn't part of the exam."""
    place = tmp_path / "exam"
    for name, practice in NAMES.items():
        shutil.copytree(folder(practice), place / name)
        alert = json.loads((place / name / "alert.json").read_text())
        (place / name / "alert.json").write_text(json.dumps(alert | {"incident": name}))
    shutil.copytree(folder("INC-005"), place / "INC-005")
    shutil.copy("shop.bundle", tmp_path / "code.bundle")
    monkeypatch.setattr(exam, "SCORES", tmp_path / "scores.jsonl")
    monkeypatch.setattr(exam, "at_a_terminal", lambda: True)
    return place


def types(monkeypatch, *words):
    left = iter(words)
    monkeypatch.setattr("builtins.input", lambda _="": next(left))


def ai_for(name, rival):
    if rival:
        return FakeAI([good({"cause": f"The secret cause of {name}", "blamed_change": "c6611ad5", "cant_tell": False, "proof_for": [], "proof_against": [], "ruled_out": [], "first_action": "", "not_checked": []})])
    said = json.loads((HERE / f"{NAMES[name].lower().replace('-', '_')}.json").read_text())
    return FakeAI([Reply(**one) for one in said])


def run(place, monkeypatch, *words, more=()):
    types(monkeypatch, *(words or [exam.SENTENCE]))
    return exam.main(["run", str(place), "--code", str(place.parent / "code.bundle"), "--expect", "3", *more], ai_for)


def was_run(place, monkeypatch, *more):
    """For the tests about what comes after a run: one real run for all test processes, and then its answers again. A run takes seconds."""
    results = place.parent / ("exam-results-v3" if more else "exam-results")
    kept = next(one for one in place.parents if one.name.startswith("pytest-") and one.name[7:].isdigit()) / results.name
    with kept.with_suffix(".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not kept.exists():
            assert run(place, monkeypatch, more=more) == 0
            shutil.copytree(results, kept)
            return
    shutil.copytree(kept, results)


def test_it_refuses_without_a_folder(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(exam, "at_a_terminal", lambda: True)
    with pytest.raises(SystemExit):
        exam.main(["run"])
    assert exam.main(["run", str(tmp_path / "nothing"), "--code", "x", "--expect", "3"]) == 1
    assert "There's no folder" in capsys.readouterr().out


def test_it_refuses_a_folder_inside_the_project(monkeypatch, settings, capsys):
    monkeypatch.setattr(exam, "at_a_terminal", lambda: True)
    assert exam.main(["run", str(settings.incidents_folder), "--code", "x", "--expect", "3"]) == 1
    assert "outside" in capsys.readouterr().out


def test_only_a_person_at_a_terminal_can_run_or_score_it(made_up, monkeypatch, capsys):
    monkeypatch.setattr(exam, "at_a_terminal", lambda: False)
    assert exam.main(["run", str(made_up), "--code", "x", "--expect", "3"], ai_for) == 1 and exam.main(["score", str(made_up), "key"]) == 1
    assert capsys.readouterr().out.count("Only you") == 2


def test_nothing_starts_without_the_sentence_or_with_another_number_of_incidents(made_up, monkeypatch, capsys):
    assert run(made_up, monkeypatch, "yes") == 1 and "Nothing was started" in capsys.readouterr().out
    shutil.rmtree(made_up / "INC-804")
    assert run(made_up, monkeypatch) == 1 and "3 incidents" in capsys.readouterr().out


def test_one_run_finds_its_records_shows_no_cause_and_leaves_nothing_in_the_project(made_up, monkeypatch, capsys):
    before = {file: file.stat().st_mtime for file in HERE.rglob("*") if "__pycache__" not in str(file)}
    assert run(made_up, monkeypatch) == 0
    out = capsys.readouterr().out
    assert "secret cause" not in out and "c6611ad" not in out and "INC-" not in out.replace(str(made_up), "")
    rows = [json.loads(line) for line in (made_up.parent / "exam-results" / "answers.jsonl").read_text().splitlines()]
    assert [(row["who"], row["incident"], row["state"]) for row in rows if row["who"] == "agent"] == [
        ("agent", "INC-801", "cause found"), ("agent", "INC-802", "can't tell"), ("agent", "INC-803", "cause found"), ("agent", "INC-804", "cause found")]
    assert len(rows) == 8 and all(row["mark"] is None and row["expected"] == 3 for row in rows)  # it doesn't mark anything itself
    assert before == {file: file.stat().st_mtime for file in HERE.rglob("*") if "__pycache__" not in str(file)} and not exam.SCORES.exists()
    assert run(made_up, monkeypatch) == 1 and "already" in capsys.readouterr().out  # once, so nobody can tune for it


def test_a_run_that_was_broken_off_goes_on_with_what_is_missing(made_up, monkeypatch):
    was_run(made_up, monkeypatch)
    file = made_up.parent / "exam-results" / "answers.jsonl"
    whole = file.read_text().splitlines(keepends=True)
    file.write_text("".join(whole[:5]))
    assert run(made_up, monkeypatch) == 0 and len(file.read_text().splitlines()) == 8


def test_no_exam_alarm_gets_help_from_an_old_case(made_up, monkeypatch):
    """Three of the four are the same failure, so a memory would show. But the exam has an empty database of its own, and nobody confirms anything in it."""
    found, real = [], Store.past_cases
    monkeypatch.setattr(Store, "past_cases", lambda self, before: found.append(real(self, before)) or found[-1])
    monkeypatch.setattr(Store, "add_hint", lambda *_: pytest.fail("an exam alarm got a hint"))
    assert run(made_up, monkeypatch) == 0
    assert found and not any(found)


def key(made_up, text=None):
    file = made_up.parent / "key.json"
    file.write_text(text or json.dumps({name: {"cause": f"what the key says about {name}"} for name in NAMES}))
    return file


def test_scoring_shows_the_key_next_to_each_answer_and_keeps_only_the_marks(made_up, monkeypatch, capsys):
    was_run(made_up, monkeypatch)
    capsys.readouterr()
    # agent and rival of each incident. INC-802 of the agent is "can't tell", so "wrong" isn't even offered there
    types(monkeypatch, "right", "right", "wrong", "right", "wrong", "partly", "wrong", "right", "wrong", "yes")
    assert exam.main(["score", str(made_up), str(key(made_up))]) == 0
    out = capsys.readouterr().out
    assert "what the key says about INC-801" in out and "The secret cause of INC-801" in out and "3 of 4 right" in out
    rows = [json.loads(line) for line in exam.SCORES.read_text().splitlines()]
    assert [(row["who"], row["exam"], row["mark"]) for row in rows] == [
        ("agent", 1, "right"), ("rival", 1, "right"), ("agent", 2, "right"), ("rival", 2, "wrong, but sure"),
        ("agent", 3, "partly"), ("rival", 3, "wrong, but sure"), ("agent", 4, "right"), ("rival", 4, "wrong, but sure")]
    assert "INC-" not in exam.SCORES.read_text() and "cause of" not in exam.SCORES.read_text() and "c6611ad" not in exam.SCORES.read_text()
    assert exam.main(["score", str(made_up), str(key(made_up))]) == 1  # not twice


@pytest.mark.parametrize("state, offered", [
    ("can't tell", ["right", "can't tell"]), ("stopped", ["no answer"]), ("checks failed", ["no answer"]), ("cause found", ["right", "partly", "wrong, but sure"])])
def test_cant_tell_never_counts_as_a_wrong_blame(state, offered):
    assert exam.marks_for(state) == offered


def test_the_key_stays_outside_too(made_up, monkeypatch, settings, capsys):
    was_run(made_up, monkeypatch)
    assert exam.main(["score", str(made_up), str(settings.team_file)]) == 1 and "outside" in capsys.readouterr().out


@pytest.mark.parametrize("text, shown", [
    ('{"INC-801": {"cause": "A"}, "INC-802": {"cause": "B"}}', "A"), ('[{"id": "INC-801", "cause": "A"}, {"id": "INC-802", "cause": "B"}]', "A"),
    ("# INC-801\nIt was A\n# INC-802\nIt was B\n", "It was A"), ("id,cause\nINC-801,A\nINC-802,B\n", "A")])
def test_it_finds_the_right_part_of_the_key(text, shown):
    assert shown in exam.part_of(text, "INC-801") and "B" not in exam.part_of(text, "INC-801")
    assert exam.part_of(text, "INC-999") is None


def test_it_refuses_before_any_ai_if_the_code_lacks_a_version(made_up, monkeypatch, capsys):
    """That's what went wrong in the first real run: nobody could open the code, and it was paid for."""
    file = made_up / "INC-803" / "deploys.jsonl"
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    file.write_text("".join(json.dumps(row | {"sha": "0123456789" * 4}) + "\n" for row in rows))
    asked = []
    types(monkeypatch, exam.SENTENCE)
    assert exam.main(["run", str(made_up), "--code", str(made_up.parent / "code.bundle"), "--expect", "3"], lambda *what: asked.append(what)) == 1
    out = capsys.readouterr().out
    assert "exam 3" in out and "INC-" not in out and "0123" not in out and not asked and not (made_up.parent / "exam-results").exists()


def test_the_code_stays_outside_and_is_gone_afterwards(made_up, monkeypatch, capsys):
    types(monkeypatch, exam.SENTENCE)
    assert exam.main(["run", str(made_up), "--code", "shop.bundle", "--expect", "3"], ai_for) == 1 and "outside" in capsys.readouterr().out
    places = []
    real = exam.unpacked
    monkeypatch.setattr(exam, "unpacked", lambda code, folder: places.append(folder) or real(code, folder))
    assert run(made_up, monkeypatch) == 0 and places and not places[0].exists()


def test_a_second_run_needs_a_reason_and_both_runs_are_kept(made_up, monkeypatch, capsys):
    was_run(made_up, monkeypatch)
    first = (made_up.parent / "exam-results" / "answers.jsonl").read_text()
    assert run(made_up, monkeypatch, more=["--again", "the code was missing"]) == 0
    assert (made_up.parent / "exam-results" / "answers.jsonl").read_text() == first
    assert run(made_up, monkeypatch, more=["--again", "once more"]) == 1 and "already" in capsys.readouterr().out  # not a third time
    types(monkeypatch, *["right"] * 8, "yes")
    assert exam.main(["score", str(made_up), str(key(made_up))]) == 0
    rows = [json.loads(line) for line in exam.SCORES.read_text().splitlines()]
    assert {(row["run"], row["again"]) for row in rows} == {(1, None), (2, "the code was missing")} and len(rows) == 16
    assert {row["mark"] for row in rows if row["run"] == 1 and row["state"] == "cause found"} == {"not marked"}  # only the last run is the score


def test_without_a_key_the_run_is_kept_without_a_score_and_without_a_cause(made_up, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(exam, "RUNS", tmp_path / "runs.jsonl")
    assert exam.main(["keep", str(made_up)]) == 1 and "Run the exam" in capsys.readouterr().out
    was_run(made_up, monkeypatch)
    assert exam.main(["keep", str(made_up)]) == 0
    text = exam.RUNS.read_text()
    rows = [json.loads(line) for line in text.splitlines()]
    assert len(rows) == 8 and {row["mark"] for row in rows} == {"not marked"} and not exam.SCORES.exists()
    assert "INC-" not in text and "cause of" not in text and "c6611ad" not in text


# Step 14: version 3 takes it once too. The simple prompt hasn't changed, so nobody pays for it again

def third(made_up, monkeypatch, *more):
    return run(made_up, monkeypatch, more=["--version-3", *more])


def test_version_3_takes_it_once_and_only_the_agent(made_up, monkeypatch, capsys):
    was_run(made_up, monkeypatch)
    before = (made_up.parent / "exam-results" / "answers.jsonl").read_text()
    capsys.readouterr()
    assert third(made_up, monkeypatch) == 0
    assert "4 answers are left, for about $0.60" in capsys.readouterr().out
    rows = [json.loads(line) for line in (made_up.parent / "exam-results-v3" / "answers.jsonl").read_text().splitlines()]
    assert [row["who"] for row in rows] == ["v3"] * 4 and (made_up.parent / "exam-results" / "answers.jsonl").read_text() == before
    assert third(made_up, monkeypatch) == 1 and "only once" in capsys.readouterr().out
    assert third(made_up, monkeypatch, "--again", "once more") == 1


def test_without_a_key_version_3_is_kept_next_to_the_first(made_up, monkeypatch, tmp_path):
    monkeypatch.setattr(exam, "RUNS", tmp_path / "runs.jsonl")
    was_run(made_up, monkeypatch)
    was_run(made_up, monkeypatch, "--version-3")
    assert exam.main(["keep", str(made_up)]) == 0
    rows = [json.loads(line) for line in exam.RUNS.read_text().splitlines()]
    assert [(row["who"], row["run"]) for row in rows] == [("agent", 1)] * 4 + [("rival", 1)] * 4 + [("v3", 3)] * 4
    monkeypatch.setattr(scores, "exam", exam)
    said = scores.scores()["exam"]
    assert not said["scored"] and said["v3"]["runs"] == 4 and said["v3"]["right"] is None and said["agent"]["runs"] == said["rival"]["runs"] == 4 and said["v3"]["expected"] == 3
    assert "| Our agent, version 3 | 3 of 4 |" in scores.as_text() and "| Our agent, version 1 | 3 of 4 |" in scores.as_text()


def test_all_three_are_scored_with_the_same_key(made_up, monkeypatch, capsys):
    was_run(made_up, monkeypatch)
    was_run(made_up, monkeypatch, "--version-3")
    types(monkeypatch, *["right"] * 11, "wrong", "yes")
    assert exam.main(["score", str(made_up), str(key(made_up))]) == 0
    assert "v3: 3 of 4 right, 1 wrong but sure" in capsys.readouterr().out
    said = scores.scores()
    assert said["exam"]["v3"]["right"] == 3 and said["exam"]["agent"]["right"] == 4
    assert ("agent", "Exam 4, version 3", "wrong, but sure") in [(one["who"], one["incident"], one["mark"]) for one in said["wrong"]]


def test_version_3_can_be_scored_after_the_others(made_up, monkeypatch, capsys):
    was_run(made_up, monkeypatch)
    types(monkeypatch, *["right"] * 8, "yes")
    assert exam.main(["score", str(made_up), str(key(made_up))]) == 0
    before = exam.SCORES.read_text()
    was_run(made_up, monkeypatch, "--version-3")
    types(monkeypatch, *["right"] * 4, "yes")
    assert exam.main(["score", str(made_up), str(key(made_up))]) == 0
    assert exam.SCORES.read_text().startswith(before) and len(exam.SCORES.read_text().splitlines()) == 12
    assert exam.main(["score", str(made_up), str(key(made_up))]) == 1 and "scored already" in capsys.readouterr().out
