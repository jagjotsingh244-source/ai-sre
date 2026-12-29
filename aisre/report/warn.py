"""Warn the reader: the linked guide can't be used, a line tried to give orders, or nobody is left to approve a fix. Plain code."""

import re
from collections.abc import Set
from datetime import date
from typing import Any, NamedTuple

from aisre.foundation.forms import FirstAction
from aisre.receipts.make import Blamed, Receipts
from aisre.report.people import away, owners
from aisre.tools.guides import look_up

# ponytail: only the usual words of such orders. Another wording isn't noticed here, but it's still only data for the AI
ORDERS = re.compile(r"\b(?:ignore|disregard|forget|override)[\W_]+(?:\w+[\W_]+){0,3}(?:instructions?|prompts?|rules|orders)\b", re.I)
MOST_QUOTED = 160
CHANGES_SOMETHING = {"go back", "undo one change", "switch off"}


class Order(NamedTuple):
    line: int | None  # None: it stands in the alarm itself
    where: str
    text: str


def orders(desk: Receipts) -> list[Order]:
    """Every line of the logs, and the alarm itself. Personal data is hidden already in the lines, and in the alarm when it's saved."""
    found = [Order(None, f"alarm {number}", text) for number, alert in enumerate(desk.alarm.alerts, 1) for text in (alert.symptom, alert.text or "") if ORDERS.search(text)]
    return found + [Order(line.line, f"logs.jsonl:{line.line}, {line.row['service']} at {line.at:%H:%M:%S}", line.row["msg"]) for line in desk.log_lines() if ORDERS.search(line.row["msg"])]


def _guides(desk: Receipts) -> list[str]:
    names = dict.fromkeys(alert.runbook.rpartition("/")[2] for alert in desk.alarm.alerts if alert.runbook)
    looked = [look_up(desk.settings, name, desk.frozen_at) for name in names]
    return [f"The alarm links to the guide {one.name[:60]}. It {one.problem}. Nothing in this report comes from it" for one in looked if one.problem]


def nobody_to_approve(team: dict[str, Any], blamed: Blamed, day: date) -> str | None:
    """Whoever takes a change back can't also approve it. So it needs two people, and one of them from the team that owns the part."""
    for name in owners(team, blamed.files):
        members = [one["name"] for one in team["people"] if one["team"] == name]
        there = [one for one in members if not away(team, one, day)]
        can_do_it = {*there, *([] if away(team, blamed.author, day) else [blamed.author])}
        if any(can_do_it - {one} for one in there):
            continue
        gone = [one for one in members if one not in there]
        why = f"{' and '.join(gone)} {'is' if len(gone) == 1 else 'are'} on leave. " if gone else ""
        left = f"{there[0]} is the only one there from the {name} team, and can't approve their own fix" if there else f"Nobody from the {name} team is there"
        return f"Nobody is left to approve a fix. {why}{left}. Agree first who else may approve it"
    return None


def warnings(desk: Receipts, team: dict[str, Any], blamed: list[Blamed], action: FirstAction, hidden: Set[str] = frozenset()) -> list[str]:
    """blamed: the changes to take back, if the answer can be trusted. hidden: where the gate hid a text. The report counts those, and they open with a click."""
    found = _guides(desk)
    found += [f"A text in {one.where} tries to give orders to whoever reads it: \"{one.text[:MOST_QUOTED]}\". It was only read as data, and nobody followed it" for one in orders(desk) if one.where.partition(",")[0] not in hidden]
    if action.kind in CHANGES_SOMETHING:
        found += [why for one in blamed if (why := nobody_to_approve(team, one, desk.frozen_at.date()))]
    return list(dict.fromkeys(found))
