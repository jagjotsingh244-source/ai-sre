"""The nine saved cases, with every sentence that was looked up in the records by hand."""

import json
from functools import cache

from aisre.check.receipts_real import PARTS
from aisre.check.same_number import SameNumber
from aisre.foundation.forms import Receipt
from aisre.proof import run_all
from aisre.timeline.saved import Saved
from tests.step6.practice import desk

MARKS = [one for one in map(json.loads, (run_all.HERE / "claims.jsonl").read_text().splitlines()) if one["who"] == "agent"]


@cache
def saved(name) -> dict:
    return json.loads((Saved().folder / f"{name}.json").read_text())


@cache
def checker(name) -> SameNumber:
    """The receipts of the saved case, but the ones about the alarms as they're made today."""
    receipts = [Receipt(**one) for one in saved(name)["receipts"]]
    here = desk(name, case=receipts[0].case)
    today = [here.measure(one.question, one.tool, **one.asked, rang=True).model_copy(update={"number": one.number}) if one.tool in ("list_alarms", "read_alarms") else one for one in receipts]
    return SameNumber(here, today)


def named_by(name, claim) -> list[int]:
    """The receipts a looked-up sentence names. claim: its place, such as how_bad.4 or cause.1.explained.2"""
    part, place, *more = claim.split(".")
    if part in PARTS:
        return saved(name)["reports"][-1][part][int(place) - 1]["receipts"]
    cause = saved(name)["causes"][int(place) - 1]
    return cause["explained"][int(more[1]) - 1]["receipts"] if more else [*cause["receipts_for"], *cause["receipts_against"]]


def says(one) -> str | None:
    """What the check says about one of these sentences."""
    same, named = checker(one["incident"]), named_by(one["incident"], one["claim"])
    return same.problem(one["text"], named) or same.misplaced(one["text"], named)
