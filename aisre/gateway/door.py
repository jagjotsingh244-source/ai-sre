"""One door to the AI. No other folder talks to it.

A question goes in as text, and a filled-in form comes back. Personal data is hidden before anything goes out.
A question is counted before it's asked, with the most it can cost. The real cost replaces it, so a crash in between can't lose it.
Every try is saved as a step with its seconds, tokens and cost, also the ones that went wrong.
This is the only place that tries again. So one failure is at most 3 tries, never 27.
Two cases share this door: only one question to the big AI is out at a time, and the next one waits for its turn.
"""

import queue
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import NamedTuple

from pydantic import ValidationError

from aisre.foundation.forms import Form, Judged
from aisre.foundation.privacy import hide
from aisre.foundation.settings import Settings
from aisre.gateway.money import NOT_ENOUGH, spent
from aisre.timeline.store import JUDGED, Store

CHARACTERS_PER_TOKEN = 2.5  # fewer than in real text, so a guess is always on the expensive side
SHORTEST_ANSWER = 1000  # tokens. With money for less than this, there's no point in asking
BROKEN_ANSWERS = 2
TURN = threading.Lock()  # one for all cases of this server
wait = time.sleep


class Question(NamedTuple):
    model: str
    thinking: str
    instructions: str
    text: str
    form: dict  # what the answer has to look like
    most_tokens: int


class Reply(NamedTuple):
    text: str
    end: str  # "done", "cut off" or "refused"
    tokens_in: int = 0
    tokens_cached: int = 0  # the part of tokens_in that Google still knew. It costs less
    tokens_out: int = 0


Send = Callable[[Question, float], Reply]


class NoAnswer(Exception):
    """Nothing came back. again: whether another try can help."""

    def __init__(self, reason: str, again: bool = True, may_cost: bool = False) -> None:
        super().__init__(reason)
        self.again, self.may_cost = again, may_cost


class Stop(Exception):
    """Why it can't go on. The text is what the human reads."""


class AIDown(Stop):
    """again: whether waiting can help. If nobody is signed in, or the model doesn't exist, it can't."""

    def __init__(self, reason: str, again: bool = False) -> None:
        super().__init__(reason)
        self.again = again


class Unusable(Stop):
    pass


class NoMoney(Stop):
    pass


class LimitReached(Stop):
    """This case has used up its time, its calls or its money. What it has measured can still be judged."""


def _in_time(send: Send, question: Question, seconds: float) -> Reply:
    """Doesn't trust the other side to stop: after that many seconds it goes on without the answer."""
    came: queue.SimpleQueue = queue.SimpleQueue()

    def ask() -> None:
        try:
            came.put(send(question, seconds))
        except Exception as error:
            came.put(error)

    threading.Thread(target=ask, daemon=True, name="asks the AI").start()
    try:
        answer = came.get(timeout=seconds)
    except queue.Empty:
        raise NoAnswer(f"no answer after {seconds:.3g} seconds", may_cost=True) from None
    if isinstance(answer, NoAnswer):
        raise answer
    if isinstance(answer, Exception):
        raise NoAnswer(type(answer).__name__, again=False)  # only the kind: its text could hold anything
    return answer


