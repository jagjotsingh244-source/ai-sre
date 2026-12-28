"""The whole app with a fake AI and a throwaway database, to see what happens when something goes wrong. It costs nothing.

    uv run python -m aisre.proof.try_it good       it investigates INC-010 with saved answers
    uv run python -m aisre.proof.try_it endless    it never stops by itself
    uv run python -m aisre.proof.try_it broken     its answers can't be used
    uv run python -m aisre.proof.try_it slow       its answer takes 2 minutes
    uv run python -m aisre.proof.try_it down       it doesn't answer

Then open http://localhost:8090. The passcode there is: only-for-trying-it
After a case has stopped, "Try again" gets a good AI. When you close it with Ctrl C, everything is gone.
"""

import sys
from collections.abc import Callable, Iterator
from itertools import repeat

import uvicorn

from aisre.foundation.app import create_app
from aisre.foundation.cases import work_on
from aisre.foundation.forms import Case, State
from aisre.foundation.settings import Settings
from aisre.proof.fake_ai import Answer, FakeAI, broken, down, endless, good, slow
from aisre.proof.throwaway import throwaway_postgres
from aisre.timeline.store import Store

PASSCODE, PORT = "only-for-trying-it", 8090
THINKS = 1.5  # seconds, so there's something to watch


def _rounds() -> Iterator[Answer]:
    """Made up for INC-010, not from the real AI."""
    cut = "The new version c6611ad5 cut checkout's database connections from 50 to 5"
    for form in (
        {"favourite": cut, "done": False, "tests": [
            {"tool": "read_change", "change": "c6611ad5", "could_show": "Whether the new version really touched the connections"},
            {"tool": "read_number", "service": "checkout", "number": "pool_in_use", "could_show": "Whether the connections ran out"}]},
        {"favourite": cut, "done": False, "tests": [
            {"tool": "read_number", "service": "postgres", "number": "cpu_pct", "could_show": "Whether the database itself is too busy",
             "would_sink": "The database is near 100% busy, so more connections wouldn't help"},
            {"tool": "can_reach", "change": "c6611ad5", "could_show": "Whether checkout even uses what was changed", "would_sink": "No path"}]},
        {"favourite": cut, "done": True, "tests": [], "sink_test": 8},
    ):
        yield slow(THINKS, good(form))


def _slowly(answers: Iterator[Answer]) -> Iterator[Answer]:
    return (slow(THINKS, answer) for answer in answers)


KINDS: dict[str, Callable[[], Iterator[Answer]]] = {
    "good": _rounds, "endless": lambda: _slowly(endless()), "broken": lambda: _slowly(repeat(broken())),
    "slow": lambda: repeat(slow(120)), "down": lambda: repeat(down()),
}


def main(words: list[str]) -> int:
    if len(words) != 1 or words[0] not in KINDS:
        print(__doc__)
        return 1
    seen = set()

    def work(case: Case, store: Store) -> State:
        answers = _rounds if case.number in seen else KINDS[words[0]]
        seen.add(case.number)
        return work_on(case, store, settings, FakeAI(answers()))

    with throwaway_postgres() as address:
        settings = Settings(_env_file=None, passcode=PASSCODE, database_url=address.format("postgres"))
        print(f"Open http://localhost:{PORT}. The passcode is {PASSCODE}. The AI is fake: {words[0]}")
        uvicorn.run(create_app(settings, work), port=PORT, log_level="warning", timeout_graceful_shutdown=2)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
