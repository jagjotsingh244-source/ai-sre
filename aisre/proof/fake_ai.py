"""A fake AI. It stands in for the real one at its door and plays back saved answers, good and broken ones. It needs no key and costs nothing."""

import json
import time
from collections.abc import Callable, Iterable, Iterator
from itertools import count
from typing import Any

from aisre.gate.lines import INSTRUCTIONS as AT_THE_GATE
from aisre.judge.weigh import INSTRUCTIONS as AS_THE_JUDGE
from aisre.gateway.door import NoAnswer, Question, Reply
from aisre.gateway.gemini import problem

Answer = Reply | NoAnswer | Callable[[], Reply]


def good(form: Any, tokens_in: int = 1000, tokens_out: int = 100, tokens_cached: int = 0) -> Reply:
    return Reply(json.dumps(form), "done", tokens_in, tokens_cached, tokens_out)


def broken(text: str = '{"favourite": "half an ans') -> Reply:
    return Reply(text, "done", 1000, 0, 100)


def refused() -> Reply:
    return Reply("", "refused", 1000, 0, 0)


def cut_off() -> Reply:
    return Reply('{"favourite": "', "cut off", 1000, 0, 8000)


def down(code: int = 503) -> NoAnswer:
    return problem(code)


def slow(seconds: float, then: Reply | None = None) -> Callable[[], Reply]:
    def answer() -> Reply:
        time.sleep(seconds)
        return then or good({})
    return answer


def allows(yes: bool) -> Reply:
    return good({"decision": "allow" if yes else "refuse", "reason": "The fake AI says so"}, 0, 0)


def endless(tests: int = 3, **more: Any) -> Iterator[Reply]:
    """Never finishes, and always wants to measure something new."""
    for number in count():
        yield good({"favourite": "The next test will show it", "done": False, "tests": [
            {"tool": "search_logs", "service": "checkout", "words": f"word{number * tests + one}", "could_show": "Something, at last"}
            for one in range(tests)]}, **more)


class Remembers:
    """A fake AI that sees in the question how far the case is. So it also fits after a restart, and for two cases at once. It plays back one saved case."""

    def __init__(self, answers: list[Reply], thinks: float = 0, gate: Callable[[str], Answer] | None = None) -> None:
        self._answers, self._thinks, self._gate = answers, thinks, FakeAI([], gate)

    def __call__(self, question: Question, seconds: float) -> Reply:
        if question.instructions == AT_THE_GATE:
            return self._gate(question, seconds)
        time.sleep(self._thinks)
        return self._answers[-1 if question.instructions == AS_THE_JUDGE else question.text.count('{"asked the AI": ')]


class FakeAI:
    """gate: what the small AI at the gate says about one line. If nothing else is said, it allows every one."""

    def __init__(self, answers: Iterable[Answer], gate: Callable[[str], Answer] | None = None) -> None:
        self._answers, self._gate = iter(answers), gate or (lambda line: allows(True))
        self.questions: list[Question] = []  # to the big AI
        self.lines: list[Question] = []  # to the small one

    def __call__(self, question: Question, seconds: float) -> Reply:
        if question.instructions == AT_THE_GATE:
            self.lines.append(question)
            answer = self._gate(json.loads(question.text.partition("\n")[2]))
            if isinstance(answer, NoAnswer):
                raise answer
            return answer if isinstance(answer, Reply) else answer()
        self.questions.append(question)
        answer = next(self._answers, None)
        if answer is None:
            raise AssertionError("the fake AI has no answer left")
        if isinstance(answer, NoAnswer):
            raise answer
        return answer if isinstance(answer, Reply) else answer()
