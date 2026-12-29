"""The one part that may change the shop: it checks everything again, opens one door only, and does it once."""

import ast
import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

import aisre
from aisre.dispatcher import dispatcher as dispatching
from aisre.dispatcher.dispatcher import Dispatcher
from aisre.foundation.refused import Refused
from aisre.shop import client
from aisre.shop.failures import GOOD, version_of
from aisre.shop.folder import git, known_version
from aisre.shop.keeper import FIX_KEY, KEY, Keeper
from tests.step10.practice import free_port
from tests.step11.practice import a_case, changes, desk, fix_for, running_shop, say, tried, two_yeses


@pytest.fixture
def broken(settings, monkeypatch):
    with running_shop(settings, monkeypatch) as (keeper, there):
        yield keeper, there


def _ready(keeper, settings, store, clock, **fix):
    fix = fix_for(settings.practice_shop, keeper.version, **fix)
    number = a_case(store, fix)
    approvals = desk(store, settings, clock, keeper.version)
    return number, fix, approvals, Dispatcher(store, settings, clock)


def _whats(store, number):
    return [one.what for one in store.decisions(number)][2:]


def test_after_two_yeses_the_good_version_runs_again(broken, store, clock):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    dispatcher.look_once()
    assert keeper.version == fix.for_version  # without a yes nothing happens
    two_yeses(approvals, number, fix, clock)
    dispatcher.look_once()
    assert keeper.version == GOOD == git(keeper.shop, "rev-parse", "HEAD") and _whats(store, number) == ["sent", "done"]
    seen = keeper.state()
    assert seen["failure"] is None and seen["good"] and seen["fixed"]["number"] == store.decisions(number)[0].fix
    assert changes(keeper)[-1]["deployed_by"].startswith("AI SRE")
    dispatcher.look_once()  # a second try does nothing
    dispatcher.carry_out(number)
    assert len(changes(keeper)) == 2 and _whats(store, number) == ["sent", "done"]
    said = approvals.status(number)
    assert said["stage"] == "done" and said["ask"] is None and "926948bf" in said["says"][0]


def test_undoing_one_change_makes_a_new_version_that_the_shop_knows_again(broken, store, clock):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock, kind="undo one change", target=keeper.version)
    two_yeses(approvals, number, fix, clock)
    dispatcher.look_once()
    assert keeper.version not in (GOOD, fix.for_version) and git(keeper.shop, "rev-parse", "HEAD^{tree}") == fix.result
    assert git(keeper.shop, "rev-parse", "HEAD^") == fix.for_version
    assert known_version(keeper.shop) == keeper.version  # so a shop that was killed there starts again


# Check it all again: each of the five made wrong once

def _refused(keeper, store, number, dispatcher, why):
    before = keeper.version
    dispatcher.carry_out(number)
    last = store.decisions(number)[-1]
    assert last.what == "refused" and why in last.why, last
    assert keeper.version == before and len(changes(keeper)) == 1


@pytest.mark.parametrize("wrong, why", [
    ({"diff": "-processor_timeout_ms = 300\n+processor_timeout_ms = 2000"}, "isn't what git makes"),
    ({"result": "a" * 40}, "isn't what git makes"),
    ({"shop": "our practice shop, another-one"}, "another shop"),
    ({"fingerprint": "f" * 64}, "fingerprint"),
    ({"target": "HEAD~9"}, "isn't"),
])
def test_a_wrong_fix_is_refused(broken, store, clock, monkeypatch, wrong, why):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock, **{key: value for key, value in wrong.items() if key != "target"})
    if "target" in wrong:
        store.add_fix(number, tried(fix := fix.model_copy(update=wrong)))
    if "shop" in wrong:  # it would never get a yes. Here somebody got around that
        monkeypatch.setattr(approvals, "_possible", lambda fix, decisions=(): None)
    two_yeses(approvals, number, fix, clock)
    _refused(keeper, store, number, dispatcher, why)


