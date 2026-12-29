"""A case of our shop with a tried fix, a clock that can be turned, and a throwaway code."""

import json
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import SecretStr

from aisre.approvals.approvals import Approvals
from aisre.foundation.forms import Alarm, Fix, GoesBack, Tested, Tried
from aisre.foundation.refused import Refused
from aisre.lab.fingerprint import fingerprint
from aisre.lab.undo import Workshop
from aisre.shop import keeper as keeping
from aisre.shop.door import open_door
from aisre.shop.failures import GOOD, version_of
from aisre.shop.keeper import Keeper
from aisre.timeline.saved import Saved
from tests.step10.practice import copy_of_the_shop, free_port
from tests.step2.practice import SETTINGS

WORDS = "only-for-the-tests"  # not a real approval code
CODE = SecretStr(WORDS)
BAD = "22a6ea78" + "0" * 32
CARD = "card processor request timed out after <n> ms"


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def later(self, **much):
        self.now += timedelta(**much)


def tested(failed):
    return Tested(failed=failed, customers=60, errors=[CARD] if failed else [], tests=52, tests_passed=True, seconds=10)


def a_fix(shop="our practice shop, pinecart-live", diff="-timeout = 300\n+timeout = 3000\n", live=BAD, result="a" * 40, before=34, after=0, **more):
    before, after = tested(before), tested(after)
    return Fix(**{"kind": "go back", "target": GOOD, "diff": diff, "for_version": live, "result": result, "shop": shop,
                  "goes_back": [GoesBack(change=live, author="Daniel Okafor", why="so slow charges stop holding checkout threads")], "how_to_undo": f"Go to version {live[:8]} again. That's a new fix, and it needs two new yeses.",
                  "before": before, "after": after, "rush": False, "fingerprint": fingerprint("go back", diff, live, shop, before, after)} | more)


def tried(fix):
    return Tried(fix=fix, not_offered=[], at=datetime.now(UTC), seconds=20)


def a_case(store, fix, incident="INC-902"):
    """It found its cause. The answer is the saved one of INC-002."""
    alarm = json.loads((SETTINGS.incidents_folder / "INC-002" / "alert.json").read_text()) | {"incident": incident}
    case, _ = store.add_case(Alarm.model_validate(alarm))
    store.finish(case.number, Saved().causes(2), Saved().reports(2)[-1], "cause found")
    store.add_fix(case.number, tried(fix))
    return case.number


def desk(store, settings, clock, runs=BAD):
    """runs: the version that the shop runs, or a list with it that the test can change."""
    def version():
        now = runs[0] if isinstance(runs, list) else runs
        if now is None:
            raise Refused("The practice shop is off")
        return now
    return Approvals(store, settings, version, clock)


def say(approvals, number, which, fix, code=WORDS, version=None):
    return approvals.yes(number, which, code, fix.fingerprint, version or fix.for_version)


def two_yeses(approvals, number, fix, clock):
    say(approvals, number, 1, fix)
    clock.later(seconds=60)
    say(approvals, number, 2, fix)


# A running copy of the shop, with a fix that git really made

def fix_for(folder, live, kind="go back", target=GOOD, **more):
    with tempfile.TemporaryDirectory() as own:
        work = Workshop(folder, Path(own) / "history")
        files = work.files_of(target) if kind == "go back" else work.undo(live, target)
        diff = work.diff(live, files)
    fix = a_fix(f"our practice shop, {folder.name}", diff, live, files, kind=kind, target=target)
    return fix.model_copy(update={"fingerprint": fingerprint(kind, diff, live, fix.shop, fix.before, fix.after)} | more)


@contextmanager
def running_shop(settings, monkeypatch, failure="card"):
    """It's broken already: (keeper, the settings that lead there)."""
    monkeypatch.setattr(keeping, "GOOD_MINUTES", 0)
    with copy_of_the_shop() as folder:
        keeper, port = Keeper(folder, free_port(), customers_a_minute=300), free_port()
        door = open_door(keeper, port)
        keeper.start()
        try:
            if failure:
                with keeper._lock:
                    keeper._failure = failure
                    keeper._deploy(version_of(folder, failure))
            yield keeper, settings.model_copy(update={"practice_shop": folder, "practice_shop_door": f"http://127.0.0.1:{port}", "look_at_shop_every": 0.1})
        finally:
            door.shutdown()
            door.server_close()
            keeper.close()


def changes(keeper):
    """Every time another version went live."""
    return [json.loads(line) for file in sorted(keeper.records.glob("*/deploys.jsonl")) for line in file.read_text().splitlines()]
