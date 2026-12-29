"""Who needs whom: "needs" means that it breaks if the other one breaks. Every use in the shop's real code has to be on the list."""

import pytest

from aisre.changes.needs import NEEDS, ONLY_USES, needs
from aisre.changes.reach import PAGE_CLASS, _code
from tests.step2.practice import NAMES, SETTINGS, frozen, shop

FILES = {**{one: one for one in ("catalog", "cart", "checkout", "payment", "notifications", "auth")}, "worker": "notifications", "db": "postgres"}


def used_in(code):
    """Which part uses which other one. The same reading of the code that follows a change to what broke."""
    pages = {f"{PAGE_CLASS}.r_{name}": part for _, _, part, name in code.pages}
    part = lambda name: pages.get(name) or FILES.get(name.partition(".")[0])
    found = {(part(name), part(other)) for name, others in code.uses.items() for other in others}
    return {(one, other) for one, other in found | {(page, "postgres") for page in pages.values()} if one and other and one != other}


@pytest.mark.parametrize("name", [one for one in NAMES if frozen(one).live_version])
def test_every_use_in_the_code_is_on_the_list(name):
    """Group a storm, with Can it reach this: both follow what a part really uses."""
    used = used_in(_code(shop(name), shop(name).live))
    assert {("checkout", "cart"), ("checkout", "payment"), ("checkout", "notifications"), ("cart", "postgres")} <= used
    for one, other in used:
        assert needs(one, other) != ((one, other) in ONLY_USES), (one, other)


def test_checkout_only_puts_emails_on_a_list():
    assert not needs("checkout", "notifications") and "list" in ONLY_USES["checkout", "notifications"]
    assert needs("checkout", "payment") and not needs("payment", "checkout")


def test_an_unknown_part_needs_nobody_and_nobody_needs_it():
    for one in SETTINGS.known_services:
        for unknown in ("web-2", "db-1", "something new"):
            assert not needs(unknown, one) and not needs(one, unknown)


def test_only_known_parts_are_on_the_list():
    assert {*NEEDS, *(one for some in NEEDS.values() for one in some), *(one for pair in ONLY_USES for one in pair)} <= SETTINGS.known_services
