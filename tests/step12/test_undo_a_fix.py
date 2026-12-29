"""Undoing a fix is a new fix: its own number, its own fingerprint, and two new yeses."""

import pytest
from fastapi.testclient import TestClient

from aisre.dispatcher.dispatcher import Dispatcher
from aisre.foundation.app import create_app
from aisre.foundation.forms import Recovery
from aisre.foundation.refused import Refused
from aisre.lab.undoing import undo
from aisre.lab.words import in_words
from aisre.shop.failures import GOOD
from aisre.shop.folder import known_version
from tests.conftest import PASSCODE
from tests.step11.practice import a_case, changes, desk, fix_for, running_shop, say, tried, two_yeses


@pytest.fixture
def broken(settings, monkeypatch):
    with running_shop(settings, monkeypatch) as (keeper, there):
        yield keeper, there


def answered(store, number, clock, answer="not fixed"):
    done = store.decisions(number)[-1]
    store.add_recovery(number, Recovery(fix=done.fix, since=done.at, version=done.version, normal_ms=400, minutes=[], good=0, answer=answer, why="A test says so", at=clock()))


@pytest.fixture(params=["go back", "undo one change"])
def fixed(broken, store, clock, request):
    """A fix that was carried out, and the way it was made."""
    keeper, settings = broken
    bad = keeper.version
    fix = fix_for(settings.practice_shop, bad, kind=request.param, target=GOOD if request.param == "go back" else bad)
    number = a_case(store, fix)
    runs = [bad]
    approvals, dispatcher = desk(store, settings, clock, runs), Dispatcher(store, settings, clock)
    two_yeses(approvals, number, fix, clock)
    dispatcher.look_once()
    runs[0] = keeper.version
    assert keeper.version != bad and store.decisions(number)[-1].what == "done"
    return keeper, settings, number, fix, bad, approvals, dispatcher, runs


def test_the_old_yeses_dont_count_for_it(fixed, store, clock):
    keeper, settings, number, fix, bad, approvals, dispatcher, runs = fixed
    answered(store, number, clock)
    undo(store, settings, number)
    new = store.fix(number).fix
    assert new.kind == "undo the fix" and new.fingerprint != fix.fingerprint and new.target == bad and new.for_version == keeper.version
    assert (new.before, new.after) == (fix.after, fix.before)  # what the copy already showed, the other way round
    said = approvals.status(number)
    assert said["ask"] == 1 and not any(one["counts"] for one in said["signed"])
    now = keeper.version
    dispatcher.look_once()
    dispatcher.carry_out(number)
    assert keeper.version == now and len(changes(keeper)) == 2  # nothing happens by itself


def test_after_two_new_yeses_the_version_from_before_is_back(fixed, store, clock):
    keeper, settings, number, fix, bad, approvals, dispatcher, runs = fixed
    answered(store, number, clock)
    undo(store, settings, number)
    new = store.fix(number).fix
    two_yeses(approvals, number, new, clock)
    dispatcher.look_once()
    assert store.decisions(number)[-1].what == "done", store.decisions(number)[-1]
    assert keeper.version == bad == known_version(keeper.shop) and len(changes(keeper)) == 3
    numbers = [one.fix for one in store.decisions(number)]
    assert numbers[0] != numbers[-1] and len(set(numbers)) == 2


def test_only_a_change_that_was_made_and_judged_can_be_undone(broken, store, clock):
    keeper, settings = broken
    fix = fix_for(settings.practice_shop, keeper.version)
    number = a_case(store, fix)
    with pytest.raises(Refused, match="No change was made"):
        undo(store, settings, number)
    two_yeses(desk(store, settings, clock, keeper.version), number, fix, clock)
    Dispatcher(store, settings, clock).look_once()
    with pytest.raises(Refused, match="still being counted"):
        undo(store, settings, number)
    answered(store, number, clock)
    undo(store, settings, number)
    with pytest.raises(Refused, match="already"):  # two clicks make one
        undo(store, settings, number)
    assert len(store.fixes(number)) == 2


def test_a_made_up_undo_gets_no_yes_and_is_never_carried_out(broken, store, clock, monkeypatch):
    """The word "undo" alone opens nothing: there has to be a change that was made with two yeses."""
    keeper, settings = broken
    fix = fix_for(settings.practice_shop, keeper.version, kind="go back")
    made_up = fix.model_copy(update={"kind": "undo the fix", "undoes": "1-1-aaaaaaaa", "before": fix.after, "after": fix.before})
    number = a_case(store, made_up)
    approvals = desk(store, settings, clock, keeper.version)
    with pytest.raises(Refused, match="No change with this number"):
        say(approvals, number, 1, made_up)
    monkeypatch.setattr(approvals, "_possible", lambda *_: None)
    two_yeses(approvals, number, made_up, clock)
    Dispatcher(store, settings, clock).look_once()
    assert store.decisions(number)[-1].what == "refused" and len(changes(keeper)) == 1


def test_a_no_to_the_undo_leaves_the_fix_and_the_lab_alone(fixed, store, clock):
    keeper, settings, number, fix, bad, approvals, dispatcher, runs = fixed
    answered(store, number, clock)
    undo(store, settings, number)
    approvals.no(number, store.fix(number).fix.fingerprint)
    assert store.without_a_fix() == [] and "stays" in " ".join(approvals.status(number)["says"])
    undo(store, settings, number)  # and it can be asked for again
    assert len(store.fixes(number)) == 3 and approvals.status(number)["ask"] == 1


def test_it_says_what_undoing_means(fixed, store, clock):
    keeper, settings, number, fix, bad, *_ = fixed
    answered(store, number, clock)
    undo(store, settings, number)
    said = in_words(store.fix(number))["fix"]
    assert said["title"].startswith("Undo the fix") and bad[:8] in said["title"]
    assert "comes back" in " ".join(said["goes_back"]) and said["before"][0] == "0 of 60 failed" and said["after"][0] == "34 of 60 failed"


def test_on_the_page_it_needs_the_passcode(fixed, store, clock):
    keeper, settings, number, *_ = fixed
    answered(store, number, clock)
    with TestClient(create_app(settings.model_copy(update={"look_at_shop_every": 600}), work=lambda case, store: "cause found"), base_url="https://testserver") as page:
        assert page.post(f"/api/cases/{number}/undo").status_code == 401
        page.post("/api/passcode", content=PASSCODE)
        assert page.get(f"/api/cases/{number}").json()["recovery"]["title"] == "Not fixed"
        assert page.post(f"/api/cases/{number}/undo").status_code == 200
        assert page.post(f"/api/cases/{number}/undo").status_code == 409
        assert page.post("/api/cases/INC-010/undo").status_code == 404
        body = page.get(f"/api/cases/{number}").json()
        assert body["approval"]["ask"] == 1 and body["fix"]["fix"]["title"].startswith("Undo the fix")
        assert page.get(f"/api/cases/{number}/recovery").json()["title"] == "Not fixed"


assert tried
