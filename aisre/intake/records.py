"""Find its records: a case reads the one folder its alarm names, and no other."""

from pathlib import Path

from aisre.foundation.forms import Alarm
from aisre.foundation.refused import Refused


def find_records(alarm: Alarm, incidents: Path, asked: str | None = None) -> Path:
    """The alarm's form allows only names like INC-010, so nobody can climb out with ../"""
    if asked is not None and asked != alarm.incident:
        raise Refused(f"This case may only read the records of {alarm.incident}")
    folder = incidents / alarm.incident
    if folder.is_symlink() or not folder.is_dir():
        raise Refused(f"There are no records for {alarm.incident}")
    return folder
