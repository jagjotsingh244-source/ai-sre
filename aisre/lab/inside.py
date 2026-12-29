"""This runs inside the empty room, next to one version of the shop. It needs nothing but Python itself.

The shop's own tests come first, before anything else ran, so nothing can have touched them. Then real customers buy.
"""

import json
import os
import random
import re
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import tomllib
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from customers import Customer, somebody

SHOP, DB, LOG = Path("/room/shop"), "/room/shop.db", Path("/room/shop.log")
AT_ONCE = 6
# Sends every email that waits, then ends. The shop's own worker would sleep 10 seconds between two rounds
SEND_THE_EMAILS = "from app import config, db, log, worker\nlog.ENABLED = True\nconn = db.connect(config.load()['db']['path'])\nwhile sum(worker.run_once(conn, 50, send=lambda text: None)): pass"


def room() -> dict:
    """What can be reached and seen from in here."""
    try:
        socket.create_connection(("1.1.1.1", 443), 2).close()
        internet = True
    except OSError:
        internet = False
    try:
        Path("/etc/written").touch()
        writable = True
    except OSError:
        writable = False
    return {"internet": internet, "settings": sorted(os.environ), "outside": [place for place in ("/Users", "/host_mnt", "/var/run/docker.sock", "/room/shop/.git", "/room/shop/.env") if os.path.exists(place)], "writable": writable}


def own_tests() -> dict:
    done = subprocess.run([sys.executable, "-m", "unittest", "-q"], cwd=SHOP, capture_output=True, text=True, timeout=60)
    ran = re.search(r"Ran (\d+) test", done.stderr)
    return {"ran": int(ran[1]) if ran else 0, "passed": done.returncode == 0}


def main(asked: dict) -> dict:
    told = {"room": room(), "tests": own_tests()}
    env = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PINECART_DB": DB, "PINECART_PROCESSOR_URL": "http://127.0.0.1:8099/v2"}
    subprocess.Popen([sys.executable, "tools/fake_processor.py", "--port", "8099"], cwd=SHOP, stdout=subprocess.DEVNULL)
    with LOG.open("w") as log:
        subprocess.Popen([sys.executable, "-u", "-m", "app.server"], cwd=SHOP, env=env, stdout=log)
    settings = tomllib.loads((SHOP / "config" / "pinecart.toml").read_text())
    at = f"http://127.0.0.1:{settings['app']['port']}"
    for _ in range(150):
        try:
            urllib.request.urlopen(at + "/health", timeout=1).close()
            break
        except OSError:
            time.sleep(0.1)
    with sqlite3.connect(DB, timeout=10) as db:  # the shop's own coupons. And one of its three members has saved an address
        db.row_factory = sqlite3.Row
        coupons = [dict(row) for row in db.execute("select * from coupons order by code")]
        if db.execute("select 1 from sqlite_master where name = 'addresses'").fetchone():  # older versions don't have them
            db.execute("insert or ignore into addresses (customer_id, line1, city, country) values (1, '1 Elm St', 'Springfield', 'US')")

    chance, seen = random.Random(asked["seed"]), defaultdict(list)
    many, hurry = asked["customers"], asked["per_second"] is not None
    express = settings.get("flags", {}).get("express_checkout", False)  # only then does the page have that button
    people = [Customer(at, somebody(chance, coupons, express), seen[number].append) for number in range(many)]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        if hurry:
            ready = list(pool.map(lambda one: one.fills_a_cart(), people))
        else:
            list(pool.map(lambda one: one.buys(), people))
    if hurry:  # everybody has a full cart. Now they pay, so many a second
        paying = []
        for one, is_ready in zip(people, ready, strict=True):
            if is_ready:
                paying.append(threading.Thread(target=one.pays))
                paying[-1].start()
                time.sleep(1 / asked["per_second"])
        for one in paying:
            one.join()
    sent = ""
    if (SHOP / "app" / "worker.py").exists():
        sent = subprocess.run([sys.executable, "-c", SEND_THE_EMAILS], cwd=SHOP, env=env, capture_output=True, text=True, timeout=60).stdout

    said, unsent, orders = defaultdict(list), {}, {}
    for text in (LOG.read_text() + sent).splitlines():
        if text.startswith("{") and (line := json.loads(text))["level"] == "error":
            said[line["request_id"]].append(line["msg"])
            if "order_id" in line:
                unsent[line["order_id"]] = line["msg"]
    failed = []
    for number in range(many):
        bad = [one for one in seen[number] if not 200 <= one["status"] < 300 or one["wrong"]]
        errors = [text for one in bad for text in (said.get(one["request"]) if one["request"] else None) or [one["wrong"] or f"{one['service']} answered {one['status']}"]]
        errors += [unsent[one["order"]] for one in seen[number] if one["order"] in unsent]
        if errors:
            failed.append(sorted(set(errors)))
    return told | {"customers": many, "failed": failed}


if __name__ == "__main__":
    print(json.dumps(main(json.loads(sys.argv[1]))))
    sys.stdout.flush()
    os._exit(0)  # the shop still runs. The room is thrown away with it
