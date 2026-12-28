import pytest

from aisre.foundation.refused import Refused
from aisre.tools.gaps import find_gaps
from aisre.tools.logs import group_logs, search_logs
from aisre.tools.numbers import read_number
from tests.step2.practice import NAMES, at, records

TOOLS = [search_logs, group_logs, find_gaps, lambda *a, **k: read_number(*a[:2], "errors", *a[2:], **k)]


@pytest.mark.parametrize("ask", TOOLS)
def test_a_month_of_logs_gets_a_clear_no(ask):
    with pytest.raises(Refused, match="13:30.*14:25"):
        ask(records("INC-010"), "checkout", at("2026-10-12 00:00"), at("2026-11-12 14:20"))


@pytest.mark.parametrize("ask", TOOLS)
def test_an_unknown_service_gets_a_clear_no(ask):
    with pytest.raises(Refused, match="payment-worker isn't known"):
        ask(records("INC-010"), "payment-worker")


@pytest.mark.parametrize("ask", TOOLS)
def test_the_end_cannot_come_before_the_start(ask):
    with pytest.raises(Refused, match="before"):
        ask(records("INC-010"), "checkout", at("2026-11-12 14:20"), at("2026-11-12 14:10"))


@pytest.mark.parametrize("version", ["abcdef1234", "c66", "HEAD", "e190c81"])
def test_an_unknown_version_gets_a_clear_no(version):
    with pytest.raises(Refused, match="version"):
        search_logs(records("INC-010"), "checkout", version=version)


@pytest.mark.parametrize("ask", TOOLS)
def test_a_known_service_without_records_says_so(ask):
    answer = ask(records("INC-008"), "edge")
    assert "edge is known, but nothing is recorded" in " ".join(answer.notes)
    assert answer.value is None and answer.sources


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("ask", TOOLS)
def test_never_more_than_30_lines_and_always_the_total(name, ask):
    answer = ask(records(name), "checkout", records(name).first, records(name).last)
    assert len(answer.rows) <= 30 and answer.total >= len(answer.rows)
    if answer.total > len(answer.rows):
        assert any(f"of {answer.total:,}" in note for note in answer.notes)


def test_without_minutes_it_starts_30_minutes_before_the_trouble():
    answer = read_number(records("INC-013"), "checkout", "errors")
    assert answer.data_from == at("2026-11-27 11:12")


def test_a_question_stays_inside_the_incidents_own_minutes():
    answer = read_number(records("INC-010"), "checkout", "errors")
    assert at("2026-11-12 13:30") <= answer.data_from <= answer.data_to <= at("2026-11-12 14:26")


def test_no_personal_data_in_any_answer():
    answer = search_logs(records("INC-013"), "checkout", records("INC-013").first, words="order placed")
    assert answer.total == 166
    assert "[email]" in str(answer.rows) and "@" not in str(answer)
