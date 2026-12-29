"""One code for one exact fix. A yes counts for this code only, so nothing can be changed after the yes."""

import hashlib
import json
from typing import Any

from aisre.foundation.forms import Tested


def _result(tested: Tested) -> dict[str, Any]:
    return tested.model_dump(mode="json", exclude={"seconds"})  # how long it took says nothing about the fix


def fingerprint(kind: str, diff: str, for_version: str, shop: str, before: Tested, after: Tested, undoes: str | None = None) -> str:
    """diff: the exact change from git, before anything is hidden or shortened for the page."""
    parts = {"kind": kind, "change": diff, "version": for_version, "shop": shop, "before": _result(before), "after": _result(after)}
    if undoes:
        parts["undoes"] = undoes
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def short(code: str) -> str:
    """For people: 98e4-02ef."""
    return f"{code[:4]}-{code[4:8]}"
