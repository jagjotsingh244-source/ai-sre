"""The addresses for the yeses: one click is one yes, and the passcode alone isn't enough."""

import json

import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.lab.words import in_words
from tests.conftest import PASSCODE
from tests.step10.test_lab import Room, _try
from tests.step11.practice import WORDS, a_case, fix_for, running_shop, tried


@pytest.fixture
def page(settings, monkeypatch):
    with running_shop(settings, monkeypatch) as (keeper, settings):
        app = create_app(settings.model_copy(update={"look_at_shop_every": 600}), work=lambda case, store: "cause found")
        with TestClient(app, base_url="https://testserver") as page:
            page.fix = fix_for(settings.practice_shop, keeper.version)
            page.number = a_case(app.state.store, page.fix)
            page.keeper = keeper
            yield page


def _yes(page, which=1, **more):
    return page.post(f"/api/cases/{page.number}/yes", json={"yes": which, "code": WORDS, "fingerprint": page.fix.fingerprint, "version": page.fix.for_version} | more)


def test_one_click_is_one_yes(page):
    assert _yes(page).status_code == 401  # the approval code alone isn't enough either
    page.post("/api/passcode", content=PASSCODE)
    assert _yes(page, code=PASSCODE).status_code == 403
    assert [_yes(page, both).status_code for both in ([1, 2], 3, "12")] == [422] * 3
    first, second = _yes(page), _yes(page, 2)
    assert first.status_code == 200 and second.status_code == 409 and "60 seconds" in second.json()["detail"]
    said = page.get(f"/api/cases/{page.number}/approval").json()
    assert said["ask"] == 2 and 0 < said["wait"] <= 60 and WORDS not in json.dumps(said)
    assert page.get(f"/api/cases/{page.number}").json()["approval"]["stage"] == "second"
    assert page.keeper.version == page.fix.for_version


def test_a_no_needs_the_passcode(page):
    ask = lambda: page.post(f"/api/cases/{page.number}/no", json={"fingerprint": page.fix.fingerprint})
    assert ask().status_code == 401
    page.post("/api/passcode", content=PASSCODE)
    assert ask().status_code == 200 and ask().status_code == 409
    assert page.get(f"/api/cases/{page.number}/approval").json()["stage"] == "no"


def test_what_isnt_a_yes_is_refused(page):
    page.post("/api/passcode", content=PASSCODE)
    for sent in (b"", b"[]", b"{" * 5000, b'{"yes": 1}'):
        assert page.post(f"/api/cases/{page.number}/yes", content=sent).status_code == 422
    assert page.post("/api/cases/INC-010/yes", json={}).status_code == 404  # a saved case can't be repaired


def test_a_fix_that_takes_back_two_changes_shows_both_with_their_reasons():
    fails = lambda work, files: files != work.files_of("56e4d7f3")
    fix = _try("INC-007", "cd8df66", Room("INC-007", fails, ["GET /cart/1 500 3ms: TypeError: unsupported operand type(s) for *: 'int' and 'NoneType'"]))
    back = in_words(fix)["fix"]["goes_back"]
    assert len(back) == 2 and all("for a reason" in one for one in back)


def test_a_no_sends_the_case_back_to_the_lab(settings, store):
    """The lab tries again without the fix that was refused. If nothing else helps, it says who to call."""
    from aisre.lab.lab import find_fix
    from tests.step2.practice import SETTINGS
    from tests.step3.practice import receipts
    room = Room("INC-007", lambda work, files: False, ["GET /cart/1 500 3ms: TypeError: unsupported operand type(s) for *: 'int' and 'NoneType'"])
    ask = lambda *refused: find_fix(receipts("INC-007"), "cd8df66", SETTINGS.shop_folder, "the shop", SETTINGS, room, refused=frozenset(refused))
    first = ask().fix
    second = ask(first.result)
    assert first.kind == "undo one change" and second.fix.kind == "go back" and "You said no" in second.not_offered[-1].why
    none = ask(first.result, second.fix.result)
    assert none.fix is None and none.call
    assert tried(None).fix is None
