"""Compare two groups of orders or requests that differ in one thing, such as a coupon. It finds a failure that causes no error."""

import re
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import NamedTuple

from aisre.foundation.forms import Answer
from aisre.foundation.records import Row
from aisre.foundation.refused import Refused
from aisre.tools.logs import kind_of
from aisre.tools.records import Records, minute_of

BY = {"orders": ("coupon", "version", "machine"), "requests": ("version", "page", "machine")}
FIELD = {"version": "build", "machine": "host", "page": "route"}
AMOUNTS = re.compile(r"\b(subtotal|discount|coupon|charged)=(\S+)")
CENT = Decimal("0.01")
MOST_GROUPS = 8
SAMPLED = "Only about 1 in 25 good requests leaves a line, but every failed one does. So this compares the groups with each other. It isn't a share of all requests"


class Compared(NamedTuple):
    answer: Answer
    other: str | None  # the next group. With no "before", that's what's normal


class Order(NamedTuple):
    line: Row
    subtotal: Decimal
    discount: Decimal
    coupon: bool
    charged: Decimal

    @property
    def right(self) -> Decimal:
        return self.subtotal - self.discount

    @property
    def wrong(self) -> bool:
        return abs(self.charged - self.right) > CENT

    @property
    def times(self) -> int | None:
        """How often the discount was taken off, if that explains the amount."""
        if not self.discount:
            return None
        times = round((self.subtotal - self.charged) / self.discount)
        return times if abs(self.subtotal - times * self.discount - self.charged) <= times * CENT else None


def _order(line: Row) -> Order | None:
    found = dict(AMOUNTS.findall(line.row["msg"]))
    try:
        return Order(line, Decimal(found["subtotal"]), Decimal(found["discount"]), found["coupon"] != "None", Decimal(found["charged"]))
    except (KeyError, InvalidOperation):
        return None


def _name(line: Row, by: str) -> str:
    value = line.row.get(FIELD[by])
    return f"{by} {kind_of(value) if by == 'page' else value}" if value else f"no {by} written down"


def compare_groups(records: Records, service: str, groups_of: str, by: str, start: datetime | None = None, end: datetime | None = None) -> Compared:
    """The value is the group with the most trouble. The other groups come in the notes. Without minutes it takes the whole incident."""
    records.service(service)
    if groups_of not in BY:
        raise Refused(f"There are no groups of {groups_of}. These exist: {', '.join(BY)}")
    if by not in BY[groups_of]:
        raise Refused(f"I can't split {groups_of} by {by}. Requests can be split by {', '.join(BY['requests'])}, and orders by {', '.join(BY['orders'])}")
    start, end = records.minutes(start or records.first, end)
    lines = [line for line in records.logs if service in (line.row["service"], line.row.get("host")) and start <= minute_of(line.at) <= end]
    rows, says, notes = _orders(lines, by) if groups_of == "orders" else _requests(lines, by)
    fields = ["subtotal", "discount", "coupon", "charged"] if groups_of == "orders" else ["status"]
    answer = records.answer("compare_groups", f"{service} {groups_of} by {by}", start, end, file="logs.jsonl", sources=[service],
                            fields=[*fields, *([FIELD[by]] if by in FIELD else [])], rows=rows,
                            value=says[0] if says else None, notes=[*says[1:MOST_GROUPS], *notes, SAMPLED])
    return Compared(answer, says[1] if len(says) > 1 else None)


def _orders(lines: list[Row], by: str) -> tuple[list[dict], list[str], list[str]]:
    """The lines, one sentence for each group with the worst one first, and what else was found."""
    orders = [order for line in lines if (order := _order(line))]
    if not orders:
        return [], [], ["No order with its amounts stands in these lines"]
    groups = defaultdict(list)
    for one in orders:
        groups[("with a coupon" if one.coupon else "without a coupon") if by == "coupon" else f"with {_name(one.line, by)}"].append(one)
    bad = {name: [one for one in group if one.wrong] for name, group in groups.items()}
    ordered = sorted(groups, key=lambda name: (-len(bad[name]) / len(groups[name]), name))
    says = [f"{len(bad[name])} of {len(groups[name])} orders {name} were charged a wrong amount" for name in ordered]
    notes = [*(f"{len(groups[name]) - len(bad[name])} of {len(groups[name])} orders {name} were charged the right amount" for name in ordered[:MOST_GROUPS]),
             "Right means: the subtotal minus the discount, to the cent"]
    wrong = [one for name in ordered for one in bad[name]]
    for times, count in sorted(Counter(one.times for one in wrong if one.times is not None).items()):
        notes.append(f"In {count} of the {len(wrong)} wrong orders the discount was {f'taken off {times} times' if times else 'not taken off'}")
    if wrong:
        one = wrong[0]
        notes.append(f"Such as logs.jsonl:{one.line.line}: {one.subtotal} minus {one.discount} is {one.right}, but {one.charged} was charged")
    return [{"line": one.line.line} for one in (wrong or groups[ordered[0]])], says, notes


def _requests(lines: list[Row], by: str) -> tuple[list[dict], list[str], list[str]]:
    groups = defaultdict(list)
    for line in lines:
        if line.row.get("status"):
            groups[_name(line, by)].append(line)
    if not groups:
        return [], [], ["No request stands in these lines"]
    failed = {name: [line for line in group if int(line.row["status"]) >= 500] for name, group in groups.items()}
    ordered = sorted(groups, key=lambda name: (-len(failed[name]), name))
    says = [f"{len(failed[name]):,} failed requests with {name}, next to {len(groups[name]) - len(failed[name]):,} logged ones that didn't fail" for name in ordered]
    left = [f"{len(ordered) - MOST_GROUPS} more groups aren't shown"] if len(ordered) > MOST_GROUPS else []
    return [{"line": line.line} for line in (failed[ordered[0]] or groups[ordered[0]])], says, left
