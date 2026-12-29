"""The real empty room. It needs Docker, so it runs with: uv run pytest -q -m real tests/step10"""

import subprocess

import pytest

from aisre.lab import room
from aisre.lab.lab import find_fix
from aisre.lab.room import in_a_room
from aisre.lab.undo import Workshop
from tests.step2.practice import SETTINGS, frozen
from tests.step3.practice import receipts

pytestmark = pytest.mark.real


@pytest.fixture(autouse=True)
def nothing_left_over(monkeypatch):
    """Only this test's own rooms: others may be busy next to it."""
    names, real = [], room._docker

    def docker(*command, **more):
        if command[0] == "run":
            names.append(command[command.index("--name") + 1])
        return real(*command, **more)
    monkeypatch.setattr(room, "_docker", docker)
    yield
    there = subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}}"], capture_output=True, text=True, check=True).stdout.split()
    assert names and not set(names) & set(there)


def test_the_room_is_empty_and_gone_afterwards(tmp_path, monkeypatch):
    monkeypatch.setenv("AISRE_PASSCODE", "nobody-may-see-this")
    work = Workshop(SETTINGS.shop_folder, tmp_path / "own")
    told = in_a_room(work, work.files_of(frozen("INC-002").live_version), SETTINGS)["room"]
    assert told["internet"] is False and told["outside"] == [] and told["writable"] is False
    assert not [name for name in told["settings"] if any(word in name for word in ("AISRE", "GOOGLE", "DATABASE", "TOKEN", "SECRET", "PASS"))], told["settings"]


@pytest.mark.parametrize("name, blamed, kind", [
    ("INC-001", "3d6a355", "go back"), ("INC-002", "9667caa", "go back"), ("INC-005", "3a86831", "go back"),
    ("INC-007", "cd8df66", "undo one change"), ("INC-010", "c6611ad", "go back"), ("INC-013", "90854f3", "undo one change"),
])
def test_a_fix_is_found_for_every_guilty_change(name, blamed, kind):
    fix = find_fix(receipts(name), blamed, SETTINGS.shop_folder, "the recorded shop", SETTINGS).fix
    assert fix.kind == kind and fix.before.failed >= 1 and fix.after.failed == 0 and fix.after.tests_passed
    assert fix.rush == (name == "INC-010")


def test_undoing_an_innocent_change_doesnt_help():
    tried = find_fix(receipts("INC-007"), "1b1b994", SETTINGS.shop_folder, "the recorded shop", SETTINGS)
    assert any(one.what == "Undo only change 1b1b994d" and "still failed" in one.why for one in tried.not_offered)
    assert find_fix(receipts("INC-013"), "68541c1", SETTINGS.shop_folder, "the recorded shop", SETTINGS).fix is None


def test_a_room_that_takes_too_long_is_thrown_away(tmp_path):
    from aisre.foundation.refused import Refused
    work = Workshop(SETTINGS.shop_folder, tmp_path / "own")
    with pytest.raises(Refused, match="wasn't done after 1 seconds"):
        in_a_room(work, work.files_of(frozen("INC-002").live_version), SETTINGS.model_copy(update={"lab_seconds": 1}))
