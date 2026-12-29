"""Throwaway copies of the shop. They stand in tmp/ and are gone afterwards."""

import os
import shutil
import socket
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import count
from pathlib import Path

from tests.step2.practice import SETTINGS

ROOT = Path(__file__).parents[2]
GOOD = "926948bfd2446bcec8f82d5554e37dae3079f6de"


@contextmanager
def copy_of_the_shop(version: str = GOOD) -> Iterator[Path]:
    (ROOT / "tmp").mkdir(exist_ok=True)
    there = Path(tempfile.mkdtemp(prefix="shop-", dir=ROOT / "tmp"))
    try:
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(SETTINGS.shop_folder), str(there / "shop")], check=True)
        subprocess.run(["git", "-C", str(there / "shop"), "checkout", "-q", "--detach", version], check=True)
        yield there / "shop"
    finally:
        shutil.rmtree(there)


_NEXT = count(20_000 + 200 * int(os.environ.get("PYTEST_XDIST_WORKER", "gw0")[2:]), 4)  # each process has its own ports, so tests side by side never meet


def free_port() -> int:
    """This one and the next one are free."""
    for port in _NEXT:
        try:
            for one in (port, port + 1):
                with socket.socket() as door:
                    door.bind(("127.0.0.1", one))
            return port
        except OSError:
            continue
    raise AssertionError
