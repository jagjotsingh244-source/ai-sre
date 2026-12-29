"""The sealed exam: four incidents that nobody opened while this was built. Only the project's owner runs and scores it, and only once.

    uv run python -m aisre.proof.exam run ~/exam --code ~/shop.bundle --expect 3
    uv run python -m aisre.proof.exam run ~/exam --code ~/shop.bundle --expect 3 --version-3
    uv run python -m aisre.proof.exam score ~/exam ~/key.json
    uv run python -m aisre.proof.exam keep ~/exam             there is no key yet: only seconds, cost and how many were answered

--version-3 is the finished version 3, once. Only the agent takes it again: the simple prompt hasn't changed.
~/exam holds the four incident folders. ~/shop.bundle is the shop's code with their versions: the one in this project
leaves them out. It's unpacked only for the run. --expect is how many of them you think it gets right. Say it before you know.
The exam, the key and the answers all stay outside this project. Only the marks come in, as exam 1 to 4: what somebody
could learn from a cause or a name isn't in there. Nobody tunes the agent on the result.
"""

import argparse
import csv
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aisre.changes.shop import Shop
from aisre.foundation.cases import work_on
from aisre.foundation.forms import Alarm
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.foundation.whole_case import show
from aisre.gateway.door import Send
from aisre.gateway.gemini import gemini
from aisre.gateway.money import may_start
from aisre.intake.clock import freeze
from aisre.proof.practice import INCIDENTS
from aisre.proof.run_all import now, one, version
from aisre.proof.simple_rival import ask_once
from aisre.proof.throwaway import throwaway_postgres
from aisre.timeline.store import Store

PROJECT = Path(__file__).resolve().parents[2]
SCORES, RUNS = Path(__file__).parent / "exam.jsonl", Path(__file__).parent / "exam_runs.jsonl"  # RUNS: as long as nobody could score it
INCIDENTS_IN_IT = 4
SENTENCE = "this is my exam"
WORK = {"agent": work_on, "rival": ask_once}
THIRD = {"v3": work_on}  # version 3, once
Choose = Callable[[str, bool], Send]


class No(Exception):
    pass


def at_a_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def outside(path: Path, what: str) -> Path:
    path = path.expanduser().resolve()
    if path.is_relative_to(PROJECT):
        raise No(f"{what} has to stay outside this project. Move it somewhere else first")
    return path


def exam_folder(path: Path) -> tuple[Path, list[str]]:
    folder = outside(path, "The exam")
    if not folder.is_dir():
        raise No(f"There's no folder {folder}")
    names = sorted(one.parent.name for one in folder.glob("INC-*/alert.json") if one.parent.name not in INCIDENTS)
    if len(names) != INCIDENTS_IN_IT:
        raise No(f"There are {len(names)} incidents in {folder} that aren't practice ones, and the exam has {INCIDENTS_IN_IT}")
    return folder, names


def _rows(file: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in file.read_text().splitlines()] if file.is_file() else []


def _alarm(folder: Path, name: str) -> Alarm:
    return Alarm.model_validate(json.loads((folder / name / "alert.json").read_text()))


def unpacked(code: Path, folder: Path) -> Path:
    """The shop's whole history. All its versions, not only the ones on a branch."""
    for command in (["init", "-q", str(folder)], ["-C", str(folder), "fetch", "-q", "--update-head-ok", str(code), "+refs/*:refs/*"]):
        if subprocess.run(["git", *command], capture_output=True, check=False).returncode:
            raise No(f"{code} can't be read as the shop's code")
    return folder


def all_versions_there(folder: Path, names: list[str], shop: Path) -> None:
    """Checked before anything is paid for. It says which exam, and nothing that's in it."""
    missing = []
    for number, name in enumerate(names, 1):
        try:
            Shop(shop, freeze(_alarm(folder, name), folder / name).live_version).live  # noqa: B018 - it's refused if it isn't there
        except Refused:
            missing.append(f"exam {number}")
    if missing:
        raise No(f"The shop's code doesn't have the version that was live in {', '.join(missing)}. Nothing was started")


def _results(folder: Path) -> list[Path]:
    """The first run, and the second one if there had to be one."""
    return [outside(folder.parent / name, "What it answers") for name in ("exam-results", "exam-results-2")]


def _third(folder: Path) -> Path:
    return outside(folder.parent / "exam-results-v3", "What it answers")


def run(path: Path, code: Path, expect: int, again: str | None, choose: Choose | None, version_3: bool = False) -> int:
    folder, names = exam_folder(path)
    code = outside(code, "The code with the exam's versions")
    with tempfile.TemporaryDirectory() as place:
        shop = unpacked(code, Path(place) / "shop")
        all_versions_there(folder, names, shop)
        return _run(folder, names, shop, expect, again, choose, version_3)


