"""One name for the model, the thinking levels and every prompt together. One changed letter gives another name.

A new model or prompt goes live only after it passed the locked test set (aisre.proof.locked_set). This says what passed.

It asks today's code for its prompts. Started as a file with another version of the code in front, it gives that version's name:

    PYTHONPATH=<that version> python -P aisre/proof/fingerprint.py
"""

import hashlib
import json
import sys
from datetime import UTC, datetime
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from aisre.foundation.forms import Alarm, Receipt
from aisre.foundation.settings import Settings
from aisre.gate import lines
from aisre.investigate import desk
from aisre.judge import weigh

PASSES = Path(__file__).with_name("locked_set.jsonl")
NOT_PASSED = "This version hasn't passed the locked test set, so no new case starts. A new model or prompt has to pass it first"

WHEN = datetime(2026, 1, 5, 10, tzinfo=UTC)
ALARM = Alarm.model_validate({"incident": "INC-900", "alerts": [{"service": "checkout", "symptom": "made up", "started_at": WHEN, "severity": "P1"}]})
RECEIPT = Receipt(number=1, case=1, run=1, tool="read_number", question="made up", sources=["metrics.csv"], fields=[], value=1, normal=0,
                  file="metrics.csv", lines=[], data_from=WHEN, data_to=WHEN, read_at=WHEN, notes=["made up"])


def _asked() -> list[Any]:
    """Everything the three AIs are told, around one made-up receipt. So no wording can change without changing the name."""
    seen: list[Any] = []

    class Door:
        def ask(self, job: str, instructions: str, text: str, form: Any, *_: Any) -> None:
            seen.append([job, instructions, text, form.model_json_schema()])

    first = weigh.Verdict(causes=[], tie=False, noticed=[], happened=[], how_bad=[], how_we_know=[], not_the_cause=[], not_checked=[],
                          action="call someone", switch=None, vendor=None, fault_in=None, wrong_charges=False)
    weigh.weigh(Door(), [RECEIPT], ["made up"], ["made up"], 60, [], first, ["made up"])
    records = SimpleNamespace(records=SimpleNamespace(first=WHEN, last=WHEN), guides=lambda: ["made-up.md"])
    seen.append(["investigate", desk.INSTRUCTIONS, desk.desk_text(ALARM, records, [RECEIPT], [], ["checkout"], 10, 120), desk.Round.model_json_schema()])
    seen.append([lines.JOB, lines.INSTRUCTIONS, lines.the_line("made up"), lines.Decision.model_json_schema()])
    if find_spec("aisre.memory"):  # versions before step 13 have none
        from aisre.memory.hint import sample
        seen.append(["hint", sample()])
    return seen


def fingerprint(settings: Settings) -> str:
    models = [settings.ai_model, sorted(settings.ai_models.items()), settings.ai_thinking, settings.ai_less_thinking]
    return hashlib.sha256(json.dumps([models, _asked()], sort_keys=True).encode()).hexdigest()[:16]


def tries(file: Path = PASSES) -> list[dict[str, Any]]:
    """Every try on the locked set, the bad ones too."""
    return [json.loads(line) for line in file.read_text().splitlines()] if file.is_file() else []


def why_not(settings: Settings, file: Path = PASSES) -> str | None:
    """Why this model with these prompts may not work on a case, or None if it passed. The newest finished try with the real AI counts."""
    name = fingerprint(settings)
    counts = [one for one in tries(file) if one["fingerprint"] == name and one["real"] and one["finished"]]
    return None if counts and counts[-1]["passed"] else NOT_PASSED


if __name__ == "__main__":
    print(fingerprint(Settings(_env_file=None, passcode="only-for-this-name", database_url="none")))
    sys.exit(0)
