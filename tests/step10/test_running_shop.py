"""Our practice shop, on a throwaway copy: what may be started, its customers, the two clicks."""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

from aisre.foundation.refused import Refused
from aisre.foundation.settings import PRACTICE_SHOP
from aisre.shop import keeper as keeping
from aisre.shop.door import open_door
from aisre.shop.failures import FAILURES, GOOD, version_of
from aisre.shop.folder import git, only_ours
from aisre.shop.keeper import Keeper
from tests.step10.practice import ROOT, copy_of_the_shop, free_port
from tests.step2.practice import SETTINGS


@pytest.fixture
def shop():
    with copy_of_the_shop() as there:
        yield there


@pytest.fixture
def keeper(shop, monkeypatch):
    monkeypatch.setattr(keeping, "GOOD_MINUTES", 0)
    one = Keeper(shop, free_port(), customers_a_minute=600)
    one.start()
    yield one
    one.close()


def _wait(true, seconds=25):
    until = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < until, "it took too long"
        time.sleep(0.1)


def _paid(keeper):
    return [one for minute in list(keeper._tally._paid.values()) for one in minute]


@pytest.mark.parametrize("folder", ["/", "/tmp", ROOT, ROOT / "environment" / "shop", ROOT / "tmp", PRACTICE_SHOP / "app", PRACTICE_SHOP.parent])
def test_every_other_folder_is_refused(folder):
    from pathlib import Path
    with pytest.raises(Refused, match="isn't our practice shop|There's no shop"):
        only_ours(Path(folder))


def test_a_link_to_another_shop_is_refused_too(shop):
    link = shop.parent / "link"
    link.symlink_to(SETTINGS.shop_folder)
    with pytest.raises(Refused, match="isn't our practice shop"):
        only_ours(link)


def test_the_command_says_no(tmp_path):
    done = subprocess.run([sys.executable, "-m", "aisre.shop", str(tmp_path), "--port", str(free_port()), "--door", str(free_port())], cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert done.returncode == 1 and "isn't our practice shop" in done.stderr


def test_files_changed_by_hand_are_never_lost(shop):
    (shop / "app" / "cart.py").write_text("# my own work\n")
    with pytest.raises(Refused, match="by hand"):
        Keeper(shop)


def test_an_unknown_version_stays_where_it_is(shop):
    git(shop, "checkout", "-q", "--detach", "HEAD~3")
    with pytest.raises(Refused, match="None of the three failures|none of the three failures"):
        Keeper(shop, free_port()).start()


def test_each_failure_is_one_change_on_top_of_the_good_version(shop):
    for name in FAILURES:
        version = version_of(shop, name)
        assert version == version_of(shop, name)
        assert git(shop, "rev-parse", f"{version}^") == GOOD
    assert "processor_timeout_ms = 300\n" in git(shop, "show", f"{version_of(shop, 'card')}:config/pinecart.toml")
    assert "checkout = 5\n" in git(shop, "show", f"{version_of(shop, 'connections')}:config/pinecart.toml")
    assert "order['customer']['first_name']" in git(shop, "show", f"{version_of(shop, 'emails')}:app/notifications.py")


def test_customers_buy_and_nothing_fails(keeper):
    _wait(lambda: len(_paid(keeper)) >= 30)
    assert all(worked for worked, _ in _paid(keeper))


def test_one_click_breaks_it_and_one_puts_it_back(keeper):
    keeper.break_it("card")
    with pytest.raises(Refused):
        keeper.break_it("emails")  # one at a time
    _wait(lambda: keeper.version != GOOD and keeper.state()["doing"] is None)
    assert git(keeper.shop, "rev-parse", "HEAD") == version_of(keeper.shop, "card")
    with pytest.raises(Refused, match="One failure at a time"):
        keeper.break_it("emails")
    before = len([one for one in _paid(keeper) if not one[0]])
    _wait(lambda: len([one for one in _paid(keeper) if not one[0]]) > before + 5)
    change = json.loads((keeper._period / "deploys.jsonl").read_text())
    assert (change["sha"], change["previous_sha"]) == (keeper.version, GOOD)
    assert change["config_diff"] == [{"key": "payment.processor_timeout_ms", "from": 3000, "to": 300}]
    keeper.put_back()
    _wait(lambda: keeper.state()["failure"] is None, 40)
    assert git(keeper.shop, "rev-parse", "HEAD") == GOOD == keeper.state()["version"]
    with pytest.raises(Refused, match="live already"):
        keeper.put_back()


def _click(port, path, key, sent=None):
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(sent or {}).encode(), {"X-Shop-Key": key}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as got:
            return got.status
    except urllib.error.HTTPError as no:
        return no.code


def test_without_the_key_nothing_changes(keeper):
    port = free_port()
    door = open_door(keeper, port)
    try:
        assert [_click(port, path, key, {"failure": "card"}) for path in ("/break", "/back") for key in ("", "wrong")] == [401] * 4
        assert keeper.state()["failure"] is None and keeper.version == GOOD
        assert _click(port, "/break", keeper.key, {"failure": "all"}) == 409
        assert _click(port, "/break", keeper.key, {"failure": "card"}) == 202
        assert keeper.state()["failure"] == "card"
        with pytest.raises(Refused, match="run already"):
            open_door(keeper, port)
    finally:
        door.shutdown()
        door.server_close()


def test_the_key_is_only_for_this_user_and_gone_afterwards(shop):
    keeper = Keeper(shop, free_port())
    keeper.start()
    key = shop / keeping.KEY
    assert key.stat().st_mode & 0o777 == 0o600 and len(key.read_text()) > 30
    keeper.close()
    assert not key.exists() and git(shop, "rev-parse", "HEAD") == GOOD


@pytest.mark.real
def test_a_whole_minute_has_80_to_120_checkouts_and_the_same_numbers_as_the_customers_own_list(shop):
    keeper, own = Keeper(shop, free_port()), []
    noted = keeper._customer_noted
    keeper._crowd._note = lambda seen: (own.append(seen), noted(seen))
    keeper.start()
    try:
        _wait(lambda: keeper.state()["minutes"], 130)
        minute = keeper.state()["minutes"][0]
        rows = {cells[1]: cells for line in (keeper._period / "metrics.csv").read_text().splitlines()[1:] if (cells := line.split(","))[0] == minute["minute"]}
    finally:
        keeper.close()
    seen = [one for one in own if one["at"][:16] == minute["minute"][:16]]
    assert 80 <= minute["checkouts"] <= 120 and minute["failures"] == 0 and minute["version"] == GOOD
    assert minute["checkouts"] == sum(one["what"] == "paid" for one in seen)
    for service in ("catalog", "cart", "checkout"):  # the shop's own lines against the customers' list. One request may end right on the minute
        assert abs(int(rows[service][2]) - sum(one["service"] == service for one in seen)) <= 2 and rows[service][3] == "0"


def test_two_test_runs_at_the_same_time_never_share_a_port():
    """While the shop changes its version, its port is free for a moment. If another run took the same one then, the shop didn't start, and its test failed."""
    ask = "from tests.step10.practice import free_port; print(*[free_port() for _ in range(60)], flush=True); input()"
    runs = [subprocess.Popen([sys.executable, "-c", ask], cwd=ROOT, env=os.environ | {"PYTEST_XDIST_WORKER": "gw0"}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) for _ in range(2)]
    try:
        one, other = (set(run.stdout.readline().split()) for run in runs)
        assert len(one) == len(other) == 60 and not one & other
    finally:
        for run in runs:
            run.communicate("\n")
