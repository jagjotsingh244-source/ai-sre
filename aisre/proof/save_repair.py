"""Keeps one real repair as a file, so a visitor can watch it online. It only reads: the database, and the shop's own records.

    uv run python -m aisre.proof.save_repair 4

It keeps what really happened, with the real times: the tried fix, both yeses, what the Dispatcher did, and each minute after it.
"""

import csv
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from aisre.approvals.approvals import Approvals
from aisre.foundation.cases import open_desk
from aisre.foundation.forms import Decision, Fix, Step
from aisre.foundation.privacy import hide
from aisre.foundation.settings import Settings, load_settings
from aisre.lab.words import in_words
from aisre.recovery.watch import Recoveries
from aisre.shop.minutes import MINUTE
from aisre.timeline.saved import FOLDER, whole
from aisre.timeline.store import Store

NOTE = ("This is a real repair of our own practice shop, which we broke on purpose. Both yeses are its owner's. New ones only run on its owner's Mac. "
        "The part \"Did it help?\" was built later. The shop's own minutes from after the repair were still there, so it counted those.")
FULL = timedelta(minutes=15)  # after the change. By then there's an answer


def minutes_of(records: Path, done: Decision, before: str) -> list[dict[str, Any]]:
    """The shop's own minutes, as it wrote them down. The minute of the change is half old and half new, and nobody counts it."""
    with (records / "metrics.csv").open() as file:
        rows = [row for row in csv.DictReader(file) if row["service"] == "checkout" and int(row["requests"] or 0)]
    return [{"minute": row["ts"].replace("Z", "+00:00"), "checkouts": int(row["requests"]), "failures": int(row["errors"]), "middle_ms": int(float(row["p50_ms"])),
             "emails": 0, "emails_failed": 0, "version": done.version if datetime.fromisoformat(row["ts"]) > done.at else before} for row in rows]


def moments(fix: Fix, tried_at: datetime, decisions: list[Decision], recovery: dict[str, Any]) -> list[tuple[datetime, str]]:
    """What happened after the AI's answer, in the order it really happened."""
    clock = lambda at: f"{at:%H:%M} UTC."
    at = {one.what: one.at for one in decisions if one.fix == decisions[-1].fix}
    done = decisions[-1]
    shown = [(tried_at, f"It tried a fix on a copy of the shop. {fix.before.failed} of {fix.before.customers} customers failed before it, and {fix.after.failed} of {fix.after.customers} after it"),
             (at["first yes"], "The page showed the cause, the exact change and the test, and the owner gave the first yes: this is the right fix"),
             (at["second yes"], "The page showed the last look at the shop, and the owner gave the second yes: do it now"),
             (done.at, f"The Dispatcher put version {done.version[:8]} in, once, and nothing else")]
    for good, one in enumerate(recovery["minutes"][-recovery["good"]:], 1):
        minute = datetime.fromisoformat(one["minute"])
        shown.append((minute + MINUTE, f"{one['failures']} of {one['checkouts']:,} checkouts failed in the minute from {minute:%H:%M}. {good} of {recovery['of']} good minutes"))
    return [(when, f"{clock(when)} {text}") for when, text in shown]


def repair(store: Store, settings: Settings, number: int) -> dict[str, Any]:
    case, decisions = store.case(number), store.decisions(number)
    tried, done = store.fix(number), decisions[-1]
    if not tried or not tried.fix or done.what != "done":
        raise SystemExit(f"Case {number} has no finished repair")
    records = settings.practice_shop / "var" / "records" / case.alarm.incident
    minutes = minutes_of(records, done, tried.fix.for_version)
    rang = case.alarm.alerts[0].started_at
    shop = {"on": True, "minutes": minutes, "before": [one for one in minutes if datetime.fromisoformat(one["minute"]) < rang]}
    recovery = Recoveries(store, settings, lambda: shop, clock=lambda: done.at + FULL).status(number)
    if recovery["answer"] != "fixed":
        raise SystemExit(f"It isn't proven that this repair helped: {recovery['says']}")
    body, desk = whole(store, number), open_desk(case, settings)
    name, last = int(case.alarm.incident.removeprefix("INC-")), body["steps"][-1]["number"]
    repaired = [Step(case=number, number=last + place, kind="repair", at=at, seconds=0, tokens=0, usd=0, text=text).model_dump(mode="json")
                for place, (at, text) in enumerate(moments(tried.fix, tried.at, decisions, recovery), 1)]
    lines = {str(one.number): desk.lines(one) for one in store.receipts(number)}
    body["steps"] += repaired
    for one in [body["case"], *body["steps"], *body["receipts"], *body["causes"], *body["reports"], *body["hidden"]]:
        one |= {key: name for key in ("case", "number") if one.get(key) == number and (key == "case" or one is body["case"])}
    recorded = {"at": case.created_at.isoformat(timespec="seconds"), "version": "step 11", "model": settings.ai_model, "note": NOTE}
    return hide({"recorded": recorded, **body, "fix": in_words(tried), "approval": Approvals(store, settings, lambda: done.version).status(number), "recovery": recovery, "lines": lines})


def main(words: list[str]) -> int:
    settings = load_settings()
    with Store(settings.database_url.get_secret_value()) as store:
        body = repair(store, settings, int(words[0]))
    file = FOLDER / "repairs" / f"{body['case']['alarm']['incident']}.json"
    file.parent.mkdir(exist_ok=True)
    file.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n")
    print(f"Kept in {file}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
