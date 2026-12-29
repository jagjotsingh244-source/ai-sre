"""Customers who walk through the shop, the way a browser would. They only know what the shop answers.

This file needs nothing but Python itself, because the fix lab also takes it into the empty room.
"""

import json
import random
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

SHELVES = ("kitchen", "bedding", "bath", "lighting", "decor", "storage", "outdoor", "gifts")
PRODUCTS = 240
GUESTS = 0.62  # so many buy without an account
WAIT = 20  # seconds


def somebody(chance: random.Random, coupons: list[dict[str, Any]] = (), express: bool = False, members: int = 3) -> dict[str, Any]:
    member = None if chance.random() < GUESTS else chance.randint(1, members)
    return {"member": member, "coupon": chance.choice([None, *coupons]), "express": express and chance.random() < 0.5,
            "products": chance.sample(range(1, PRODUCTS + 1), chance.randint(1, 3)), "shelf": chance.choice(SHELVES)}


class Customer:
    def __init__(self, shop: str, who: dict[str, Any], note: Callable[[dict[str, Any]], None]) -> None:
        self._shop, self._who, self._note = shop, who, note
        self._cart, self._to_pay = "", 0

    def _ask(self, method: str, path: str, sent: dict | None = None, what: str = "") -> dict | None:
        """One request, and a line in the customers' own list. None if it failed."""
        began, status, answer, name = time.monotonic(), 0, {}, None
        request = urllib.request.Request(self._shop + path, None if sent is None else json.dumps(sent).encode(), {"Content-Type": "application/json"}, method=method)
        try:
            with urllib.request.urlopen(request, timeout=WAIT) as got:
                status, name, answer = got.status, got.headers["X-Request-Id"], json.loads(got.read())
        except urllib.error.HTTPError as error:
            status, name = error.code, error.headers["X-Request-Id"]
        except (OSError, ValueError):
            pass  # no answer at all. The status stays 0
        wrong = None
        if what == "paid" and status == 201 and answer.get("charged_cents") != self._to_pay:
            wrong = "charged a wrong amount"
        self._note({"at": datetime.now(UTC).isoformat(), "service": path.split("/")[1].partition("?")[0], "what": what, "status": status, "wrong": wrong,
                    "ms": round((time.monotonic() - began) * 1000), "request": name, "order": answer.get("order_id")})
        return answer if 200 <= status < 300 else None

    def fills_a_cart(self, looks_around: bool = True) -> bool:
        who, prices = self._who, {}
        if looks_around and self._ask("GET", f"/catalog/category/{who['shelf']}") is None:
            return False
        for product in who["products"]:
            if looks_around:
                if (page := self._ask("GET", f"/catalog/products/{product}")) is None:
                    return False
                prices[product] = page["price_cents"]
        if (cart := self._ask("POST", "/cart", {"customer_id": who["member"]})) is None:
            return False
        self._cart = cart["cart_id"]
        for product in who["products"]:
            if self._ask("POST", f"/cart/{self._cart}/items", {"sku": f"PC-{product:05d}", "qty": 1}) is None:
                return False
        together, coupon = sum(prices.values()), who["coupon"]
        if coupon and self._ask("POST", f"/cart/{self._cart}/coupon", {"code": coupon["code"]}) is None:
            return False
        off = 0 if not coupon else together * coupon["percent_off"] // 100 if coupon["kind"] == "percent" else min(coupon["amount_off_cents"], together)
        self._to_pay = together - off
        return not looks_around or self._ask("GET", f"/cart/{self._cart}") is not None and self._ask("GET", f"/checkout/{self._cart}/summary") is not None

    def pays(self, looked_around: bool = True) -> bool:
        body = {"cart_id": self._cart, "email": "customer@pinecart.example", "card_token": "tok_4242"}
        path = "/checkout/express" if self._who["express"] else "/checkout"
        return self._ask("POST", path, body, "paid" if looked_around else "paid in a hurry") is not None

    def buys(self) -> bool:
        return self.fills_a_cart() and self.pays()


class Crowd:
    """Customers who keep coming, so many a minute. They can be asked to wait outside while the version changes."""

    def __init__(self, shop: str, a_minute: float, note: Callable[[dict[str, Any]], None]) -> None:
        self.a_minute, self._shop, self._note = a_minute, shop, note
        self._open, self._ended, self._inside, self._counting = threading.Event(), threading.Event(), 0, threading.Lock()
        self._chance = random.Random()
        self.in_a_hurry = False

    def start(self) -> None:
        self._open.set()
        threading.Thread(target=self._come, daemon=True, name="customers").start()

    def _come(self) -> None:
        turn = time.monotonic()
        while not self._ended.is_set():
            if not self._open.wait(0.2):
                turn = time.monotonic()
                continue
            with self._counting:
                self._inside += 1
            threading.Thread(target=self._visit, args=(self.in_a_hurry,), daemon=True).start()
            turn = max(turn + 60 / self.a_minute, time.monotonic() - 1)  # after a sleeping Mac they don't all come at once
            self._ended.wait(max(0.0, turn - time.monotonic()))

    def _visit(self, hurry: bool) -> None:
        try:
            one = Customer(self._shop, somebody(self._chance), self._note)
            if one.fills_a_cart(looks_around=not hurry):
                one.pays(looked_around=not hurry)
        finally:
            with self._counting:
                self._inside -= 1

    def wait_outside(self, patience: float = 12) -> None:
        """Nobody new comes in, and whoever is inside may finish."""
        self._open.clear()
        until = time.monotonic() + patience
        while self._inside and time.monotonic() < until:
            time.sleep(0.05)

    def come_in(self) -> None:
        self._open.set()

    def go_home(self) -> None:
        self._ended.set()
