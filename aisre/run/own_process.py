"""Cut off slow tools: each one runs in a process of its own, and after its seconds that process is really stopped.

A thread can't be stopped from outside, so a stuck tool in a thread would hang there forever. A process can.
What it measured until then is thrown away. It's "not checked", never "none found".
"""

import multiprocessing
import os
import signal
from collections.abc import Callable
from multiprocessing.connection import Connection
from typing import Any

from aisre.foundation.refused import Refused

# A clean helper process that has the code loaded already. Copying the server itself could copy a lock that somebody holds
_WAY = multiprocessing.get_context("forkserver")
_WAY.set_forkserver_preload(["aisre.receipts.make"])


class CutOff(Refused):
    pass


def _work(answer: Connection, work: Callable[..., Any], given: tuple) -> None:
    os.setsid()  # git runs inside it. So both can be stopped together
    try:
        answer.send((work(*given), None))
    except Refused as no:
        answer.send((None, Refused(str(no))))
    except Exception as error:  # only the kind: its text could hold a customer's data
        answer.send((None, Refused(type(error).__name__)))


def in_own_process(seconds: float, work: Callable[..., Any], *given: Any) -> Any:
    """What work gives back. Refused with the reason if it can't, or CutOff after that many seconds."""
    here, there = _WAY.Pipe(duplex=False)
    process = _WAY.Process(target=_work, args=(there, work, given), daemon=True)
    process.start()
    there.close()
    try:
        if not here.poll(seconds):
            raise CutOff(f"it was cut off after {seconds:.3g} seconds")
        found, no = here.recv()
    except EOFError:
        raise Refused("its process broke down") from None
    finally:
        for stop in (lambda: os.killpg(process.pid, signal.SIGKILL), process.kill):  # it may not have its own group yet
            try:
                stop()
            except (ProcessLookupError, PermissionError):
                pass
        process.join()
        here.close()
    if no:
        raise no
    return found
