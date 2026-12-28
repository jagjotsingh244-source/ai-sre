"""Look at an incident's evidence in the terminal. No AI, and nothing is saved.

    uv run python -m aisre.foundation.evidence INC-010
    uv run python -m aisre.foundation.evidence INC-010 read_number checkout errors --from 14:03 --to 14:24
    uv run python -m aisre.foundation.evidence INC-010 search_logs checkout --words "database connection"
    uv run python -m aisre.foundation.evidence INC-007 read_change cd8df66
    uv run python -m aisre.foundation.evidence INC-010 receipts
    uv run python -m aisre.foundation.evidence INC-010 receipts --change "2=900 of 2,418 requests failed"
"""

import argparse
import json
import re
import sys
from datetime import UTC, datetime

from aisre.changes.history import list_changes, read_change
from aisre.changes.reach import can_reach
from aisre.changes.shop import Shop
from aisre.foundation.forms import Alarm, Answer, Receipt
from aisre.foundation.refused import Refused
from aisre.foundation.settings import Settings, load_settings
from aisre.intake.clock import freeze
from aisre.intake.records import find_records
from aisre.investigate.first_look import first_look
from aisre.receipts.make import Receipts
from aisre.tools.gaps import find_gaps
from aisre.tools.logs import failing_pages, group_logs, search_logs
from aisre.tools.numbers import read_number
from aisre.tools.records import Records


def where_it_fails(alarm: Alarm, records: Records) -> list[str]:
    """The pages the error lines name. A service without such lines counts as a whole, such as one with wrong amounts."""
    services = dict.fromkeys(alert.service for alert in alarm.alerts)
    return list(dict.fromkeys(page for service in services for page in failing_pages(records, service) or [service]))


