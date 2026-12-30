"""An alarm rings some minutes after its trouble began. The receipt says both times, and which is which."""

import pytest

from aisre.foundation.forms import Receipt
from aisre.receipts.make import Receipts
from tests.step2.practice import SETTINGS, alarm, folder, frozen
from tests.step5.practice import run
from tests.step6.practice import EMPTY, NOTHING_PICKED, answer, desk
from tests.step15.practice import saved


def test_both_times_and_which_is_which():
    listed = desk("INC-007").measure("Which alarms went off, and when?", "list_alarms", rang=True)
    assert listed.notes[0] == "Alarm 1 rang at 10:07, and the trouble behind it began at 10:01. cart, P2: 5xx error rate above 5% for 5 minutes. It measured 0.0943"
    assert (f"{listed.data_from:%H:%M}", f"{listed.data_to:%H:%M}") == ("10:01", "10:07") and "fired_at" in listed.fields


def test_if_nobody_wrote_down_when_it_rang():
    told = alarm("INC-007")
    silent = told.model_copy(update={"alerts": [one.model_copy(update={"fired_at": None}) for one in told.alerts]})
    here = Receipts(silent, folder("INC-007"), frozen("INC-007").at, frozen("INC-007").live_version, SETTINGS)
    first = here.measure("?", "list_alarms", rang=True).notes[0]
    assert first.startswith("Nobody wrote down when alarm 1 rang. The trouble behind it began at 10:01. cart, P2") and "rang at" not in first


@pytest.mark.parametrize("name", ["INC-002", "INC-004", "INC-007", "INC-008"])
def test_an_old_receipt_still_gives_the_same_again(name):
    old = [Receipt(**one) for one in saved(name)["receipts"] if one["tool"] in ("list_alarms", "read_alarms")]
    assert old and {desk(name, case=one.case).again(one) for one in old} == {"same"}


def test_the_judge_reads_both_times(store, settings):
    ai = run(store, settings, answer(**EMPTY), name="INC-008", rounds=NOTHING_PICKED)
    asked = ai.questions[-1].text
    assert "Alarm 4 rang at 09:13, and the trouble behind it began at 08:57. web-2, P4" in asked
    assert "Alarm 4, 08:57" not in asked  # one time alone is what made three sentences wrong
