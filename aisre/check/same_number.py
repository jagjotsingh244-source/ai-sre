"""Same number twice. Every receipt an answer uses is measured again, and every number in its text must stand on one of its receipts.
And a number belongs to its minutes and its name: 13 of 977 for 03:10 to 03:35 isn't 13 of 977 for 03:15 to 03:28.

ponytail: a number written as a word, such as "half", isn't checked. For the minutes, neither is a rounded share such as "4 in 10",
nor a single "at 03:15". If one part of a sentence names two stretches of time, a number only has to fit one of them.
"""

import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import NamedTuple

from aisre.foundation.forms import Receipt
from aisre.foundation.refused import Refused
from aisre.receipts.make import Receipts
from aisre.tools.records import MINUTE, minute_of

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

SECONDS = re.compile(r"[\s-]?(?:s|seconds?)\b")

CLOCK = r"(?:(20\d\d-\d\d-\d\d) )?((?:[01]?\d|2[0-3]):[0-5]\d)(?::\d\d(?:\.\d+)?)?(?!:?\d)"
FROM_TO = re.compile(rf"(?:\bbetween {CLOCK} and|(?<![\d:.-]){CLOCK} (?:to|until|till|through)) {CLOCK}", re.I)
FROM_ON = re.compile(rf"\b(?:after|since|(?:starting|beginning) (?:at|from)) {CLOCK}|\bfrom {CLOCK} on(?:wards?)?\b", re.I)
UP_TO = re.compile(rf"\b(?:until|before|up to) {CLOCK}", re.I)
NOT_YET = re.compile(r"n't\b|\b(?:not|never)\b", re.I)  # "it didn't recover until 14:24" says when something began, not when it ended
AT = re.compile(rf"\bat {CLOCK}", re.I)
CLAUSES = re.compile(r"[,;] (?=(?:and|but|then|while|whereas|compared|versus|instead|up from|down from)\b)|(?= compared (?:to|with)\b)|(?= versus\b)")
COUNTS_MINUTES = {"find_start", "read_number", "group_logs", "search_logs", "compare_groups", "find_gaps"}  # a new version or one request has no minutes to count over
LEFT_OUT = 2 * MINUTE  # "before 13:30" may end at 13:28: the receipt itself doesn't call the minute right before normal
RANG = re.compile(r"\b(?:alarms?|alerts?)\b[^.;]{0,60}?\b(?:went off|fired|rang|sounded|triggered|raised)\b|\b(?:triggered|raised|fired|set off)\b(?: [\w-]+){0,4} (?:alarms?|alerts?)\b", re.I)
RANG_AT = re.compile(rf"\Aalarm \d+ rang at {CLOCK}, and the trouble behind it began at {CLOCK}", re.I)
SERVICE_AFTER, SERVICE_BEFORE = re.compile(r" +(?:the +|all +)?([a-z][\w-]*) requests\b"), re.compile(r"\bin (?:the +)?([a-z][\w-]*),? +\Z", re.I)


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


def _written(value: float | str | None) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".") if isinstance(value, float) else str(value or "")


def _on(receipt: Receipt) -> str:
    return "\n".join([receipt.question, _written(receipt.value), _written(receipt.normal), *receipt.notes, *(f"{at:%Y-%m-%d %H:%M}" for at in (receipt.data_from, receipt.data_to))])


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
        if SECONDS.match(after) and value * 1000 in numbers:  # the records count in thousandths
            continue
        wrong.append(written)
    return list(dict.fromkeys(wrong))


class Span(NamedTuple):
    start: datetime
    end: datetime
    is_open: bool = False  # "after 13:30" has no end of its own, so it lasts until the records end

    def __str__(self) -> str:
        return f"{self.start:%H:%M}" if self.start == self.end else f"{self.start:%H:%M} to {self.end:%H:%M}"


class Home(NamedTuple):
    """One text on a receipt, and the minutes its numbers were measured in."""
    said: Said
    counted: Span  # what a share such as "31 of 111" was counted over
    looked: Span  # all the minutes that were looked at
    is_normal: bool
    service: str | None


