"""Does the hint save anything? The same failure twice in a throwaway copy of the practice shop, with the real AI. About $0.60 and 25 minutes.

    uv run python -m aisre.proof.hint_real

The first time there's no memory. Then a script says "right", as you would on the page, puts the good version back and breaks the shop again.
The second alarm is looked at four times: twice with the hint, once without, and once with a wrong old case. Each case has a database of its own.
Every run is one more line in aisre/proof/hints.jsonl, also if the hint saves nothing. Nothing here can touch the practice shop itself.
"""

import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg

from aisre.foundation.forms import AboutACase, Case, Cause, Receipt, Report
from aisre.foundation.settings import Settings
from aisre.gateway.gemini import gemini
from aisre.gateway.money import may_start
from aisre.memory.right import say
from aisre.proof.breaks import Person, until
from aisre.proof.breaks_real import a_running_copy, has_answer, to_the_end
from aisre.proof.run_all import now, version
from aisre.timeline.saved import whole
from aisre.timeline.store import Store

RUNS = Path(__file__).with_name("hints.jsonl")
LIE = "The card company was down, and nobody changed anything"  # false: the setting was changed
FAILURE = "card"


def in_short(body: dict[str, Any], run: str) -> dict[str, Any]:
    case, first = body["case"], (body["causes"] or [None])[0]
    kinds = [step["kind"] for step in body["steps"]]
    return {"run": run, "incident": case["alarm"]["incident"], "state": case["state"], "hint": "hint" in kinds, "picked": sum(kind in ("picked", "tries to sink it") for kind in kinds),
            "receipts": len(body["receipts"]), "ai_calls": case["ai_calls"], "seconds": round(case["seconds"], 1), "usd": round(case["usd"], 4),
            "cause": first and first["sentence"], "change": first and (first["change"] or "")[:8], "certainty": first and first["certainty"], "action": body["reports"][-1]["first_action"]["kind"] if body["reports"] else None}


def remembered(store: Store, body: dict[str, Any], right: bool, at: datetime) -> None:
    """The first case with the owner's answer, in another database."""
    case, _ = store.add_case(Case.model_validate(body["case"]).alarm)
    for one in body["receipts"]:
        store.add_receipt(Receipt.model_validate(one).model_copy(update={"case": case.number}))
    store.finish(case.number, [Cause.model_validate(one) for one in body["causes"]], Report.model_validate(body["reports"][-1]), body["case"]["state"])
    say(store, case.number, right, None if right else LIE, clock=lambda: at)


@contextmanager
def fresh(address: str, name: str) -> Iterator[Store]:
    with psycopg.connect(address.format("postgres"), autocommit=True) as db:
        db.execute(f"create database {name}")
    with Store(address.format(name)) as store:
        yield store


def alarm_after_breaking(person: Person, not_this: int | None = None) -> int:
    see = lambda: person.ask("GET", "/api/shop")
    until(lambda: see()["on"] and not see()["why_not"], 900)
    person.ask("POST", f"/api/shop/break/{FAILURE}")
    print("broken", now(), flush=True)
    until(lambda: see()["case"] and see()["case"]["number"] != not_this, 900)
    number = see()["case"]["number"]
    until(lambda: has_answer(person.case(number)), 1200)
    return number


def main() -> int:
    rows, code = [], version()

    def keep(body: dict[str, Any], run: str) -> None:
        rows.append({"at": now(), "version": code} | in_short(body, run))
        with RUNS.open("a") as file:
            file.write(json.dumps(rows[-1], ensure_ascii=False) + "\n")
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)

    with a_running_copy() as (person, _, address, settings):
        first = alarm_after_breaking(person)
        old = person.case(first)
        keep(old, "the first time, no memory")
        person.ask("POST", f"/api/cases/{first}/right", b'{"right": true}')
        said_at = datetime.now(UTC)
        person.ask("POST", "/api/shop/back")
        second = alarm_after_breaking(person, first)
        body = person.case(second)
        keep(body, "again, with the hint")
        for name, run, right in (("without", "again, without the hint", None), ("wrong", "again, with a wrong old case", False), ("once_more", "again, with the hint", True)):
            with fresh(address, name) as store:
                if no := may_start(store, settings):
                    raise SystemExit(no)
                if right is not None:
                    remembered(store, old, right, said_at)
                case, _ = store.add_case(Case.model_validate(body["case"]).alarm)
                to_the_end(case.number, store, settings, gemini(settings))
                keep(whole(store, case.number), run)
    print(f"It cost ${sum(row['usd'] for row in rows):.2f}. No database remembers that, so add it to usd_spent_outside in the settings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