class Door:
    def __init__(self, case: int, store: Store, settings: Settings, send: Send, clean: Callable[[str, float, "Door"], str] | None = None) -> None:
        """clean: the gate. Every question to the big AI goes through it, so no text can come in by another way."""
        self._case, self._store, self._settings, self._send, self._clean = case, store, settings, send, clean
        self.tries = settings.ai_tries  # a case that waited for the AI sets it to 1

    def _money_left(self) -> float:
        """What the next call may cost at most. Whatever limit is the closest decides."""
        case, limits = self._store.case(self._case), self._settings
        return min(limits.usd_per_case - case.usd, limits.usd_for_project - spent(self._store, limits).project)

    def _too_little(self) -> Stop:
        limits, needed = self._settings, SHORTEST_ANSWER * self._price()[2]
        if limits.usd_for_project - spent(self._store, limits).project < needed + NOT_ENOUGH:
            return NoMoney(f"The money for the whole project is used up, ${limits.usd_for_project:g}. What's measured is saved")
        return LimitReached(f"the ${limits.usd_per_case:.2f} for this case are used up")

    def model(self, job: str) -> str:
        return self._settings.ai_models.get(job, self._settings.ai_model)

    def _price(self, job: str = "") -> tuple[float, float, float]:
        """In dollars for one token: new ones in, repeated ones in, and out."""
        model = self.model(job)
        if model not in self._settings.usd_per_million_tokens:
            raise ValueError(f"The settings have no price for {model}, so its cost can't be counted")
        new, cached, out = self._settings.usd_per_million_tokens[model]
        return new / 1e6, cached / 1e6, out / 1e6

    def _cost(self, job: str, reply: Reply) -> float:
        new, cached, out = self._price(job)
        return (reply.tokens_in - reply.tokens_cached) * new + reply.tokens_cached * cached + reply.tokens_out * out

    @contextmanager
    def _turn(self, ends: float) -> Iterator[None]:
        """The waiting is part of the case's time."""
        if not TURN.acquire(timeout=max(0, ends - time.monotonic())):
            raise LimitReached("the time is up")
        try:
            yield
        finally:
            TURN.release()

    def ask[F: Form](self, job: str, instructions: str, text: str, form: type[F], say: Callable[[F], str], seconds: float, thinking: str | None = None) -> F:
        """seconds: what the case has left. say: how the step describes the answer. thinking: if this question needs another one than usual."""
        limits, ends = self._settings, time.monotonic() + seconds
        new, _, out = self._price(job)
        text, schema = hide(text), form.model_json_schema()
        if self._clean:
            text = self._clean(text, seconds, self)
        tokens_in = round((len(instructions) + len(text) + len(str(schema))) / CHARACTERS_PER_TOKEN)
        thinking = thinking or limits.ai_thinking
        broken, began = 0, time.monotonic()  # a try's seconds hold the waiting before it
        for tried in range(1, self.tries + 1):
            with self._turn(ends):
                if self._store.case(self._case).ai_calls >= limits.ai_calls_per_case:
                    raise LimitReached(f"all {limits.ai_calls_per_case} AI calls of this case are used up")
                most_tokens = min(limits.ai_longest_answer, int((self._money_left() - tokens_in * new) / out))
                if most_tokens < SHORTEST_ANSWER:
                    raise self._too_little()
                question = Question(self.model(job), thinking, instructions, text, schema, most_tokens)
                left = ends - time.monotonic()
                if left <= 0:
                    raise LimitReached("the time is up")
                most, most_usd = tokens_in + most_tokens, tokens_in * new + most_tokens * out
                asked = self._store.open_question(self._case, most, most_usd)
                try:
                    reply = _in_time(self._send, question, min(left, limits.ai_call_seconds))
                except NoAnswer as no:
                    # Google may still charge for an answer nobody waited for. Then the most it could cost gets counted
                    tokens, usd = (most, most_usd) if no.may_cost else (0, 0)
                    note = ". It may still cost something, so the most it could cost is counted" if no.may_cost else ""
                    self._store.add_step(self._case, "no answer", time.monotonic() - began, tokens, usd, closes=asked,
                                         text=f"The AI didn't answer, try {tried} of {self.tries}: {no}{note}")
                    if ends - time.monotonic() <= 0:
                        raise LimitReached("the time is up") from None
                    # A call that hangs isn't repeated at once: each one could cost the most, and then nothing is left for the judge
                    if tried == self.tries or not no.again or no.may_cost:
                        raise AIDown(f"The AI didn't answer, so there's no cause. It was tried {tried} time{'s' * (tried > 1)}. What's measured is saved", no.again) from None
                    reply = None
                else:
                    took, tokens, usd = time.monotonic() - began, reply.tokens_in + reply.tokens_out, self._cost(job, reply)
                    filled, wrong = _fill(form, reply)
                    if filled is not None:
                        self._store.add_step(self._case, "asked the AI", took, tokens, usd, text=say(filled), closes=asked, answer=(job, filled))
                        return filled
                    self._store.add_step(self._case, "unusable answer", took, tokens, usd, text=f"The AI's answer {wrong}, so it was thrown away", closes=asked)
            began = time.monotonic()
            if reply is None:
                pause = limits.ai_waits_seconds[min(tried, len(limits.ai_waits_seconds)) - 1]
                if pause >= ends - time.monotonic():
                    raise LimitReached("the time is up")
                wait(pause)  # without the turn, so the other case can ask in the meantime
                continue
            broken += 1
            if reply.end == "cut off":  # its thinking is part of the answer, so the same again would be cut off again
                thinking = limits.ai_less_thinking
            if broken == BROKEN_ANSWERS:
                raise Unusable("The AI gave two answers that can't be used, so there's no cause. What's measured is saved")
        raise AIDown(f"The AI didn't give a usable answer in {self.tries} tries, so there's no cause. What's measured is saved", True)

    def ask_each[F: Form](self, job: str, instructions: str, texts: Sequence[str], form: type[F], seconds: float,
                          decide: Callable[[int, F | None, str], Judged], say: Callable[[list[Judged]], str]) -> list[Judged]:
        """The same question about each text alone, all at the same time. decide: what an answer means, or no answer and why. One step holds them all.
        These are small questions to a small AI. They don't wait for the turn, and they aren't part of the 15 calls."""
        limits, began, schema = self._settings, time.monotonic(), form.model_json_schema()
        try:
            new, _, out = self._price(job)
        except ValueError as no:
            found, tokens, usd, asked = [(None, str(no))] * len(texts), 0, 0.0, None
        else:
            most = sum((len(instructions) + len(text) + len(str(schema))) / CHARACTERS_PER_TOKEN for text in texts), limits.gate_longest_answer * len(texts)
            most_usd = most[0] * new + most[1] * out
            if most_usd > self._money_left() or seconds <= 0:
                found, tokens, usd, asked = [(None, "no time or money was left")] * len(texts), 0, 0.0, None
            else:
                asked, longest = self._store.open_question(self._case, round(sum(most)), most_usd, small=True), min(seconds, limits.gate_seconds)

                def one(text: str, again: bool = True) -> tuple[Reply | None, str]:
                    question = Question(self.model(job), limits.ai_less_thinking, instructions, text, schema, limits.gate_longest_answer)
                    try:
                        return _in_time(self._send, question, longest), ""
                    except NoAnswer as no:
                        if again and no.again and not no.may_cost:  # such as too many at once
                            wait(1)
                            return one(text, again=False)
                        return None, f"{no}{' at a price' if no.may_cost else ''}"

                with ThreadPoolExecutor(len(texts)) as at_once:
                    replies = list(at_once.map(one, texts))
                tokens = sum(reply.tokens_in + reply.tokens_out for reply, _ in replies if reply)
                usd = sum(self._cost(job, reply) for reply, _ in replies if reply) + sum(most_usd / len(texts) for reply, why in replies if reply is None and why.endswith(" at a price"))
                found = [_fill(form, reply) if reply else (None, f"didn't come: {why.removesuffix(' at a price')}") for reply, why in replies]
        judged = [decide(place, filled, why) for place, (filled, why) in enumerate(found)]
        self._store.add_step(self._case, JUDGED, time.monotonic() - began, tokens, usd, text=say(judged), closes=asked, judged=judged)
        return judged

    def note_judged(self, judged: list[Judged], text: str) -> None:
        """What was decided without asking anybody."""
        self._store.add_step(self._case, JUDGED, 0, text=text, judged=judged)


def _fill[F: Form](form: type[F], reply: Reply) -> tuple[F | None, str]:
    """The filled-in form, or what's wrong with the answer. Never the answer's own words."""
    if reply.end != "done":
        return None, "was refused" if reply.end == "refused" else "was cut off"
    try:
        return form.model_validate_json(reply.text), ""
    except ValidationError:
        return None, "didn't fit the form"
