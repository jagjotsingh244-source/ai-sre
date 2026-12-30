"""Throwaway copies of the shop. They stand in tmp/ and are gone afterwards."""

import shutil
import socket
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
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


def _own_ports() -> Iterator[int]:
    """Tests run side by side, two runs can go at the same time, and a test can start tests of its own. So each process takes a block of ports that nobody has.
    It keeps the first port of the block until it ends. That's the sign for everybody else."""
    kept = []
    for start in range(20_000, 32_000, 200):
        sign = socket.socket()
        try:
            sign.bind(("127.0.0.1", start))
        except OSError:
            sign.close()
            continue
        kept.append(sign)
        yield from range(start + 4, start + 200, 4)


_NEXT = _own_ports()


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
