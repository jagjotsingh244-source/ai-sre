"""The locked test set: four practice incidents that every new model or prompt has to pass before it works on a case.

    uv run python -m aisre.proof.locked_set                          what has passed so far, and whether today's version has
    uv run python -m aisre.proof.locked_set --real                   runs the four with the real AI. About $0.51
    uv run python -m aisre.proof.locked_set --real --model NAME      another model. It needs a price in the settings
    uv run python -m aisre.proof.locked_set --saved 4abb6d22         takes the saved real runs of that version. It costs nothing

To pass: 0 wrong blames and 4 of 4 right, as version 1 and version 2 always had. It stops at the first wrong blame, so a bad change is cheap.
If the AI doesn't answer, that's no result: the incident runs once more, and then the try isn't finished.
Every try is one more line in aisre/proof/locked_set.jsonl, the bad ones too. The app only works with what has passed.
The agent was built with these four. So passing shows that a change makes nothing worse, not that the agent is good.
"""

import argparse
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable, Iterable
from io import BytesIO
from pathlib import Path
from typing import Any

from aisre.foundation.cases import work_on
from aisre.foundation.forms import Alarm
from aisre.foundation.settings import Settings
from aisre.gateway.door import Send
from aisre.gateway.gemini import gemini
from aisre.gateway.money import may_start
from aisre.proof import run_all
from aisre.proof.fingerprint import PASSES, fingerprint, tries, why_not
from aisre.proof.practice import LOCKED
from aisre.proof.throwaway import throwaway_postgres
from aisre.timeline.store import Store

PROJECT = Path(__file__).parents[2]
NO_ANSWER = "The AI didn't answer"
KEPT = ("incident", "mark", "state", "why", "seconds", "usd")
Row = dict[str, Any]


def verdict(rows: Iterable[Row]) -> tuple[bool, bool, str]:
    """Is it finished, did it pass, and why."""
    marks = {row["incident"]: row["mark"] for row in rows}
    if wrong := [name for name, mark in marks.items() if mark == "wrong, but sure"]:
        return True, False, f"Refused at {wrong[0]}: it blamed something wrong, and was sure"
    if silent := [name for name in LOCKED if marks.get(name) in (None, "no result")]:
        return False, False, f"Not finished: no result for {', '.join(silent)}"
    right = sum(mark == "right" for mark in marks.values())
    return True, right == len(LOCKED), f"{right} of {len(LOCKED)} right, 0 wrong blames" + ("" if right == len(LOCKED) else ". All four have to be right")


def _row(name: str, model: str, thinking: str, rows: list[Row], code: str, real: bool, note: str) -> Row:
    finished, passed, why = verdict(rows)
    return {"at": run_all.now(), "fingerprint": name, "version": code, "model": model, "thinking": thinking, "real": real, "finished": finished, "passed": passed, "why": why, "note": note,
            "answers": [{part: row[part] for part in KEPT} for row in rows], "usd": round(sum(row["usd"] for row in rows), 4)}


def keep(row: Row, file: Path) -> Row:
    with file.open("a") as kept:
        kept.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def run(store: Store, settings: Settings, choose: Callable[[str], Send], file: Path = PASSES, real: bool = True) -> Row:
    """choose: the AI for each incident. store: an empty one, so no hint and nothing from another case can help."""
    settings = settings.model_copy(update={"ai_waits_minutes": ()})  # nobody waits here for an AI that's down
    rows: list[Row] = []
    for incident in LOCKED:
        if real and (no := may_start(store, settings)):
            print(no)
            break
        case, _ = store.add_case(Alarm.model_validate(json.loads((settings.incidents_folder / incident / "alert.json").read_text())))
        for again in (True, False):
            row = run_all.one(case, store, settings, choose(incident), real, "", work_on)
            silent = row["state"] == "stopped" and (row["why"] or "").startswith(NO_ANSWER)
            if not silent or not again:
                break
            store.start_again(case.number)
        rows.append(row | ({"mark": "no result"} if silent else {}))
        print(f"{incident}  {rows[-1]['mark']:15}  {row['state']:13}  {row['seconds']:6.1f} s  ${row['usd']:.3f}", flush=True)
        if row["mark"] == "wrong, but sure":
            break
    return keep(_row(fingerprint(settings), settings.ai_model, settings.ai_thinking, rows, run_all.version(), real, "run"), file)


def fingerprint_of(version: str) -> str:
    """What an older version of the code would call itself."""
    packed = subprocess.run(["git", "archive", version, "aisre"], cwd=PROJECT, capture_output=True, check=False)
    if packed.returncode:
        raise SystemExit(f"There's no version {version}")
    with tempfile.TemporaryDirectory() as place:
        with tarfile.open(fileobj=BytesIO(packed.stdout)) as files:
            files.extractall(place, filter="data")
        here = {name: value for name, value in os.environ.items() if not name.startswith("AI_")}
        return subprocess.run([sys.executable, "-P", str(Path(__file__).with_name("fingerprint.py"))], cwd=place, env=here | {"PYTHONPATH": place}, capture_output=True, text=True, check=True).stdout.strip()


def take_saved(version: str, settings: Settings, results: Path = run_all.RESULTS, file: Path = PASSES) -> Row:
    """The newest saved real run of each of the four, from one version. Only if that version had today's model and prompts."""
    rows = [json.loads(line) for line in results.read_text().splitlines()]
    found = {row["incident"]: row for row in rows if row["real"] and row["version"].partition(" ")[0] == version and row["incident"] in LOCKED}
    if len(found) < len(LOCKED):
        raise SystemExit(f"Version {version} has no saved real run of {', '.join(name for name in LOCKED if name not in found)}")
    name = fingerprint(settings)
    others = {(row["model"], row["thinking"]) for row in found.values()} - {(settings.ai_model, settings.ai_thinking)}
    if others or fingerprint_of(version) != name:
        raise SystemExit(f"Version {version} had another model or other prompts. So its runs say nothing about today's version")
    return keep(_row(name, settings.ai_model, settings.ai_thinking, [found[one] for one in LOCKED], version, True, "taken from saved real runs"), file)


def main(words: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="locked_set", description="Four locked incidents that every new model or prompt has to pass.")
    parser.add_argument("--real", action="store_true", help="runs them with the real AI. It costs money")
    parser.add_argument("--saved", metavar="VERSION", help="takes the saved real runs of that version")
    parser.add_argument("--model")
    parser.add_argument("--thinking")
    asked = parser.parse_args(words)
    settings = Settings(_env_file=None, passcode="only-for-this-terminal", database_url="none")
    settings = settings.model_copy(update={name: value for name, value in (("ai_model", asked.model), ("ai_thinking", asked.thinking)) if value})
    if settings.ai_model not in settings.usd_per_million_tokens:
        raise SystemExit(f"There's no price for {settings.ai_model} in the settings, so nobody can count what it costs")
    if asked.saved:
        row = take_saved(asked.saved, settings)
    elif asked.real:
        with throwaway_postgres() as address, Store(address.format("postgres")) as store:
            row = run(store, settings, lambda incident: gemini(settings))
        print(f"It cost ${row['usd']:.2f}. No database remembers that, so add it to usd_spent_outside in the settings")
    else:
        for one in tries():
            print(f"{one['at'][:10]}  {one['fingerprint']}  {one['model']}, {one['thinking']}  {'passed' if one['passed'] else 'not passed'}  {one['why']}")
        print(f"Today's version is {fingerprint(settings)}. {why_not(settings) or 'It has passed'}")
        return 0
    print(f"{row['fingerprint']}: {row['why']}")
    return 0 if row["passed"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
