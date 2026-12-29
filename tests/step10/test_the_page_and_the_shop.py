"""Two clicks with the passcode, and an alarm that opens a case by itself."""

import ast
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import aisre
from aisre.foundation.app import create_app
from aisre.shop import keeper as keeping
from aisre.shop.door import open_door
from aisre.shop.failures import GOOD
from aisre.shop.keeper import Keeper
from tests.conftest import PASSCODE
from tests.step10.practice import copy_of_the_shop, free_port
from tests.step10.test_running_shop import _wait
from tests.step2.practice import SETTINGS


@pytest.fixture
def shop(settings, monkeypatch):
    """A running copy with its door, and the settings that lead there."""
    monkeypatch.setattr(keeping, "GOOD_MINUTES", 0)
    with copy_of_the_shop() as folder:
        port = free_port()
        keeper = Keeper(folder, free_port(), customers_a_minute=300)
        door = open_door(keeper, port)
        keeper.start()
        try:
            yield keeper, settings.model_copy(update={"practice_shop": folder, "practice_shop_door": f"http://127.0.0.1:{port}", "look_at_shop_every": 0.1})
        finally:
            door.shutdown()
            door.server_close()
            keeper.close()


def _page(settings, work=lambda case, store: "cause found"):
    return TestClient(create_app(settings, work=work), base_url="https://testserver")


def test_only_with_the_passcode(shop):
    keeper, settings = shop
    with _page(settings) as page:
        seen = page.get("/api/shop").json()
        assert seen["on"] and seen["version"] == GOOD and len(seen["failures"]) == 3
        assert keeper.key not in json.dumps(seen)
        assert [page.post(path).status_code for path in ("/api/shop/break/card", "/api/shop/back")] == [401, 401]
        assert keeper.state()["failure"] is None
        page.post("/api/passcode", content=PASSCODE)
        assert page.post("/api/shop/break/card").status_code == 202
        assert page.post("/api/shop/break/emails").status_code == 409
        _wait(lambda: page.get("/api/shop").json()["doing"] is None)
        assert page.post("/api/shop/back").status_code == 202
        _wait(lambda: page.get("/api/shop").json()["good"] and keeper.state()["failure"] is None, 40)


def _alarm(incident="INC-900"):
    old = json.loads((SETTINGS.incidents_folder / "INC-002" / "alert.json").read_text())
    return old | {"incident": incident, "alerts": old["alerts"][:1]}


def test_ringing_ten_times_opens_one_case(shop):
    keeper, settings = shop
    with _page(settings) as page:
        keeper._alarm = _alarm()
        _wait(lambda: page.get("/api/shop").json()["case"])
        for _ in range(10):
            page.app.state.watch._sent = None  # as after a restart of the page
            page.app.state.watch.look_once()
        assert [one["alarm"]["incident"] for one in page.get("/api/cases").json()] == ["INC-900"]
        keeper._alarm = _alarm("INC-901")  # the next failure is a case of its own
        _wait(lambda: len(page.get("/api/cases").json()) == 2)


def test_an_alarm_during_a_database_problem_is_sent_later(shop):
    keeper, settings = shop
    with _page(settings) as page:
        store, real, down = page.app.state.store, page.app.state.store.add_case, [True]

        def add(alarm):
            if down[0]:
                from aisre.timeline.store import DatabaseDown
                raise DatabaseDown
            return real(alarm)
        store.add_case = add
        keeper._alarm = _alarm()
        time.sleep(0.5)
        assert page.get("/api/cases").json() == []
        down[0] = False
        _wait(lambda: page.get("/api/cases").json())


def test_off_and_not_here_are_said_plainly(settings, tmp_path):
    with _page(settings) as page:
        assert "only runs on the owner's Mac" in page.get("/api/shop").json()["off"]
        page.post("/api/passcode", content=PASSCODE)
        assert page.post("/api/shop/break/card").status_code == 409
    with _page(settings.model_copy(update={"practice_shop": tmp_path, "practice_shop_door": f"http://127.0.0.1:{free_port()}"})) as page:
        seen = page.get("/api/shop").json()
        assert seen["on"] is False and "is off" in seen["off"]


def test_only_the_two_clicks_can_reach_the_key():
    """The AI, its tools, the checks and the lab don't import anything that can break the shop."""
    root, may = Path(aisre.__file__).parent, {"foundation/api.py", "foundation/app.py"}
    for file in root.rglob("*.py"):
        name = file.relative_to(root).as_posix()
        if name in may or name.startswith(("shop/", "dispatcher/")):  # step 11: the Dispatcher has a key of its own
            continue
        for node in ast.walk(ast.parse(file.read_text())):
            names = [f"{node.module}.{one.name}" for one in node.names] if isinstance(node, ast.ImportFrom) else [one.name for one in node.names] if isinstance(node, ast.Import) else []
            # customers and minutes only count. Neither can change the shop
            assert not any(one.startswith("aisre.shop") and not one.startswith(("aisre.shop.customers", "aisre.shop.minutes")) for one in names), name
