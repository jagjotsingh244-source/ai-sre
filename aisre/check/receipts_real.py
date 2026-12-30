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
    struck: list[CrossedOut]  # only this one sentence falls, not the answer


def check(verdict: Verdict, receipts: Iterable[Receipt], steps: Iterable[Step], case: int, run: int,
          also: Callable[[str, list[int]], str | None] = lambda text, named: None,
          misplaced: Callable[[str, list[int]], str | None] = lambda text, named: None) -> Checked:
    """also: the next check, for a sentence whose receipts are real. It says what's wrong, or None.
    misplaced: a real number next to the wrong minutes or name. In a sentence that carries the cause that's as bad as a false one. Anywhere else only the sentence falls."""
    made = {step.receipt for step in steps if step.case == case and step.receipt}
    real = {one.number for one in receipts if one.case == case and one.run <= run and one.number in made}

    def all_named(text: str, named: list[int]) -> list[int]:
        # A number inside the sentence counts too, or an invented one could hide there
        return sorted({*named, *(int(number) for number in re.findall(r"\bR(\d{1,6})\b", text))})

    def problem(text: str, named: list[int]) -> str | None:
        named = all_named(text, named)
        if not named:
            return "It has no receipt"
        fake = [f"R{number}" for number in named if number not in real]
        return f"No tool made {', '.join(fake)} in this case" if fake else also(text, named)

    carries = [(idea.sentence, [*idea.receipts_for, *idea.receipts_against]) for idea in verdict.causes]
    carries += [(one.text, one.receipts) for idea in verdict.causes for one in idea.explained]
    crossed_out = [CrossedOut(text=text, why=why) for text, named in carries if (why := problem(text, named) or misplaced(text, all_named(text, named)))]
    claims, struck = {}, []
    for part in PARTS:
        claims[part] = []
        for one in getattr(verdict, part):
            if why := problem(one.text, one.receipts):
                crossed_out.append(CrossedOut(text=one.text, why=why))
            elif why := misplaced(one.text, all_named(one.text, one.receipts)):
                struck.append(CrossedOut(text=one.text, why=why))
            else:
                claims[part].append(Claim(text=one.text, receipts=one.receipts))
    return Checked(claims, crossed_out, struck)
