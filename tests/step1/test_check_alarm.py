import json
from pathlib import Path

import pytest

from aisre.intake.check import AlarmRefused, check_alarm
from tests.step1 import examples


def alarm(**changes):
    alert = {k: v for k, v in (examples.ALERT | changes).items() if v != "gone"}
    return {"incident": "INC-900", "alerts": [alert]}


def reasons(settings, sent):
    with pytest.raises(AlarmRefused) as refused:
        check_alarm(sent, settings)
    return refused.value.reasons


@pytest.mark.parametrize("number", ["001", "002", "003", "004", "005", "007", "008", "010", "013"])
def test_the_nine_practice_alarms_get_in(settings, number):
    sent = json.loads(Path(f"environment/incidents/INC-{number}/alert.json").read_text())
    checked = check_alarm(sent, settings)
    assert (checked.incident, len(checked.alerts)) == (f"INC-{number}", len(sent["alerts"]))


@pytest.mark.parametrize("empty", ["gone", None, "", "  "])
@pytest.mark.parametrize("field, name", [
    ("service", "service"), ("symptom", "symptom"), ("started_at", "start time"), ("severity", "severity")])
def test_a_missing_field_is_named(settings, field, name, empty):
    assert reasons(settings, alarm(**{field: empty})) == [f"Alert 1: the {name} is missing"]


def test_every_problem_is_named_at_once(settings):
    sent = alarm(severity="gone")
    sent["alerts"].append(examples.ALERT | {"service": "warehouse", "started_at": "yesterday", "colour": "red"})
    assert reasons(settings, sent) == [
        "Alert 1: the severity is missing",
        "Alert 2: the start time can't be used",
        "Alert 2: there's no field called colour",
        "Alert 2: the service warehouse isn't known",
    ]


@pytest.mark.parametrize("sent", [None, [], "alarm", 5, {}, {"incident": "INC-900"}, {"incident": "INC-900", "alerts": []},
                                  {"incident": "INC-900", "alerts": ["x"]}, {"incident": "../x", "alerts": [examples.ALERT]}])
def test_nonsense_is_refused_with_a_reason(settings, sent):
    assert all(reasons(settings, sent))


def test_a_reason_never_repeats_personal_data(settings):
    said = str(reasons(settings, alarm(service="sam@mail.example", severity="sam@mail.example") | {"sam@mail.example": 1}))
    assert "sam@mail" not in said


def test_a_long_reason_is_not_cut_in_the_middle_of_an_email(settings):
    start = len("Alert 1: the service ")
    said = reasons(settings, alarm(service="x" * (200 - start - 9) + " sam@mail.example"))
    assert "sam@" not in str(said)


@pytest.mark.parametrize("field, value, name", [
    ("symptom", "a\x00b", "symptom"),  # Postgres can't store a zero character
    ("text", "a\x00b", "text"),
    ("started_at", "0001-01-01T00:00:00+05:00", "start time"),  # an empty date in some tools
    ("started_at", "9999-12-31T23:59:00-05:00", "start time"),
])
def test_what_cannot_be_saved_is_refused_with_a_reason(settings, field, value, name):
    assert reasons(settings, alarm(**{field: value})) == [f"Alert 1: the {name} can't be used"]


@pytest.mark.parametrize("sent", [alarm(service="\ud800"), alarm(**{"\ud800": 1})])
def test_a_reason_can_always_be_sent(settings, sent):
    for reason in reasons(settings, sent):
        reason.encode()  # half a character would break the answer itself
