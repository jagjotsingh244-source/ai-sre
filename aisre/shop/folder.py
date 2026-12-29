"""Only one folder may ever be changed or broken: our practice shop. Or a throwaway copy of it in this project's tmp/."""

import os
import subprocess
from pathlib import Path

from aisre.foundation.refused import Refused
from aisre.foundation.settings import PRACTICE_SHOP
from aisre.shop.failures import FAILURES, GOOD, version_of
from aisre.shop.fixing import FIXES

COPIES = Path(__file__).parents[2] / "tmp"


def git(shop: Path, *command: str) -> str:
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_CONFIG_GLOBAL": "/dev/null"}
    done = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-C", str(shop), *command], env=env, capture_output=True, text=True, timeout=30, check=False)
    if done.returncode:
        raise Refused(f"Git said no in {shop.name}")
    return done.stdout.strip()


def only_ours(folder: Path) -> Path:
    """The real place of the folder, or a no. A link to somewhere else doesn't help."""
    real = folder.resolve()
    if real != PRACTICE_SHOP.resolve() and COPIES.resolve() not in real.parents:
        raise Refused(f"{folder} isn't our practice shop. Nothing else may ever be started, changed or broken")
    if not (real / ".git").is_dir() or not (real / "app" / "server.py").is_file():
        raise Refused(f"There's no shop in {folder}")
    if git(real, "status", "--porcelain", "--untracked-files=no"):
        raise Refused("Somebody changed files in the practice shop by hand. Put them back first, so nothing gets lost")
    return real


def known_version(shop: Path) -> str:
    """What stands there now. It has to be one of ours: then going back to the good version loses nothing."""
    now = git(shop, "rev-parse", "HEAD")
    ours = {GOOD, *git(shop, "for-each-ref", "--format=%(objectname)", FIXES).split()}
    if now not in ours and now not in {version_of(shop, name) for name in FAILURES}:
        raise Refused(f"The practice shop stands at {now[:8]}. That isn't the good version, and none of the three failures")
    return now
