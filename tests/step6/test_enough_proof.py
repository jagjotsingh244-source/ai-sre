"""The four rules for "can't tell", in numbers. And how sure each cause is, from counted receipts."""

import pytest

from aisre.check.enough_proof import missing_proof
from aisre.check.how_sure import how_sure, link_only_in_code
from aisre.check.to_blame import Cleared
from aisre.foundation.forms import NextTo
from aisre.judge.weigh import Verdict
from tests.step5.practice import idea, run, said
from tests.step6.practice import LOOKED_AT_THE_DATABASE, NOTHING_PICKED, answer, desk
from tests.step6.test_same_number import receipt

LOGS, NUMBERS, VERSIONS, CODE = (receipt(n, tool=tool, file=file, value="something") for n, tool, file in (
    (1, "group_logs", "logs.jsonl"), (2, "read_number", "metrics.csv"), (3, "list_changes", "deploys.jsonl"), (4, "read_change", "shop c6611ad5")))
REACH, GAPS = receipt(5, tool="can_reach", file="shop c6611ad5", value="can reach"), receipt(6, tool="find_gaps", file="logs.jsonl, metrics.csv", value="1 of 20")
SAME_KIND, NOTHING = receipt(7, tool="search_logs", file="logs.jsonl", value="4 lines"), receipt(8, tool="search_logs", file="logs.jsonl", value="0 lines")
ALL = {one.number: one for one in (LOGS, NUMBERS, VERSIONS, CODE, REACH, GAPS, SAME_KIND, NOTHING)}


class NothingUnseen:
    @staticmethod
    def unseen():
        return 0, 20, ""


def missing(*causes, side=(), here=NothingUnseen, **more):
    return missing_proof(here, Verdict.model_validate(answer(*causes, **more)), ALL, list(side), True)


# Rule 1: 2 receipts from 2 kinds of records

@pytest.mark.parametrize("numbers", [[1, 2], [1, 3], [2, 3], [1, 4], [1, 2, 3, 4]])
def test_two_from_two(numbers):
    assert missing(idea(receipts_for=numbers)) == []


@pytest.mark.parametrize("numbers, why", [
    ([1], "Only 1 receipt from logs"), ([1, 1], "Only 1 receipt"), ([1, 7], "Only 2 receipts from logs"), ([1, 5], "Only 1 receipt"),
    ([1, 6], "Only 1 receipt"), ([2, 8], "Only 1 receipt from numbers"), ([3, 4], "one has to be a log or a number"), ([5, 6], "No receipt that counts"),
])
def test_too_few_or_all_of_one_kind(numbers, why):
    assert why in missing(idea(receipts_for=numbers))[0]


# Rule 2: more than half of the bad minutes

@pytest.mark.parametrize("gone, enough", [(0, True), (10, True), (11, False), (20, False)])
def test_half_of_the_bad_minutes(gone, enough):
    class Unseen:
        @staticmethod
        def unseen():
            return gone, 20, "14:00 to 14:10"
    found = missing(idea(receipts_for=[1, 2]), here=Unseen)
    assert (found == []) == enough and (enough or (f"{gone} of the 20 bad minutes" in found[0] and "see R6" in found[0]))


@pytest.mark.parametrize("name, unseen", [("INC-003", (17, 17, "2026-09-23 03:12 to 03:40")), ("INC-008", (0, 4, "")), ("INC-010", (0, 22, "")), ("INC-013", (0, 17, ""))])
def test_the_bad_minutes_of_real_records(name, unseen):
    assert desk(name).unseen() == unseen


# Rule 3: a tie

def test_a_tie(store, settings):
    assert missing(idea(receipts_for=[1, 2]), idea("Another one", receipts_for=[1, 3]), tie=True)[0] == "Two causes are equally likely"
    tie = answer(idea(receipts_for=[3, 4]), idea("The database is too busy", change=None, receipts_for=[2, 3]), tie=True)
    ai = run(store, settings, tie, rounds=NOTHING_PICKED)
    assert store.case(1).state == "can't tell" and {one.certainty for one in store.causes(1)} == {"not enough proof"}
    assert len([one for one in ai.questions if "You are the judge" in one.instructions]) == 1  # that's an honest answer, not a mistake


# Rule 4: something against it that nothing explains

def test_what_speaks_against_it_needs_an_explanation_with_a_receipt_of_its_own():
    doubted = idea(receipts_for=[1, 2, 3], receipts_against=[4])
    assert missing(doubted) == ["R4 speaks against it, and nothing explains why"]
    assert missing(doubted | {"explained": [said("It only looks like that.", 4)]}) and missing(doubted | {"explained": [said("Just because.", 99)]})
    assert missing(doubted | {"explained": [said("That page wasn't open yet.", 7)]})  # it doesn't say what it explains
    assert missing(doubted | {"explained": [said("That page wasn't open yet.", 7) | {"explains": 4}]}) == []


