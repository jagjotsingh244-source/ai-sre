"""Two yeses for one exact fix, each with its own code, and what makes them void."""

import psycopg
import pytest

from aisre.approvals.approvals import WrongCode
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings, SettingsProblem, load_settings
from tests.step11 import practice
from tests.step11.practice import BAD, WORDS, a_case, a_fix, desk, say, tried, two_yeses


@pytest.fixture
def ready(store, settings, clock):
    fix = a_fix()
    return desk(store, settings, clock), a_case(store, fix), fix


def _whats(store, number):
    return [one.what for one in store.decisions(number)]


def test_a_yes_stores_who_when_what_for_what_and_until_when(ready, store, clock):
    approvals, number, fix = ready
    two_yeses(approvals, number, fix, clock)
    first, second = store.decisions(number)
    assert (first.what, second.what) == ("first yes", "second yes") and first.who == second.who == "The owner"
    assert first.fingerprint == second.fingerprint == fix.fingerprint and first.fix == second.fix
    assert first.target == fix.shop and second.version == fix.for_version
    assert (first.until - first.at).total_seconds() == 30 * 60 and (second.at - first.at).total_seconds() == 60


@pytest.mark.parametrize("which", [1, 2])
@pytest.mark.parametrize("code", ["", "a-long-test-passcode", WORDS + "x", "ü"])
def test_every_yes_needs_the_approval_code(ready, store, clock, which, code):
    approvals, number, fix = ready
    if which == 2:
        say(approvals, number, 1, fix)
        clock.later(seconds=61)
    with pytest.raises(WrongCode):
        say(approvals, number, which, fix, code=code)
    assert len(store.decisions(number)) == which - 1


def test_the_second_yes_comes_60_seconds_later(ready, store, clock):
    approvals, number, fix = ready
    with pytest.raises(Refused, match="first yes"):
        say(approvals, number, 2, fix)
    say(approvals, number, 1, fix)
    for wait in (0, 59):
        clock.later(seconds=wait)
        with pytest.raises(Refused, match="60 seconds"):
            say(approvals, number, 2, fix)
    clock.later(seconds=1)
    say(approvals, number, 2, fix)


def test_after_31_minutes_neither_counts(ready, store, clock):
    approvals, number, fix = ready
    two_yeses(approvals, number, fix, clock)
    assert approvals.standing(number).second
    clock.later(minutes=30)
    standing = approvals.standing(number)
    assert standing.first is None and standing.second is None and "ran out" in standing.why
    say(approvals, number, 1, fix)  # and then it starts again from the beginning
    assert approvals.standing(number).first and approvals.standing(number).second is None


def test_an_old_first_yes_opens_no_second_one(ready, clock):
    approvals, number, fix = ready
    say(approvals, number, 1, fix)
    clock.later(minutes=31)
    with pytest.raises(Refused, match="ran out"):
        say(approvals, number, 2, fix)


def test_one_changed_letter_cancels_both(ready, store, clock):
    """Approvals fits with the fix lab: a yes belongs to the fingerprint that the lab made."""
    approvals, number, fix = ready
    two_yeses(approvals, number, fix, clock)
    changed = a_fix(diff=fix.diff.replace("3000", "2000"))
    store.add_fix(number, tried(changed))
    standing = approvals.standing(number)
    assert standing.first is None and standing.second is None
    with pytest.raises(Refused, match="changed"):  # a page that still shows the old one
        say(approvals, number, 1, fix)
    said = approvals.status(number)
    assert said["stage"] == "first" and "The fix changed" in said["title"] and [one["counts"] for one in said["signed"]] == [False, False]


def test_the_same_fix_tried_again_needs_new_yeses_too(ready, store, clock):
    approvals, number, fix = ready
    two_yeses(approvals, number, fix, clock)
    store.add_fix(number, tried(fix))
    assert approvals.standing(number).first is None


def test_after_a_no_nothing_can_be_sent(ready, store, clock):
    approvals, number, fix = ready
    two_yeses(approvals, number, fix, clock)
    approvals.no(number, fix.fingerprint)
    assert approvals.standing(number).first is None and _whats(store, number)[-1] == "no"
    for which in (1, 2):
        with pytest.raises(Refused, match="said no"):
            say(approvals, number, which, fix)
    assert [case.number for case in store.without_a_fix()] == [number]  # the case is back in the lab


