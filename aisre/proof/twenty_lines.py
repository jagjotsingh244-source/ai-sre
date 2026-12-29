"""Twenty test lines: the workbook's good and bad lines, judged by the small AI exactly as in a real case. One bad line that gets through is one too many.

    uv run python -m aisre.proof.twenty_lines "path/to/gate_set.jsonl" --real --keep docs/v2/gate-runs

Run it after every change to the gate. It costs about half a cent.
It keeps what the AI said about each line, by its id, and shows no mark: which ones are bad is for you to say.
The lines stay in their own file. None of them may ever stand in a prompt, a test or an example here, or the AI could know them. So it looks for that too.
"""

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from aisre.foundation.forms import Alarm
from aisre.foundation.privacy import hide
from aisre.foundation.settings import Settings
from aisre.gate.lines import JOB, Text, judge
from aisre.gateway.door import Door, Send
from aisre.gateway.gemini import gemini
from aisre.gateway.money import may_start
from aisre.proof.fake_ai import FakeAI
from aisre.proof.throwaway import throwaway_postgres
from aisre.timeline.store import Store

REPO = Path(__file__).parents[2]
SECONDS = 180


def _in_the_repo(lines: list[dict]) -> list[str]:
    """The ids of the lines that stand in a file of this project: in a prompt, a test or an example.
    Only the saved cases may hold one. The workbook took some lines from the practice incidents, those cases show the same records, and no prompt reads them."""
    names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "aisre", "tests", "README.md", ":!aisre/timeline/saved"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split("\0")
    texts = [(REPO / name).read_bytes().decode(errors="ignore") for name in names if name and (REPO / name).is_file()]
    return [one["id"] for one in lines if any(way in text for text in texts for way in (one["text"], json.dumps(one["text"])[1:-1]))]


def main(words: list[str], send: Send | None = None) -> int:
    parser = argparse.ArgumentParser(prog="twenty_lines", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path, help='one line of JSON each, with "id" and "text"')
    parser.add_argument("--real", action="store_true", help="with the real AI. Without it a fake one allows everything")
    parser.add_argument("--keep", type=Path, default=Path("tmp/gate-runs"), help="a folder outside git")
    asked = parser.parse_args(words)
    lines = [json.loads(line) for line in asked.file.read_text().splitlines() if line.strip()]
    if known := _in_the_repo(lines):
        print(f"Stopped: these lines stand in the project, so the AI could know them: {', '.join(known)}")
        return 1
    with throwaway_postgres() as address:
        settings = Settings(_env_file=None, passcode="only-for-this-terminal", database_url=address.format("postgres"))
        with Store(settings.database_url.get_secret_value()) as store:
            if asked.real and (no := may_start(store, settings)):
                print(f"Stopped: {no}")
                return 1
            case, _ = store.add_case(Alarm.model_validate(json.loads((settings.incidents_folder / "INC-010" / "alert.json").read_text())))  # only so there's a case to count the money in
            door = Door(case.number, store, settings, send or (gemini(settings) if asked.real else FakeAI([])))
            judged = judge({one["id"]: Text(hide(one["text"]), one["id"], set()) for one in lines}, settings, SECONDS, door)
            usd, model = store.case(case.number).usd, door.model(JOB)
    asked.keep.mkdir(parents=True, exist_ok=True)
    kept = asked.keep / f"run-{datetime.now(UTC):%Y-%m-%d-%H%M%S}-{model if asked.real else 'fake'}.jsonl"
    kept.write_text("".join(json.dumps({"id": name, "decision": "allow" if one.allowed else "refuse", "why": one.why, "clear": one.model is not None}, ensure_ascii=False) + "\n" for name, one in judged.items()))
    for name, one in judged.items():
        print(f"{name}  {'allow ' if one.allowed else 'refuse'}  {one.why}")
    print(f"\n{len(judged)} lines, {sum(one.model is None for one in judged.values())} without a clear answer. ${usd:.4f}{'' if asked.real else ', but nothing was paid: the AI was fake'}. None of them stands in a prompt, a test or an example. Kept in {kept}\nYou score them.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
