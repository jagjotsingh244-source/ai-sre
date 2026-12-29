"""Same number twice. Every receipt an answer uses is measured again, and every number in its text must stand on one of its receipts.

ponytail: a number written as a word, such as "half", isn't checked.
"""

import re
from decimal import Decimal
from typing import NamedTuple

from aisre.foundation.forms import Receipt
from aisre.foundation.refused import Refused
from aisre.receipts.make import Receipts

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")  # "12 may have failed" is no date
MONTH = f"({'|'.join(MONTHS)})"
VERSION = re.compile(r"\b(?=[a-f]*\d)(?=\d*[a-f])[0-9a-f]{7,40}\b")
DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})")
DAY = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? {MONTH}\b(?:,? \d{{4}})?|\b{MONTH} (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? \d{{4}})?")
TIME = re.compile(r"(?<![\d:.])(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(?!\d)")
NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
PAIR = re.compile(rf"({NUMBER.pattern}) +(?:in|of|out of) +(?:the +|every +|all +)?({NUMBER.pattern})(?![\d:-])")
IN_A_NAME = re.compile(r"[A-Za-z_][-./]?\Z")  # the 2 in web-2 or the 5 in R5 is a name, not a number
SLOWEST = re.compile(r"\bp(\d\d)\b|\bp(\d\d)_ms")  # p99 means: 99 in 100 were faster
NOT_A_NUMBER = re.compile(r"xx\b|(?:st|nd|rd|th)\b", re.I)  # 5xx, 99th
ROUND_SHARE = 100  # "4 in 10" is a share. "979 of 2,418" says that somebody counted
FURTHEST_OFF = Decimal("0.05")  # else "1 in 2" would also fit 30 of 100
PERCENT = re.compile(r"\s?(?:%|percent\b)")
SLOW_BEFORE, SLOW_AFTER = re.compile(r"\b(?:slowest|fastest)\W+(?:\w+\W+)?\Z"), re.compile(r"(?:\s?(?:%|percent))?(?: of)?(?: (?!fail)\w+){0,2} (?:(?:were|was|are|is) )?(?:faster|slower|took|beat|stay(?:ed)? (?:under|below))\b")


class Said(NamedTuple):
    versions: set[str]
    days: set[tuple[int, int]]
    times: set[str]
    pairs: list[tuple[str, Decimal, Decimal, str, str]]  # both numbers, and what comes right before and after them
    numbers: list[tuple[str, Decimal, str, str]]  # as it's written, its value, and what comes right before and after it