def test_an_answer_that_blames_no_change_must_say_why_it_is_not_the_one_that_could():
    could = NextTo(change="9667caa3" + "0" * 32, author="A", what="b", touched="c", errors="d", way="can reach", receipts=[5])
    nobody = idea("The card company is down", change=None, receipts_for=[1, 2])
    assert "Change 9667caa3 can reach what fails" in missing(nobody, side=[could])[0]
    assert missing(nobody, side=[could.model_copy(update={"way": "no path"})]) == []
    assert missing(nobody, idea("The new version", change="9667caa", receipts_for=[], receipts_against=[2]), side=[could]) == []
    assert missing(nobody, side=[could], not_the_cause=[said("Change 9667caa3 only touched a comment.", 4)]) == []


def test_inc_002_the_card_company_is_not_blamed_while_a_change_could_have_done_it(store, settings):
    bad = answer(idea("The card company is down", change=None, family="dependency down", receipts_for=[2, 3]), action="wait for the vendor", vendor="CardProc")
    run(store, settings, bad, bad, name="INC-002", rounds=NOTHING_PICKED)
    assert store.case(1).state == "can't tell" and "9667caa3" in str(store.reports(1)[0].missing) and store.reports(1)[0].first_action.kind == "call someone"


# How sure is it?

def sure(cause, gone=None, first=True, problem=None):
    return how_sure(Verdict.model_validate(answer(cause)).causes[0], ALL, gone, first, problem)


def test_proven_says_how_many_receipts_speak_for_it():
    assert sure(idea(receipts_for=[1, 2, 5])) == ("proven", "2 receipts from 2 kinds of records speak for it: logs, numbers")


def test_only_the_first_cause_can_be_proven():
    assert sure(idea(receipts_for=[1, 2]), first=False) == ("not enough proof", "Another cause fits the receipts better")


@pytest.mark.parametrize("cause, gone, how", [
    (idea(receipts_for=[1, 2, 3]), Cleared("No path"), "ruled out"),
    (idea(receipts_for=[1], receipts_against=[2]), None, "ruled out"), (idea(receipts_for=[], receipts_against=[2]), None, "ruled out"),
    (idea(receipts_for=[2], receipts_against=[2]), None, "not enough proof"), (idea(receipts_for=[1, 3], receipts_against=[2]), None, "not enough proof"),
    (idea(receipts_for=[], receipts_against=[]), None, "not enough proof"),
])
def test_ruled_out_or_not_enough(cause, gone, how):
    assert sure(cause, gone, first=False)[0] == how


def test_the_ai_is_never_asked_how_sure_it_is():
    assert not any(word in str(Verdict.model_json_schema()).lower() for word in ("certain", "confiden", "how sure", "proven"))


# A link that only the code shows

@pytest.mark.parametrize("name, change, link", [
    ("INC-007", "cd8df66", "cart.cart_totals"), ("INC-013", "90854f3", "checkout.place_order"),
    ("INC-001", "3d6a355", None), ("INC-002", "9667caa", None), ("INC-005", "3a86831", None), ("INC-010", "c6611ad", None),
])
def test_code_names_the_link_that_no_error_line_shows(name, change, link):
    here = desk(name)
    reach = here.measure("Can it?", "can_reach", change=here.shop.version(change))
    found = link_only_in_code(here, Verdict.model_validate(answer(idea(change=change))).causes[0], reach)
    assert (link in found and "see R1" in found) if link else found is None


def test_inc_007_is_proven_and_the_report_names_the_link(store, settings):
    right = idea("The coupon change crashes on some coupons", change="cd8df66", family="code regression", receipts_for=[3, 4])
    run(store, settings, answer(right, action="undo one change"), name="INC-007", rounds=NOTHING_PICKED)
    run_again = answer(right | {"link_only_in_code": "No log line names the coupon"}, action="undo one change")
    assert store.case(1).state == "cause found" and store.causes(1)[0].certainty == "proven" and "Only" not in store.causes(1)[0].why
    assert "No error line names cart.cart_totals" in store.causes(1)[0].link_only_in_code
    store.set_state(1, "stopped")
    run(store, settings, run_again, name="INC-007", rounds=[])
    assert store.causes(1)[-1].link_only_in_code == "No log line names the coupon" and store.causes(1)[-1].certainty == "proven"


def test_the_busy_database_is_ruled_out_next_to_the_real_cause(store, settings):
    run(store, settings, answer(idea(receipts_for=[3, 4]), idea("The database is too busy", family="degradation", change=None, receipts_for=[3], receipts_against=[6])),
        rounds=LOOKED_AT_THE_DATABASE)
    assert [one.certainty for one in store.causes(1)] == ["proven", "ruled out"] and "R6 speaks against it" in store.causes(1)[1].why
