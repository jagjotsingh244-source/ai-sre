"""The nine practice cases of a real run, kept as files. Anybody can watch them, also while the database or the AI is down.

One real repair is kept too, in the folder "repairs". It has more in it: the tried fix, both yeses, and whether it helped.
It answers the same questions as the Store, so the page and the terminal can't see a difference. It can only read.
"""

import json
from functools import cache
from pathlib import Path
from typing import Any

from aisre.foundation.forms import Case, Cause, Judged, Receipt, Report, Step

FOLDER = Path(__file__).parent / "saved"


@cache
def _read(file: Path) -> dict[str, Any]:
    return json.loads(file.read_text())


def whole(shelf: Any, number: int) -> dict[str, Any]:
    """Everything about one case, as the page and the terminal get it. shelf: the Store or the saved ones."""
    form = lambda what: [one.model_dump(mode="json") for one in what]
    return {"case": shelf.case(number).model_dump(mode="json"), "steps": form(shelf.steps(number)), "receipts": form(shelf.receipts(number)),
            "causes": form(shelf.causes(number)), "reports": form(shelf.reports(number)), "hidden": form(one for one in shelf.judged(number) if not one.allowed)}


class Saved:
    news = 0  # nothing here ever changes

    def __init__(self, folder: Path = FOLDER) -> None:
        self.folder = folder
        self._nine = {file.stem: file for file in sorted(folder.glob("INC-*.json"))}
        self._repairs = {file.stem: file for file in sorted(folder.glob("repairs/INC-*.json"))}
        self._files = self._nine | self._repairs

    def names(self) -> list[str]:
        """The practice incidents. A repair isn't one of them."""
        return list(self._nine)

    def repairs(self) -> list[str]:
        return list(self._repairs)

    def file(self, name: str) -> Path:
        return self._files[name]

    def number(self, name: str) -> int | None:
        """INC-010 is number 10. None if it isn't kept."""
        return int(name.removeprefix("INC-")) if name in self._files else None

    def recorded(self, name: str) -> dict[str, str]:
        """When it really ran, with which version of the code and which model."""
        return _read(self._files[name])["recorded"]

    def repair(self, name: str) -> dict[str, Any]:
        """What only a repair has. Empty for the others."""
        return {part: _read(self._files[name])[part] for part in ("fix", "approval", "recovery")} if name in self._repairs else {}

    def lines(self, number: int, receipt: int) -> list[dict[str, Any]] | None:
        """The real lines of a repair's receipt. Its records stay on the owner's Mac, so they're kept here. None: the records are there."""
        return kept.get(str(receipt), []) if (kept := self._body(number).get("lines")) is not None else None

    def _body(self, number: int) -> dict[str, Any]:
        return _read(self._files[f"INC-{number:03}"])

    def case(self, number: int) -> Case:
        return Case.model_validate(self._body(number)["case"])

    def steps(self, number: int, after: int = 0) -> list[Step]:
        return [step for one in self._body(number)["steps"] if (step := Step.model_validate(one)).number > after]

    def receipts(self, number: int) -> list[Receipt]:
        return [Receipt.model_validate(one) for one in self._body(number)["receipts"]]

    def causes(self, number: int) -> list[Cause]:
        return [Cause.model_validate(one) for one in self._body(number)["causes"]]

    def reports(self, number: int) -> list[Report]:
        return [Report.model_validate(one) for one in self._body(number)["reports"]]

    def judged(self, number: int) -> list[Judged]:
        """Only what was hidden. Cases from before step 9 had no gate."""
        return [Judged.model_validate(one) for one in self._body(number).get("hidden", [])]
