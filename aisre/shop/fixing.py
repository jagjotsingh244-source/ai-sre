"""The shop's own side of a fix. It takes no files from anybody: it's told which change to take back, and makes the version itself.

Every fix has a number. The shop writes it down before it changes anything, so the same number never works twice.
"""

import json
from pathlib import Path

from aisre.foundation.refused import Refused
from aisre.lab.undo import Workshop
from aisre.shop.failures import WHEN

FIXES = "refs/aisre/fixes/"
LIST = "fixes.jsonl"  # next to the records of the alarms


def fixed_version(shop: Path, order: dict[str, str]) -> str:
    """The version that the fix leads to. If its files aren't exactly the tested ones, it's a no."""
    work, live = Workshop(shop, own=None), order["version"]
    files = work.fixed(live, order["kind"], order["target"])
    if files != order["result"]:
        raise Refused("This isn't the change that was tested")
    if order["kind"] in ("go back", "undo the fix"):
        return work.name("rev-parse", "--verify", f"{order['target']}^{{commit}}")
    person = {f"GIT_{role}_{part}": value for role in ("AUTHOR", "COMMITTER") for part, value in (("NAME", "AI SRE"), ("EMAIL", "ai-sre@pinecart.example"), ("DATE", WHEN))}
    version = work.name("commit-tree", files, "-p", live, "-m", f"Fix {order['number']}: {order['kind']}, {order['target']}", **person)
    work.git("update-ref", f"{FIXES}{order['number']}", version)  # so git keeps it, and the shop knows it at the next start
    return version


def known_fixes(records: Path) -> dict[str, str | None]:
    """Each number with the version it put live. None: it began, and nobody knows of an end."""
    try:
        lines = (records / LIST).read_text().splitlines()
    except FileNotFoundError:
        return {}
    return {one["number"]: one["version"] for one in map(json.loads, lines)}


def note(records: Path, number: str, version: str | None) -> None:
    records.mkdir(parents=True, exist_ok=True)
    with (records / LIST).open("a", encoding="utf-8") as file:
        file.write(json.dumps({"number": number, "version": version}) + "\n")
