"""Six bad answers, one for each check. They're the tempting wrong answers of the practice incidents."""

import json
import shutil
from typing import Any, NamedTuple

from aisre.receipts.make import Receipts
from tests.step2.practice import SETTINGS, alarm, folder, frozen
from tests.step4.practice import pick, round_of
from tests.step5.practice import idea, run, said, verdict

NOTHING_PICKED = [round_of(done=True, favourite=None)]
LOOKED_AT_THE_DATABASE = [round_of(pick("read_number", service="postgres", number="cpu_pct", would_sink="It's far from busy")), round_of(done=True, sink_test=6)]
EMPTY = {"noticed": [], "happened": [], "how_bad": [], "how_we_know": [], "not_the_cause": [], "not_checked": []}


def answer(*causes, **more) -> dict[str, Any]:
    """A judge's answer with nothing in it but its causes, so a test sees only the one thing it's about."""
    return verdict(**EMPTY | {"causes": list(causes), "fault_in": None} | more)


class Bad(NamedTuple):
    incident: str
    rounds: list[dict]
    judged: dict[str, Any]
    state: str
    why: str  # what the check says. Each one has its own reason


BAD = {
    "same number twice": Bad("INC-002", NOTHING_PICKED, answer(
        idea("The card company stopped answering", family="dependency down", change=None, receipts_for=[2, 3]),
        action="call someone", how_bad=[said("All 799 errors say that the card company timed out.", 3)]), "checks failed", "799 isn't on R3"),
    "is the time right": Bad("INC-002 with a late change", NOTHING_PICKED, answer(
        idea("A new version cut the time limit for card payments", change="9667caa", receipts_for=[2, 3, 4])), "checks failed", "after the trouble had started"),
    "can it be to blame": Bad("INC-004", NOTHING_PICKED, answer(
        idea("The new version of the catalog broke card payments", family="code regression", change="f9aa74f", receipts_for=[2, 3, 4])), "checks failed", "can't reach what fails"),
    "is it enough proof": Bad("INC-003", NOTHING_PICKED, answer(
        idea("The archive job at night slowed the database down", family="degradation", change=None, receipts_for=[2, 3]), action="call someone"), "can't tell", "18 of the 18 bad minutes"),
    "how sure is it": Bad("INC-010", LOOKED_AT_THE_DATABASE, answer(
        idea("The database is too busy", family="degradation", change=None, receipts_for=[1, 3], receipts_against=[6]), action="call someone"), "can't tell", "R6 speaks against it"),
    "is the action real": Bad("INC-010", NOTHING_PICKED, answer(
        idea(receipts_for=[3, 4]), action="switch off", switch="flags.every_service"), "checks failed", "no switch called flags.every_service"),
}


def late_change(tmp_path):
    """INC-002 in a folder of its own, where the new version went live a minute after the first error."""
    shutil.copytree(folder("INC-002"), tmp_path / "INC-002")
    file = tmp_path / "INC-002" / "deploys.jsonl"
    text = file.read_text()
    assert "2026-09-16T13:30:12Z" in text
    file.write_text(text.replace("2026-09-16T13:30:12Z", "2026-09-16T13:31:43Z"))
    return tmp_path


def try_bad(name, store, settings, tmp_path, *judged):
    bad = BAD[name]
    if "late" in bad.incident:
        settings = settings.model_copy(update={"incidents_folder": late_change(tmp_path)})
    return run(store, settings, *(judged or [bad.judged, bad.judged]), name=bad.incident[:7], rounds=bad.rounds)


def desk(name, **more) -> Receipts:
    return Receipts(alarm(name), folder(name), frozen(name).at, frozen(name).live_version, SETTINGS, **more)


def shown(store) -> str:
    """Everything a human can read about the case."""
    return json.dumps([one.model_dump(mode="json") for one in (*store.causes(1), *store.reports(1), *store.steps(1))], ensure_ascii=False)