def _run(folder: Path, names: list[str], shop: Path, expect: int, again: str | None, choose: Choose | None, version_3: bool) -> int:
    first, second = _results(folder)
    if again and len(_rows(first / "answers.jsonl")) < len(names) * len(WORK):
        raise No("The first run isn't finished, so there's no second one")
    if again and version_3:
        raise No("Version 3 takes it only once")
    results, takes = (_third(folder), THIRD) if version_3 else (second if again else first, WORK)
    answers = results / "answers.jsonl"
    done = {(row["incident"], row["who"]) for row in _rows(answers)}
    left = [(name, who) for name in names for who in takes if (name, who) not in done]
    if not left:
        raise No(f"This exam was run already, and it runs only once. The answers are in {results}")
    print(f"{'Version 3 gets' if version_3 else 'The agent and the simple rival get'} {len(names)} incidents{'' if version_3 else ' each'}. {len(left)} answers are left, for about ${0.15 * len(left):.2f}. You expect {expect} right.")
    if input(f'Type "{SENTENCE}" to start: ').strip() != SENTENCE:
        raise No("Nothing was started")
    results.mkdir(exist_ok=True)
    built = version()
    for who, work in takes.items():  # each with a database of its own: the same alarm would open only one case
        paid = sum(row["usd_paid"] for row in _rows(answers))
        with throwaway_postgres() as address:
            settings = Settings(_env_file=None, passcode="only-for-this-terminal", database_url=address.format("postgres"), incidents_folder=folder, shop_folder=shop)
            settings = settings.model_copy(update={"usd_spent_outside": settings.usd_spent_outside + paid})
            with Store(settings.database_url.get_secret_value()) as store:
                for name in (name for name in names if (name, who) in left):
                    if choose is None and (no := may_start(store, settings)):
                        raise No(no)
                    case, _ = store.add_case(_alarm(folder, name))
                    row = one(case, store, settings, choose(name, who == "rival") if choose else gemini(settings), choose is None, built, work)
                    with answers.open("a") as file:
                        file.write(json.dumps(row | {"who": who, "expected": expect, "again": again, "mark": None}, ensure_ascii=False) + "\n")
                    with (results / f"{name}-{who}.txt").open("w") as file:
                        show(store, case.number, file)
                    print(f"Exam {names.index(name) + 1}, {who}: {row['state']}, {row['seconds']:.0f} s, ${row['usd']:.2f}", flush=True)
    paid = sum(row["usd_paid"] for row in _rows(answers))
    print(f"\nDone. The answers are in {results}. It cost ${paid:.2f}: add that to usd_spent_outside in the settings. Now score it.")
    return 0


def part_of(text: str, name: str) -> str | None:
    """What the key says about one incident. Nobody knows how the key is written, so it takes JSON, a table or plain text."""
    try:
        key = json.loads(text)
    except ValueError:
        key = None
    if isinstance(key, dict) and name in key:
        return json.dumps(key[name], indent=2, ensure_ascii=False)
    if isinstance(key, dict):  # one level deeper, such as {"incidents": [...]}
        key = next((inside for inside in key.values() if isinstance(inside, (list, dict)) and name in json.dumps(inside)), None)
        if isinstance(key, dict) and name in key:
            return json.dumps(key[name], indent=2, ensure_ascii=False)
    if isinstance(key, list):
        found = [entry for entry in key if name in json.dumps(entry)]
        return json.dumps(found[0], indent=2, ensure_ascii=False) if found else None
    lines = text.splitlines()
    if lines and "," in lines[0] and (row := next((row for row in csv.DictReader(lines) if name in row.values()), None)):
        return "\n".join(f"{column}: {value}" for column, value in row.items())
    start = next((number for number, line in enumerate(lines) if name in line), None)
    if start is None:
        return None
    end = next((number for number in range(start + 1, len(lines)) if re.search(r"INC-\d{3}", lines[number].replace(name, ""))), len(lines))
    return "\n".join(lines[start:end])


def marks_for(state: str) -> list[str]:
    """Whoever says "can't tell" never blamed anybody. So "wrong, but sure" isn't on offer there."""
    return {"cause found": ["right", "partly", "wrong, but sure"], "can't tell": ["right", "can't tell"]}.get(state, ["no answer"])


def _choose(offered: list[str]) -> str:
    while len(offered) > 1:
        said = input(f"Your mark ({' / '.join(offered)}): ").strip().lower()
        if said and (found := [mark for mark in offered if mark.startswith(said)]):
            return found[0]
    return offered[0]


def _all_runs(folder: Path) -> list[list[dict[str, Any]]]:
    return [rows for place in _results(folder) if (rows := _rows(place / "answers.jsonl"))] or [[]]