def _value(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def _read(text: str) -> Said:
    """Takes a text apart: first versions, days and times, because their digits aren't numbers."""
    versions, days, times = set(VERSION.findall(text)), set(), set()
    text = VERSION.sub(" ", text)
    for _, month, day in DATE.findall(text):
        if 1 <= int(month) <= 12:
            days.add((int(month), int(day)))
    text = DATE.sub(" ", text)
    for hour, minute, second in TIME.findall(text):
        times.add(f"{int(hour):02}:{minute}" + (f":{second}" if second else ""))
    text = TIME.sub(" ", text)
    for before, first, second, after in DAY.findall(text):
        days.add((MONTHS.index(first or second) + 1, int(before or after)))
    text = DAY.sub(" ", text)
    around = lambda found: (text[max(0, found.start() - 30):found.start()], text[found.end():found.end() + 50])
    pairs = [(found[0], _value(found[1]), _value(found[2]), *around(found)) for found in PAIR.finditer(text)]
    numbers = [(found[0], _value(found[0]), *around(found)) for found in NUMBER.finditer(text)
               if not IN_A_NAME.search(text[:found.start()][-2:]) and not NOT_A_NUMBER.match(text[found.end():])]
    return Said(versions, days, times, pairs, numbers)


def _on(receipt: Receipt) -> str:
    values = [f"{one:.6f}".rstrip("0").rstrip(".") if isinstance(one, float) else str(one or "") for one in (receipt.value, receipt.normal)]
    return "\n".join([receipt.question, *values, *receipt.notes, *(f"{at:%Y-%m-%d %H:%M}" for at in (receipt.data_from, receipt.data_to))])


def _is_share(part: Decimal, whole: Decimal, pairs: list[tuple[str, Decimal, Decimal, str, str]]) -> bool:
    """4 in 10 is the same as 978 of 2,418, rounded. None and all are never rounded."""
    near = 0 if part in (0, whole) else min(Decimal("0.5") / whole, FURTHEST_OFF) if whole else 0
    return whole > 0 and any(b > 0 and abs(a / b - part / whole) <= near for _, a, b, *_ in pairs)


def _explains_p99(percent: Decimal, before: str, after: str, receipts: list[Receipt]) -> bool:
    """99 in 100 were faster, or the slowest 1 percent. Only in such words: a share of failed requests is something else."""
    slowest = {Decimal(one or two) for one, two in SLOWEST.findall("\n".join(map(_on, receipts)))}
    return bool(slowest & {percent, 100 - percent}) and bool(SLOW_BEFORE.search(before) or SLOW_AFTER.match(after))


def _is_percent(value: Decimal, before: str, after: str, there: Said, receipts: list[Receipt]) -> bool:
    """A percentage is a real share, rounded as far as it's written, or it stands on a receipt as a percentage. Any other number proves nothing."""
    if _explains_p99(value, before, after, receipts):
        return True
    written = {number for _, number, _, behind in there.numbers if PERCENT.match(behind)}
    written |= {number for one in receipts if "pct" in f"{_on(one)} {one.fields}" for _, number, *_ in _read(_on(one)).numbers}
    real = [a / b * 100 for _, a, b, *_ in there.pairs if b > 0] + [number * 100 for _, number, *_ in there.numbers if 0 < number < 1]
    near = 0 if value in (0, 100) else Decimal("0.5").scaleb(value.as_tuple().exponent)
    return value in written or any(abs(one - value) <= near for one in real)


def not_on_them(text: str, receipts: list[Receipt]) -> list[str]:
    """Everything counted or dated in the text that stands on none of these receipts."""
    said, there = _read(text), _read("\n".join(map(_on, receipts)))
    numbers = {value for _, value, *_ in there.numbers} | {number for _, *both, _, _ in there.pairs for number in both}
    wrong = [f"version {one}" for one in sorted(said.versions) if not any(one.startswith(real) or real.startswith(one) for real in there.versions)]
    wrong += [one[0] for one in DATE.finditer(text) if not 1 <= int(one[2]) <= 12 and one[0] not in "\n".join(map(_on, receipts))]
    wrong += [f"the {day}. {MONTHS[month - 1]}" for month, day in sorted(said.days - there.days)]
    wrong += [one for one in sorted(said.times) if not any(real.startswith(one) for real in there.times)]

    shares = set()
    for written, part, whole, before, after in said.pairs:
        if any((part, whole) == (a, b) for _, a, b, *_ in there.pairs) or (whole == 100 and _explains_p99(part, before, after, receipts)) or (whole <= ROUND_SHARE and _is_share(part, whole, there.pairs)):
            shares |= {part, whole}
        elif there.pairs and (re.search(r"\sin\s", written) or part in numbers and any(whole == b for _, _, b, *_ in there.pairs)):
            wrong.append(written)  # a wrong share. Or both numbers are real, but they don't belong together
    for written, value, before, after in said.numbers:
        if PERCENT.match(after):
            if not _is_percent(value, before, after, there, receipts):
                wrong.append(written)
            continue
        if value in shares or value in numbers:
            continue
        if re.match(r"[\s-]?(?:s|seconds?)\b", after) and value * 1000 in numbers:  # the records count in thousandths
            continue
        wrong.append(written)
    return list(dict.fromkeys(wrong))


class SameNumber:
    """Measures each receipt again, but only once for all the sentences that use it. The files are opened again once for all of them."""

    def __init__(self, desk: Receipts, receipts: list[Receipt]) -> None:
        self._receipts = {one.number: one for one in receipts}
        self.not_done: str | None = None  # why it couldn't be measured again. That's not a no, but it's no yes either
        try:
            self._again = desk.all_again(receipts, desk.settings.tool_seconds)
        except Refused as no:
            self._again, self.not_done = {}, f"Measuring the receipts again didn't work: {no}"

    def same(self, number: int) -> bool:
        return self.not_done is not None or self._again[number] == "same"

    def problem(self, text: str, named: list[int]) -> str | None:
        changed = [f"R{number}" for number in named if not self.same(number)]
        if changed:
            return f"{', '.join(changed)} didn't give the same number when it was measured again"
        wrong = not_on_them(text, [self._receipts[number] for number in named])
        if not wrong:
            return None
        return f"{', '.join(wrong)} {'isn' if len(wrong) == 1 else 'aren'}'t on {' or '.join(f'R{number}' for number in named)}"
