"""If a file of the records is gone, the case still ends with an answer that says so. It never crashes."""

import shutil

import pytest

from aisre.check.how_sure import link_only_in_code
from aisre.foundation.refused import Refused
from aisre.judge.weigh import Verdict
from tests.step2.practice import folder
from tests.step5.practice import idea, run
from tests.step6.practice import NOTHING_PICKED, answer, desk


@pytest.mark.parametrize("file", ["logs.jsonl", "metrics.csv"])
def test_a_missing_file_never_crashes_the_checks(store, settings, tmp_path, file):
    shutil.copytree(folder("INC-010"), tmp_path / "INC-010")
    (tmp_path / "INC-010" / file).unlink()
    bad = answer(idea("A change did it", change="c6611ad", receipts_for=[1, 2]))
    run(store, settings.model_copy(update={"incidents_folder": tmp_path}), bad, bad, rounds=NOTHING_PICKED)
    assert store.case(1).state in ("checks failed", "can't tell") and store.causes(1)[0].certainty != "proven"
    assert store.reports(1)[0].first_action.kind == "call someone" and any("Not checked" in (step.text or "") for step in store.steps(1))


def test_without_the_list_of_new_versions_it_stops_before_any_ai_and_says_why(store, settings, tmp_path):
    shutil.copytree(folder("INC-010"), tmp_path / "INC-010")
    (tmp_path / "INC-010" / "deploys.jsonl").unlink()
    ai = run(store, settings.model_copy(update={"incidents_folder": tmp_path}), rounds=[])
    assert store.case(1).state == "stopped" and "deploys.jsonl" in store.steps(1)[-1].text and not ai.questions


def test_settings_that_cannot_be_read_name_no_link(monkeypatch):
    here = desk("INC-007")
    reach = here.measure("Can it?", "can_reach", change=here.shop.version("cd8df66"))

    def broken(change):
        raise Refused("The settings are broken")
    monkeypatch.setattr(here, "settings_of", broken)
    assert link_only_in_code(here, Verdict.model_validate(answer(idea(change="cd8df66"))).causes[0], reach) is None
