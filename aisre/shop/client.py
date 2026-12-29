"""How the AI SRE's page talks to our practice shop. This is the only file outside the shop's own program that ever takes its key,
and it does so only for a person's click. The AI and its tools can't get here: a test holds that."""

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.shop.failures import FAILURES
from aisre.shop.keeper import KEY

OFF = "The practice shop is off. Start it on the Mac with: uv run python -m aisre.shop"
NOT_HERE = "The practice shop only runs on the owner's Mac, so it can't be broken here"


def _ask(settings: Settings, path: str, key: str | None = None, sent: dict | None = None) -> Any:
    if settings.practice_shop is None:
        raise Refused(NOT_HERE)
    request = urllib.request.Request(settings.practice_shop_door + path, None if key is None else json.dumps(sent or {}).encode(), {"X-Shop-Key": key} if key else {})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=20) as answer:
            return json.loads(answer.read())
    except urllib.error.HTTPError as no:
        raise Refused(json.loads(no.read())["detail"]) from None
    except (OSError, ValueError):
        raise Refused(OFF) from None


def look(settings: Settings) -> dict[str, Any]:
    """How the shop is doing. Off or not here is an answer too, never a guess."""
    failures = [{"name": name, "title": one.title, "says": one.says, "like": one.like} for name, one in FAILURES.items()]
    try:
        return {"on": True, "failures": failures, "off": None, **_ask(settings, "/state")}
    except Refused as no:
        return {"on": False, "failures": failures, "off": str(no)}


def live_version(settings: Settings) -> str:
    """What the shop runs right now, asked fresh."""
    return _ask(settings, "/state")["version"]


def _key(settings: Settings) -> str:
    try:
        return (Path(settings.practice_shop or "") / KEY).read_text()
    except OSError:
        raise Refused(NOT_HERE if settings.practice_shop is None else OFF) from None


def break_it(settings: Settings, failure: str) -> None:
    _ask(settings, "/break", _key(settings), {"failure": failure})


def put_back(settings: Settings) -> None:
    _ask(settings, "/back", _key(settings))
