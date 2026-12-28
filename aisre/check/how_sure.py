"""How sure is it? Proven, not enough proof or ruled out. Code counts the receipts, and never asks the AI how sure it feels."""

import re
from typing import Any

from aisre.changes.reach import CAN
from aisre.check.enough_proof import against, kind, names, speaks_for, too_few
from aisre.check.to_blame import Cleared
from aisre.foundation.forms import Certainty, Receipt
from aisre.foundation.refused import Refused
from aisre.judge.weigh import Idea
from aisre.receipts.make import Receipts


def how_sure(idea: Idea, receipts: dict[int, Receipt], gone: Cleared | None, first: bool, problem: str | None) -> tuple[Certainty, str]:
    """problem: what keeps the first cause from being proven. Only the first one can be: the judge ranked the others lower."""
    if gone:
        return "ruled out", f"Code cleared it. {gone.why}"
    found, doubts = speaks_for(idea, receipts), against(idea, receipts)
    only_for, only_against = {one.number for one in found} - set(idea.receipts_against), set(doubts) - set(idea.receipts_for)
    if only_against and len(only_for) <= len(only_against):
        return "ruled out", f"{names(sorted(only_against))} speak{'s' * (len(only_against) == 1)} against it, and no more than that speaks for it"
    if first and problem is None and idea.family != "insufficient evidence":
        kinds = sorted({kind(one) for one in found})
        return "proven", f"{len(found)} receipts from {len(kinds)} kinds of records speak for it: {', '.join(kinds)}"
    if idea.separate and idea.family == "insufficient evidence" and not problem:
        return "not enough proof", "This is a separate problem, and no receipt shows its cause"
    return "not enough proof", (problem if first else too_few(idea, receipts)) or "Another cause fits the receipts better"


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+|\d+", text.lower()))


def _names(line: str, touched: str, settings: dict[str, Any]) -> bool:
    """Does an error line name what the change touched? A new number has to be in the line itself, such as size=5."""
    words, value = _words(line), settings.get(touched)
    if isinstance(value, int | float) and not isinstance(value, bool):
        return f"{value:g}" in words and bool(_words(touched) & words)
    return _words(touched.rpartition(".")[2]) <= words


def link_only_in_code(desk: Receipts, idea: Idea, reach: Receipt | None) -> str | None:
    """The link that no log shows. If the judge didn't name it, code does: no error line names what the change touched."""
    if idea.link_only_in_code or idea.change is None or reach is None or reach.value != CAN:
        return idea.link_only_in_code
    ways = [note.partition(". It touched ") for note in reach.notes if " -> " in note and ". It touched " in note]
    touched = list(dict.fromkeys(what for _, _, what in ways))
    try:
        settings, lines = desk.settings_of(idea.change), desk.errors()
    except Refused:  # nobody can say what the lines name, so nothing is claimed
        return None
    if not touched or any(_names(line, what, settings) for what in touched for line in lines):
        return None
    return f"No error line names {' or '.join(touched)}, which this change touched. The way from there to what fails stands only in the code, see R{reach.number}"
