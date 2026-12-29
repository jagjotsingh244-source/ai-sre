"""How the AI SRE talks to our practice shop. The key for "Break it" and "Put it back" is only taken here, and only for a person's click.
The Dispatcher has a key of its own, and brings it along. The AI and its tools can't get here: a test holds that."""

import json
import urllib.error
import urllib.parse
import urllib.request
from http.client import HTTPException
from pathlib import Path
from typing import Any

from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings
from aisre.shop.failures import FAILURES
from aisre.shop.keeper import KEY

OFF = "The practice shop is off. Start it on the Mac with: uv run python -m aisre.shop"
NOT_HERE = "The practice shop only runs on the owner's Mac, so it can't be broken here"


class Silent(Refused):
    """No answer. That says nothing about whether the shop heard it."""


def ask(settings: Settings, path: str, key: str | None = None, sent: dict | None = None) -> Any:
    if settings.practice_shop is None:
        raise Refused(NOT_HERE)
    if urllib.parse.urlsplit(settings.practice_shop_door).hostname != "127.0.0.1":
        raise Refused("The practice shop's door has to be on this Mac, so no key ever leaves it")
    request = urllib.request.Request(settings.practice_shop_door + path, None if key is None else json.dumps(sent or {}).encode(), {"X-Shop-Key": key} if key else {})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=20) as answer:
            return json.loads(answer.read())
    except urllib.error.HTTPError as no:
        try:
            why = json.loads(no.read())["detail"]
        except (OSError, ValueError, KeyError, HTTPException):
            raise Silent(OFF) from None
        raise Refused(why) from None
    except (OSError, ValueError, HTTPException):
        raise Silent(OFF) from None


def look(settings: Settings) -> dict[str, Any]:
    """How the shop is doing. Off or not here is an answer too, never a guess."""
    failures = [{"name": name, "title": one.title, "says": one.says, "like": one.like} for name, one in FAILURES.items()]
    try:
        return {"on": True, "failures": failures, "off": None, **ask(settings, "/state")}
    except Refused as no:
        return {"on": False, "failures": failures, "off": str(no)}


def live_version(settings: Settings) -> str:
    """What the shop runs right now, asked fresh."""
    return ask(settings, "/state")["version"]


def _key(settings: Settings) -> str:
    try:
        return (Path(settings.practice_shop or "") / KEY).read_text()
    except OSError:
        raise Refused(NOT_HERE if settings.practice_shop is None else OFF) from None


def break_it(settings: Settings, failure: str) -> None:
    ask(settings, "/break", _key(settings), {"failure": failure})


def put_back(settings: Settings) -> None:
    ask(settings, "/back", _key(settings))
