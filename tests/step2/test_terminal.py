"""One test per incident: what the terminal shows, next to what docs/v0/catalog.md found by hand."""

import pytest

from aisre.foundation.evidence import main
from tests.step2.practice import SETTINGS

SHOWN = {
    "INC-001": ["175 of 436 requests failed", "0 of 661 requests failed", "'NoneType' object is not subscriptable", "3d6a355", "Hannah Brooks", "can reach"],
    "INC-002": ["394 of 602 requests failed", "0 of 760 requests failed", "timed out after # ms", "payment.processor_timeout_ms: 3000 to 300", "can reach"],
    "INC-003": ["2026-09-23 03:12 to 03:40", "dropped 41822 records", "No new version"],
    "INC-004": ["CardProc is temporarily unavailable", "f9aa74f", "no path"],
    "INC-005": ["212 of 1,983 requests failed", "0 of 2,330 requests failed", "KeyError: 'shipping_method'", "flags.express_checkout: False to True", "can reach"],
    "INC-007": ["211 of 2,286 requests failed", "1 of 2,905 requests failed", "cd8df66", "Marcus Lee", "1b1b994", "Sofia Marquez", "can reach", "no path"],
    "INC-008": ["cloud-events", "failed health checks", "% full", "No new version"],
    "INC-010": ["978 of 2,418 requests failed", "0 of 3,375 requests failed", "timed out waiting for a database connection", "db.pools.checkout: 50 to 5", "2026-11-12T14:02:13Z", "can reach"],
    "INC-013": ["No minute is missing", "90854f3", "68541c1", "can reach", "no path"],
}
FROM_TO = {  # the minutes the catalog compares: before, and after the minute of the new version
    "INC-001": ("notifications", "09:45", "10:20", "10:21", "10:42"),
    "INC-002": ("payment", "13:00", "13:29", "13:31", "13:52"),
    "INC-005": ("checkout", "10:35", "11:01", "11:03", "11:24"),
    "INC-007": ("cart", "09:30", "09:59", "10:01", "10:22"),
    "INC-010": ("checkout", "13:30", "14:01", "14:03", "14:24"),
}


@pytest.mark.parametrize("name", SHOWN)
def test_the_terminal_shows_what_the_catalog_says(name, capsys):
    assert main([name], SETTINGS) == 0
    if name in FROM_TO:
        service, *minutes = FROM_TO[name]
        for start, end in (minutes[:2], minutes[2:]):
            assert main([name, "read_number", service, "errors", "--from", start, "--to", end], SETTINGS) == 0
    shown = capsys.readouterr().out
    for words in SHOWN[name]:
        assert words in shown, words
    assert "@" not in shown


@pytest.mark.parametrize("question, reason", [
    (["INC-010", "group_logs", "checkout", "--records", "INC-007"], "only read the records of INC-010"),
    (["INC-010", "search_logs", "checkout", "--from", "2026-10-12 00:00"], "outside this incident"),
    (["INC-010", "search_logs", "payment-worker"], "isn't known"),
    (["INC-010", "read_change", "e190c81"], "isn't part of"),
    (["INC-010", "search_logs", "checkout", "--from", "yesterday"], "HH:MM"),
    (["INC-999"], "no records"),
    (["../INC-007"], "INC-010"),
])
def test_a_clear_no_in_the_terminal(question, reason, capsys):
    assert main(question, SETTINGS) == 1
    shown = capsys.readouterr().out
    assert shown.startswith("No. ") and reason in shown


def test_every_tool_can_be_asked_alone(capsys):
    for question in (["search_logs", "checkout", "--words", "database connection", "--level", "error"], ["group_logs", "checkout"],
                     ["find_gaps", "checkout"], ["list_changes"], ["read_change", "c6611ad"], ["can_reach", "c6611ad"]):
        assert main(["INC-010", *question], SETTINGS) == 0
        assert capsys.readouterr().out
