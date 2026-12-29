"""Cut off slow tools: each one runs in its own process. After its seconds that process is gone, and it's "not checked", never "none found"."""

import os
import time

import pytest

from aisre.foundation.refused import Refused
from aisre.proof.fake_ai import FakeAI
from aisre.proof.run_all import said_once
from aisre.receipts import make
from aisre.run.own_process import CutOff, in_own_process
from tests.step2.practice import alarm
from tests.step5.practice import run
from tests.step6.practice import NOTHING_PICKED, answer, desk
from tests.step5.practice import idea


def hangs(file):
    """Writes down its own number and git's, and never comes back."""
    import subprocess
    child = subprocess.Popen(["sleep", "300"])
    with open(file, "w") as out:
        out.write(f"{os.getpid()} {child.pid}")
    time.sleep(300)


def breaks():
    raise RuntimeError("sam@mail.example")


def dies():
    os._exit(1)


def is_alive(number):
    try:
        os.kill(number, 0)
    except ProcessLookupError:
        return False
    return True


def stuck(opened_with, more, question, tool, asked):
    """group_logs never comes back, and the others work."""
    if tool == "group_logs":
        time.sleep(300)
    return make.Receipts(*opened_with, **more).measure(question, tool, **asked)


def test_a_stuck_tool_is_really_stopped_with_everything_it_started(tmp_path):
    began, file = time.monotonic(), tmp_path / "numbers"
    with pytest.raises(CutOff, match="cut off after 3 seconds"):
        in_own_process(3, hangs, str(file))
    assert time.monotonic() - began < 6
    time.sleep(0.2)
    assert not any(is_alive(int(one)) for one in file.read_text().split())


def test_a_tool_that_breaks_says_only_what_kind_of_problem_it_was():
    with pytest.raises(Refused, match="^RuntimeError$"):
        in_own_process(10, breaks)
    with pytest.raises(Refused, match="its process broke down"):
        in_own_process(10, dies)


def test_the_case_goes_on_and_the_cut_off_tool_is_not_checked(store, settings, monkeypatch):
    monkeypatch.setattr(make, "_measure_there", stuck)
    good = answer(idea(receipts_for=[2, 3]), action="go back", fault_in="checkout")
    began = time.monotonic()
    run(store, settings.model_copy(update={"tool_seconds": 3}), good, good, rounds=NOTHING_PICKED)
    assert time.monotonic() - began < 60 and store.case(1).state not in ("stopped", "working")
    [cut] = [step for step in store.steps(1) if step.kind == "not checked" and "What do the errors say?" in step.text]
    assert "cut off after 3 seconds" in cut.text and 3 <= cut.seconds < 6  # its time counts
    [report] = store.reports(1)
    assert any("cut off" in one for one in report.not_checked) and "0 lines" not in str(cut) and all(one.question != "What do the errors say?" for one in store.receipts(1))


def test_a_stuck_tool_only_gets_what_the_case_has_left(store, settings, monkeypatch):
    monkeypatch.setattr(make, "_measure_there", stuck)
    here = desk("INC-010")
    here.settings = settings.model_copy(update={"tool_seconds": 10})
    from aisre.investigate.first_look import measure
    began = time.monotonic()
    found = measure(here, "What do the errors say?", "group_logs", {"service": "checkout"}, seconds=1.5)
    assert found.receipt is None and "1.5 seconds" in found.reason and time.monotonic() - began < 5


def test_receipts_that_cannot_be_measured_again_in_time_prove_nothing(store, settings, monkeypatch):
    good = answer(idea(receipts_for=[2, 3, 4]), action="go back", fault_in="checkout")

    def broken(self, receipts, seconds):
        raise CutOff("it was cut off after 10 seconds")
    monkeypatch.setattr(make.Receipts, "all_again", broken)
    run(store, settings, good, good, rounds=NOTHING_PICKED)
    assert store.case(1).state == "can't tell" and store.causes(1)[0].certainty == "not enough proof"
    assert "do they give the same numbers again" in " ".join(store.reports(1)[0].missing)


def test_a_whole_case_with_every_tool_in_its_own_process_ends_the_same(store, settings):
    store.add_case(alarm("INC-010"))
    from aisre.foundation.cases import work_on
    assert work_on(store.take_next(), store, settings.model_copy(update={"tool_seconds": 10}), FakeAI(said_once("INC-010"))) == "cause found"