def _moment(day: str | None, clock: str, near: datetime) -> datetime:
    """A time without a day is the next one after near, because records may go past midnight."""
    try:
        at = datetime.fromisoformat(f"{day or near.date()} {clock:0>5}").replace(tzinfo=UTC)
    except ValueError:  # a log line may name a day that doesn't exist
        return _moment(None, clock, near)
    return at if day or at >= minute_of(near) else at + timedelta(days=1)


def _spans(text: str, first: datetime, last: datetime) -> list[Span]:
    """The stretches of time a text names."""
    found = []
    for one in FROM_TO.finditer(text):
        day, clock = one.group(1, 2) if one[2] else one.group(3, 4)
        start = _moment(day, clock, first)
        found.append(Span(start, _moment(one[5], one[6], start)))
    text = FROM_TO.sub(" ", text)
    for one in FROM_ON.finditer(text):
        found.append(Span(_moment(one[1] or one[3], one[2] or one[4], first), last, True))
    text = FROM_ON.sub(" ", text)
    return found + [Span(first, _moment(one[1], one[2], first), True) for one in UP_TO.finditer(text) if not NOT_YET.search(text[:one.start()])]


def _at(text: str, first: datetime) -> list[Span]:
    """The single minutes a text names."""
    return [Span(*[_moment(*one, first)] * 2) for one in AT.findall(text)]


def _homes(receipt: Receipt, first: datetime, last: datetime) -> Iterator[Home]:
    looked = Span(*(minute_of(at.astimezone(UTC)) for at in (receipt.data_from, receipt.data_to)))
    service = receipt.asked.get("service") if receipt.tool == "read_number" else None
    for place, text in enumerate((_written(receipt.value), _written(receipt.normal), *receipt.notes)):
        own = _at(text, first)[:1] if AT.match(text) else _spans(text, first, last)  # "At 14:03, 31 of 111 requests failed"
        counted = own[0] if own else looked
        yield Home(_read(text), counted, counted if place == 1 else looked, place == 1, service)


def _same_minutes(counted: Span, said: Span) -> bool:
    """A share counts everything in its minutes, so they have to be the same ones. "To 14:25" is also right for a last minute of 14:24."""
    if said.is_open:
        return said.start <= counted.start <= said.start + LEFT_OUT and said.end - LEFT_OUT <= counted.end <= said.end
    return counted.start == said.start and said.end - MINUTE <= counted.end <= said.end


def _covers(looked: Span, said: Span) -> bool:
    if said.is_open:
        return looked.start <= said.start + LEFT_OUT and looked.end >= said.end - LEFT_OUT
    return looked.start <= said.start and looked.end >= said.end - MINUTE


def _wrong_minutes(part: str, homes: list[Home], elsewhere: set[Decimal], spans: list[Span], minutes: list[Span]) -> list[str]:
    """One part of a sentence that names a stretch of time, and maybe single minutes. elsewhere: numbers that weren't counted over minutes, such as a new setting."""
    said, wrong, to_compare, fits = _read(part), [], [], False
    in_a_share = {number for _, *both, _, _ in said.pairs for number in both}
    on = lambda value: [home for home in homes if any(value == one for _, one, *_ in home.said.numbers)]

    def look(found: list[Home], right: bool, why: str) -> None:
        nonlocal fits
        if right:
            fits = True
        elif found:  # a rounded share stands on no receipt, so nobody knows its minutes
            (to_compare if all(home.is_normal for home in found) else wrong).append(why)

    named = " or ".join(map(str, spans))
    for written, part_of, whole, *_ in said.pairs:
        found = [home for home in homes if any((part_of, whole) == (a, b) for _, a, b, *_ in home.said.pairs)]
        look(found, any(_same_minutes(home.counted, span) for home in found for span in (*spans, *minutes)), f"{written} is the number for {found[0].counted if found else ''}, not for {named}")
    for written, value, _, after in said.numbers:
        if value in in_a_share or value in elsewhere:
            continue
        found = SECONDS.match(after) and on(value * 1000) or on(value)
        look(found, any(_covers(home.looked, span) for home in found for span in spans), f"{written} was measured from {found[0].looked if found else ''}. That doesn't cover {named}")
    return wrong if fits else wrong + to_compare  # a normal number may stand next to other minutes, if a number of these minutes stands there too


