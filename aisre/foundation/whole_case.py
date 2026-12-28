"""One whole case in the terminal, with the real AI: the ranked causes and the report. Its database is thrown away afterwards.

    uv run python -m aisre.foundation.whole_case INC-010
    uv run python -m aisre.foundation.whole_case INC-010 --keep tmp/answers.json     also saves what the AI said, for a free replay

It costs about $0.10. No database remembers that, so add it to usd_spent_outside in the settings.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import TextIO

from aisre.dashboard.terminal import answer_lines, fold
from aisre.foundation.cases import work_on
from aisre.foundation.forms import Alarm
from aisre.foundation.settings import Settings
from aisre.gateway.door import Question, Reply
from aisre.gateway.gemini import gemini
from aisre.proof.throwaway import throwaway_postgres
from aisre.timeline.saved import whole
from aisre.timeline.store import Store


def show(store: Store, number: int, file: TextIO | None = None) -> None:
    """The answer, as "aisre watch" shows it. file: where it's written. None: in the terminal."""
    print("", *(part for line in answer_lines(whole(store, number)) for part in fold(line)), sep="\n", file=file)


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
