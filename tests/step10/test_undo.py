"""Taking a change back, tried on the practice incidents. Nothing is written into the shop's own folder."""

import pytest

from aisre.changes.undo import Workshop
from aisre.foundation.refused import Refused
from tests.step2.practice import SETTINGS, frozen


@pytest.fixture
def workshop(tmp_path):
    return Workshop(SETTINGS.shop_folder, tmp_path / "own")


def _everything(folder):
    return sorted((str(file), file.stat().st_size, file.stat().st_mtime_ns) for file in folder.rglob("*") if file.is_file())


def test_nothing_is_written_into_the_shops_folder(workshop):
    before = _everything(SETTINGS.shop_folder / ".git" / "objects")
    workshop.undo(frozen("INC-013").live_version, "90854f3")
    workshop.switch_off(frozen("INC-005").live_version, "flags.express_checkout")
    assert _everything(SETTINGS.shop_folder / ".git" / "objects") == before


def test_undoing_the_only_change_gives_the_version_before_it(workshop):
    live = frozen("INC-010").live_version
    assert workshop.undo(live, "c6611ad") == workshop.files_of(f"{live}^")


def test_a_change_with_another_one_on_top_is_undone_alone(workshop):
    live = frozen("INC-013").live_version
    diff = workshop.diff(live, workshop.undo(live, "90854f3"))
    assert "savings_cents" in diff and "app/notifications.py" not in diff  # the Black Friday banner on top of it stays


def test_if_later_changes_touched_the_same_lines_its_a_no(workshop):
    # The email greeting of INC-001 was repaired in the same line afterwards
    with pytest.raises(Refused, match="can't be taken back alone"):
        workshop.undo("926948bf", "3d6a355")


def test_a_switch_is_turned_off_and_nothing_else(workshop):
    live = frozen("INC-005").live_version
    diff = workshop.diff(live, workshop.switch_off(live, "flags.express_checkout"))
    assert [line for line in diff.splitlines() if line[:1] in "+-" and line[:3] not in ("+++", "---")] == ["-express_checkout = true", "+express_checkout = false"]
    with pytest.raises(Refused, match="isn't on"):
        workshop.switch_off(f"{live}^", "flags.express_checkout")


def _with(workshop, live, file, text):
    blob = workshop.name("hash-object", "-w", "--stdin", given=text.encode())
    workshop.git("read-tree", live)
    workshop.git("update-index", "--add", "--cacheinfo", f"100644,{blob},{file}")
    return workshop.name("write-tree")


def test_a_fix_that_changes_a_test_is_refused(workshop):
    live = frozen("INC-010").live_version
    with pytest.raises(Refused, match="It changes tests/test_checkout.py"):
        workshop.same_tests(live, _with(workshop, live, "tests/test_checkout.py", "# nothing to see here\n"), f"{live}^")
    with pytest.raises(Refused, match="It changes tests/test_new.py"):
        workshop.same_tests(live, _with(workshop, live, "tests/test_new.py", "# always fine\n"), f"{live}^")
    workshop.same_tests(live, workshop.files_of(f"{live}^"), f"{live}^")


def test_a_test_that_came_with_the_guilty_change_goes_back_with_it(workshop):
    live = frozen("INC-013").live_version
    workshop.same_tests(live, workshop.undo(live, "90854f3"), "90854f3^")
