"""The three failures that can be picked. Each one is an ordinary version of the shop with one guilty change on top of the good one.

They stand in the practice shop's own history, so the tools find and read them like any other change.
"""

from pathlib import Path
from typing import NamedTuple

from aisre.changes.undo import Workshop

GOOD = "926948bfd2446bcec8f82d5554e37dae3079f6de"
WHEN = "2026-12-01T09:00:00+00:00"  # always the same, so the same failure is always the same version. Dates prove nothing anyway


class Failure(NamedTuple):
    title: str
    says: str  # for the page
    like: str  # the recorded incident it's like
    author: tuple[str, str]
    message: str
    add: str | None = None  # the change it puts on top of the good version
    undo: str | None = None  # or the change it takes out
    busy: bool = False  # it only shows when many customers come at once


FAILURES = {
    "card": Failure("Card payments get too little time", "Paying by card may only take 0.3 seconds instead of 3. The card company often needs longer.", "INC-002",
                    ("Daniel Okafor", "daniel.okafor@pinecart.example"), "payment: cut CardProc timeout to 300 ms so slow charges stop holding checkout threads", add="9667caa33e3c72422cd6bb40715f17759b8e1481"),
    "emails": Failure("Guests get no emails", "The order email greets everybody by first name. Guests don't have one, so their email is never sent.", "INC-001",
                      ("Hannah Brooks", "hannah.brooks@pinecart.example"), "notifications: simplify the greeting in order emails", undo="f0daa2ef8ee8da337518cd38378cb423e42d2525"),
    "connections": Failure("Checkout gets too few connections", "Checkout may use 5 connections to the database instead of 50. It only shows when the shop is busy, so many more customers come first.", "INC-010",
                           ("Daniel Okafor", "daniel.okafor@pinecart.example"), "checkout: lower db pool to 5 after the db instance downsize", add="c6611ad545e93df77e626bca463a51340d68798f", busy=True),
}


def version_of(shop: Path, name: str) -> str:
    """The version with this failure. It's written into our practice shop's history the first time, and nowhere else."""
    failure, work = FAILURES[name], Workshop(shop, own=None)
    files = work.add(GOOD, failure.add) if failure.add else work.undo(GOOD, failure.undo or "")
    who, mail = failure.author
    person = {f"GIT_{role}_{part}": value for role in ("AUTHOR", "COMMITTER") for part, value in (("NAME", who), ("EMAIL", mail), ("DATE", WHEN))}
    version = work.name("commit-tree", files, "-p", GOOD, "-m", failure.message, **person)
    work.git("update-ref", f"refs/aisre/failures/{name}", version)  # so git never throws it away
    return version
