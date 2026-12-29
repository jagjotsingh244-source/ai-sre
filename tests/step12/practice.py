"""Minutes of a shop, written down the way the practice shop does it."""

from datetime import UTC, datetime

from aisre.foundation.forms import Decision
from aisre.shop.minutes import MINUTE, iso
from tests.step11.practice import BAD, GOOD

NOON = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
CHANGED = NOON.replace(second=20)  # so 12:01 is the first whole minute after it
FIRST = NOON + MINUTE
NUMBER = "1-1-98e402ef"


def minute(at, failed=0, all_of=100, ms=400, version=GOOD, **more):
    return {"minute": iso(at), "version": version, "failure": None, "checkouts": all_of, "failures": failed, "middle_ms": ms, "emails": 100, "emails_failed": 0} | more


def row(*minutes, start=FIRST):
    """A number is how many of 100 failed, None is a minute that nobody counted, and a dict changes anything else."""
    made = []
    for place, one in enumerate(minutes):
        at = start + place * MINUTE
        made.append({"minute": iso(at)} if one is None else minute(at, **(one if isinstance(one, dict) else {"failed": one})))
    return made


BEFORE = [minute(NOON - back * MINUTE) for back in range(12, 7, -1)]


def seen(minutes, before=BEFORE, services=("checkout",), **more):
    """What the shop tells everybody who looks."""
    alarm = {"alerts": [{"service": one} for one in services]}
    return {"on": True, "off": None, "version": GOOD, "minutes": minutes, "before": before, "alarm": alarm, "fixed": {"number": NUMBER, "at": iso(CHANGED), "version": GOOD}, "fixes": {NUMBER: GOOD}} | more


def after(minutes):
    """So many whole minutes are over, and their last lines have arrived."""
    return FIRST + minutes * MINUTE + MINUTE / 4


def told_done(store, number, fix, clock, name=None, version=None):
    """Somebody says "done". Whether the shop got better is another question."""
    from aisre.approvals.rules import fix_number
    name = name or fix_number(number, len(store.fixes(number)), fix)
    for what, live in (("first yes", fix.for_version), ("second yes", fix.for_version), ("sent", fix.for_version), ("done", version or fix.target)):
        store.add_decision(number, Decision(what=what, who="a test", at=clock(), fix=name, fingerprint=fix.fingerprint, target=fix.shop, version=live))
    return name


__all__ = ["BAD", "GOOD"]