def test_a_fix_that_changed_after_the_yeses_is_refused(broken, store, clock):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    two_yeses(approvals, number, fix, clock)
    store.add_fix(number, tried(fix_for(settings.practice_shop, keeper.version, kind="undo one change", target=keeper.version)))
    _refused(keeper, store, number, dispatcher, "changed")


def test_a_missing_yes_is_refused(broken, store, clock):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    say(approvals, number, 1, fix)
    _refused(keeper, store, number, dispatcher, "no second yes")


@pytest.mark.parametrize("minutes", [29.5, 30], ids=["only-the-first-yes-ran-out", "both-ran-out"])
def test_a_yes_that_is_31_minutes_old_is_refused(broken, store, clock, minutes):
    """The Dispatcher and the approvals count the same 30 minutes. The second yes came a minute after the first."""
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    two_yeses(approvals, number, fix, clock)
    clock.later(minutes=minutes)
    _refused(keeper, store, number, dispatcher, "ran out")
    assert approvals.standing(number).first is None and approvals.status(number)["ask"] == 1


def test_another_version_than_the_one_you_saw_is_refused(broken, store, clock):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    two_yeses(approvals, number, fix, clock)
    with keeper._lock:
        keeper._deploy(version_of(keeper.shop, "emails"))
    dispatcher.carry_out(number)
    last = store.decisions(number)[-1]
    assert last.what == "refused" and "runs version" in last.why and len(changes(keeper)) == 2


def test_a_shop_that_is_off_gets_nothing_sent(settings, store, clock, monkeypatch):
    with running_shop(settings, monkeypatch) as (keeper, there):
        number, fix, approvals, dispatcher = _ready(keeper, there, store, clock)
    two_yeses(approvals, number, fix, clock)
    dispatcher.carry_out(number)
    assert _whats(store, number) == ["refused"] and "off" in store.decisions(number)[-1].why


# One target only

def _knock(settings, path, key, sent=None):
    request = urllib.request.Request(settings.practice_shop_door + path, json.dumps(sent or {}).encode(), {"X-Shop-Key": key})
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            return answer.status
    except urllib.error.HTTPError as no:
        return no.code


def test_its_key_opens_our_shop_and_no_other(broken, settings, store, clock, monkeypatch):
    keeper, ours = broken
    with running_shop(settings, monkeypatch) as (other, theirs):
        key = (ours.practice_shop / FIX_KEY).read_text()
        assert _knock(ours, "/fix", key) == 409  # it's let in, and then an empty fix is refused
        assert _knock(theirs, "/fix", key) == 401
        number, fix, approvals, _ = _ready(keeper, ours, store, clock)
        two_yeses(approvals, number, fix, clock)
        # Our folder, but somebody turned the address to the other shop's door
        Dispatcher(store, ours.model_copy(update={"practice_shop_door": theirs.practice_shop_door}), clock).carry_out(number)
        last = store.decisions(number)[-1]
        assert last.what == "refused" and "key" in last.why
        assert [len(changes(one)) for one in (keeper, other)] == [1, 1]


def test_each_of_the_two_keys_opens_only_its_own_doors(broken):
    """The human's two clicks and the Dispatcher are two ways into the shop, each with its own key."""
    keeper, settings = broken
    clicks, fixes = ((settings.practice_shop / name).read_text() for name in (KEY, FIX_KEY))
    assert clicks != fixes and (settings.practice_shop / FIX_KEY).stat().st_mode & 0o777 == 0o600
    assert [_knock(settings, path, fixes, {"failure": "card"}) for path in ("/break", "/back")] == [401, 401]
    assert _knock(settings, "/fix", clicks) == 401 and _knock(settings, "/fix", "") == 401
    assert clicks not in json.dumps(keeper.state()) and fixes not in json.dumps(keeper.state())


