"""The whole app with a fake AI and a throwaway database, to see what happens when something goes wrong. It costs nothing.

    uv run python -m aisre.proof.try_it good       what the real AI answered for INC-010. Send that alarm
    uv run python -m aisre.proof.try_it endless    it never stops by itself
    uv run python -m aisre.proof.try_it broken     its answers can't be used
    uv run python -m aisre.proof.try_it slow       its answer takes 2 minutes
    uv run python -m aisre.proof.try_it down       it doesn't answer

Then open http://localhost:8090. The passcode there is: only-for-trying-it
After a case has stopped, "Try again" gets a good AI. After endless its answer names the wrong receipts, because it was given for other tests. When you close it with Ctrl C, everything is gone.
"""

import json
import sys
from collections.abc import Callable, Iterable, Iterator
from itertools import repeat
from pathlib import Path

import uvicorn

from aisre.foundation.app import create_app
from aisre.foundation.cases import work_on
from aisre.foundation.forms import Case, State, Step
from aisre.foundation.settings import Settings
from aisre.gateway.door import Reply
from aisre.investigate.loop import INVESTIGATED
from aisre.proof.fake_ai import Answer, FakeAI, broken, down, endless, slow
from aisre.proof.throwaway import throwaway_postgres
from aisre.timeline.store import Store

PASSCODE, PORT = "only-for-trying-it", 8090
THINKS = 1.5  # seconds, so there's something to watch


def saved(incident: str) -> Iterator[Reply]:
    """What the real AI answered once, with its real tokens. So it's the same case again, for free."""
    file = Path(__file__).with_name(f"{incident.lower().replace('-', '_')}.json")
    return (Reply(**one) for one in json.loads(file.read_text()))


def good_ai(steps: Iterable[Step] = ()) -> Iterator[Answer]:
    """If the case is already investigated, only the judge's answer is left. It's the last one."""
    answers = list(saved("INC-010"))
    return iter(answers[-1:] if any(step.kind == INVESTIGATED for step in steps) else answers)


def _slowly(answers: Iterator[Answer]) -> Iterator[Answer]:
    return (slow(THINKS, answer) for answer in answers)


KINDS: dict[str, Callable[[], Iterator[Answer]]] = {
    "good": lambda: _slowly(good_ai()), "endless": lambda: _slowly(endless()), "broken": lambda: _slowly(repeat(broken())),
    "slow": lambda: repeat(slow(120)), "down": lambda: repeat(down()),
}


def main(words: list[str]) -> int:
    if len(words) != 1 or words[0] not in KINDS:
        print(__doc__)
        return 1
    seen = set()

    def work(case: Case, store: Store) -> State:
        answers = _slowly(good_ai(store.steps(case.number))) if case.number in seen else KINDS[words[0]]()
        seen.add(case.number)
        return work_on(case, store, settings, FakeAI(answers))

    with throwaway_postgres() as address:
        settings = Settings(_env_file=None, passcode=PASSCODE, database_url=address.format("postgres"))
        print(f"Open http://localhost:{PORT}. The passcode is {PASSCODE}. The AI is fake: {words[0]}")
        uvicorn.run(create_app(settings, work), port=PORT, log_level="warning", timeout_graceful_shutdown=2)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
