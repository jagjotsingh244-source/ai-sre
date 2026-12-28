"""One door to the AI. No other folder talks to it.

A question goes in as text, and a filled-in form comes back. Personal data is hidden before anything goes out.
Every try is saved as a step with its seconds, tokens and cost, also the ones that went wrong.
This is the only place that tries again. So one failure is at most 3 tries, never 27.
"""

import queue
import threading
import time
from collections.abc import Callable
from typing import NamedTuple

from pydantic import ValidationError

from aisre.foundation.forms import Form
from aisre.foundation.privacy import hide
from aisre.foundation.settings import Settings
from aisre.gateway.money import NOT_ENOUGH, spent
from aisre.timeline.store import Store

CHARACTERS_PER_TOKEN = 2.5  # fewer than in real text, so a guess is always on the expensive side
SHORTEST_ANSWER = 1000  # tokens. With money for less than this, there's no point in asking
BROKEN_ANSWERS = 2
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
    pass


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
    def __init__(self, case: int, store: Store, settings: Settings, send: Send) -> None:
        self._case, self._store, self._settings, self._send = case, store, settings, send

    def _money_left(self) -> float:
        """What the next call may cost at most. Whatever limit is the closest decides."""
        case, limits = self._store.case(self._case), self._settings
        if case.ai_calls >= limits.ai_calls_per_case:
            raise LimitReached(f"all {limits.ai_calls_per_case} AI calls of this case are used up")
        today, project = spent(self._store, limits)
        return min(limits.usd_per_case - case.usd, limits.usd_per_day - today, limits.usd_for_project - project)

    def _too_little(self) -> Stop:
        today, project = spent(self._store, self._settings)
        limits, needed = self._settings, SHORTEST_ANSWER * self._price()[2]
        if limits.usd_for_project - project < needed + NOT_ENOUGH:
            return NoMoney(f"The money for the whole project is used up, ${limits.usd_for_project:g}. What's measured is saved")
        if limits.usd_per_day - today < needed + NOT_ENOUGH:
            return NoMoney(f"The money for today is used up, ${limits.usd_per_day:g}. What's measured is saved, and tomorrow it can go on")
        return LimitReached(f"the ${limits.usd_per_case:.2f} for this case are used up")

    def _model(self, job: str) -> str:
        return self._settings.ai_models.get(job, self._settings.ai_model)

    def _price(self, job: str = "") -> tuple[float, float, float]:
        """In dollars for one token: new ones in, repeated ones in, and out."""
        model = self._model(job)
        if model not in self._settings.usd_per_million_tokens:
            raise ValueError(f"The settings have no price for {model}, so its cost can't be counted")
        new, cached, out = self._settings.usd_per_million_tokens[model]
        return new / 1e6, cached / 1e6, out / 1e6

    def ask[F: Form](self, job: str, instructions: str, text: str, form: type[F], say: Callable[[F], str], seconds: float, thinking: str | None = None) -> F:
        """seconds: what the case has left. say: how the step describes the answer. thinking: if this question needs another one than usual."""
        limits, ends = self._settings, time.monotonic() + seconds
        new, cached, out = self._price(job)
        text, schema = hide(text), form.model_json_schema()
        tokens_in = round((len(instructions) + len(text) + len(str(schema))) / CHARACTERS_PER_TOKEN)
        thinking = thinking or limits.ai_thinking
        broken, began = 0, time.monotonic()  # a try's seconds hold the waiting before it
        for tried in range(1, limits.ai_tries + 1):
            most_tokens = min(limits.ai_longest_answer, int((self._money_left() - tokens_in * new) / out))
            if most_tokens < SHORTEST_ANSWER:
                raise self._too_little()
            question = Question(self._model(job), thinking, instructions, text, schema, most_tokens)
            left = ends - time.monotonic()
            if left <= 0:
                raise LimitReached("the time is up")
            try:
                reply = _in_time(self._send, question, min(left, limits.ai_call_seconds))
            except NoAnswer as no:
                # Google may still charge for an answer nobody waited for. Then the most it could cost gets counted
                tokens, usd = (tokens_in + most_tokens, tokens_in * new + most_tokens * out) if no.may_cost else (0, 0)
                note = ". It may still cost something, so the most it could cost is counted" if no.may_cost else ""
                self._store.add_step(self._case, "no answer", time.monotonic() - began, tokens, usd,
                                     text=f"The AI didn't answer, try {tried} of {limits.ai_tries}: {no}{note}")
                if ends - time.monotonic() <= 0:
                    raise LimitReached("the time is up") from None
                if tried == limits.ai_tries or not no.again:
                    raise AIDown(f"The AI didn't answer, so there's no cause. It was tried {tried} time{'s' * (tried > 1)}. What's measured is saved") from None
                pause = limits.ai_waits_seconds[min(tried, len(limits.ai_waits_seconds)) - 1]
                if pause >= ends - time.monotonic():
                    raise LimitReached("the time is up") from None
                began = time.monotonic()
                wait(pause)
                continue

            took, tokens = time.monotonic() - began, reply.tokens_in + reply.tokens_out
            usd = (reply.tokens_in - reply.tokens_cached) * new + reply.tokens_cached * cached + reply.tokens_out * out
            filled, wrong = _fill(form, reply)
            if filled is not None:
                self._store.add_step(self._case, "asked the AI", took, tokens, usd, text=say(filled))
                return filled
            broken += 1
            if reply.end == "cut off":  # its thinking is part of the answer, so the same again would be cut off again
                thinking = limits.ai_less_thinking
            self._store.add_step(self._case, "unusable answer", took, tokens, usd, text=f"The AI's answer {wrong}, so it was thrown away")
            began = time.monotonic()
            if broken == BROKEN_ANSWERS:
                raise Unusable("The AI gave two answers that can't be used, so there's no cause. What's measured is saved")
        raise AIDown(f"The AI didn't give a usable answer in {limits.ai_tries} tries, so there's no cause. What's measured is saved")


def _fill[F: Form](form: type[F], reply: Reply) -> tuple[F | None, str]:
    """The filled-in form, or what's wrong with the answer. Never the answer's own words."""
    if reply.end != "done":
        return None, "was refused" if reply.end == "refused" else "was cut off"
    try:
        return form.model_validate_json(reply.text), ""
    except ValidationError:
        return None, "didn't fit the form"
