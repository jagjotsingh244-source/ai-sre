"""A hint, never proof: an old case that began in the same way says what to measure first.

Only the AI that investigates reads it. It's no receipt, and the judge, the checks and the report never see it.
It only holds words of our own code, the family of the old cause, and what the owner typed. Never a text from the old records:
an outsider could have written that, and the gate only knows the records of the new case.
"""

import json
from collections.abc import Iterable
from operator import attrgetter

from aisre.foundation.forms import Hint, PastCase, Receipt
from aisre.memory.past import alike, for_people, kinds_of, part_of

HINT = "hint"  # the kind of its step
MOST = 3
NO_MEMORY = "The memory couldn't be read, so this case starts without a hint. It goes on as always"


def hint_for(past: Iterable[PastCase], receipts: Iterable[Receipt]) -> Hint | None:
    """past: only what the owner confirmed before this alarm fired. The Store takes care of that. The newest ones come first."""
    receipts = list(receipts)
    part, errors = part_of(receipts), kinds_of(receipts)
    same = sorted((one for one in past if alike(part, errors, one.part, one.errors)), key=attrgetter("confirmed_at"), reverse=True)[:MOST]
    if not same:
        return None
    return Hint(cases=[one.case for one in same], why=f"{part} broke first there too, with the same kind of error",
                causes=list(dict.fromkeys(f"a {one.family}" if one.family else one.cause for one in same)), first=list(dict.fromkeys(test for one in same for test in one.tests)))


def in_words(hint: Hint) -> str:
    """For the page. The first sentence says that it's no proof."""
    cases = f"case {hint.cases[0]}" if len(hint.cases) == 1 else f"cases {', '.join(map(str, hint.cases))}"
    return (f"A hint, not proof: {cases} began in the same way. {hint.why[0].upper()}{hint.why[1:]}. The owner said what the cause was: {'. Or: '.join(hint.causes)}. "
            + (f"So it looks first at what helped there: {for_people(hint.first)}. " if hint.first else "") + "If that doesn't fit, it goes on as always")


def for_the_ai(hint: Hint) -> list[str]:
    said = json.dumps({"why_alike": hint.why, "kind_of_cause_there": hint.causes, "what_helped_there": hint.first}, ensure_ascii=False)
    return ["A HINT FROM A PAST CASE. IT'S NO RECEIPT AND NO PROOF", said,
            "Measure first what helped there, if the receipts don't answer it already. When that settles it, you need no more tests than that. "
            "But this case can have another cause: if a result doesn't fit, forget the hint and go on as always.", ""]


def sample() -> list[str]:
    """Its words around something made up, for the fingerprint of all prompts."""
    return for_the_ai(Hint(cases=[1], why="made up", causes=["made up"], first=["made up"]))