@pytest.mark.parametrize("door", ["http://example.com:8070", "http://127.0.0.1.example.com", "http://localhost@example.com"])
def test_a_key_never_leaves_this_mac(settings, door):
    with pytest.raises(Refused, match="this Mac"):
        client.ask(settings.model_copy(update={"practice_shop_door": door}), "/fix", "a key", {})


def test_no_other_folder_of_our_code_can_load_its_key():
    root = Path(aisre.__file__).parent
    for file in root.rglob("*.py"):
        name, text = file.relative_to(root).as_posix(), file.read_text()
        if not name.startswith("dispatcher/") and name != "shop/keeper.py":
            assert "FIX_KEY" not in text and "fix-key" not in text, name
        if name.startswith("dispatcher/") or name == "foundation/app.py":
            continue
        for node in ast.walk(ast.parse(text)):
            names = [f"{node.module}.{one.name}" for one in node.names] if isinstance(node, ast.ImportFrom) else [one.name for one in node.names] if isinstance(node, ast.Import) else []
            assert not any(one.startswith("aisre.dispatcher") for one in names), name


# Do it once

class _Cut:
    """The connection breaks: before the shop hears it, or after it did it."""

    def __init__(self, monkeypatch, after):
        self.real, self.after, self.sent, self.dead = client.ask, after, 0, False
        monkeypatch.setattr(dispatching, "ask", self)

    def __call__(self, settings, path, key=None, sent=None):
        if self.dead:
            raise client.Silent(client.OFF)
        if path != "/fix":
            return self.real(settings, path, key, sent)
        self.sent += 1
        if self.sent > 1:
            return self.real(settings, path, key, sent)
        if self.after:
            self.real(settings, path, key, sent)
        self.dead = True
        raise client.Silent(client.OFF)


def test_a_lost_answer_ends_in_was_done_already(broken, store, clock, monkeypatch):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    two_yeses(approvals, number, fix, clock)
    line = _Cut(monkeypatch, after=True)
    for _ in range(3):  # as long as the shop is silent it only looks, and says so once
        dispatcher.look_once()
    assert _whats(store, number) == ["sent", "unknown"] and approvals.status(number)["stage"] == "unknown"
    line.dead = False
    dispatcher.look_once()
    assert _whats(store, number) == ["sent", "unknown", "was done already"] and line.sent == 1
    assert keeper.version == GOOD and len(changes(keeper)) == 2 and approvals.status(number)["stage"] == "done"


def test_if_the_shop_never_heard_it_the_same_number_is_sent_again(broken, store, clock, monkeypatch):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    two_yeses(approvals, number, fix, clock)
    line = _Cut(monkeypatch, after=False)
    dispatcher.look_once()
    assert keeper.version == fix.for_version
    line.dead = False
    dispatcher.look_once()
    assert _whats(store, number) == ["sent", "unknown", "sent", "done"] and line.sent == 2 and len(changes(keeper)) == 2


def test_and_not_if_the_yeses_ran_out_meanwhile(broken, store, clock, monkeypatch):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    two_yeses(approvals, number, fix, clock)
    line = _Cut(monkeypatch, after=False)
    dispatcher.look_once()
    line.dead = False
    clock.later(minutes=31)
    dispatcher.look_once()
    assert _whats(store, number)[-1] == "refused" and line.sent == 1 and keeper.version == fix.for_version


def test_the_shop_itself_does_a_number_only_once(broken):
    keeper, settings = broken
    fix = fix_for(settings.practice_shop, keeper.version)
    order = {"number": "7-1-98e402ef", "kind": fix.kind, "target": fix.target, "version": fix.for_version, "result": fix.result}
    answers = []
    both = [threading.Thread(target=lambda: answers.append(keeper.fix(order))) for _ in range(2)]
    [one.start() for one in both], [one.join() for one in both]
    assert sorted(one["done"] for one in answers) == ["done", "was done already"] and len(changes(keeper)) == 2
    with keeper._lock:  # broken in the same way again: the old number still doesn't work
        keeper._deploy(fix.for_version)
    assert keeper.fix(order)["done"] == "was done already" and keeper.version == fix.for_version


