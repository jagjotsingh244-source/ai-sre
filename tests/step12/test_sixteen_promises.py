"""All promises with one command. The first ten are asked over the link. The others run as tests on this Mac, because only it has the practice shop.

Each of version 2's six is broken on purpose once: one real line of the code is changed in a throwaway copy, and the command has to say which promise it was."""

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from aisre.proof import promises
from aisre.proof.promises import ON_THIS_MAC, main, on_this_mac

HERE = Path(__file__).parents[2]
BROKEN = {
    11: ("check/each_alarm.py", 'return ends("couldn\'t be done", f"{alarm}', 'return ends("passed", f"{alarm}'),
    12: ("intake/worker.py", "self._store.cut_off(self._goes_on)", "self._store.cut_off(0)"),
    13: ("gate/lines.py", 'allowed=said == "allow"', 'allowed=said != "refuse"'),
    14: ("lab/lab.py", "if after.failed or not after.tests", "if not after.tests"),
    15: ("approvals/rules.py", "if first and not first.at <= now < first.until:", "if False:"),
    16: ("recovery/count.py", "FAILS = 0.01", "FAILS = 2"),
}


def broken_copy(folder: Path, number: int, broken: dict[int, tuple[str, str, str]]) -> Path:
    """The code with one changed line. The practice records are only linked, never copied or changed."""
    there = folder / f"promise {number}"
    for part in ("aisre", "tests"):
        shutil.copytree(HERE / part, there / part, ignore=shutil.ignore_patterns("node_modules", "__pycache__", "dist"))
    shutil.copy(HERE / "pyproject.toml", there)
    (there / "environment").symlink_to(HERE / "environment")
    git = ["git", "-C", there, "-c", "user.name=test", "-c", "user.email=test@example.com"]  # some of them ask which version this is
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "a copy"], check=True)
    file, old, new = broken[number]
    code = (there / "aisre" / file).read_text()
    assert code.count(old) == 1, f"{file} has changed: {old}"
    (there / "aisre" / file).write_text(code.replace(old, new))
    return there


def test_all_six_are_kept_and_each_broken_one_is_named(tmp_path):
    """One test, because it starts many. The neighbour next to the broken one still holds."""
    assert list(ON_THIS_MAC)[:6] == list(range(11, 17))
    assert [(row["number"], row["problems"], row["mac"]) for row in on_this_mac(range(11, 17))] == [(number, [], True) for number in range(11, 17)]
    beside = {11: 16, 12: 16, 13: 11, 14: 11, 15: 14, 16: 11}
    with ThreadPoolExecutor(3) as together:
        ran = list(together.map(lambda number: on_this_mac([number, beside[number]], broken_copy(tmp_path, number, BROKEN)), BROKEN))
    for number, rows in zip(BROKEN, ran):
        kept = {row["number"]: not row["problems"] for row in rows}
        assert kept == {number: False, beside[number]: True}, (number, rows)


def test_a_promise_that_nobody_could_check_is_not_kept(tmp_path):
    [row] = on_this_mac([14], tmp_path)
    assert row["problems"] and "couldn't be checked" in row["problems"][0]


@pytest.fixture
def quiet(monkeypatch, tmp_path):
    good = lambda numbers, **more: [{"number": n, "text": "x", "problems": [], **more} for n in numbers]
    monkeypatch.setattr(promises, "RESULTS", tmp_path / "promises.jsonl")
    monkeypatch.setattr(promises, "check", lambda ask, live=False: good(range(1, 11)))
    monkeypatch.setattr(promises, "on_this_mac", lambda: good(range(11, 21), mac=True))


def test_one_command_checks_all_of_them(quiet, capsys):
    assert main([]) == 0
    said = capsys.readouterr().out
    assert "10 of 10 kept, on https://" in said and "10 of 10 kept, on this Mac" in said
    [kept] = map(json.loads, promises.RESULTS.read_text().splitlines())
    assert [row["number"] for row in kept["promises"]] == list(range(1, 21))


def test_one_broken_new_promise_and_the_command_fails(quiet, capsys, monkeypatch):
    monkeypatch.setattr(promises, "on_this_mac", lambda: [{"number": 13, "text": "x", "problems": ["a line got through"], "mac": True}])
    assert main([]) == 1 and "13  broken" in capsys.readouterr().out
