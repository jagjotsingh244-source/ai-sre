"""Live, with catch-up: a page that comes back gets the steps it missed first, then the live ones.

It only reads what's saved, so watching never starts anything. The page says which step it has last.
"""

import asyncio
import json
from collections.abc import AsyncIterator

from starlette.concurrency import run_in_threadpool

from aisre.foundation.forms import Case, Receipt, Step
from aisre.timeline.store import DatabaseDown, Store

LOOK_EVERY = 0.1  # seconds. It only looks at a number in memory, not into the database
SIGN_OF_LIFE = 15  # seconds. Without one, somebody on the way may close a quiet connection


def _event(name: str, data: object) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


def _since(store: Store, number: int, after: int) -> tuple[Case | None, list[Step], dict[int, Receipt]]:
    # The case first: if it says that it's finished, then all of its steps are already saved.
    case, steps = store.case(number), store.steps(number, after)
    receipts = {one.number: one for one in store.receipts(number)} if any(step.receipt for step in steps) else {}
    return case, steps, receipts


async def live(store: Store, number: int, after: int = 0) -> AsyncIterator[str]:
    # ponytail: the number in memory is right for one server. With two, the database has to ring the bell
    seen, last_case, quiet = None, None, 0.0
    while True:
        if store.news == seen and quiet < SIGN_OF_LIFE:
            await asyncio.sleep(LOOK_EVERY)
            quiet += LOOK_EVERY
            continue
        if quiet >= SIGN_OF_LIFE:
            yield ": still here\n\n"
        seen, quiet = store.news, 0.0  # before reading, so nothing that comes in the meantime gets lost
        try:
            case, steps, receipts = await run_in_threadpool(_since, store, number, after)
        except DatabaseDown:
            return  # without an "end". So the page knows that something broke, and comes back
        for step in steps:
            receipt = receipts.get(step.receipt)
            yield _event("step", {"step": step.model_dump(mode="json"), "receipt": receipt and receipt.model_dump(mode="json")})
            after = step.number
        if case != last_case:
            yield _event("case", case.model_dump(mode="json"))
            last_case = case
        if case.state not in ("waiting", "working"):
            yield _event("end", None)
            return