def test_the_shop_remembers_its_numbers_after_a_restart(broken):
    keeper, settings = broken
    fix = fix_for(settings.practice_shop, keeper.version)
    keeper.fix({"number": "7-1-98e402ef", "kind": fix.kind, "target": fix.target, "version": fix.for_version, "result": fix.result})
    assert Keeper(settings.practice_shop, free_port()).state()["fixes"] == {"7-1-98e402ef": GOOD}


def test_a_change_the_shop_never_finished_goes_to_a_person(broken, store, clock):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    two_yeses(approvals, number, fix, clock)
    keeper._fixes[store.decisions(number)[0].fix] = None  # it began, and then the shop went down
    dispatcher.look_once()
    assert _whats(store, number) == ["refused"] and "never finished" in store.decisions(number)[-1].why and len(changes(keeper)) == 1


KILLED = """
import os, sys
from datetime import datetime
from aisre.dispatcher import dispatcher as d
from aisre.timeline.store import Store
from aisre.foundation.settings import Settings
from pathlib import Path
address, shop, door, now, number = sys.argv[1:]
real = d.ask
def ask(settings, path, key=None, sent=None):
    answer = real(settings, path, key, sent)
    if path == "/fix":
        os._exit(9)  # the shop did it, and nobody saved that
    return answer
d.ask = ask
settings = Settings(_env_file=None, passcode="a-long-test-passcode", database_url=address, practice_shop=Path(shop), practice_shop_door=door)
with Store(address) as store:
    d.Dispatcher(store, settings, lambda: datetime.fromisoformat(now)).carry_out(int(number))
"""


def test_killed_right_after_the_change_its_not_done_twice(broken, store, clock):
    """Do it once fits with going on after a restart."""
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    two_yeses(approvals, number, fix, clock)
    done = subprocess.run([sys.executable, "-c", KILLED, settings.database_url.get_secret_value(), str(settings.practice_shop), settings.practice_shop_door, clock().isoformat(), str(number)],
                          cwd=Path(aisre.__file__).parents[1], capture_output=True, text=True, timeout=60)
    assert done.returncode == 9, done.stderr
    assert keeper.version == GOOD and _whats(store, number) == ["sent"]
    dispatcher.look_once()  # the next start
    assert _whats(store, number) == ["sent", "was done already"] and len(changes(keeper)) == 2


def test_a_change_that_broke_off_is_never_called_nothing_changed(broken, store, clock, monkeypatch):
    keeper, settings = broken
    number, fix, approvals, dispatcher = _ready(keeper, settings, store, clock)
    two_yeses(approvals, number, fix, clock)
    real = keeper._put_live

    def breaks(version):
        real(version)
        raise Refused("The shop doesn't start")
    monkeypatch.setattr(keeper, "_put_live", breaks)
    dispatcher.look_once()
    assert _whats(store, number) == ["sent", "refused"] and keeper.state()["trouble"]
    for runs in (keeper.version, fix.for_version, None):
        said = " ".join(desk(store, settings, clock, [runs]).status(number)["says"])
        assert "began" in said and "Nothing was changed" not in said, runs


def test_while_the_change_is_going_in_nobody_calls_it_unfinished(broken, monkeypatch):
    """A look in that very moment sees no number yet. Whoever asks again then gets "was done already"."""
    keeper, settings = broken
    fix, seen, real = fix_for(settings.practice_shop, keeper.version), [], keeper._put_live
    monkeypatch.setattr(keeper, "_put_live", lambda version: (seen.append(keeper.state()), real(version)))
    keeper.fix({"number": "7-1-98e402ef", "kind": fix.kind, "target": fix.target, "version": fix.for_version, "result": fix.result})
    assert seen[0]["fixes"] == {} and seen[0]["doing"] and keeper.state()["fixes"] == {"7-1-98e402ef": GOOD}
