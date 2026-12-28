"""Are the receipts real? Plain code. Every claim needs one, made by a tool in this case, in this run or an earlier one."""

import re
from collections.abc import Callable, Iterable
from typing import NamedTuple

from aisre.foundation.forms import Claim, CrossedOut, Receipt, Step
from aisre.judge.weigh import Verdict

PARTS = ("noticed", "happened", "how_bad", "how_we_know", "not_the_cause")


class Checked(NamedTuple):
    claims: dict[str, list[Claim]]  # only the good ones, for each part of the report
    crossed_out: list[CrossedOut]


def check(verdict: Verdict, receipts: Iterable[Receipt], steps: Iterable[Step], case: int, run: int,
          also: Callable[[str, list[int]], str | None] = lambda text, named: None) -> Checked:
    """also: the next check, for a sentence whose receipts are real. It says what's wrong, or None."""
    made = {step.receipt for step in steps if step.case == case and step.receipt}
    real = {one.number for one in receipts if one.case == case and one.run <= run and one.number in made}

    def problem(text: str, named: list[int]) -> str | None:
        # A number inside the sentence counts too, or an invented one could hide there
        named = sorted({*named, *(int(number) for number in re.findall(r"\bR(\d{1,6})\b", text))})
        if not named:
            return "It has no receipt"
        fake = [f"R{number}" for number in named if number not in real]
        return f"No tool made {', '.join(fake)} in this case" if fake else also(text, named)

    crossed_out = [CrossedOut(text=idea.sentence, why=why) for idea in verdict.causes
                   if (why := problem(idea.sentence, [*idea.receipts_for, *idea.receipts_against]))]
    crossed_out += [CrossedOut(text=one.text, why=why) for idea in verdict.causes for one in idea.explained if (why := problem(one.text, one.receipts))]
    claims = {}
    for part in PARTS:
        claims[part] = []
        for one in getattr(verdict, part):
            if why := problem(one.text, one.receipts):
                crossed_out.append(CrossedOut(text=one.text, why=why))
            else:
                claims[part].append(Claim(text=one.text, receipts=one.receipts))
    return Checked(claims, crossed_out)
