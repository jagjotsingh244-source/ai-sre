"""A throwaway Postgres of our own, reached through a file. It never touches the one on this Mac or Neon."""

import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def throwaway_postgres() -> Iterator[str]:
    """Gives its address, with {} where the name of the database goes."""
    folder = Path(tempfile.mkdtemp(prefix="pg", dir="/tmp"))  # a short path, or the file's name gets too long
    run = lambda *command: subprocess.run(command, check=True, capture_output=True, timeout=30)
    try:
        run("initdb", "-D", folder / "data", "-A", "trust", "-U", "test", "-E", "UTF8", "--locale", "C", "--no-sync")
        run("pg_ctl", "-D", folder / "data", "-w", "-l", folder / "log", "-o", f"-k {folder} -c listen_addresses='' -F", "start")
        try:
            yield f"postgresql://test@/{{}}?host={folder}"
        finally:
            run("pg_ctl", "-D", folder / "data", "-m", "immediate", "stop")
    finally:
        shutil.rmtree(folder)
