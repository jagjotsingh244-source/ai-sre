"""All nine in one go: runs the practice incidents and keeps every result, the bad ones too.

    uv run python -m aisre.proof.run_all                            with the fake AI. It costs nothing
    uv run python -m aisre.proof.run_all --real                     with the real AI. About $1
    uv run python -m aisre.proof.run_all --real --only INC-008      only some of them

Each result is one more line in aisre/proof/results.jsonl, with its date, the version of the code and the model.
The fake AI plays back what the real one said once. Where nothing is saved, it's an AI that doesn't answer.
A real run stops before the money for the whole project is used up. No database remembers what it cost,
so add it to usd_spent_outside in the settings right afterwards.
"""

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from itertools import repeat
from pathlib import Path
from typing import Any

from aisre.foundation.cases import work_on
from aisre.foundation.forms import Alarm, Case
from aisre.foundation.settings import Settings
from aisre.foundation.whole_case import show
from aisre.gateway.door import Question, Reply, Send
from aisre.gateway.gemini import gemini
from aisre.gateway.money import may_start
from aisre.proof.fake_ai import Answer, FakeAI, down
from aisre.proof.practice import INCIDENTS, mark
from aisre.proof.throwaway import throwaway_postgres
from aisre.timeline.store import Store

HERE = Path(__file__).parent
RESULTS = HERE / "results.jsonl"


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def version() -> str:
    """The version of the code. If something isn't committed yet, it says so."""
    ask = lambda *what: subprocess.run(["git", *what], cwd=HERE, capture_output=True, text=True, check=True).stdout.strip()
    return ask("rev-parse", "--short=8", "HEAD") + (" with changes" if ask("status", "--porcelain", "--untracked-files=no", ".", "..") else "")


def said_once(incident: str) -> Iterator[Answer]:
    file = HERE / f"{incident.lower().replace('-', '_')}.json"
    return iter([Reply(**one) for one in json.loads(file.read_text())]) if file.is_file() else repeat(down())


def one(case: Case, store: Store, settings: Settings, send: Send, real: bool, code: str) -> dict[str, Any]:
    incident = case.alarm.incident
    began = time.monotonic()
    try:
        state = work_on(store.take_next(), store, settings, send)
    except Exception as error:  # a crash is a result too, and the others still get their turn
        state = "stopped"
        store.add_step(case.number, "stopped", seconds=0, text=f"It crashed: {type(error).__name__}")
    took = time.monotonic() - began
    store.set_state(case.number, state)
    case, causes = store.case(case.number), store.causes(case.number)
    last = store.steps(case.number)[-1]
    return {"at": now(), "version": code, "model": settings.ai_model, "thinking": settings.ai_thinking, "real": real, "incident": incident, "mark": mark(incident, state, causes),
            "state": state, "causes": [{"sentence": cause.sentence, "change": cause.change and cause.change[:8], "family": cause.family, "certainty": cause.certainty, "separate": cause.separate, "fault_in": cause.fault_in} for cause in causes],
            "why": last.text if state == "stopped" else None, "seconds": round(took, 1), "ai_calls": case.ai_calls, "tokens": sum(step.tokens for step in store.steps(case.number)),
            "usd": round(case.usd, 4), "usd_paid": round(case.usd, 4) if real else 0}


def whole(store: Store, number: int, row: dict[str, Any]) -> dict[str, Any]:
    """The whole case as one file: what the page needs to play it again. The saved ones in aisre/timeline/saved are made with this."""
    form = lambda what: [one.model_dump(mode="json") for one in what]
    return {"recorded": {"at": row["at"], "version": row["version"], "model": row["model"]}, "case": store.case(number).model_dump(mode="json"), "steps": form(store.steps(number)),
            "receipts": form(store.receipts(number)), "causes": form(store.causes(number)), "reports": form(store.reports(number))}


def main(words: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="run_all", description="Runs the practice incidents and keeps every result.")
    parser.add_argument("--real", action="store_true", help="with the real AI. It costs money")
    parser.add_argument("--only", nargs="+", choices=list(INCIDENTS), default=list(INCIDENTS), metavar="INC-010")
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--keep", type=Path, help="a folder for what the AI said and for each whole case and report")
    asked, code = parser.parse_args(words), version()
    rows = []
    with throwaway_postgres() as address:
        settings = Settings(_env_file=None, passcode="only-for-this-terminal", database_url=address.format("postgres"))
        with Store(settings.database_url.get_secret_value()) as store:
            for incident in asked.only:
                if asked.real and (no := may_start(store, settings)):
                    print(f"Stopped before {incident}: {no}")
                    break
                said: list[Reply] = []
                send = gemini(settings) if asked.real else FakeAI(said_once(incident))

                def remember(question: Question, seconds: float, send: Send = send, said: list[Reply] = said) -> Reply:
                    said.append(send(question, seconds))
                    return said[-1]

                case, _ = store.add_case(Alarm.model_validate(json.loads((settings.incidents_folder / incident / "alert.json").read_text())))
                row = one(case, store, settings, remember, asked.real, code)
                rows.append(row)
                with asked.results.open("a") as file:  # right away, so a later crash can't lose it
                    file.write(json.dumps(row, ensure_ascii=False) + "\n")
                print(f"{incident}  {row['mark']:15}  {row['state']:13}  {row['seconds']:6.1f} s  {row['ai_calls']:2} calls  ${row['usd']:.3f}  {row['causes'][0]['sentence'][:110] if row['causes'] else row['why'] or ''}", flush=True)
                if asked.keep:
                    asked.keep.mkdir(parents=True, exist_ok=True)
                    (asked.keep / f"{incident.lower().replace('-', '_')}.json").write_text(json.dumps([reply._asdict() for reply in said], indent=1, ensure_ascii=False))
                    (asked.keep / f"{incident}.json").write_text(json.dumps(whole(store, case.number, row), indent=1, ensure_ascii=False))
                    with (asked.keep / f"{incident}.txt").open("w") as file:
                        for step in store.steps(case.number):
                            print(f"{step.seconds:5.1f} s  ${step.usd:.3f}  {step.kind}: {step.text or f'R{step.receipt}'}", file=file)
                        show(store, case.number, file)
    marks = [row["mark"] for row in rows]
    print(f"\n{marks.count('right')} of {len(rows)} right, {marks.count('wrong, but sure')} wrong but sure. The slowest took {max((row['seconds'] for row in rows), default=0):.1f} s, "
          f"the most expensive cost ${max((row['usd'] for row in rows), default=0):.3f}. Paid: ${sum(row['usd_paid'] for row in rows):.2f}. Kept in {asked.results}")
    return 0 if len(rows) == len(asked.only) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
