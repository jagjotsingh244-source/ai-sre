"""Is the action real? One of the five, and it names a version, a change, a switch or a vendor that exists. "Restart everything" isn't one of them."""

from typing import Any

from aisre.foundation.refused import Refused
from aisre.judge.weigh import Verdict
from aisre.receipts.make import Blamed, Receipts
from aisre.report.write import first_action


NEEDS_CODE = {"go back", "undo one change", "switch off"}


def not_real(desk: Receipts, verdict: Verdict, blamed: Blamed | None, team: dict[str, Any]) -> str | None:
    """What's wrong with the first action, or None."""
    try:
        first_action(verdict, blamed, team, [])
        if verdict.action == "go back":
            desk.shop.version(blamed.before)
        if verdict.action == "switch off":
            switches = desk.switches()
            if verdict.switch not in switches:
                raise Refused(f"There's no switch called {verdict.switch}. These exist: {', '.join(switches)}")
            if not switches[verdict.switch]:
                raise Refused(f"The switch {verdict.switch} was already off")
    except Refused as no:
        return str(no)
    return None
