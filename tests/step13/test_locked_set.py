"""The locked test set: a new model or prompt goes live only with 0 wrong blames and 4 of 4 right."""

import json

import pytest

from aisre.gateway.door import NoAnswer
from aisre.investigate import desk
from aisre.judge import weigh
from aisre.proof import locked_set, run_all
from aisre.proof.fake_ai import FakeAI
from aisre.proof.fingerprint import PASSES, fingerprint, tries, why_not
from aisre.proof.practice import INCIDENTS, LOCKED
from aisre.timeline.saved import Saved


def good_one(incident):
    return FakeAI(run_all.said_once(incident))


def row(**more):
    return {"fingerprint": "x", "real": True, "finished": True, "passed": True} | more


def test_the_four_are_practice_incidents_and_the_most_tempting_one_comes_first():
    assert set(LOCKED) == {"INC-003", "INC-004", "INC-007", "INC-013"} < set(INCIDENTS) and LOCKED[0] == "INC-004"


def test_a_good_version_passes_and_the_try_is_kept(store, settings, tmp_path):
    file = tmp_path / "tries.jsonl"
    assert why_not(settings, file)
    said = locked_set.run(store, settings, good_one, file)
    assert said["passed"] and said["why"] == "4 of 4 right, 0 wrong blames" and [one["mark"] for one in said["answers"]] == ["right"] * 4
    assert tries(file) == [said] and why_not(settings, file) is None


def test_an_ai_that_does_not_answer_is_no_result_and_runs_once_more(store, settings, tmp_path):
    asked = []

    def choose(incident):
        asked.append(incident)
        return FakeAI([NoAnswer("busy", again=False)]) if asked == ["INC-004"] else good_one(incident)
    said = locked_set.run(store, settings, choose, tmp_path / "tries.jsonl")
    assert asked[:3] == ["INC-004", "INC-004", "INC-007"] and said["passed"]


def test_an_ai_that_stays_down_is_no_failure_and_no_pass(store, settings, tmp_path):
    file = tmp_path / "tries.jsonl"
    said = locked_set.run(store, settings, lambda incident: FakeAI([NoAnswer("busy", again=False)]), file)
    assert not said["finished"] and not said["passed"] and "Not finished" in said["why"] and why_not(settings, file)


def test_three_of_four_is_not_enough():
    rows = [{"incident": name, "mark": "right"} for name in LOCKED[:3]] + [{"incident": LOCKED[3], "mark": "can't tell"}]
    assert locked_set.verdict(rows) == (True, False, "3 of 4 right, 0 wrong blames. All four have to be right")


def test_only_a_finished_real_try_counts_and_the_newest_one(settings, tmp_path):
    file, name = tmp_path / "tries.jsonl", fingerprint(settings)
    write = lambda *rows: file.write_text("".join(json.dumps(one) + "\n" for one in rows))
    for rows, passes in (([row(fingerprint=name)], True), ([row()], False), ([row(fingerprint=name, real=False)], False),
                         ([row(fingerprint=name), row(fingerprint=name, passed=False)], False),
                         ([row(fingerprint=name), row(fingerprint=name, passed=False, finished=False)], True)):
        write(*rows)
        assert (why_not(settings, file) is None) == passes, rows


@pytest.mark.parametrize("change", [{"ai_model": "gemini-3.5-flash-lite"}, {"ai_thinking": "high"}, {"ai_less_thinking": "medium"}, {"ai_models": {"gate": "gemini-4-hydrogen"}}])
def test_another_model_or_thinking_level_is_another_version(settings, change):
    assert fingerprint(settings.model_copy(update=change)) != fingerprint(settings)


def test_a_limit_or_a_key_is_no_new_version(settings):
    assert fingerprint(settings.model_copy(update={"usd_per_case": 0.1, "passcode": "another"})) == fingerprint(settings)


@pytest.mark.parametrize("where", [desk, weigh])
def test_one_changed_letter_in_a_prompt_is_another_version(settings, monkeypatch, where):
    before = fingerprint(settings)
    monkeypatch.setattr(where, "INSTRUCTIONS", where.INSTRUCTIONS.replace("Pinecart", "Pinecarts", 1))
    assert fingerprint(settings) != before


def test_the_words_around_the_receipts_count_too(settings, monkeypatch):
    before = fingerprint(settings)
    monkeypatch.setattr(weigh, "receipt_text", lambda receipt: "another way to write a receipt")
    assert fingerprint(settings) != before


def saved_rows(version, **more):
    return [{"at": "2026-12-29", "version": version, "model": "gemini-4-hydrogen", "thinking": "medium", "real": True, "incident": name, "mark": "right", "state": "cause found", "why": None, "seconds": 60, "usd": 0.1} | more for name in LOCKED]


def test_saved_runs_count_only_for_the_version_that_made_them(settings, tmp_path, monkeypatch):
    results, file = tmp_path / "results.jsonl", tmp_path / "tries.jsonl"
    write = lambda rows: results.write_text("".join(json.dumps(one) + "\n" for one in rows))
    monkeypatch.setattr(locked_set, "fingerprint_of", lambda version: fingerprint(settings) if version == "aaaa1111" else "another")
    write(saved_rows("aaaa1111 with changes"))
    assert locked_set.take_saved("aaaa1111", settings, results, file)["passed"]
    for version, rows in (("bbbb2222", saved_rows("bbbb2222")), ("aaaa1111", saved_rows("aaaa1111", model="another")), ("aaaa1111", saved_rows("aaaa1111")[:3]),
                          ("aaaa1111", saved_rows("aaaa1111", real=False))):
        write(rows)
        with pytest.raises(SystemExit):
            locked_set.take_saved(version, settings, results, file)
    assert len(tries(file)) == 1


def test_version_2_passed_with_its_saved_runs():
    v2 = next(one for one in tries(PASSES) if one["version"] == "4abb6d22")
    assert v2["passed"] and v2["why"] == "4 of 4 right, 0 wrong blames" and v2["real"]


def test_the_saved_cases_are_still_there_for_visitors():
    assert set(LOCKED) <= set(Saved().names())
