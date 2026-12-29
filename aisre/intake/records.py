"""Find its records: a case reads the one folder its alarm names, and no other."""

from pathlib import Path

from aisre.foundation.forms import Alarm
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings

OUR_RECORDS = "var/records"  # inside our practice shop


def _our_shop(settings: Settings) -> Path:
    if settings.practice_shop is None:
        raise Refused("This case is about our practice shop, and that only runs on the Mac")
    return settings.practice_shop


def records_of(alarm: Alarm, settings: Settings, asked: str | None = None) -> Path:
    """A recorded incident, or our own running shop. The tools can't tell the difference."""
    return find_records(alarm, _our_shop(settings) / OUR_RECORDS if alarm.of_our_shop else settings.incidents_folder, asked)


def code_of(alarm: Alarm, settings: Settings) -> Path:
    return _our_shop(settings) if alarm.of_our_shop else settings.shop_folder


def find_records(alarm: Alarm, incidents: Path, asked: str | None = None) -> Path:
    """The alarm's form allows only names like INC-010, so nobody can climb out with ../"""
    if asked is not None and asked != alarm.incident:
        raise Refused(f"This case may only read the records of {alarm.incident}")
    folder = incidents / alarm.incident
    if folder.is_symlink() or not folder.is_dir():
        raise Refused(f"There are no records for {alarm.incident}")
    return folder
