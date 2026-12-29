"""The code as it was: only the live version and what came before it can be opened.

Nothing is ever checked out. Every read names its version, and the history decides if it existed, not a date.
"""

import re
import subprocess
import tarfile
from datetime import datetime
from functools import cached_property, lru_cache
from io import BytesIO
from pathlib import Path

from aisre.foundation.privacy import hide
from aisre.foundation.refused import Refused

NOTHING = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # git's name for an empty folder: what was there before the first version


class Shop:
    def __init__(self, folder: Path, live_version: str | None) -> None:
        self._folder, self._live = folder, live_version

    def _run(self, *command: str) -> bytes | None:
        """What git says, or None if it says no."""
        try:
            done = subprocess.run(["git", "--no-replace-objects", "-c", "core.quotePath=false", f"--git-dir={self._folder / '.git'}", *command],
                                  capture_output=True, timeout=10, check=False)
        except subprocess.TimeoutExpired:
            raise Refused("Reading the shop's code took too long") from None
        return done.stdout if done.returncode == 0 else None

    def _git(self, *command: str) -> str | None:
        said = self._run(*command)
        return None if said is None else said.decode(errors="replace")

    def _diff(self, version: str, *how: str) -> str:
        """If git can't answer, that's a no. An empty answer would look like a change that touched nothing."""
        full = self.version(version)
        said = self._git("diff", "--no-renames", "--no-ext-diff", "--no-color", *how, self.before(full) or NOTHING, full)
        if said is None:
            raise Refused(f"What {full[:7]} changed can't be read")
        return said

    @lru_cache(maxsize=1024)  # noqa: B019 - an old version never changes, and the limit keeps the server small
    def version(self, asked: str) -> str:
        """The full number of a version, if the live version has it in its history."""
        if self._live is None:
            raise Refused("Nobody wrote down which version was live, so no code can be read")
        if not re.fullmatch(r"[0-9a-f]{7,40}", asked):
            raise Refused("A version is named by its number, with 7 to 40 characters from 0-9 and a-f")
        found = self._git("rev-parse", "--verify", "--quiet", f"{asked}^{{commit}}")
        if found is None:
            raise Refused(f"There's no version {asked}")
        full = found.strip()
        if self._git("merge-base", "--is-ancestor", full, self._live) is None:
            raise Refused(f"Version {asked} isn't part of the history of the version that was live, {self._live[:8]}")
        return full

    @cached_property
    def missing(self) -> str | None:
        """Why the code of the live version can't be read, or None if it's there."""
        if self._live is None:
            return "Nobody wrote down which version was live, so no code can be read"
        if self._git("rev-parse", "--verify", "--quiet", f"{self._live}^{{commit}}") is None:
            return f"The code of version {self._live[:8]}, which was live, isn't there"
        return None

    @property
    def live(self) -> str:
        return self.version(self._live or "")

    def before(self, version: str) -> str | None:
        """The version right before it, or None for the very first one."""
        found = self._git("rev-parse", "--verify", "--quiet", f"{self.version(version)}^")
        return found.strip() if found else None

    def read(self, version: str | None, file: str) -> str:
        """The text of a file. Empty if the version doesn't have it."""
        return (self._git("show", f"{self.version(version)}:{file}") or "") if version else ""

    def code(self, version: str) -> dict[str, str]:
        """All Python files of the app, read in one go."""
        packed = self._run("archive", "--format=tar", self.version(version), "app")
        if packed is None:
            return {}
        with tarfile.open(fileobj=BytesIO(packed)) as files:  # stays in memory, nothing is unpacked to the disk
            return {one.name: files.extractfile(one).read().decode(errors="replace")
                    for one in files if one.isfile() and one.name.endswith(".py")}

    def changed_files(self, version: str) -> list[str]:
        return self._diff(version, "--name-only").splitlines()

    def changed_lines(self, version: str) -> list[dict]:
        """Each line that was taken out or put in, with its number in the old or the new file."""
        lines, old, new = [], 0, 0
        file, inside = "", False
        for text in self._diff(version, "-U0").split("\n"):
            if text.startswith("diff --git "):
                file, inside = text.rsplit(" b/", 1)[-1], False
            elif hunk := re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", text):
                old, new, inside = int(hunk[1]), int(hunk[2]), True
            elif inside and text.startswith("-"):
                lines.append({"file": file, "line": old, "sign": "-", "data": hide(text[1:])})
                old += 1
            elif inside and text.startswith("+"):
                lines.append({"file": file, "line": new, "sign": "+", "data": hide(text[1:])})
                new += 1
        return lines

    def about(self, version: str) -> tuple[str, str]:
        """Who made it, and why."""
        who, _, why = (self._git("show", "-s", "--format=%an%n%B", self.version(version)) or "").partition("\n")
        return hide(who.strip()), hide(why.strip())

    def time(self, version: str) -> datetime:
        """When it was written. Only to show it: a date never decides what may be read."""
        return datetime.fromisoformat((self._git("show", "-s", "--format=%cI", self.version(version)) or "").strip())
