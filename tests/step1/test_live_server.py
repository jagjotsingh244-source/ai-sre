"""What goes up to the live server, and how it runs there."""

import re
import subprocess
from pathlib import Path

import pytest

FOUNDATION = Path("aisre/foundation")
PRACTICE = {f"INC-{n:03}" for n in (1, 2, 3, 4, 5, 7, 8, 10, 13)}
EXAM = Path("environment/eval/heldout.txt").read_text().split()  # only their numbers


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    folder = tmp_path_factory.mktemp("package")
    subprocess.run(["sh", FOUNDATION / "pack.sh", folder], check=True)
    return folder


def test_only_the_app_the_records_and_the_shop_go_up(package):
    assert {p.name for p in package.iterdir()} == {
        "Dockerfile", "aisre", "environment", "pyproject.toml", "shop.bundle", "uv.lock"}
    assert {p.name for p in (package / "environment").iterdir()} == {"incidents", "runbooks", "team.json"}
    assert {p.name for p in (package / "environment/incidents").iterdir()} == PRACTICE


def test_no_keys_and_no_exam_go_up(package):
    assert len(EXAM) == 4 and not PRACTICE & set(EXAM)
    for file in package.rglob("*"):
        assert not file.name.startswith(".env"), file
        assert "answer" not in file.name.lower(), file
        if file.is_file():
            text = file.read_bytes()
            assert not any(number.encode() in text for number in EXAM), file.relative_to(package)


def test_the_shops_history_does_not_name_the_exam(package, tmp_path):
    subprocess.run(["git", "clone", "-q", package / "shop.bundle", tmp_path / "shop"], check=True)
    history = subprocess.run(["git", "log", "--all", "-p"], cwd=tmp_path / "shop", check=True, capture_output=True).stdout
    assert history.count(b"\ncommit ") == 62  # 63 versions, and the first line has no line break before it
    assert not any(number.encode() in history for number in EXAM)


def test_one_copy_that_keeps_working_after_it_answered():
    command = (FOUNDATION / "deploy.sh").read_text()
    for rule in ("--max 1", "--no-cpu-throttling", "--project pinecart-ai-sre"):
        assert re.search(rf"{rule}\b", command), rule
