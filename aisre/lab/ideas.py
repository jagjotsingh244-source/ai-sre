"""The only three kinds of fixes, and what each would change exactly. Nothing is tried here, and no new code is ever written."""

from typing import NamedTuple

from aisre.lab.undo import Workshop
from aisre.foundation.forms import GoesBack, NotOffered
from aisre.foundation.refused import Refused
from aisre.receipts.make import Receipts

LONGEST_DIFF = 5000  # a person has to see every line of it


class Idea(NamedTuple):
    kind: str
    target: str  # the version, the change or the switch
    files: str  # git's name for the files after it
    diff: str
    goes_back: list[GoesBack]


def ideas(desk: Receipts, blamed: str, work: Workshop) -> tuple[list[Idea], list[NotOffered]]:
    """In the order to try them. If good changes came along, taking back only the guilty one goes first, and going back a whole version last."""
    live, guilty, no = desk.shop.live, desk.blamed(blamed), []
    about = lambda change: GoesBack(change=change, author=desk.shop.about(change)[0], why=desk.shop.about(change)[1].partition("\n")[0])
    since = work.name("rev-list", live, f"^{guilty.before}").splitlines() if guilty.before else []
    others = [change for change in since if change != guilty.change]
    switches = [name for name, value in desk.settings_of(guilty.change).items() if value is True and desk.switches().get(name) is True]

    def back() -> tuple[str, str, str, list[GoesBack]]:
        return "go back", guilty.before or "", work.files_of(guilty.before or ""), [about(guilty.change), *map(about, others)]

    def undo() -> tuple[str, str, str, list[GoesBack]]:
        return "undo one change", guilty.change, work.undo(live, guilty.change), [about(guilty.change)]

    def off(name: str) -> tuple[str, str, str, list[GoesBack]]:
        return "switch off", name, work.switch_off(live, name), []

    ways = [("Undo only this change", undo), *((f"Switch off {name}", lambda name=name: off(name)) for name in switches)]
    if guilty.before:
        ways.insert(len(ways) if others else 0, (f"Go back to version {guilty.before[:8]}", back))
    found: list[Idea] = []
    for name, way in ways:
        try:
            kind, target, files, takes_back = way()
            work.same_tests(live, files, guilty.before if kind == "go back" else f"{guilty.change}^")
            if files == work.files_of(live):
                raise Refused("It changes nothing")
            diff = work.diff(live, files)
            if any(line.startswith(("--- a/migrations/", "+++ b/migrations/")) for line in diff.splitlines()):
                raise Refused("It takes back a change to the database, and taking back the code doesn't take back the data")
            if len(diff) > LONGEST_DIFF:
                raise Refused("The exact change is too long to show every line of it, so nobody could check it")
        except Refused as why:
            no.append(NotOffered(what=name, why=str(why)))
            continue
        if files not in {one.files for one in found}:  # two ways to the very same files are one fix
            found.append(Idea(kind, target, files, diff, takes_back))
    return found, no
