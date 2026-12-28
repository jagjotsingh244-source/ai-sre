"""One whole case in the terminal, with the real AI: the ranked causes and the report. Its database is thrown away afterwards.

    uv run python -m aisre.foundation.whole_case INC-010
    uv run python -m aisre.foundation.whole_case INC-010 --keep tmp/answers.json     also saves what the AI said, for a free replay

It costs about $0.10. No database remembers that, so add it to usd_spent_outside in the settings.
"""

import argparse
import builtins
import json
import re
import sys
from functools import partial
from pathlib import Path
from typing import TextIO

from aisre.foundation.cases import work_on
from aisre.foundation.forms import Alarm, Claim
from aisre.foundation.settings import Settings
from aisre.gateway.door import Question, Reply
from aisre.gateway.gemini import gemini
from aisre.proof.throwaway import throwaway_postgres
from aisre.timeline.store import Store

PARTS = {"noticed": "What customers noticed", "happened": "What happened", "how_bad": "How bad", "how_we_know": "How we know", "not_the_cause": "What it's not"}


def _receipts(numbers: list[int]) -> str:
    return ", ".join(f"R{number}" for number in numbers) or "nothing"


def show(store: Store, number: int, file: TextIO | None = None) -> None:
    """file: where it's written. None: in the terminal."""
    print = partial(builtins.print, file=file)
    case = store.case(number)
    print(f"\n{case.state.upper()}  {case.seconds:.1f} s, {case.ai_calls} AI calls, ${case.usd:.3f}")
    for place, cause in enumerate(store.causes(number), 1):
        if cause.separate:
            print("\nA separate problem:")
        print(f"\n{place}. {cause.sentence}\n   {cause.family}, change {(cause.change or 'none')[:8]}\n   For: {_receipts(cause.receipts_for)}. Against: {_receipts(cause.receipts_against)}\n   {cause.certainty.upper()}. {cause.why}")
        if cause.alarms:
            print(f"   It explains alarm {', '.join(map(str, cause.alarms))}. The fault is in {cause.fault_in}")
        if cause.link_only_in_code:
            print(f"   Only the code shows this link: {cause.link_only_in_code}")
        for one in cause.explained:
            print(f"   Explained: {one.text} [{_receipts(one.receipts)}]")
    for report in store.reports(number)[-1:]:
        for part, title in PARTS.items():
            claims: list[Claim] = getattr(report, part)
            print(f"\n{title}", *(f"  {claim.text} [{_receipts(claim.receipts)}]" for claim in claims), sep="\n")
        action = report.first_action
        print("\nWhat we couldn't check", *(f"  {one}" for one in report.not_checked), f"\nFirst action: {action.kind}, {action.target}", *(f"  {one}" for one in action.check_before),
              "\nCall", *(f"  {one}" for one in report.call), sep="\n")
        if report.warnings:
            print("\nWarnings", *(f"  {one}" for one in report.warnings), sep="\n")
        if report.missing:
            print("\nWhy it can't tell", *(f"  {one}" for one in report.missing), sep="\n")
        if report.side_by_side:
            print("\nEach change, next to what the errors say", *(f"  {one.change[:8]} by {one.author}: {one.what}\n    {one.touched}. {one.way.capitalize()}\n    The errors: {one.errors}" for one in report.side_by_side), sep="\n")
        if report.crossed_out:
            print("\nCrossed out", *(f"  {one.text} ({one.why})" for one in report.crossed_out), sep="\n")


def main(words: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="whole_case", description="One whole case with the real AI. It costs money.")
    parser.add_argument("incident", help="such as INC-010")
    parser.add_argument("--keep", type=Path, help="where to save what the AI said")
    asked, said = parser.parse_args(words), []
    with throwaway_postgres() as address:
        settings = Settings(_env_file=None, passcode="only-for-this-terminal", database_url=address.format("postgres"))
        file = settings.incidents_folder / asked.incident / "alert.json"
        if not re.fullmatch(r"INC-[0-9]{3}", asked.incident) or not file.is_file():
            print(f"There are no records for {asked.incident}")
            return 1
        send = gemini(settings)

        def ask(question: Question, seconds: float) -> Reply:
            said.append(send(question, seconds))
            return said[-1]

        with Store(settings.database_url.get_secret_value()) as store:
            case, _ = store.add_case(Alarm.model_validate(json.loads(file.read_text())))
            store.set_state(case.number, work_on(store.take_next(), store, settings, ask))
            for step in store.steps(case.number):
                print(f"{step.seconds:5.1f} s  ${step.usd:.3f}  {step.kind}: {step.text or f'R{step.receipt}'}")
            show(store, case.number)
    if asked.keep:
        asked.keep.write_text(json.dumps([reply._asdict() for reply in said], indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
