"""Fail the same way first. A fix only counts if the copy fails like the shop without it, and nobody fails with it.

An innocent change can't pass: taking it back leaves the failure where it was. A copy that never failed proves nothing.
"""

import json
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aisre.lab.undo import Workshop
from aisre.foundation.forms import Fix, NotOffered, Tested, Tried
from aisre.foundation.records import Row
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.lab.fingerprint import fingerprint
from aisre.lab.ideas import Idea, ideas
from aisre.lab.room import DockerOff, in_a_room, ready
from aisre.receipts.make import Receipts
from aisre.report.people import who_to_call
from aisre.tools.groups import _order
from aisre.tools.logs import kind_of, says

WRONG_AMOUNT = "charged a wrong amount"
Room = Callable[[Workshop, str, Settings, bool], dict[str, Any]]


def _kind(text: str) -> str:
    return kind_of(says(Row(1, datetime.now(UTC), {"msg": text})))


def signs(desk: Receipts) -> set[str]:
    """How the shop itself failed: the kinds of its error lines, and orders that were charged a wrong amount."""
    found = {_kind(text) for text in desk.errors()}
    if any((order := _order(line)) and order.wrong for line in desk.log_lines()):
        found.add(WRONG_AMOUNT)
    return found


def _tested(told: dict[str, Any], seconds: float) -> Tested:
    kinds = sorted({_kind(text) for errors in told["failed"] for text in errors})
    return Tested(failed=len(told["failed"]), customers=told["customers"], errors=kinds, tests=told["tests"]["ran"], tests_passed=told["tests"]["passed"], seconds=round(seconds, 1))


def _undoing(idea: Idea, live: str) -> str:
    if idea.kind == "switch off":
        return f"Switch {idea.target} on again. That's a new fix, and it needs two new yeses."
    return f"Go to version {live[:8]} again. That's a new fix, and it needs two new yeses."


def find_fix(desk: Receipts, blamed: str, folder: Path, shop: str, settings: Settings, room: Room = in_a_room, refused: frozenset[str] = frozenset()) -> Tried:
    """folder: the shop's own. It's only copied, never changed. refused: the files that a person already said no to. Raises DockerOff if no copy can be made right now."""
    began = time.monotonic()
    if room is in_a_room:
        ready(settings)
    with tempfile.TemporaryDirectory(prefix="aisre-lab-") as own:
        work = Workshop(folder, Path(own) / "history")
        fix, no = _try(desk, blamed, work, shop, settings, room, refused)
    team = json.loads(settings.team_file.read_text())
    call = [] if fix else who_to_call(team, desk.alarm, desk.frozen_at.date(), desk.blamed(blamed).files)
    return Tried(fix=fix, not_offered=no, call=call, at=datetime.now(UTC), seconds=round(time.monotonic() - began, 1))


def _try(desk: Receipts, blamed: str, work: Workshop, shop: str, settings: Settings, room: Room, refused: frozenset[str]) -> tuple[Fix | None, list[NotOffered]]:
    live, own = desk.shop.live, signs(desk)
    found, no = ideas(desk, blamed, work)
    names = {"go back": "Go back to version {}", "undo one change": "Undo only change {}", "switch off": "Switch off {}"}
    name = lambda idea: names[idea.kind].format(idea.target if idea.kind == "switch off" else idea.target[:8])

    no += [NotOffered(what=name(idea), why="You said no to it") for idea in found if idea.files in refused]
    found = [idea for idea in found if idea.files not in refused]
    if refused and not found:
        return None, no

    def test(files: str, rush: bool) -> Tested:
        start = time.monotonic()
        return _tested(room(work, files, settings, rush), time.monotonic() - start)

    before, rush = test(work.files_of(live), False), False
    if before.failed == 0:  # some failures only come when it's busy
        before, rush = test(work.files_of(live), True), True
    if before.failed == 0 or not own & set(before.errors):
        why = "The copy never failed, so it can't show that a fix helps" if before.failed == 0 else "The copy failed with another error than the shop, so it can't show that a fix helps"
        return None, [*no, *(NotOffered(what=name(idea), why=why) for idea in found)]
    for idea in found:
        try:
            after = test(idea.files, rush)
        except DockerOff:
            raise
        except Refused as why:
            no.append(NotOffered(what=name(idea), why=str(why)))
            continue
        if after.failed or not after.tests or not after.tests_passed:
            alone = ". So this change alone isn't the cause" if idea.kind == "undo one change" else ""
            no.append(NotOffered(what=name(idea), why=f"With it, {after.failed} of {after.customers} customers still failed in the copy{alone}" if after.failed else "The shop's own tests don't pass with it"))
            continue
        return Fix(kind=idea.kind, target=idea.target, diff=idea.diff, for_version=live, result=idea.files, shop=shop, goes_back=idea.goes_back, how_to_undo=_undoing(idea, live),
                   before=before, after=after, rush=rush, fingerprint=fingerprint(idea.kind, idea.diff, live, shop, before, after)), no
    return None, no
