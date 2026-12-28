"""Trusted guides only: a team guide can be read if a person marked it as trusted, and if it was already there on that day."""

import re
from datetime import UTC, date, datetime, time
from typing import NamedTuple

from aisre.foundation.forms import Answer
from aisre.foundation.privacy import hide
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings

REVIEWED = re.compile(r"Last reviewed: (\d{4}-\d{2}-\d{2})")
NAME = re.compile(r"[a-z0-9-]+\.md")
MOST_LINES = 60


class Guide(NamedTuple):
    name: str
    reviewed: date | None
    problem: str | None  # why it can't be used
    text: str  # empty if it can't be used, so nobody can quote it


def look_up(settings: Settings, name: str, at: datetime) -> Guide:
    file = settings.guides_folder / name
    if not NAME.fullmatch(name) or not file.is_file() or file.is_symlink():
        return Guide(name, None, "isn't one of the team guides", "")
    text = file.read_text(encoding="utf-8")
    found = REVIEWED.search(text)
    reviewed = date.fromisoformat(found[1]) if found else None
    if name not in settings.trusted_guides:
        return Guide(name, reviewed, f"is outdated: nobody has reviewed it since {reviewed}" if reviewed else "isn't marked as trusted", "")
    if reviewed is None:
        return Guide(name, None, "doesn't say when it was reviewed", "")
    if reviewed >= at.date():  # on the same day nobody knows which came first
        return Guide(name, reviewed, f"was reviewed on {reviewed}, after the trouble had started. So it didn't exist like this yet", "")
    return Guide(name, reviewed, None, text)


def readable(settings: Settings, at: datetime) -> list[str]:
    return [name for name in sorted(settings.trusted_guides) if look_up(settings, name, at).problem is None]


def read_guide(settings: Settings, name: str, at: datetime) -> Answer:
    guide = look_up(settings, name.removeprefix("runbooks/"), at)
    if guide.problem:
        raise Refused(f"The guide {guide.name[:60] or '(no name)'} {guide.problem}. These can be read: {', '.join(readable(settings, at)) or 'none'}")
    others = {file.name for file in settings.guides_folder.glob("*.md")} - set(readable(settings, at))
    notes = ["It's advice from the team, no proof of what happened"]
    for line in filter(str.strip, guide.text.splitlines()):
        notes.append("(One line is left out: it sends the reader to a guide that can't be used)" if any(other in line for other in others) else hide(line))
    day = datetime.combine(guide.reviewed, time(), UTC)
    return Answer(tool="read_guide", question=f"the guide {guide.name}", file=f"runbooks/{guide.name}", sources=[guide.name], fields=["text"], data_from=day, data_to=day,
                  value=f"Reviewed on {guide.reviewed}", total=len(notes), rows=[], notes=notes[:MOST_LINES])
