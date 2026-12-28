"""Promise 6: it never says "it's fine" without proof. Without a receipt that looked everywhere it says "not checked"."""

import pytest

from tests.step4.practice import pick, round_of
from tests.step5.practice import everything, idea, run, said
from tests.step6.practice import answer

RIGHT = idea(receipts_for=[3, 4])
ONE_SOURCE = pick(service="postgres", words="database connection", start="14:03")  # the other sources are full of it
EVERYWHERE = pick(service="checkout", words="nothing-says-this", start="14:03")


def rounds(test):
    return [round_of(test | {"would_sink": "It's there"}), round_of(done=True, sink_test=6)]


def test_there_is_none_after_looking_in_only_one_source_is_not_checked(store, settings):
    claim = "No line speaks of a database connection."
    run(store, settings, answer(RIGHT, action="go back", not_the_cause=[said(claim, 6)]), rounds=rounds(ONE_SOURCE))
    [report] = store.reports(1)
    assert claim not in {one.text for one in everything(report)}
    [line] = [one for one in report.not_checked if claim in one]
    assert "Not checked" in line and "R6" in line and "postgres" in line
    assert store.case(1).state == "cause found"  # it's not a mistake in the cause


def test_there_is_none_after_looking_everywhere_is_a_claim(store, settings):
    claim = "No line says this."
    run(store, settings, answer(RIGHT, action="go back", not_the_cause=[said(claim, 6)]), rounds=rounds(EVERYWHERE))
    assert claim in {one.text for one in everything(store.reports(1)[0])}


@pytest.mark.parametrize("claim, test, fine", [
    ("The database was fine.", pick("read_number", service="postgres", number="cpu_pct"), True),
    ("The database was fine.", pick("read_number", service="postgres", number="p99_ms"), False),  # nothing is recorded for that
    ("The database was healthy.", pick("find_gaps", service="postgres", start="13:40"), False),  # that no minute is missing says nothing about its health
])
def test_fine_needs_a_measured_number(store, settings, claim, test, fine):
    run(store, settings, answer(RIGHT, action="go back", not_the_cause=[said(claim, 6)]), rounds=rounds(test))
    [report] = store.reports(1)
    assert (claim in {one.text for one in everything(report)}) == fine
    assert any(claim in one and "Not checked" in one for one in report.not_checked) == (not fine)


def test_what_it_had_no_time_for_is_not_checked(store, settings):
    """Investigate: Stop in time, with Checked and fine."""
    settings = settings.model_copy(update={"picked_tests_per_case": 1})
    two = [round_of(EVERYWHERE, pick("read_number", service="postgres", number="cpu_pct"))]
    run(store, settings, answer(RIGHT, action="go back"), rounds=two)
    assert any("cpu_pct of postgres" in one and "Not checked" in one for one in store.reports(1)[0].not_checked)
