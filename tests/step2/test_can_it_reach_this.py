import subprocess
from textwrap import dedent

import pytest

from aisre.changes.reach import can_reach
from aisre.changes.shop import Shop
from aisre.foundation.evidence import where_it_fails
from tests.step2.practice import alarm, records, shop

# From docs/v0/tries: 6 can be to blame, 3 can't
FOUND = [
    ("INC-001", "3d6a355", "can reach"),
    ("INC-002", "9667caa", "can reach"),
    ("INC-004", "f9aa74f", "no path"),
    ("INC-005", "3a86831", "can reach"),
    ("INC-007", "cd8df66", "can reach"),
    ("INC-007", "1b1b994", "no path"),
    ("INC-010", "c6611ad", "can reach"),
    ("INC-013", "90854f3", "can reach"),
    ("INC-013", "68541c1", "no path"),
]


@pytest.mark.parametrize("name, change, verdict", FOUND)
def test_all_nine_changes_come_out_right(name, change, verdict):
    answer = can_reach(shop(name), change, where_it_fails(alarm(name), records(name)))
    assert answer.value == verdict, answer.rows
    assert bool(answer.rows) == (verdict == "can reach")


def test_it_starts_at_the_pages_the_error_lines_name():
    assert where_it_fails(alarm("INC-005"), records("INC-005")) == ["POST /checkout/express"]
    assert where_it_fails(alarm("INC-013"), records("INC-013")) == ["checkout"]  # nothing fails, but the amounts are wrong
    assert "payment" in where_it_fails(alarm("INC-002"), records("INC-002"))  # its own error lines name no page


def test_the_way_is_shown():
    [row, *_] = can_reach(shop("INC-007"), "cd8df66", ["GET /checkout/#/summary"]).rows
    assert row["path"][0] == "GET /checkout/#/summary" and row["path"][-1] == "cart.cart_totals"
    assert "checkout.order_summary" in row["path"]


def test_a_setting_only_reaches_the_pages_that_use_it():
    assert can_reach(shop("INC-010"), "c6611ad", ["catalog"]).value == "no path"
    assert can_reach(shop("INC-005"), "3a86831", ["GET /checkout/#/summary"]).value == "no path"


def test_can_reach_never_says_guilty():
    assert any("doesn't mean" in note for note in can_reach(shop("INC-010"), "c6611ad", ["checkout"]).notes)


SERVER = """
    from app import cart, db
    ROUTES = [("GET", ("cart", "*"), "cart", "get_cart"), ("GET", ("help",), "help", "help")]

    class App:
        def handle(self, method, path):
            with self.pools["cart"].connection() as conn:
                return getattr(self, "r_get_cart")(conn)

        def r_get_cart(self, conn):
            return cart.show(conn)

        def r_help(self, conn):
            return "help"
"""
BASE = {
    "app/server.py": SERVER,
    "app/cart.py": """
        MOST = 20

        def show(conn):
            return price(conn.execute("SELECT * FROM products"))[:MOST]

        def price(rows):
            return rows

        def unused():
            return 1
    """,
    "app/stock.py": """
        def refill(conn):
            conn.execute("UPDATE products SET stock = 1")
    """,
    "app/db.py": """
        class Pool:
            def __init__(self, wait):
                self.wait = wait

            def connection(self):
                return self.wait

        def make_pools(cfg):
            return Pool(cfg["wait_s"])
    """,
    "config/pinecart.toml": "wait_s = 8\n",
}


def tiny_shop(folder, changed):
    """A made-up shop with one change: files with their new text, or None for deleted."""
    git = lambda *command: subprocess.run(
        ["git", "-C", folder, "-c", "user.name=Sam", "-c", "user.email=s@example.com", *command], check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    for files, message in ((BASE, "before"), (changed, "the change")):
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(dedent(text))
        git("add", "-A")
        git("commit", "-qm", message)
    change = git("rev-parse", "HEAD")
    return Shop(folder, change), change


@pytest.mark.parametrize("what, file, old, new, page, verdict", [
    ("a function further down", "app/cart.py", "return rows", "return rows[1:]", "GET /cart/#", "can reach"),
    ("the same, for another page", "app/cart.py", "return rows", "return rows[1:]", "GET /help", "no path"),
    ("a fixed number", "app/cart.py", "MOST = 20", "MOST = 0", "GET /cart/#", "can reach"),
    ("a function nobody uses", "app/cart.py", "return 1", "return 2", "GET /cart/#", "no path"),
    ("a deleted function", "app/cart.py", "def price(rows):", "def prize(rows):", "GET /cart/#", "can reach"),
    ("only a comment", "app/cart.py", "MOST = 20", "MOST = 20  # at most", "GET /cart/#", "no path"),
    ("what writes the table the page reads", "app/stock.py", "stock = 1", "stock = 0", "GET /cart/#", "can reach"),
    ("the shared connections", "app/db.py", "return self.wait", "return None", "GET /help", "can reach"),
    ("a setting that is read once at the start", "config/pinecart.toml", "8", "0", "GET /help", "can reach"),
    ("a page that doesn't exist", "app/cart.py", "return rows", "return rows[1:]", "GET /nowhere", "can't follow"),
])
def test_other_kinds_of_changes(tmp_path, what, file, old, new, page, verdict):
    small, change = tiny_shop(tmp_path, {file: BASE[file].replace(old, new)})
    assert can_reach(small, change, [page]).value == verdict


@pytest.mark.parametrize("file, text, verdict", [
    ("migrations/0002.sql", "drop table products;", "can't follow"),
    ("config/pinecart.toml", "wait_s = 8\nnobody_reads_this = 1\n", "can't follow"),
    ("app/broken.py", "def (", "can't follow"),
    ("docs/cart.md", "hello", "no path"),
    ("tests/test_cart.py", "def test(): pass", "no path"),
])
def test_what_it_cannot_follow_is_never_cleared(tmp_path, file, text, verdict):
    small, change = tiny_shop(tmp_path, {file: text})
    assert can_reach(small, change, ["GET /cart/#"]).value == verdict


def test_a_service_without_pages_or_lines_cannot_be_followed():
    assert can_reach(shop("INC-010"), "c6611ad", ["postgres"]).value == "can't follow"


def test_a_later_change_is_refused():
    from aisre.foundation.refused import Refused
    with pytest.raises(Refused):
        can_reach(shop("INC-010"), "e190c81", ["checkout"])
