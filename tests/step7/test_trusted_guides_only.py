"""A team guide is only read if a person marked it as trusted, and if it existed on that day."""

import pytest

from aisre.foundation.refused import Refused
from aisre.tools.guides import readable
from tests.step2.practice import SETTINGS, frozen
from tests.step6.practice import desk

OUTDATED_ADVICE = ("Roll back the most recent deploy first", "payment-worker", "almost always caused by that deploy")


def read(name, guide):
    return desk(name).measure("?", "read_guide", guide=guide)


def test_seven_of_the_eight_are_trusted():
    there = {file.name for file in SETTINGS.guides_folder.glob("*.md")}
    assert len(there) == 8 and there - SETTINGS.trusted_guides == {"payment-errors.md"} and SETTINGS.trusted_guides < there


def test_a_trusted_guide_that_existed():
    receipt = read("INC-010", "cardproc-outage.md")
    assert receipt.value == "Reviewed on 2026-07-20" and receipt.file == "runbooks/cardproc-outage.md" and len(receipt.notes) > 3


def test_a_guide_from_later_does_not_exist_yet():
    """Freeze the clock, with Trusted guides only."""
    with pytest.raises(Refused, match="reviewed on 2026-10-29, after"):
        read("INC-008", "database.md")
    assert read("INC-010", "database.md").value == "Reviewed on 2026-10-29"


def test_the_outdated_guide_is_never_read_or_quoted():
    with pytest.raises(Refused, match="outdated") as no:
        read("INC-010", "payment-errors.md")
    assert not any(one in str(no.value) for one in OUTDATED_ADVICE)


def test_a_step_that_sends_the_reader_to_the_outdated_guide_is_left_out():
    text = "\n".join(read("INC-010", "checkout-errors.md").notes)
    assert "payment-errors.md" not in text and "left out" in text


@pytest.mark.parametrize("name", ["../team.json", "../../.env", "nothing.md", ""])
def test_nothing_else_can_be_opened(name):
    with pytest.raises(Refused):
        read("INC-010", name)


def test_the_ai_only_hears_of_guides_it_may_read():
    assert "database.md" not in readable(SETTINGS, frozen("INC-008").at) and "database.md" in readable(SETTINGS, frozen("INC-010").at)
    assert all("payment-errors.md" not in readable(SETTINGS, frozen(name).at) for name in ("INC-002", "INC-008", "INC-013"))


def test_a_guide_is_no_proof_for_a_cause():
    from aisre.check.enough_proof import counts
    assert not counts(read("INC-010", "database.md"))
