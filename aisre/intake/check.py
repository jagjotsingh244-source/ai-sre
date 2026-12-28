"""Check the alarm: it needs a known service, a symptom, a start time and a severity. If not, it's sent back."""

from typing import Any

from pydantic import ValidationError

from aisre.foundation.forms import Alarm
from aisre.foundation.privacy import hide
from aisre.foundation.settings import Settings

NAMES = {"started_at": "start time", "fired_at": "time it fired", "incident": "incident's number", "alerts": "list of alerts"}


class AlarmRefused(Exception):
    def __init__(self, reasons: list[str]) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def _reason(problem: dict) -> str:
    place, given = problem["loc"], problem["input"]
    alert = f"Alert {place[1] + 1}: " if len(place) > 1 else ""
    field = place[-1] if place and isinstance(place[-1], str) else None
    if field is None:
        return alert + "this isn't an alarm I can read"
    name = NAMES.get(field, field)
    if problem["type"] == "extra_forbidden":
        return f"{alert}there's no field called {name}"
    if problem["type"] == "missing" or given is None or (isinstance(given, str) and not given.strip()):
        return f"{alert}the {name} is missing"
    return f"{alert}the {name} can't be used"


def _services(sent: Any) -> list[tuple[int, str]]:
    alerts = sent.get("alerts") if isinstance(sent, dict) else None
    named = [(i, a.get("service")) for i, a in enumerate(alerts, 1) if isinstance(a, dict)] if isinstance(alerts, list) else []
    return [(i, service.strip()) for i, service in named if isinstance(service, str) and service.strip()]


def check_alarm(sent: Any, settings: Settings) -> Alarm:
    """Gives back the filled-in form, or says everything that's wrong with it at once."""
    reasons, alarm = [], None
    try:
        alarm = Alarm.model_validate(sent)
    except ValidationError as error:
        reasons = [_reason(problem) for problem in error.errors()]
    reasons += [f"Alert {i}: the service {s} isn't known" for i, s in _services(sent) if s not in settings.known_services]
    if reasons or alarm is None:
        # Half a character, which JSON allows, becomes a question mark. It would break the answer.
        raise AlarmRefused([hide(reason.encode(errors="replace").decode(), 200) for reason in reasons[:20]])
    return alarm
