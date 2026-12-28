"""Same number twice. Every receipt an answer uses is measured again, and every number in its text must stand on one of its receipts.

ponytail: a number written as a word, such as "half", isn't checked.
"""

import re
from decimal import Decimal
from typing import NamedTuple

from aisre.foundation.forms import Receipt
from aisre.receipts.make import Receipts

MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
MONTH = f"({'|'.join(MONTHS)})"
VERSION = re.compile(r"\b(?=[a-f]*\d)(?=\d*[a-f])[0-9a-f]{7,40}\b")
DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})")
DAY = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? {MONTH}\b(?:,? \d{{4}})?|\b{MONTH} (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? \d{{4}})?", re.I)
TIME = re.compile(r"(?<![\d:.])(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(?!\d)")
NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
PAIR = re.compile(rf"({NUMBER.pattern}) +(?:in|of|out of) +(?:the +|every +|all +)?({NUMBER.pattern})(?![\d:-])")
IN_A_NAME = re.compile(r"[A-Za-z_][-./]?\Z")  # the 2 in web-2 or the 5 in R5 is a name, not a number
SLOWEST = re.compile(r"\bp(\d\d)\b|\bp(\d\d)_ms")  # p99 means: 99 in 100 were faster
NOT_A_NUMBER = re.compile(r"xx\b|(?:st|nd|rd|th)\b", re.I)  # 5xx, 99th
ROUND_SHARE = 100  # "4 in 10" is a share. "979 of 2,418" says that somebody counted


class Said(NamedTuple):
    versions: set[str]
    days: set[tuple[int, int]]
    times: set[str]
    pairs: list[tuple[str, Decimal, Decimal]]
    numbers: list[tuple[str, Decimal, str]]  # as it's written, its value, and what comes right after it


def _value(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def _read(text: str) -> Said:
    """Takes a text apart: first versions, days and times, because their digits aren't numbers."""
    versions, days, times = set(VERSION.findall(text)), set(), set()
    text = VERSION.sub(" ", text)
    for _, month, day in DATE.findall(text):
        days.add((int(month), int(day)))
    text = DATE.sub(" ", text)
    for before, first, second, after in DAY.findall(text):
        days.add((MONTHS.index((first or second).lower()) + 1, int(before or after)))
    text = DAY.sub(" ", text)
    for hour, minute, second in TIME.findall(text):
        times.add(f"{int(hour):02}:{minute}" + (f":{second}" if second else ""))
    text = TIME.sub(" ", text)
    pairs = [(found[0], _value(found[1]), _value(found[2])) for found in PAIR.finditer(text)]
    numbers = [(found[0], _value(found[0]), text[found.end():found.end() + 12]) for found in NUMBER.finditer(text)
               if not IN_A_NAME.search(text[:found.start()][-2:]) and not NOT_A_NUMBER.match(text[found.end():])]
    return Said(versions, days, times, pairs, numbers)


def _on(receipt: Receipt) -> str:
    values = [f"{one:.6f}".rstrip("0").rstrip(".") if isinstance(one, float) else str(one or "") for one in (receipt.value, receipt.normal)]
    return "\n".join([receipt.question, *values, *receipt.notes, *(f"{at:%Y-%m-%d %H:%M}" for at in (receipt.data_from, receipt.data_to))])


def _is_share(part: Decimal, whole: Decimal, pairs: list[tuple[str, Decimal, Decimal]]) -> bool:
    """4 in 10 is the same as 978 of 2,418, rounded."""
    return whole > 0 and any(b > 0 and abs(a / b - part / whole) <= Decimal("0.5") / whole for _, a, b in pairs)


def not_on_them(text: str, receipts: list[Receipt]) -> list[str]:
    """Everything counted or dated in the text that stands on none of these receipts."""
    said, there = _read(text), _read("\n".join(map(_on, receipts)))
    numbers = {value for _, value, _ in there.numbers} | {number for _, *both in there.pairs for number in both}
    slowest = {Decimal(one or two) for one, two in SLOWEST.findall("\n".join(map(_on, receipts)))}
    wrong = [f"version {one}" for one in sorted(said.versions) if not any(one.startswith(real) or real.startswith(one) for real in there.versions)]
    wrong += [f"the {day}. {MONTHS[month - 1].capitalize()}" for month, day in sorted(said.days - there.days)]
    wrong += [one for one in sorted(said.times) if not any(real.startswith(one) for real in there.times)]

    shares = set()
    for written, part, whole in said.pairs:
        if any((part, whole) == (a, b) for _, a, b in there.pairs) or (whole <= ROUND_SHARE and _is_share(part, whole, there.pairs)):
            shares |= {part, whole}
        elif part in numbers and any(whole == b for _, _, b in there.pairs):
            wrong.append(written)  # both numbers are real, but they don't belong together
    for written, value, after in said.numbers:
        if value in shares or value in numbers:
            continue
        if re.match(r"\s?(?:%|percent)", after) and (slowest & {value, 100 - value} or _is_share(value, Decimal(100), there.pairs) or any(round(one * 100, max(0, -value.as_tuple().exponent)) == value for one in numbers if one <= 1)):
            continue
        if re.match(r"[\s-]?(?:s|seconds?)\b", after) and value * 1000 in numbers:  # the records count in thousandths
            continue
        wrong.append(written)
    return list(dict.fromkeys(wrong))


class SameNumber:
    """Measures each receipt again, but only once for all the sentences that use it. The files are opened again once for all of them."""

    def __init__(self, desk: Receipts, receipts: list[Receipt]) -> None:
        self._desk, self._receipts, self._again = desk, {one.number: one for one in receipts}, {}
        self._opened = desk.opened_again()

    def same(self, number: int) -> bool:
        if number not in self._again:
            self._again[number] = self._desk.again(self._receipts[number], self._opened)
        return self._again[number] == "same"

    def problem(self, text: str, named: list[int]) -> str | None:
        changed = [f"R{number}" for number in named if not self.same(number)]
        if changed:
            return f"{', '.join(changed)} didn't give the same number when it was measured again"
        wrong = not_on_them(text, [self._receipts[number] for number in named])
        if not wrong:
            return None
        return f"{', '.join(wrong)} {'isn' if len(wrong) == 1 else 'aren'}'t on {' or '.join(f'R{number}' for number in named)}"
