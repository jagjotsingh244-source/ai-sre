"""The lab with a made-up room: what counts as a fix, in which order, and what's never offered. The real room has its own tests."""

import json
from pathlib import Path

import pytest

from aisre.foundation.forms import Tested
from aisre.foundation.refused import Refused
from aisre.lab.fingerprint import fingerprint
from aisre.lab.ideas import ideas
from aisre.lab.lab import find_fix, signs
from aisre.lab.room import DockerOff
from aisre.lab.undo import Workshop
from aisre.lab.words import exact_change, in_words
from tests.step2.practice import SETTINGS, frozen
from tests.step3.practice import receipts

CARD = "card processor request timed out after 300 ms (attempt 2/2)"


class Room:
    """Fails for the files it's told, and for all others nobody does."""

    def __init__(self, name, bad, errors=(CARD,), only_in_a_rush=False, tests=True):
        self.live, self.bad, self.errors, self.only_in_a_rush, self.tests, self.asked = frozen(name).live_version, bad, list(errors), only_in_a_rush, tests, []

    def __call__(self, work, files, settings, rush):
        self.asked.append((files, rush))
        fails = files == work.files_of(self.live) or self.bad(work, files)
        many = settings.lab_rush_customers if rush else settings.lab_customers
        return {"tests": {"ran": 52, "passed": self.tests}, "customers": many, "failed": [self.errors] * 34 if fails and (rush or not self.only_in_a_rush) else []}


def _never(work, files):
    return False


def _try(name, blamed, room):
    return find_fix(receipts(name), blamed, SETTINGS.shop_folder, "the shop", SETTINGS, room)


def test_going_back_comes_first_if_the_guilty_change_came_alone():
    tried = _try("INC-002", "9667caa", Room("INC-002", _never))
    assert (tried.fix.kind, tried.fix.target[:8], tried.fix.before.failed, tried.fix.after.failed) == ("go back", "926948bf", 34, 0)
    assert tried.not_offered == [] and "two new yeses" in tried.fix.how_to_undo
    assert tried.fix.goes_back[0].why.startswith("payment: cut CardProc timeout")


def test_with_good_changes_on_top_only_the_guilty_one_is_undone():
    tried = _try("INC-013", "90854f3", Room("INC-013", _never, ["charged a wrong amount"]))
    assert (tried.fix.kind, tried.fix.target[:8]) == ("undo one change", "90854f39")
    assert "Black Friday" not in tried.fix.diff and len(tried.fix.goes_back) == 1


def test_if_undoing_isnt_enough_the_whole_version_goes_back():
    fails = lambda work, files: files != work.files_of("56e4d7f3")
    tried = _try("INC-007", "cd8df66", Room("INC-007", fails, ["GET /cart/1 500 3ms: TypeError: unsupported operand type(s) for *: 'int' and 'NoneType'"]))
    assert tried.fix.kind == "go back" and {one.change[:7] for one in tried.fix.goes_back} == {"cd8df66", "1b1b994"}
    assert "34 of 60 customers still failed" in tried.not_offered[0].why and "isn't the cause" in tried.not_offered[0].why


def test_a_failure_that_needs_a_rush_gets_one():
    room = Room("INC-010", _never, ["timed out waiting for a database connection (pool=checkout size=5 waited=8000ms)"], only_in_a_rush=True)
    tried = _try("INC-010", "c6611ad", room)
    assert tried.fix.rush and tried.fix.after.customers == 300 and [rush for _, rush in room.asked] == [False, True, True]


@pytest.mark.parametrize("room, why", [
    (dict(errors=["KeyError: 'something else'"]), "another error than the shop"),
    (dict(tests=False), "own tests don't pass"),
])
def test_whats_never_offered(room, why):
    tried = _try("INC-002", "9667caa", Room("INC-002", _never, **room))
    assert tried.fix is None and why in tried.not_offered[-1].why
    assert "Wei Chen" in tried.call[0]  # then somebody has to be called: whoever owns the settings