def _kept(row: dict[str, Any], run: int, names: list[str], mark: str | None = None) -> dict[str, Any]:
    """What may come into the project: no name and no cause."""
    mark = mark or ("no answer" if marks_for(row["state"]) == ["no answer"] else "not marked")
    return {name: row[name] for name in ("at", "version", "model", "who", "state", "seconds", "usd", "expected")} | {
        "again": row.get("again"), "run": run, "exam": names.index(row["incident"]) + 1, "mark": mark}


def _write(file: Path, rows: list[dict[str, Any]]) -> None:
    file.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    print(f"Kept in {file}. Now write them into the README and the results: uv run python -m aisre.proof.scores")


def keep(path: Path) -> int:
    """Without a key. It opens no incident and prints nothing that was said."""
    folder, names = exam_folder(path)
    runs = _all_runs(folder)
    if len(runs[-1]) != len(names) * len(WORK):
        raise No("Run the exam to its end first")
    if len(third := _rows(_third(folder) / "answers.jsonl")) not in (0, len(names)):
        raise No("Run the exam with version 3 to its end first")
    _write(RUNS, [_kept(row, number, names) for number, rows in [*enumerate(runs, 1), (3, third)] for row in rows])
    return 0


def score(path: Path, key_file: Path) -> int:
    folder, names = exam_folder(path)
    key_file = outside(key_file, "The answer key")
    if not key_file.is_file():
        raise No(f"There's no file {key_file}")
    runs = _all_runs(folder)
    rows = {(row["incident"], row["who"]): row for row in runs[-1]}
    if len(rows) != len(names) * len(WORK):
        raise No(f"{len(rows)} of {len(names) * len(WORK)} answers are there. Run the exam to its end first")
    if len(third := _rows(_third(folder) / "answers.jsonl")) not in (0, len(names)):
        raise No("Run the exam with version 3 to its end first")
    before = _rows(SCORES)
    there = {row["who"] for row in before}
    left = [who for who in (*WORK, *(THIRD if third else ())) if who not in there]
    if not left:
        raise No(f"It's scored already: {SCORES}")
    rows |= {(row["incident"], row["who"]): row for row in third}
    key = key_file.read_text()
    kept = []
    for number, name in enumerate(names, 1):
        print(f"\n===== Exam {number}, {name}\nTHE KEY SAYS\n{part_of(key, name) or 'Nothing I can find. Look into the key yourself'}")
        for who in left:
            row = rows[name, who]
            print(f"\n{who.upper()} SAYS: {row['state']}", *(f"\n  {cause['sentence']} (change: {cause['change'] or 'none'}, {cause['certainty']})" for cause in row["causes"]), *([f"\n  {row['why']}"] if row["why"] else []))
            kept.append(_kept(row, 3 if who in THIRD else len(runs), names, _choose(marks_for(row["state"]))))
    for who in left:
        marks = [row["mark"] for row in kept if row["who"] == who]
        print(f"\n{who}: {marks.count('right')} of {len(marks)} right, {marks.count('wrong, but sure')} wrong but sure")
    if input('Type "yes" to keep these marks. They can\'t be changed later: ').strip().lower() != "yes":
        raise No("Nothing was kept")
    for number, earlier in enumerate([] if before else runs[:-1], 1):  # it's kept too, but only the last run is the score
        kept += [_kept(row, number, names) for row in earlier]
    _write(SCORES, before + kept)
    return 0


def main(words: list[str], choose: Choose | None = None) -> int:
    """choose: a fake AI for each incident, for the tests."""
    parser = argparse.ArgumentParser(prog="exam", description="The sealed exam. Only the project's owner runs and scores it.")
    commands = parser.add_subparsers(dest="command", required=True)
    runs, scores, keeps = commands.add_parser("run"), commands.add_parser("score"), commands.add_parser("keep")
    for command in (runs, scores, keeps):
        command.add_argument("folder", type=Path, help="the folder that holds the four incident folders, outside this project")
    runs.add_argument("--code", type=Path, required=True, help="the shop's code with the exam's versions, as a git bundle outside this project")
    runs.add_argument("--again", metavar="WHY", help="a second run, only if the first one was set up wrong. Why? It's shown on the scoreboard")
    runs.add_argument("--version-3", action="store_true", help="the finished version 3 takes it once, without the simple prompt")
    runs.add_argument("--expect", type=int, choices=range(INCIDENTS_IN_IT + 1), required=True, help="how many of the 4 you expect to be right")
    scores.add_argument("key", type=Path, help="the answer key, outside this project")
    asked = parser.parse_args(words)
    try:
        if asked.command == "keep":
            return keep(asked.folder)
        if not at_a_terminal():
            raise No("Only you run and score the exam, by hand in a terminal")
        return run(asked.folder, asked.code, asked.expect, asked.again, choose, asked.version_3) if asked.command == "run" else score(asked.folder, asked.key)
    except No as no:
        print(no)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
