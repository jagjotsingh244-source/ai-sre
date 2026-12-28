"""Who to call: the owner of the fault on that day, not only the team whose alarm went off."""

from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from aisre.foundation.forms import Alarm

PLATFORM, PAYMENTS = "platform", "payments"


def _owner(team: dict[str, Any], file: str) -> str | None:
    return next((name for name, one in team["teams"].items() for owned in one["owns"]
                 if file == owned or (owned.endswith("/") and file.startswith(owned))), None)


def _team_of(team: dict[str, Any], service: str, known: Iterable[str]) -> str | None:
    """A part of the shop belongs to whoever owns its code. The database and the machines belong to the platform team."""
    return _owner(team, f"app/{service}.py") or (PLATFORM if service in known else None)


def _away(team: dict[str, Any], name: str, day: date) -> bool:
    return any(one["person"] == name and one["from"] <= day.isoformat() <= one["to"] for one in team["leave"])


def _there(team: dict[str, Any], name: str, day: date) -> tuple[str | None, str]:
    """Who can be called from a team, and why that person. On leave: the lead, then anybody else from the team."""
    week = next((one for one in team["oncall"]["schedule"]
                 if date.fromisoformat(one["week_start"]) <= day < date.fromisoformat(one["week_start"]) + timedelta(days=7)), {})
    on_call, lead = week.get(name), team["teams"][name]["lead"]
    if on_call and not _away(team, on_call, day):
        return on_call, f"{name} team, on call"
    why = f". {on_call} is on call, but on leave" if on_call else ". Nobody is on the list for that week"
    if not _away(team, lead, day):
        return lead, f"leads the {name} team{why}"
    other = next((one["name"] for one in team["people"] if one["team"] == name and not _away(team, one["name"], day)), None)
    return other, f"{name} team{why}, and so is the team lead"


def _lead(team: dict[str, Any], name: str, day: date) -> tuple[str | None, str]:
    lead = team["teams"][name]["lead"]
    return _there(team, name, day) if _away(team, lead, day) else (lead, f"leads the {name} team")


def who_to_call(team: dict[str, Any], alarm: Alarm, day: date, files: list[str], fault_in: str | None = None, *, author: str | None = None,
                wrong_charges: bool = False, known: Iterable[str] = ("postgres", "edge")) -> list[str]:
    """files: what the blamed change touched. The most important person comes first."""
    reasons: dict[str, list[str]] = {}

    def add(who: tuple[str | None, str], why: str, name: str) -> None:
        person, role = who
        if person is None:
            person, _ = _lead(team, PLATFORM, day)
            role = f"nobody from the {name} team is there that day"
        if person is None:  # then only the team is left to name
            person = f"The {name} team"
        for one in (role, why):
            if one not in reasons.setdefault(person, []):
                reasons[person].append(one)

    owners = list(dict.fromkeys(owner for file in files if (owner := _owner(team, file))))
    if not owners and fault_in and (owner := _team_of(team, fault_in, known)):
        owners = [owner]
    for name in owners:
        add(_there(team, name, day), "their part has the fault", name)
    for name in dict.fromkeys(_team_of(team, alert.service, known) or alert.team for alert in alarm.alerts):
        if name in team["teams"]:
            add(_there(team, name, day), "their alarm went off", name)
    if any(alert.severity == "P1" for alert in alarm.alerts):
        add(_lead(team, PLATFORM, day), "it's a P1", PLATFORM)
    if wrong_charges:
        add(_lead(team, PAYMENTS, day), "customers paid a wrong amount", PAYMENTS)
        reasons["Finance"] = ["customers paid a wrong amount"]
    if author in reasons:
        reasons[author].append("wrote the change")
    return [f"{person}: {'; '.join(why)}" for person, why in reasons.items()]
