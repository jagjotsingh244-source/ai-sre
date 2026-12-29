"""Opens one practice incident by its name, the way a case does."""

import json
from datetime import UTC, datetime
from functools import cache

from aisre.changes.shop import Shop
from aisre.foundation.forms import Alarm
from aisre.foundation.settings import Settings
from aisre.intake.clock import freeze
from aisre.intake.records import find_records
from aisre.tools.records import Records

NAMES = ["INC-001", "INC-002", "INC-003", "INC-004", "INC-005", "INC-007", "INC-008", "INC-010", "INC-013"]
SETTINGS = Settings(_env_file=None, passcode="a-long-test-passcode", database_url="not used here", tool_seconds=None)


def alarm(name: str) -> Alarm:
    return Alarm.model_validate(json.loads((SETTINGS.incidents_folder / name / "alert.json").read_text()))


@cache
def records(name: str) -> Records:
    return Records(find_records(alarm(name), SETTINGS.incidents_folder), alarm(name), SETTINGS)


@cache
def frozen(name: str):
    return freeze(alarm(name), find_records(alarm(name), SETTINGS.incidents_folder))


def at(text: str) -> datetime:
    """at("2026-11-12 14:03")"""
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


@cache
def shop(name: str) -> Shop:
    return Shop(SETTINGS.shop_folder, frozen(name).live_version)


def folder(name: str):
    return SETTINGS.incidents_folder / name
