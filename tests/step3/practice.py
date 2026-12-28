"""Opens a practice incident ready to be measured, the way a case does."""

from functools import cache

from aisre.investigate.first_look import Measured, first_look
from aisre.receipts.make import Receipts
from tests.step2.practice import SETTINGS, alarm, folder, frozen


def receipts(name: str, **more) -> Receipts:
    clock = frozen(name)
    return Receipts(more.pop("alarm", alarm(name)), more.pop("folder", folder(name)), clock.at, clock.live_version, SETTINGS, **more)


CHECKOUT_ERRORS = {"service": "checkout", "number": "errors", "start": "2026-11-12T14:03:00Z", "end": "2026-11-12T14:24:00Z"}


def one(name: str = "INC-010", **more):
    return receipts(name, **more).measure("How many requests fail?", "read_number", **CHECKOUT_ERRORS)


@cache
def looked(name: str) -> list[Measured]:
    """The first look at an incident. The same for every test that only reads it."""
    return list(first_look(receipts(name)))