def test_docker_off_is_not_a_no():
    def off(*_):
        raise DockerOff("Docker is off")
    with pytest.raises(DockerOff):
        _try("INC-002", "9667caa", off)


def test_a_room_that_breaks_down_offers_nothing():
    calls = []

    def room(work, files, settings, rush):
        calls.append(files)
        if len(calls) > 1:
            raise Refused("The copy wasn't done after 180 seconds")
        return Room("INC-002", _never)(work, files, settings, rush)
    tried = _try("INC-002", "9667caa", room)
    assert tried.fix is None and "180 seconds" in tried.not_offered[0].why


@pytest.mark.parametrize("name", ["INC-001", "INC-002", "INC-005", "INC-007", "INC-010", "INC-013"])
def test_every_incident_with_a_guilty_change_shows_how_it_failed(name):
    assert signs(receipts(name))


SAME = dict(kind="go back", diff="-timeout = 300\n+timeout = 3000\n", for_version="9667caa", shop="our practice shop",
            before=Tested(failed=34, customers=60, errors=["timed out"], tests=52, tests_passed=True, seconds=6), after=Tested(failed=0, customers=60, errors=[], tests=52, tests_passed=True, seconds=6))


@pytest.mark.parametrize("change", [
    dict(kind="undo one change"), dict(diff="-timeout = 300\n+timeout = 2000\n"), dict(diff="-timeout = 300\n+timeout = 3000"), dict(for_version="9667cab"), dict(shop="another shop"),
    dict(before=SAME["before"].model_copy(update={"failed": 33})), dict(after=SAME["after"].model_copy(update={"tests": 51})),
])
def test_one_changed_letter_gives_a_new_fingerprint(change):
    assert fingerprint(**SAME) != fingerprint(**SAME | change)


def test_the_same_fix_has_the_same_fingerprint():
    slower = SAME["after"].model_copy(update={"seconds": 9})  # how long the test took isn't part of the fix
    code = fingerprint(**SAME)
    assert code == fingerprint(**SAME | {"after": slower}) and len(code) == 64
    one, two = (_try("INC-002", "9667caa", Room("INC-002", _never)).fix for _ in range(2))
    assert one.fingerprint == two.fingerprint


def test_the_page_shows_every_changed_line(tmp_path):
    live = frozen("INC-013").live_version
    work = Workshop(SETTINGS.shop_folder, tmp_path / "own")
    diff = work.diff(live, work.undo(live, "90854f3"))
    shown = exact_change(diff)
    assert sum(line["kind"] != "file" for line in shown) == sum(line[:1] in ("+", "-") and line[:4] not in ("+++ ", "--- ") for line in diff.splitlines())
    assert [line["text"] for line in shown if line["kind"] == "file"] == ["app/checkout.py", "tests/test_checkout.py"]


def test_in_words():
    said = in_words(_try("INC-002", "9667caa", Room("INC-002", _never)))
    assert said["fix"]["title"] == "Go back to version 926948bf" and said["fix"]["before"][0] == "34 of 60 failed" and said["fix"]["after"][0] == "0 of 60 failed"
    assert {"kind": "plus", "text": "+processor_timeout_ms = 3000"} in said["fix"]["change"]


@pytest.mark.parametrize("name", ["INC-001", "INC-002", "INC-005", "INC-007", "INC-010", "INC-013"])
def test_the_lab_can_try_what_the_report_suggests(name, tmp_path):
    """One first action (step 5) and the three fixes end with the same files. In INC-005 "switch off" and "go back" are the same change."""
    case = json.loads(Path(f"aisre/timeline/saved/{name}.json").read_text())
    action, desk, work = case["reports"][-1]["first_action"], receipts(name), Workshop(SETTINGS.shop_folder, tmp_path / "own")
    first, second = [*action["target"].split(), ""][:2]
    files = {"go back": lambda: work.files_of(second), "undo one change": lambda: work.undo(desk.shop.live, second), "switch off": lambda: work.switch_off(desk.shop.live, first)}[action["kind"]]()
    assert files in {one.files for one in ideas(desk, case["causes"][0]["change"], work)[0]}
