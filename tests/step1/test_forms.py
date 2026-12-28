import pytest
from pydantic import ValidationError

from aisre.foundation import forms
from tests.step1 import examples

FORMS = [
    (forms.Alarm, examples.ALARM), (forms.Case, examples.CASE), (forms.Receipt, examples.RECEIPT),
    (forms.Cause, examples.CAUSE), (forms.Report, examples.REPORT), (forms.Step, examples.STEP),
]


@pytest.mark.parametrize("form, good", FORMS)
def test_a_good_one_fits_and_comes_back_the_same(form, good):
    made = form.model_validate(good)
    assert form.model_validate_json(made.model_dump_json()) == made


@pytest.mark.parametrize("form, good", FORMS)
def test_a_wrong_or_missing_field_is_refused(form, good):
    with pytest.raises(ValidationError):
        form.model_validate(good | {"surprise": 1})
    for name, field in form.model_fields.items():
        if field.is_required():
            with pytest.raises(ValidationError):
                form.model_validate({k: v for k, v in good.items() if k != name})


@pytest.mark.parametrize("form, good", FORMS)
def test_a_filled_in_form_cannot_be_changed(form, good):
    made = form.model_validate(good)
    with pytest.raises(ValidationError):
        setattr(made, next(iter(form.model_fields)), "other")


@pytest.mark.parametrize("form, good, wrong", [
    (forms.Alarm, examples.ALARM, {"alerts": []}),
    (forms.Alarm, examples.ALARM, {"incident": "../INC-900"}),
    (forms.Alarm, examples.ALARM, {"alerts": [examples.ALERT | {"severity": "P5"}]}),
    (forms.Alarm, examples.ALARM, {"alerts": [examples.ALERT | {"symptom": "  "}]}),
    (forms.Alarm, examples.ALARM, {"alerts": [examples.ALERT | {"started_at": "2026-01-05T10:00:00"}]}),  # which time zone?
    (forms.Case, examples.CASE, {"state": "fixed"}),
    (forms.Receipt, examples.RECEIPT, {"sources": []}),
    (forms.Cause, examples.CAUSE, {"family": "bad luck"}),
    (forms.Cause, examples.CAUSE, {"certainty": "87%"}),
    (forms.Report, examples.REPORT, {"happened": [examples.CLAIM | {"receipts": []}]}),
    (forms.Report, examples.REPORT, {"first_action": {"kind": "restart everything", "check_before": []}}),
    (forms.Step, examples.STEP, {"usd": -1}),
])
def test_a_value_that_makes_no_sense_is_refused(form, good, wrong):
    with pytest.raises(ValidationError):
        form.model_validate(good | wrong)
