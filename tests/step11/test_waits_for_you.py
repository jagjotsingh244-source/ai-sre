"""The whole way through the app, also over a restart between the two yeses."""

import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.shop.failures import GOOD
from tests.conftest import PASSCODE
from tests.step10.test_running_shop import _wait
from tests.step11.practice import WORDS, a_case, changes, fix_for, running_shop


@pytest.fixture
def broken(settings, monkeypatch):
    with running_shop(settings, monkeypatch) as (keeper, there):
        yield keeper, there.model_copy(update={"seconds_between_yeses": 1})


def _app(settings):
    page = TestClient(create_app(settings, work=lambda case, store: "cause found"), base_url="https://testserver")
    return page


def _yes(page, number, which, fix):
    return page.post(f"/api/cases/{number}/yes", json={"yes": which, "code": WORDS, "fingerprint": fix.fingerprint, "version": fix.for_version}).status_code


def test_restarted_between_the_two_yeses_the_first_one_still_counts(broken):
    keeper, settings = broken
    fix = fix_for(settings.practice_shop, keeper.version)
    with _app(settings) as page:
        page.post("/api/passcode", content=PASSCODE)
        number = a_case(page.app.state.store, fix)
        assert _yes(page, number, 1, fix) == 200
    with _app(settings) as page:  # a new process knows it from the database
        page.post("/api/passcode", content=PASSCODE)
        _wait(lambda: page.get(f"/api/cases/{number}/approval").json()["wait"] == 0)
        assert page.get(f"/api/cases/{number}/approval").json()["ask"] == 2 and keeper.version == fix.for_version
        assert _yes(page, number, 2, fix) == 200
        _wait(lambda: page.get(f"/api/cases/{number}/approval").json()["stage"] == "done")
        assert page.get("/api/shop").json()["version"] == GOOD and len(changes(keeper)) == 2
        assert _yes(page, number, 1, fix) == 409


def test_restarted_after_the_second_yes_it_goes_on(broken, monkeypatch):
    from aisre.dispatcher.dispatcher import Dispatcher
    keeper, settings = broken
    fix = fix_for(settings.practice_shop, keeper.version)
    with monkeypatch.context() as still:
        still.setattr(Dispatcher, "start", lambda self: None)  # it goes down before anybody acts
        with _app(settings) as page:
            page.post("/api/passcode", content=PASSCODE)
            number = a_case(page.app.state.store, fix)
            assert _yes(page, number, 1, fix) == 200
            _wait(lambda: _yes(page, number, 2, fix) == 200)
            assert page.get(f"/api/cases/{number}/approval").json()["stage"] == "sent"
    assert keeper.version == fix.for_version
    with _app(settings) as page:
        _wait(lambda: page.get(f"/api/cases/{number}/approval").json()["stage"] == "done")
    assert keeper.version == GOOD


def test_online_theres_no_dispatcher_and_no_yes(settings):
    with _app(settings.model_copy(update={"practice_shop": None})) as page:
        page.post("/api/passcode", content=PASSCODE)
        from tests.step11.practice import a_fix
        fix = a_fix()
        number = a_case(page.app.state.store, fix)
        assert _yes(page, number, 1, fix) == 409
        assert "owner's Mac" in page.get(f"/api/cases/{number}/approval").json()["says"][0]
