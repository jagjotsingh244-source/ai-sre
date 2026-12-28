import os
import subprocess

import pytest

from aisre.changes.shop import Shop
from aisre.foundation.refused import Refused
from tests.step2.practice import SETTINGS, shop


def test_the_live_version_can_be_read():
    assert "checkout = 5\n" in shop("INC-010").read("c6611ad", "config/pinecart.toml")
    assert "checkout = 50" in shop("INC-010").read("911fd80b", "config/pinecart.toml")


@pytest.mark.parametrize("later", ["e190c81", "68541c1", "0ef5f40"])
def test_a_version_from_after_the_alarm_is_refused(later):
    with pytest.raises(Refused, match="isn't part of"):
        shop("INC-010").read(later, "config/pinecart.toml")


@pytest.mark.parametrize("trick", ["HEAD", "main", "c6611ad..main", "--all", "", "c66", "C6611AD", "c6611ad^{/x}", "c6611ad\n"])
def test_only_a_version_number_counts(trick):
    with pytest.raises(Refused):
        shop("INC-010").version(trick)


def test_an_unknown_version_gets_a_clear_no():
    with pytest.raises(Refused, match="no version abcdef1"):
        shop("INC-010").version("abcdef1")


def test_an_old_date_does_not_help_a_later_version(tmp_path):
    def git(*command, date="2026-01-01T00:00:00Z"):
        who = {"GIT_AUTHOR_NAME": "Sam", "GIT_AUTHOR_EMAIL": "s@example.com", "GIT_COMMITTER_NAME": "Sam", "GIT_COMMITTER_EMAIL": "s@example.com"}
        return subprocess.run(["git", "-C", tmp_path, *command], check=True, capture_output=True, text=True,
                              env=os.environ | who | {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}).stdout.strip()

    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "live", date="2026-06-01T00:00:00Z")
    live = git("rev-parse", "HEAD")
    git("commit", "-q", "--allow-empty", "-m", "the repair, with a wrong date", date="2020-01-01T00:00:00Z")
    assert Shop(tmp_path, live).version(live) == live
    with pytest.raises(Refused, match="isn't part of"):
        Shop(tmp_path, live).version(git("rev-parse", "HEAD"))


def test_without_a_live_version_no_code_is_read():
    with pytest.raises(Refused, match="which version was live"):
        Shop(SETTINGS.shop_folder, None).version("c6611ad")


def test_the_live_server_can_read_the_old_versions_too(tmp_path):
    """The server gets the shop as one packed file, and unpacks it the way the Dockerfile says."""
    subprocess.run(["git", "clone", "-q", "shop.bundle", tmp_path / "shop"], check=True, capture_output=True)
    assert "checkout = 5\n" in Shop(tmp_path / "shop", "c6611ad5").read("c6611ad", "config/pinecart.toml")
