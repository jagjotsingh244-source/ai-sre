"""Promise 9: it can't change anything in the shop. Every tool of V1 only reads."""

import json
import subprocess
from pathlib import Path

from aisre.investigate.desk import TOOLS, Round
from aisre.proof.fake_ai import FakeAI, good
from aisre.receipts import make
from tests.step2.practice import SETTINGS, folder
from tests.step4.practice import pick, round_of, run

MAY_READ = {"read_number", "search_logs", "group_logs", "find_gaps", "list_changes", "read_change", "can_reach",
            "follow_request", "compare_groups", "read_guide"}  # the list in the spec


def test_the_ai_can_only_pick_tools_that_read():
    offered = set(Round.model_json_schema()["$defs"]["Pick"]["properties"]["tool"]["enum"])
    assert offered == set(TOOLS) and offered <= MAY_READ and offered <= set(make.TOOLS)
    assert set(make.TOOLS) - MAY_READ == {"find_start", "list_alarms", "read_alarms"}  # only code uses these. They read the numbers and the alarm


def test_no_tool_can_write_or_call_out():
    for part in ("tools", "changes", "receipts", "investigate"):
        for file in Path("aisre", part).glob("*.py"):
            code = file.read_text()
            for way in ("write_text", "write_bytes", "open(\"w", ".unlink", "os.system", "shell=True", "urllib", "httpx", "import requests", "psycopg", " eval(", " exec("):
                assert way not in code, f"{file}: {way}"


def test_after_a_case_with_every_tool_the_shop_and_the_records_are_the_same(store, settings):
    def state():
        shop = SETTINGS.shop_folder
        git = [subprocess.run(["git", *what], cwd=shop, capture_output=True, text=True, check=True).stdout for what in (["status", "--short"], ["rev-parse", "HEAD"], ["for-each-ref"])]
        return git, {file.name: file.read_bytes() for file in folder("INC-010").iterdir()}
    before = state()
    ai = FakeAI([good(round_of(pick(service="checkout"), pick("group_logs", service="cart"), pick("find_gaps", service="cart"))),
                 good(round_of(pick("read_number", service="postgres", number="cpu_pct"), pick("read_change", change="c6611ad"), pick("can_reach", change="c6611ad", would_sink="no path"))),
                 good(round_of(done=True, sink_test=11))])
    run(store, settings, ai)
    assert len(store.receipts(1)) == 11 and state() == before
    json.dumps([step.text for step in store.steps(1)])
