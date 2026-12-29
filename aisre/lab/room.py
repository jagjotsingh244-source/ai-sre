"""An empty room: a container with one version of the shop. No keys, no internet, no folder of this Mac, nothing to write on but its own memory.

It's thrown away afterwards, whatever happens.
"""

import io
import json
import os
import secrets
import subprocess
import tarfile
from pathlib import Path
from typing import Any

from aisre.lab.undo import Workshop
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.shop import customers

MARK = "aisre-room"
LOCKED = ["--network", "none", "--read-only", "--tmpfs", "/room:size=200m,mode=1777", "--tmpfs", "/tmp:size=50m,mode=1777", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
          "--pids-limit", "1500", "--memory", "768m", "--memory-swap", "768m", "--cpus", "2", "--user", "65534:65534", "--env", "HOME=/tmp", "--env", "PYTHONDONTWRITEBYTECODE=1", "--pull", "never", "--label", MARK]
SEED = 10  # the same customers buy before and after the fix


class DockerOff(Refused):
    """Nothing is wrong with the fix. The lab just can't work right now."""


def _docker(*command: str, given: bytes | None = None, seconds: float = 15) -> subprocess.CompletedProcess:
    env = {name: os.environ[name] for name in ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT") if name in os.environ}  # no key of this program goes along
    try:
        return subprocess.run(["docker", *command], input=given, env=env, capture_output=True, timeout=seconds, check=False)
    except FileNotFoundError:
        raise DockerOff("Docker isn't on this computer, so no copy of the shop can be made") from None


def ready(settings: Settings) -> None:
    try:
        there = _docker("image", "inspect", settings.lab_image, "--format", "{{.Id}}")
        on = there.returncode == 0 or _docker("version", "--format", "{{.Server.Version}}").returncode == 0
    except subprocess.TimeoutExpired:
        raise DockerOff("Docker doesn't answer, so no copy of the shop can be made") from None
    if not on:
        raise DockerOff("Docker is off, so no copy of the shop can be made. Open Docker Desktop, and it goes on by itself")
    if there.returncode:
        raise DockerOff(f"Docker doesn't have {settings.lab_image} yet. Get it once with: docker pull {settings.lab_image}")


def _packed(work: Workshop, files: str) -> bytes:
    box = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(work.packed(files))) as shop, tarfile.open(fileobj=box, mode="w") as out:
        for one in shop:
            if one.isdir() or one.isfile():  # no links that could lead out
                one.name = f"shop/{one.name}"
                out.addfile(one, shop.extractfile(one) if one.isfile() else None)
        for source in (Path(__file__).with_name("inside.py"), Path(customers.__file__)):
            one, text = tarfile.TarInfo(source.name), source.read_bytes()
            one.size, one.mode = len(text), 0o644
            out.addfile(one, io.BytesIO(text))
    return box.getvalue()


def in_a_room(work: Workshop, files: str, settings: Settings, rush: bool = False) -> dict[str, Any]:
    """What the shop's own tests and the customers say about these files."""
    asked = {"seed": SEED, "customers": settings.lab_rush_customers if rush else settings.lab_customers, "per_second": settings.lab_rush_per_second if rush else None}
    name = f"{MARK}-{secrets.token_hex(6)}"
    try:
        done = _docker("run", "--rm", "-i", "--name", name, *LOCKED, settings.lab_image, "sh", "-c", 'cd /room && tar xf - && exec python inside.py "$1"', "room", json.dumps(asked),
                       given=_packed(work, files), seconds=settings.lab_seconds)
    except subprocess.TimeoutExpired:
        raise Refused(f"The copy wasn't done after {settings.lab_seconds} seconds") from None
    finally:
        try:
            _docker("rm", "-f", name)
        except (subprocess.TimeoutExpired, DockerOff):
            pass  # Docker went away, and the room with it
    if done.returncode:
        ready(settings)  # says so if it's Docker's fault
        raise Refused("The shop didn't run in the copy")
    try:
        return json.loads(done.stdout.decode().strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Refused("The copy gave no answer") from None
