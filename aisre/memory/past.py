"""Remember past cases, and find the ones that are alike. Plain code, no AI: everything comes from the saved receipts.

Two cases are alike if the same part broke first, and at least two thirds of the errors of both are of the same kinds.
Half isn't enough: 51% of INC-004's errors say "timed out" like INC-002's, and its cause was another one.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import datetime

from aisre.foundation.forms import Case, Cause, PastCase, Receipt
from aisre.tools.logs import kind_of

ENOUGH, FEWEST = 2 / 3, 10
FIRST_LOOK = 5  # the receipts every case has. The ones after them were picked
PAGE = re.compile(r"^[A-Z]+ \S+ \d{3} \d+ms: ")
SAME = re.compile(r"^([\d,]+) of [\d,]+ errors say the same: (.+)$", re.S)
OTHERS = re.compile(r"^([\d,]+) times?: \S+ said, at [\d:]+, logs\.jsonl:\d+: (.+)$", re.S)


def part_of(receipts: Iterable[Receipt]) -> str | None:
    """The part that broke first. None if nothing failed, or nobody could measure it."""
    receipts = list(receipts)
    start = next((one for one in receipts if one.tool == "find_start"), None)
    if start is None or start.value in (None, "No bad minute"):
        return None
    return next((one.asked.get("service") for one in receipts if one.tool == "read_number" and one.asked.get("number") == "errors"), None)


def kinds_of(receipts: Iterable[Receipt]) -> dict[str, int]:
    """How often each kind of error came. The page's address and the numbers in a text don't count for the kind."""
    look = next((one for one in receipts if one.tool == "group_logs"), None)
    found: Counter[str] = Counter()
    for said in [SAME.match(str(look.value)), *map(OTHERS.match, look.notes)] if look else []:
        if said:
            found[kind_of(PAGE.sub("", said[2]))] += int(said[1].replace(",", ""))
    return dict(found)


def shared(one: Mapping[str, int], other: Mapping[str, int]) -> float:
    """Which part of their errors both have in common, from 0 to 1. Each case counts the same, however many errors it had."""
    if min(sum(one.values()), sum(other.values())) == 0:
        return 0
    return sum(min(one[kind] / sum(one.values()), other[kind] / sum(other.values())) for kind in one.keys() & other.keys())


def alike(part: str | None, errors: Mapping[str, int], other_part: str | None, other_errors: Mapping[str, int]) -> bool:
    both = errors.keys() & other_errors.keys()
    enough = all(sum(some[kind] for kind in both) >= FEWEST for some in (errors, other_errors))
    return part is not None and part == other_part and enough and shared(errors, other_errors) >= ENOUGH


def _in_words(receipt: Receipt) -> str:
    """One test, without anything that only fits the old case, and without any text from its records."""
    asked = receipt.asked
    service = asked.get("service")
    what = {
        "read_number": f"{asked.get('number')} of {service}", "read_change": "what the newest change touched", "can_reach": "whether the newest change can reach what fails",
        "compare_groups": f"{asked.get('groups_of')} of {service}, split by {asked.get('by')}", "follow_request": f"one failed request of {service}",
        "read_guide": f"the guide {asked.get('guide')}", "list_changes": "every new version",
    }.get(receipt.tool, f"the lines of {service}")
    return f"{receipt.tool}: {what}"


def tests_that_found_it(receipts: Iterable[Receipt], cause: Cause) -> list[str]:
    """The picked tests that speak for the cause. If none of them does, all the picked ones."""
    picked = [one for one in receipts if one.number > FIRST_LOOK and one.tool not in ("list_alarms", "read_alarms", "find_start")]
    return list(dict.fromkeys(map(_in_words, [one for one in picked if one.number in cause.receipts_for] or picked)))


def for_people(tests: Iterable[str]) -> str:
    """The same tests without the tools' names. Only the AI needs those."""
    return ", ".join(test.partition(": ")[2] for test in tests)


def remember(case: Case, receipts: Iterable[Receipt], cause: str, found: Cause | None, at: datetime) -> PastCase | None:
    """found: the cause of the answer, if the owner said that it was right. None if there's nothing a new case could be compared with."""
    receipts = list(receipts)
    part, errors = part_of(receipts), kinds_of(receipts)
    if part is None or not errors:
        return None
    return PastCase(case=case.number, part=part, errors=errors, cause=cause, family=found.family if found else None,
                    tests=tests_that_found_it(receipts, found) if found else [], confirmed_at=at)
