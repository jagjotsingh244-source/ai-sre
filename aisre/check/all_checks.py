"""All the checks, one after the other, on one answer of the judge. Plain code. It changes nothing in the answer, it only says what holds."""

from collections.abc import Iterable
from typing import Any, NamedTuple

from aisre.check.action_real import NEEDS_CODE, not_real
from aisre.check.each_alarm import came_first, unexplained
from aisre.check.enough_proof import ENOUGH, against, missing_proof, records_there
from aisre.check.how_sure import how_sure, link_only_in_code
from aisre.check.receipts_real import check
from aisre.check.same_number import VERSION, SameNumber
from aisre.check.to_blame import LIVE, REACHES, Cleared, cleared, in_time, reaches
from aisre.foundation.forms import LONGEST_TEXT, Cause, CheckResult, Claim, CrossedOut, NextTo, Receipt, State, Step
from aisre.foundation.refused import Refused
from aisre.judge.split_storm import Problem, problems
from aisre.judge.weigh import Verdict, cant_tell
from aisre.receipts.fine import not_checked
from aisre.receipts.make import Blamed, Receipts

REAL, ACTION, VERSIONS = "Are the receipts real, and do they give the same numbers again?", "Is the first action real?", "Could a new version have done it?"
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
    checks: list[CheckResult]  # every check, and how it ended
    names_a_cause: bool
    struck: list[CrossedOut]  # single sentences with a real number next to the wrong minutes or name. They fall, and the cause stands

    @property
    def problems(self) -> list[str]:
        """What the judge gets told before its one more try."""
        return [f'"{one.text}": {one.why}' for one in (*self.crossed_out, *self.struck)] + self.missing

    @property
    def holds(self) -> bool:
        """Good enough to stay, also if a single sentence in it falls."""
        return not self.crossed_out and (not self.missing or not self.names_a_cause)


def named_in(sentence: str, desk: Receipts) -> list[str]:
    """The new changes that a sentence names."""
    return [change for change in desk.changes() if any(change.startswith(one) for one in VERSION.findall(sentence))]


def _innocent_in(sentence: str, blamed: Blamed | None, desk: Receipts, reach: dict[str, Receipt | None]) -> Cleared | None:
    """A change can also be blamed in words only. The version that brought the blamed change may be named."""
    for change in named_in(sentence, desk) if desk.no_code is None else []:
        other = desk.blamed(change)
        if (blamed is None or other.went_live != blamed.went_live) and (why := cleared(desk, other, reach.get(change))):
            return why
    return None


def check_all(verdict: Verdict, desk: Receipts, receipts: list[Receipt], steps: Iterable[Step], side: list[NextTo], team: dict[str, Any]) -> Outcome:
    same = SameNumber(desk, receipts)
    checked = check(verdict, receipts, steps, desk.case, desk.run, same.problem, same.misplaced)
    crossed_out, names_a_cause = list(checked.crossed_out), not cant_tell(verdict)
    checks = [CheckResult(name=REAL, ending="failed" if crossed_out else "couldn't be done" if same.not_done else "passed", why=f"{crossed_out[0].text}: {crossed_out[0].why}"[:LONGEST_TEXT] if crossed_out else same.not_done)]
    by_number, claims, unsure = {one.number: one for one in receipts}, {}, []
    for part, said in checked.claims.items():
        claims[part] = []
        for one in said:
            if why := not_checked(one.text, [by_number[number] for number in one.receipts]):
                unsure.append(f"{one.text} Not checked: {why}")
            else:
                claims[part].append(one)
    unsaid = {line.partition(" Not checked: ")[0] for line in unsure} | {one.text for one in checked.struck}  # neither can clear a change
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
        answers = place < leading or place in separate
        tell = lambda one, place=place: one.model_copy(update={"why": f"Problem {place + 1}: {one.why}"}) if separate else one  # noqa: B023 - it's used right here
        if idea.change and desk.no_code:  # no code, no path, no blame
            if answers:
                checks += [tell(CheckResult(name=name, ending="couldn't be done", why=desk.no_code)) for name in (LIVE, REACHES)]
        elif idea.change:
            try:
                change = desk.blamed(idea.change)
                why = cleared(desk, change, reach.get(change.change))
                if answers:
                    checks += [tell(in_time(desk, change)), tell(reaches(desk, change, reach.get(change.change)))]
            except Refused as no:
                crossed_out.append(CrossedOut(text=idea.sentence, why=str(no)))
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

    for one in storm:
        first = came_first(desk, one, verdict.causes[one.place].change)
        checks.append(first.model_copy(update={"why": f"Problem {one.place + 1}: {first.why}"}) if separate else first)
        if first.ending == "failed":
            crossed_out.append(CrossedOut(text=verdict.causes[one.place].sentence, why=first.why))
    checks.append(records_there(desk, good))
    missing = missing_proof(desk, verdict, good, side, names_a_cause, separate) + (unexplained(desk, storm) if names_a_cause else [])
    checks.append(CheckResult(name=ENOUGH, ending="failed" if missing else "passed", why=missing[0] if missing else None))
    if names_a_cause and desk.no_code and not verdict.causes[0].change and (new := desk.changes()):
        checks.append(CheckResult(name=VERSIONS, ending="couldn't be done", why=f"{desk.no_code}, so nobody can say if change {' or '.join(one[:8] for one in new)} did it"))
    if names_a_cause and desk.no_code and verdict.action in NEEDS_CODE:
        checks.append(CheckResult(name=ACTION, ending="couldn't be done", why=desk.no_code))
    elif names_a_cause:
        why = not_real(desk, verdict, blamed[0], team)
        checks.append(CheckResult(name=ACTION, ending="failed" if why else "passed", why=why))
        if why:
            crossed_out.append(CrossedOut(text=f"First action: {verdict.action}", why=why))
    if names_a_cause:  # not checked, not passed
        missing += [f'The check "{one.name}" couldn\'t be done. {one.why}' for one in checks if one.ending == "couldn't be done"]

    causes = []
    for place, (idea, change, why, link) in enumerate(zip(verdict.causes, blamed, gone, links, strict=True)):
        problem = FAILED if crossed_out else missing[0] if missing else None
        certainty, counted = how_sure(idea, good, why, place == 0 or place in separate, problem)
        explained = [Claim(text=one.text, receipts=one.receipts) for one in idea.explained if one.explains in idea.receipts_against and one.explains not in against(idea, good) and one.receipts]
        causes.append(Cause(sentence=idea.sentence, family=idea.family, change=change.change if change else None if desk.no_code else idea.change, receipts_for=idea.receipts_for,
                            receipts_against=idea.receipts_against, certainty=certainty, link_only_in_code=link, explained=explained, why=counted,
                            separate=place in separate, alarms=idea.alarms, fault_in=idea.fault_in or (verdict.fault_in if place == 0 else None)))
    state = "checks failed" if crossed_out else "can't tell" if missing or not names_a_cause else "cause found"
    return Outcome(claims, crossed_out, missing, causes, blamed[0] if blamed else None, state, unsure, [(one, blamed[one.place]) for one in storm[1:]], checks, names_a_cause, checked.struck)
