"""Watch real failures, and give one of three honest answers.

It counts the whole minutes after the change, as the shop's customers saw them. The shop's own "I'm healthy" isn't asked:
it says yes even while checkout fails. A minute that nobody counted is missing, and never a good one.
"""

from datetime import datetime, timedelta
from statistics import median
from typing import Any

from aisre.foundation.forms import Counted, Recovery
from aisre.shop.minutes import MINUTE, whole_minute

IN_A_ROW, WATCHED = 5, 10  # minutes
ENOUGH = 300  # checkouts. With 300 and no failure it's 95% sure that under 1% fail
FAILS = 0.01  # a good minute has less than this
TIMES = 2  # the middle checkout may take this much longer than before
AS_BUSY = 2  # a shop slows down with more customers. So only minutes with half to double as many are compared
LATE = timedelta(seconds=10)  # until the last lines of a minute have arrived for sure


def _share(failed: int | None, all_of: int | None) -> float:
    return (failed or 0) / all_of if all_of else 0.0


def normal_speed(before: list[dict[str, Any]], checkouts: int) -> int | None:
    """The middle checkout before it broke, in the minutes that were about as busy. A minute that already failed isn't normal."""
    speeds = [one["middle_ms"] for one in before if one.get("checkouts") and one["checkouts"] / AS_BUSY <= checkouts <= one["checkouts"] * AS_BUSY and _share(one["failures"], one["checkouts"]) < FAILS]
    return int(median(speeds)) if speeds else None


def _bad(one: Counted, normal: int | None) -> bool:
    return _share(one.failed, one.checkouts) >= FAILS or _share(one.emails_failed, one.emails) >= FAILS or bool(normal and one.middle_ms and one.middle_ms > TIMES * normal)


def _clock(at: datetime) -> str:
    return f"{at:%H:%M}"


def judge(shop: dict[str, Any], since: datetime, version: str, now: datetime) -> Recovery:
    """shop: what it says about its minutes. since: when the change was made. version: the one it should run after it."""
    first = whole_minute(since) + MINUTE  # the minute of the change is half old and half new
    known = {datetime.fromisoformat(one["minute"]): one for one in shop.get("minutes", [])}
    normal: int | None = None
    about_emails = any(one["service"] == "notifications" for one in (shop.get("alarm") or {}).get("alerts", []))
    minutes: list[Counted] = []
    bad: list[bool] = []
    good, arrived, answer, why = 0, False, None, None

    def result(answer: str | None, why: str | None) -> Recovery:
        return Recovery(since=since, version=version, normal_ms=normal, minutes=minutes, good=good, answer=answer, why=why, at=now)

    for place in range(WATCHED):
        at = first + place * MINUTE
        one = known.get(at, {})
        if not one.get("checkouts") and now < at + MINUTE + LATE:
            return result(None, None)  # it isn't over yet
        runs = one.get("version")
        if arrived and runs and runs != version:
            return result("too few to tell", f"Another version went live at {_clock(at)} UTC, before there were {IN_A_ROW} good minutes in a row. So nobody can tell what this change did")
        arrived = arrived or runs == version
        counted = Counted(at=at, checkouts=one.get("checkouts") or 0, failed=one.get("failures") or 0, middle_ms=one.get("middle_ms"), emails=one.get("emails") or 0, emails_failed=one.get("emails_failed") or 0, good=False)
        normal = normal_speed(shop.get("before") or [], counted.checkouts) if counted.checkouts else normal
        fine = bool(counted.checkouts and normal and runs == version and (counted.emails or not about_emails) and not _bad(counted, normal))
        bad.append(_bad(counted, normal))
        good = good + 1 if fine else 0
        minutes.append(counted.model_copy(update={"good": fine}))
        last = minutes[-IN_A_ROW:]
        paid = sum(one.checkouts for one in last)
        if good >= IN_A_ROW and paid >= ENOUGH:
            return result("fixed", f"{sum(one.failed for one in last)} of {paid:,} real checkouts failed from {_clock(last[0].at)} to {_clock(at)} UTC. The middle one took {int(median(one.middle_ms for one in last))} ms, and {normal} ms is normal")

    failed, slowest = sum(one.failed for one in last), max((one.middle_ms or 0 for one in last), default=0)
    if paid < ENOUGH:
        answer, why = "too few to tell", f"Only {paid} checkouts were seen in the last {IN_A_ROW} minutes, and {failed} of them failed. It takes {ENOUGH} to be sure"
        if not shop.get("on", True):
            why += f". {shop.get('off')}"
    elif any(bad[-IN_A_ROW:]):
        answer = "not fixed"
        if failed:
            why = f"{failed} of {paid:,} checkouts still failed in the last {IN_A_ROW} minutes"
        elif any(one.emails_failed for one in last):
            why = f"{sum(one.emails_failed for one in last)} of {sum(one.emails for one in last)} order emails still failed in the last {IN_A_ROW} minutes"
        else:
            why = f"The middle checkout still took up to {slowest} ms, and {normal} ms is normal"
    else:
        answer = "too few to tell"
        why = ("Nobody counted a good minute with about as many customers before it broke, so the normal speed isn't known" if normal is None
               else "The shop didn't run the version of this change" if not arrived
               else f"There were never {IN_A_ROW} good minutes in a row that somebody counted")
    return result(answer, why)
