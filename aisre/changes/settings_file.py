"""What a change did to the shop's settings."""

import tomllib
from typing import Any

from aisre.changes.shop import Shop
from aisre.foundation.refused import Refused

SETTINGS = "config/pinecart.toml"
ABSENT = "not there"


def _flat(settings: dict, before: str = "") -> dict[str, Any]:
    found = {}
    for name, value in settings.items():
        found |= _flat(value, f"{before}{name}.") if isinstance(value, dict) else {before + name: value}
    return found


def all_settings(shop: Shop, version: str | None) -> dict[str, Any]:
    try:
        return _flat(tomllib.loads(shop.read(version, SETTINGS)))
    except tomllib.TOMLDecodeError:
        raise Refused(f"{SETTINGS} is broken in version {(version or '')[:8]}") from None


def changed_settings(shop: Shop, version: str) -> list[dict]:
    try:
        old, new = (all_settings(shop, v) for v in (shop.before(version), version))
    except Refused:
        raise Refused(f"{SETTINGS} is broken in this change or right before it") from None
    return [{"setting": name, "from": old.get(name, ABSENT), "to": new.get(name, ABSENT)}
            for name in sorted(old | new) if old.get(name, ABSENT) != new.get(name, ABSENT)]
