"""Promise 11: a check that couldn't be done never counts as passed."""

from tests.step9.practice import checks, run_alone


def test_the_disk_alarm_that_fooled_the_first_version_is_not_proven(store, settings):
    """The disk filled at 08:57, and the database died at 09:14. The answer was "the database did it", and "Proven"."""
    run_alone(store, settings, "disk_of_web_2")
    [report] = store.reports(1)
    assert store.case(1).state == "can't tell" and all(cause.certainty != "proven" for cause in store.causes(1))
    assert checks(store)["Did the fault come before the alarm?"].ending == "couldn't be done"
    assert any("Did the fault come before the alarm?" in one and "db-1" in one for one in report.missing)
    assert report.first_action.kind == "call someone"
