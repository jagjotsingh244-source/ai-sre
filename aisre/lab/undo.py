"""Take changes back, without touching the shop's folder. Git puts together the files as they would be, and no file on the disk changes.

A change that has other changes on top of it can be undone too, if git can put it together. If not, that's a no: nobody guesses.
"""

import os
import re
import subprocess
from pathlib import Path

from aisre.changes.settings_file import SETTINGS
from aisre.foundation.refused import Refused

TESTS = "tests/"


class Workshop:
    def __init__(self, folder: Path, own: Path | None) -> None:
        """own: an empty folder for a copy of the shop's history, so the original is only read once. None: right in the shop itself, which only our practice shop allows."""
        self._env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_OPTIONAL_LOCKS": "0"}
        git = folder / ".git"
        if own is not None:
            if not own.exists():
                done = subprocess.run(["git", "clone", "-q", "--mirror", "--no-hardlinks", str(folder), str(own)], env=self._env, capture_output=True, timeout=30, check=False)
                if done.returncode:
                    raise Refused("The shop's history can't be copied")
            git = own
        self._command = ["git", "--no-replace-objects", "-c", "core.quotePath=false", "-c", "core.hooksPath=/dev/null", f"--git-dir={git}"]
        self._env["GIT_INDEX_FILE"] = str(git / "aisre-index")

    def git(self, *command: str, given: bytes | None = None, **env: str) -> bytes:
        done = subprocess.run([*self._command, *command], input=given, env=self._env | env, capture_output=True, timeout=20, check=False)
        if done.returncode:
            raise Refused("Git can't put this together")
        return done.stdout

    def name(self, *command: str, given: bytes | None = None, **env: str) -> str:
        return self.git(*command, given=given, **env).decode().strip()

    def files_of(self, version: str) -> str:
        """Git's name for all the files of a version. The same files have the same name."""
        return self.name("rev-parse", "--verify", f"{version}^{{tree}}")

    def _merged(self, base: str, live: str, other: str) -> str:
        return self.name("merge-tree", "--write-tree", "--no-messages", f"--merge-base={base}", live, other)

    def undo(self, live: str, change: str) -> str:
        """The live files without this one change. What came after it stays."""
        try:
            return self._merged(change, live, f"{change}^")
        except Refused:
            raise Refused("Later changes touched the same lines, so it can't be taken back alone") from None

    def add(self, live: str, change: str) -> str:
        return self._merged(f"{change}^", live, change)

    def switch_off(self, live: str, setting: str) -> str:
        """The live files with one switch turned from true to false."""
        part, _, name = setting.rpartition(".")
        inside, found, lines = "", False, []
        for line in self.git("show", f"{live}:{SETTINGS}").decode().splitlines(keepends=True):
            if header := re.match(r"\s*\[([^\]]+)\]", line):
                inside = header[1].strip()
            elif inside == part and (hit := re.match(rf"(\s*{re.escape(name)}\s*=\s*)true\b(.*)", line, re.S)):
                line, found = f"{hit[1]}false{hit[2]}", True
            lines.append(line)
        if not found:
            raise Refused(f"The switch {setting} isn't on")
        blob = self.name("hash-object", "-w", "--stdin", given="".join(lines).encode())
        self.git("read-tree", live)
        self.git("update-index", "--cacheinfo", f"100644,{blob},{SETTINGS}")
        return self.name("write-tree")

    def _in_history(self, live: str, target: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{40}", target):
            raise Refused("That isn't the full name of a version")
        try:
            self.git("merge-base", "--is-ancestor", target, live)
        except Refused:
            raise Refused(f"Version {target[:8]} isn't in the history of {live[:8]}") from None
        return target

    def _before_or_after(self, live: str, target: str) -> str:
        """Undoing a "go back" goes forward again."""
        try:
            return self._in_history(live, target)
        except Refused:
            self._in_history(target, live)
            return target

    def fixed(self, live: str, kind: str, target: str) -> str:
        """The files after a fix, put together fresh from its kind and its target."""
        if kind == "go back":
            return self.files_of(self._in_history(live, target))
        if kind == "undo one change":
            return self.undo(live, self._in_history(live, target))
        if kind == "switch off":
            return self.switch_off(live, target)
        if kind == "undo the fix":
            return self.files_of(self._before_or_after(live, target))
        raise Refused("There's no such kind of fix")

    def diff(self, live: str, files: str) -> str:
        return self.git("diff", "--no-renames", "--no-ext-diff", "--no-color", "--full-index", live, files).decode(errors="replace")

    def packed(self, files: str) -> bytes:
        """Only what git has: no .git, no .env, nothing else from the folder."""
        return self.git("archive", "--format=tar", files)

    def _tests(self, version: str) -> dict[str, str]:
        found = (line.split("\t", 1) for line in self.name("ls-tree", "-r", version, "--", TESTS).splitlines())
        return {file: what for what, file in found}

    def same_tests(self, live: str, files: str, before: str) -> None:
        """No fix may change the shop's tests. The only exception: a test that came with the guilty change goes back, exactly to how it was before it."""
        now, then, old = self._tests(live), self._tests(files), self._tests(before)
        for file in sorted(now.keys() | then.keys()):
            if then.get(file) not in (now.get(file), old.get(file)):
                raise Refused(f"It changes {file}. No fix may change the shop's own tests")
