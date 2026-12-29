"""The four breaks with the stand-in AI, run by the same command as the real comparison. Here the AI thinks 20 times faster, and only what must hold is checked."""

import json

from aisre.proof import breaks


def test_the_breaks_of_the_first_version_do_not_break_this_one():
    """One test for all: each break starts real servers, and eight test processes would start all of them eight times."""
    ran = {one["name"]: one for one in breaks.run(0.05)}
    assert list(ran) == ["the AI is down", "the AI hangs", "the server dies", "it dies later", "20 alarms at once", "a slow tool", "a stuck tool"]
    assert all(one["v1"] and one["v3"] for one in ran.values())
    saw = {name: one["saw"] for name, one in ran.items()}

    for name in ("the AI is down", "the AI hangs", "the server dies", "it dies later"):  # it goes on without a click, and measures nothing twice
        one = saw[name]
        assert (one["state"], one["clicks"], one["measured_twice"]) == ("cause found", 0, 0) and one["usd"] <= 0.25, (name, one)
    for name in ("the server dies", "it dies later"):  # really killed. Only the question that was out is asked again
        assert saw[name]["saved_steps_kept"] and saw[name]["went_on"] == 1 and saw[name]["asked"] == 4, (name, saw[name])

    storm = saw["20 alarms at once"]
    assert storm["cases"] == storm["ended"] == 3 and storm["alarms"] == 20 and storm["not_looked_at"] <= 5  # the emails and the disk began at once, and their other five came later
    assert storm["started_before_first_p1"] <= 2 and storm["small_between"] == 0, storm  # only the ones that were already running

    for name in ("a slow tool", "a stuck tool"):  # it blocks nobody
        one = saw[name]
        assert one["not_checked"] >= 1 and one["seconds"] < 180 and {one["state"], one["next_state"]} <= {"cause found", "can't tell", "checks failed"}, (name, one)


def test_only_a_run_at_real_speed_is_kept(tmp_path, monkeypatch):
    rows = [{"name": "a stuck tool", "v1": "one", "v3": "two", "saw": {"state": "can't tell"}}]
    monkeypatch.setattr(breaks, "RESULTS", tmp_path / "breaks.jsonl")
    monkeypatch.setattr(breaks, "run", lambda pace, only=None: rows)
    assert breaks.main(["--quick"]) == 0 and not breaks.RESULTS.exists()
    assert breaks.main([]) == 0
    [kept] = [json.loads(line) for line in breaks.RESULTS.read_text().splitlines()]
    assert kept["breaks"] == rows