def _question(words: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evidence", description="Look at an incident's evidence. No AI.")
    parser.add_argument("incident", help="such as INC-010")
    parser.add_argument("--records", help="whose records to read. Only the incident's own are allowed")
    tools = parser.add_subparsers(dest="tool", help="one tool alone. Without one, you get the first look")
    for name in ("read_number", "search_logs", "group_logs", "find_gaps"):
        tool = tools.add_parser(name)
        tool.add_argument("service")
        if name == "read_number":
            tool.add_argument("number")
        if name == "search_logs":
            for option in ("--version", "--level", "--words"):
                tool.add_argument(option)
        tool.add_argument("--from", dest="start", help="HH:MM, or YYYY-MM-DD HH:MM")
        tool.add_argument("--to", dest="end", help="this minute still counts")
        tool.add_argument("--records", default=argparse.SUPPRESS)
    for name in ("list_changes", "read_change", "can_reach"):
        tool = tools.add_parser(name)
        if name != "list_changes":
            tool.add_argument("change")
        tool.add_argument("--records", default=argparse.SUPPRESS)
    five = tools.add_parser("receipts", help="the five first receipts")
    five.add_argument("--change", metavar="NUMBER=VALUE", help="change one on purpose, to see that measuring again catches it")
    five.add_argument("--records", default=argparse.SUPPRESS)
    return parser.parse_args(words)


def _time(text: str | None, day: datetime) -> datetime | None:
    if text is None:
        return None
    try:
        return datetime.fromisoformat(text if "-" in text else f"{day:%Y-%m-%d} {text}").replace(tzinfo=UTC)
    except ValueError:
        raise Refused(f"I can't read the time {text}. Write HH:MM, or YYYY-MM-DD HH:MM, in UTC") from None


def _text(value: object) -> str:
    if isinstance(value, list):
        return "; ".join(_text(one) for one in value)
    if isinstance(value, dict):
        if set(value) == {"setting", "from", "to"}:
            return f"{value['setting']}: {value['from']} to {value['to']}"
        return ", ".join(f"{name} {_text(one)}" for name, one in value.items())
    return f"{value:g}" if isinstance(value, float) else str(value)


def show(answer: Answer) -> None:
    value = "" if answer.value is None else f" = {_text(answer.value)}"
    print(f"\n{answer.tool}: {answer.question}{value}")
    for note in answer.notes:
        print(f"  * {note}")
    print(f"  * Looked in {answer.file}: {', '.join(answer.sources)}. Fields: {', '.join(answer.fields)}")
    for row in answer.rows:
        path = row.get("path")
        print("    " + (" -> ".join(path) + f"  [{row['touched']}]" if path else "  ".join(f"{name}={_text(one)}" for name, one in row.items() if one not in ([], None))))


def show_receipt(receipt: Receipt) -> None:
    print(f"\nR{receipt.number}  {receipt.question}\n    {receipt.value or 'Nothing is recorded'}")
    print(f"    Normal: {receipt.normal or 'nothing to compare with'}")
    for note in receipt.notes:
        print(f"    * {note}")
    lines = "".join(f", {receipt.file}:{line}" for line in receipt.lines[:3])
    more = f" and {len(receipt.lines) - 3} more lines" if len(receipt.lines) > 3 else ""
    print(f"    From {receipt.tool}, {', '.join(receipt.sources)}{lines or f', {receipt.file}'}{more}")


def show_receipts(receipts: Receipts, change: str | None) -> None:
    number, _, value = (change or "").partition("=")
    for found in first_look(receipts):
        if found.receipt is None:
            print(f"\n--  {found.question}\n    Not checked: {found.reason}")
            continue
        receipt = found.receipt
        if number == str(receipt.number):
            receipt = receipt.model_copy(update={"value": value})
        show_receipt(receipt)
        same = receipts.again(receipt)
        print(f"    Measured again: {same}{'' if same == 'same' else '. Thrown out'}. {found.seconds:.1f} s")


def main(words: list[str], settings: Settings) -> int:
    asked = _question(words)
    try:
        file = settings.incidents_folder / asked.incident / "alert.json"
        if not re.fullmatch(r"INC-[0-9]{3}", asked.incident):
            raise Refused("An incident is named like INC-010")
        if not file.is_file():
            raise Refused(f"There are no records for {asked.incident}")
        alarm = Alarm.model_validate(json.loads(file.read_text()))
        folder = find_records(alarm, settings.incidents_folder, asked.records)
        records, clock = Records(folder, alarm, settings), freeze(alarm, folder)
        shop, day = Shop(settings.shop_folder, clock.live_version), records.trouble
        times = [_time(getattr(asked, name, None), day) for name in ("start", "end")]
        if asked.tool == "receipts":
            show_receipts(Receipts(alarm, folder, clock.at, clock.live_version, settings), asked.change)
            return 0
        match asked.tool:
            case "read_number":
                answers = [read_number(records, asked.service, asked.number, *times)]
            case "search_logs":
                answers = [search_logs(records, asked.service, *times, version=asked.version, level=asked.level, words=asked.words)]
            case "group_logs":
                answers = [group_logs(records, asked.service, *times)]
            case "find_gaps":
                answers = [find_gaps(records, asked.service, *times)]
            case "list_changes":
                answers = [list_changes(folder, clock.at, shop)]
            case "read_change":
                answers = [read_change(folder, clock.at, shop, asked.change)]
            case "can_reach":
                answers = [can_reach(shop, asked.change, where_it_fails(alarm, records))]
            case _:
                service = alarm.alerts[0].service
                changes = list_changes(folder, clock.at, shop)
                answers = [read_number(records, service, "error_rate"), group_logs(records, service),
                           find_gaps(records, service, records.first), changes]
                answers += [can_reach(shop, one["change"], where_it_fails(alarm, records)) for version in changes.rows for one in version["changes"]]
    except Refused as no:
        print(f"No. {no}")
        return 1
    print(f"{asked.incident}. The first alert fired at {clock.at:%Y-%m-%d %H:%M:%S} UTC. Live then: {(clock.live_version or 'nobody wrote it down')[:8]}")
    for answer in answers:
        show(answer)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], load_settings()))