def _wrong_name(part: str, homes: list[Home], known: set[str]) -> Iterator[str]:
    """A share that was counted for one service and stands right next to the name of another one."""
    for written, a, b, before, after in _read(part).pairs:
        named = {one[1].lower() for one in (SERVICE_AFTER.match(after), SERVICE_BEFORE.search(before)) if one} & known
        counted = {home.service for home in homes if any((a, b) == (c, d) for _, c, d, *_ in home.said.pairs)}
        if named and counted and None not in counted and not named & counted:
            yield f"{written} was counted for {' and '.join(sorted(counted))}, not for {' and '.join(sorted(named))}"


def _not_when_it_rang(part: str, receipts: list[Receipt], first: datetime, last: datetime) -> Iterator[str]:
    """An alarm "went off" when it rang. The trouble behind it began some minutes before."""
    alarms = [found for one in receipts for note in one.notes if (found := RANG_AT.match(note))]
    if not alarms or not RANG.search(part):
        return
    rang, began = ({_moment(*one.group(*place), first) for one in alarms} for place in ((1, 2), (3, 4)))
    ends = [end for span in _spans(part, first, last) if not span.is_open for end in span[:2]]
    times = ends or [_moment(*one, first) for one in re.findall(CLOCK, part)]
    if times and not (all if ends else any)(one in rang for one in times):
        for one in dict.fromkeys(one for one in times if one not in rang):
            yield f"{one:%H:%M} is {'when the trouble behind an alarm began, not when it rang' if one in began else 'no time when one of these alarms rang'}"
        yield f"The alarms rang at {', '.join(f'{one:%H:%M}' for one in sorted(rang))}"


def in_the_wrong_place(text: str, receipts: list[Receipt], first: datetime, last: datetime, known: set[str],
                       there: Callable[[Receipt, Span], Receipt | None] = lambda receipt, minutes: None) -> list[str]:
    """Real numbers and times that stand next to the wrong minutes or under the wrong name. first, last: the first and the last minute of the records.
    there: asks a receipt's question again for other minutes."""
    counted = [one for one in receipts if one.tool in COUNTS_MINUTES]
    homes = [home for one in counted for home in _homes(one, first, last)]
    elsewhere = {value for one in receipts if one.tool not in COUNTS_MINUTES for _, value, *_ in _read(_on(one)).numbers}
    wrong = []
    for part in CLAUSES.split(text):
        if (spans := _spans(part, first, last)) and _wrong_minutes(part, homes, elsewhere, spans, _at(part, first)):
            # The receipt is about other minutes. The number may still be right for these, so they're measured before the sentence falls
            measured = [home for one in counted for span in spans if (new := there(one, span)) for home in _homes(new, first, last)]
            wrong += _wrong_minutes(part, [*homes, *measured], elsewhere, spans, _at(part, first))
        wrong += [*_wrong_name(part, homes, known), *_not_when_it_rang(part, receipts, first, last)]
    return list(dict.fromkeys(wrong))


class SameNumber:
    """Measures each receipt again, but only once for all the sentences that use it. The files are opened again once for all of them."""

    def __init__(self, desk: Receipts, receipts: list[Receipt]) -> None:
        self._desk, self._receipts = desk, {one.number: one for one in receipts}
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

    def misplaced(self, text: str, named: list[int]) -> str | None:
        """Every number is real, but one of them stands next to the wrong minutes or name."""
        try:
            first, last = self._desk.records.first, self._desk.records.last
        except Refused:  # a whole file is gone, so nobody knows where the records begin and end
            return None
        return ". ".join(in_the_wrong_place(text, [self._receipts[number] for number in named], first, last, set(self._desk.settings.known_services), self._there)) or None

    def _there(self, receipt: Receipt, minutes: Span) -> Receipt | None:
        """The same question for other minutes. It's only looked at and never kept. None: it couldn't be measured, and that's no yes."""
        asked = {name: value for name, value in receipt.asked.items() if name != "details"} | {"start": minutes.start.isoformat(), "end": minutes.end.isoformat()}
        desk, limit = self._desk.opened_again(), self._desk.settings.tool_seconds
        try:
            return desk.measure(receipt.question, receipt.tool, **asked) if limit is None else desk.measure_apart(receipt.question, receipt.tool, asked, limit)
        except Exception:
            return None
