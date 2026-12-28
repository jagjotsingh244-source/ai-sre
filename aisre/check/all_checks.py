"""All the checks, one after the other, on one answer of the judge. Plain code. It changes nothing in the answer, it only says what holds."""

from collections.abc import Iterable
from typing import Any, NamedTuple

from aisre.check.action_real import not_real
from aisre.check.each_alarm import impossible, unexplained
from aisre.check.enough_proof import against, missing_proof
from aisre.check.how_sure import how_sure, link_only_in_code
from aisre.check.receipts_real import check
from aisre.check.same_number import VERSION, SameNumber
from aisre.check.to_blame import Cleared, cleared
from aisre.foundation.forms import Cause, Claim, CrossedOut, NextTo, Receipt, State, Step
from aisre.foundation.refused import Refused
from aisre.judge.split_storm import Problem, problems
from aisre.judge.weigh import Verdict, cant_tell
from aisre.receipts.fine import not_checked
from aisre.receipts.make import Blamed, Receipts

FAILED = "The checks failed, so nobody should rely on it yet"


class Outcome(NamedTuple):
    claims: dict[str, list[Claim]]
    crossed_out: list[CrossedOut]  # what's wrong
    missing: list[str]  # what's not wrong, but not enough
    causes: list[Cause]
    blamed: Blamed | None  # the change of the first cause
    state: State
    not_checked: list[str]  # sentences that say "fine" or "there is none", without a receipt that could show it
    separate: list[tuple[Problem, Blamed | None]]  # the other problems of a storm

    @property
    def problems(self) -> list[str]:
        """What the judge gets told before its one more try."""
        return [f'"{one.text}": {one.why}' for one in self.crossed_out] + self.missing


def named_in(sentence: str, desk: Receipts) -> list[str]:
    """The new changes that a sentence names."""
    return [change for change in desk.changes() if any(change.startswith(one) for one in VERSION.findall(sentence))]


def _innocent_in(sentence: str, blamed: Blamed | None, desk: Receipts, reach: dict[str, Receipt | None]) -> Cleared | None:
    """A change can also be blamed in words only. The version that brought the blamed change may be named."""
    for change in named_in(sentence, desk):
        other = desk.blamed(change)
        if (blamed is None or other.went_live != blamed.went_live) and (why := cleared(desk, other, reach.get(change))):
            return why
    return None


def check_all(verdict: Verdict, desk: Receipts, receipts: list[Receipt], steps: Iterable[Step], side: list[NextTo], team: dict[str, Any]) -> Outcome:
    same = SameNumber(desk, receipts)
    checked = check(verdict, receipts, steps, desk.case, desk.run, same.problem)
    crossed_out, names_a_cause = list(checked.crossed_out), not cant_tell(verdict)
    by_number, claims, unsure = {one.number: one for one in receipts}, {}, []
    for part, said in checked.claims.items():
        claims[part] = []
        for one in said:
            if why := not_checked(one.text, [by_number[number] for number in one.receipts]):
                unsure.append(f"{one.text} Not checked: {why}")
            else:
                claims[part].append(one)
    unsaid = {line.partition(" Not checked: ")[0] for line in unsure}
    verdict = verdict.model_copy(update={"not_the_cause": [one for one in verdict.not_the_cause if one.text not in unsaid]})
    storm = problems(verdict, desk.alarm) if names_a_cause else []
    separate = [one.place for one in storm[1:]]
    used = {number for idea in verdict.causes for number in (*idea.receipts_for, *idea.receipts_against, *(one for said in idea.explained for one in said.receipts))}
    # Whatever is made up or gave another number doesn't count. What only says that something is missing may still be named
    good = {one.number: one for one in receipts if one.number not in used or same.same(one.number)}
    reach = {row.change: good.get(row.receipts[0]) for row in side if row.receipts}

    blamed, gone = [], []
    leading = 2 if verdict.tie else 1  # these are the answer. The others only stand there to be ruled out
    for place, idea in enumerate(verdict.causes):
        change, why = None, None
        if idea.change:
            try:
                change = desk.blamed(idea.change)
                why = cleared(desk, change, reach.get(change.change))
            except Refused as no:
                crossed_out.append(CrossedOut(text=idea.sentence, why=str(no)))
        answers = place < leading or place in separate
        if why and answers:
            crossed_out.append(CrossedOut(text=idea.sentence, why=why.why))
        elif answers and (other := _innocent_in(idea.sentence, change, desk, reach)):
            crossed_out.append(CrossedOut(text=idea.sentence, why=other.why))
        blamed.append(change)
        gone.append(why)

    links = []
    for idea, change in zip(verdict.causes, blamed, strict=True):
        link = link_only_in_code(desk, idea, reach.get(change.change) if change else None)
        if idea.link_only_in_code and (why := same.problem(link, sorted(used & good.keys()))):
            crossed_out.append(CrossedOut(text=link, why=why))
            link = None
        links.append(link)

    crossed_out += [CrossedOut(text=verdict.causes[one.place].sentence, why=why) for one in storm if (why := impossible(desk, one))]
    missing = missing_proof(desk, verdict, good, side, names_a_cause, separate) + (unexplained(desk, storm) if names_a_cause else [])
    if names_a_cause and (why := not_real(desk, verdict, blamed[0], team)):
        crossed_out.append(CrossedOut(text=f"First action: {verdict.action}", why=why))

    causes = []
    for place, (idea, change, why, link) in enumerate(zip(verdict.causes, blamed, gone, links, strict=True)):
        problem = FAILED if crossed_out else missing[0] if missing else None
        certainty, counted = how_sure(idea, good, why, place == 0 or place in separate, problem)
        explained = [Claim(text=one.text, receipts=one.receipts) for one in idea.explained if one.explains in idea.receipts_against and one.explains not in against(idea, good) and one.receipts]
        causes.append(Cause(sentence=idea.sentence, family=idea.family, change=change.change if change else idea.change, receipts_for=idea.receipts_for,
                            receipts_against=idea.receipts_against, certainty=certainty, link_only_in_code=link, explained=explained, why=counted,
                            separate=place in separate, alarms=idea.alarms, fault_in=idea.fault_in or (verdict.fault_in if place == 0 else None)))
    state = "checks failed" if crossed_out else "can't tell" if missing or not names_a_cause else "cause found"
    return Outcome(claims, crossed_out, missing, causes, blamed[0] if blamed else None, state, unsure, [(one, blamed[one.place]) for one in storm[1:]])