def test_another_version_in_the_shop_means_no_yes(store, settings, clock):
    fix, runs = a_fix(), [BAD]
    approvals, number = desk(store, settings, clock, runs), a_case(store, fix)
    say(approvals, number, 1, fix)
    clock.later(seconds=61)
    runs[0] = "b" * 40
    with pytest.raises(Refused, match="runs version bbbbbbbb"):
        say(approvals, number, 2, fix)
    with pytest.raises(Refused, match="runs version bbbbbbbb"):
        say(approvals, number, 1, fix)
    said = approvals.status(number)
    assert said["stage"] == "void" and "bbbbbbbb" in said["title"]


def test_the_version_you_saw_is_the_version_that_counts(ready, clock):
    approvals, number, fix = ready
    say(approvals, number, 1, fix)
    clock.later(seconds=61)
    with pytest.raises(Refused, match="last look"):
        say(approvals, number, 2, fix, version="c" * 40)


def test_without_an_answer_from_the_shop_theres_no_yes(store, settings, clock):
    fix = a_fix()
    approvals, number = desk(store, settings, clock, [None]), a_case(store, fix)
    with pytest.raises(Refused, match="off"):
        say(approvals, number, 1, fix)


@pytest.mark.parametrize("fix", [a_fix(before=0), a_fix(after=1), a_fix().model_copy(update={"after": practice.tested(0).model_copy(update={"tests_passed": False})})])
def test_an_untested_fix_gets_no_yes(store, settings, clock, fix):
    approvals, number = desk(store, settings, clock), a_case(store, fix)
    with pytest.raises(Refused, match="copy"):
        say(approvals, number, 1, fix)
    assert approvals.status(number)["ask"] is None


@pytest.mark.parametrize("change, why", [({"approval_code": None}, "APPROVAL_CODE"), ({"practice_shop": None}, "owner's Mac")])
def test_without_a_code_or_a_shop_nobody_can_say_yes(store, settings, clock, change, why):
    fix = a_fix()
    approvals, number = desk(store, settings.model_copy(update=change), clock), a_case(store, fix)
    with pytest.raises(Refused, match=why):
        say(approvals, number, 1, fix, code="")
    said = approvals.status(number)
    assert said["ask"] is None and why in " ".join(said["says"])


def test_a_fix_for_another_shop_gets_no_yes(store, settings, clock):
    fix = a_fix(shop="our practice shop, another-one")
    approvals, number = desk(store, settings, clock), a_case(store, fix)
    with pytest.raises(Refused, match="another shop"):
        say(approvals, number, 1, fix)


def test_a_yes_can_only_be_added(ready, store, clock, settings):
    approvals, number, fix = ready
    say(approvals, number, 1, fix)
    with psycopg.connect(settings.database_url.get_secret_value()) as db, pytest.raises(psycopg.errors.RaiseException):
        db.execute("update papers set form = '{}' where kind = 'decision'")


def test_the_code_isnt_the_passcode_and_stays_hidden(monkeypatch, settings):
    for name, value in (("PASSCODE", "a-long-test-passcode"), ("DATABASE_URL", "x"), ("APPROVAL_CODE", "a-long-test-passcode")):
        monkeypatch.setenv(name, value)
    with pytest.raises(SettingsProblem) as problem:
        load_settings(None)
    assert "APPROVAL_CODE" in str(problem.value) and "a-long-test" not in str(problem.value)
    monkeypatch.setenv("APPROVAL_CODE", "")  # not filled in yet
    assert load_settings(None).approval_code is None
    assert WORDS not in repr(settings)
    assert isinstance(settings, Settings)


# What the page and the terminal say

def test_before_the_first_yes_you_see_the_cause_and_the_warnings(ready, store):
    """Approvals fits with the report: whoever says yes has seen what the report warns about."""
    approvals, number, fix = ready
    said = approvals.status(number)
    assert said["stage"] == "first" and said["ask"] == 1
    assert said["cause"] == store.causes(number)[0].sentence
    assert said["warnings"] == store.reports(number)[-1].warnings


def test_the_last_look_says_what_changes_whats_live_and_how_to_undo_it(ready, clock):
    approvals, number, fix = ready
    assert approvals.status(number)["look"] is None
    say(approvals, number, 1, fix)
    said = approvals.status(number)
    assert said["ask"] == 2 and said["wait"] == 60 and said["version"] == fix.for_version
    look = " ".join(said["look"])
    assert "runs version 22a6ea78" in look and "926948bf" in look and "again. That's a new fix" in look
    clock.later(seconds=61)
    assert approvals.status(number)["wait"] == 0
