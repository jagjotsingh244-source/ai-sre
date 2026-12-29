"""Is it enough proof? Counted, not felt. Each rule says in numbers what's missing. One is enough for "can't tell".

1. Fewer than 2 receipts from 2 different kinds of records, or none of them is a log or a number.
2. More than half of the bad minutes have no logs or no numbers.
3. Two causes are equally likely.
4. Something speaks against the cause, and nothing explains it. A change that isn't cleared speaks against
   every answer that blames no change, until the answer says why it's not that one.
"""

from collections.abc import Iterable

from aisre.changes.reach import CAN, CANNOT
from aisre.foundation.forms import CheckResult, NextTo, Receipt
from aisre.judge.weigh import Idea, Verdict
from aisre.receipts.fine import not_checked
from aisre.receipts.make import Receipts

THERE, ENOUGH = "Are the records of the bad minutes there?", "Is it enough proof?"
KINDS = {"logs.jsonl": "logs", "metrics.csv": "numbers", "deploys.jsonl": "new versions", "alert.json": "alarms"}
MEASURED = {"logs", "numbers"}
# What's missing, that a change isn't cleared, which alarms went off, and what a team advises. None of that shows a cause
PROVES_NOTHING = {"find_gaps", "can_reach", "list_alarms", "read_guide"}
FOUND_NOTHING = {None, "0 lines", "No error line", "No bad minute", "No new version"}


def kind(receipt: Receipt) -> str:
    return KINDS.get(receipt.file, "code" if receipt.file.startswith("shop ") else receipt.file)


def counts(receipt: Receipt) -> bool:
    return receipt.tool not in PROVES_NOTHING and receipt.value not in FOUND_NOTHING


def names(receipts: Iterable[int]) -> str:
    return " and ".join(f"R{number}" for number in receipts)


def speaks_for(idea: Idea, receipts: dict[int, Receipt]) -> list[Receipt]:
    return [receipts[number] for number in dict.fromkeys(idea.receipts_for) if number in receipts and counts(receipts[number])]


def against(idea: Idea, receipts: dict[int, Receipt]) -> list[int]:
    """What speaks against it and nothing explains. Each one needs its own explanation, with another receipt."""
    doubts = [number for number in dict.fromkeys(idea.receipts_against) if number in receipts]
    explained = {one.explains for one in idea.explained if set(one.receipts) - set(doubts) and set(one.receipts) <= receipts.keys()
                 and not not_checked(one.text, [receipts[number] for number in one.receipts])}  # "not checked" isn't "fine"
    return [number for number in doubts if number not in explained]


def too_few(idea: Idea, receipts: dict[int, Receipt]) -> str | None:
    kinds = [kind(one) for one in speaks_for(idea, receipts)]
    if len(kinds) >= 2 and len(set(kinds)) >= 2 and MEASURED & set(kinds):
        return None
    have = f"Only {len(kinds)} receipt{'s' * (len(kinds) != 1)} from {' and '.join(sorted(set(kinds)))}" if kinds else "No receipt that counts"
    return f"{have} speak{'s' * (len(kinds) < 2)} for it. It takes 2 from 2 kinds of records, and one has to be a log or a number"


def records_there(desk: Receipts, receipts: dict[int, Receipt]) -> CheckResult:
    counted = desk.unseen()
    if counted is None:
        return CheckResult(name=THERE, ending="couldn't be done", why="A whole file of the records is gone")
    gone, bad, gaps = counted
    if gone * 2 <= bad:
        return CheckResult(name=THERE, ending="passed", why=f"{bad - gone} of the {bad} bad minutes have logs and numbers")
    looked = [number for number, one in receipts.items() if one.tool == "find_gaps"][-1:]
    return CheckResult(name=THERE, ending="failed", why=f"{gone} of the {bad} bad minutes have no logs or no numbers. The records are missing for {gaps}{f', see R{looked[0]}' if looked else ''}")


def not_ruled_out(verdict: Verdict, side: Iterable[NextTo]) -> str | None:
    """The answer blames no change, but one could have done it, and nobody says why it didn't."""
    if verdict.causes[0].change:
        return None
    doubted = [idea.change for idea in verdict.causes[1:] if idea.change and idea.receipts_against]
    told = " ".join(one.text for one in verdict.not_the_cause)
    left = [one for one in side if one.way != CANNOT and one.change[:7] not in told and not any(one.change.startswith(change) for change in doubted)]
    what = "can reach what fails" if all(one.way == CAN for one in left) else "isn't cleared" if len(left) == 1 else "aren't cleared"
    return f"Change {' and '.join(one.change[:8] for one in left)} {what}, and the answer doesn't say with a receipt why that's not the cause" if left else None


def missing_proof(desk: Receipts, verdict: Verdict, receipts: dict[int, Receipt], side: list[NextTo], names_a_cause: bool, separate: Iterable[int] = ()) -> list[str]:
    """What's missing for a cause. Empty: there's enough. receipts: only the ones that are real and gave the same number again.
    separate: which of the causes are other problems of a storm. Each needs its own proof."""
    there = records_there(desk, receipts)  # if it couldn't be done, check_all says so
    found = [there.why if there.ending == "failed" else None]
    if verdict.tie and len(verdict.causes) > 1:
        found.append("Two causes are equally likely")
    if names_a_cause:
        first = verdict.causes[0]
        doubts = against(first, receipts)
        found += [too_few(first, receipts), f"{names(doubts)} speak{'s' * (len(doubts) == 1)} against it, and nothing explains why" if doubts else None, not_ruled_out(verdict, side)]
        for place in separate:
            other = verdict.causes[place]
            doubts = against(other, receipts)
            found += [f"Problem {place + 1}: {why}" for why in (too_few(other, receipts), f"{names(doubts)} speak{'s' * (len(doubts) == 1)} against it, and nothing explains why" if doubts else None) if why]
    return [one for one in found if one]
