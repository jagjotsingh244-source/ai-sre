"""The same in the terminal: one command sends an alarm, one watches a case. Both ask the same addresses as the page.

    uv run aisre watch INC-010                                      one of the saved cases, played again
    uv run aisre watch 7                                            a case of the live server
    uv run aisre send alert.json                                    needs the passcode in your .env file. The practice alarms are in the incidents folder
    uv run aisre send alert.json --one-by-one                       each alarm in it alone, in the order they rang. The ones that belong together share a case

They talk to the live link. For another server add --at http://localhost:8080
"""

import argparse
import json
import re
import sys
import textwrap
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any

from aisre.foundation.settings import LIVE_LINK, SettingsProblem, load_settings

WIDE = 78
TRY_AGAIN_AFTER, TRIES = 2, 5
NO_ANSWER = "The server doesn't answer."

STATES = {"waiting": "Waiting", "working": "Working", "cause found": "Cause found", "can't tell": "Can't tell", "checks failed": "Checks failed", "stopped": "Stopped", "waiting for the AI": "Waiting for the AI"}
STORY = {"happened": "What happened", "how_bad": "How bad", "how_we_know": "How we know", "not_the_cause": "What it's not"}
ACTIONS = {"go back": "Go back to", "undo one change": "Undo only", "switch off": "Switch off", "wait for the vendor": "Wait for", "call someone": "Call"}
SURE = {"proven": "Proven", "not enough proof": "Not enough proof", "ruled out": "Ruled out"}
ENDINGS = {"passed": "Passed", "failed": "Failed", "couldn't be done": "Couldn't be done", "doesn't fit this case": "Doesn't fit this case"}
WAYS = {"can reach": "It can reach what fails. That alone proves nothing.", "no path": "It can't reach what fails.", "can't follow": "Code can't follow it, so it isn't cleared."}


# What it says. test_same_in_the_terminal.py holds these lines next to the page, word for word

def took(seconds: float) -> str:
    return f"{seconds:.1f} s" if seconds < 60 else f"{int(seconds // 60)} min {int(seconds % 60 + 0.5)} s"  # rounded as a browser does it


def usd(dollars: float) -> str:
    return f"${dollars:.{3 if 0 < dollars < 0.1 else 2}f}"


def _when(alarm: dict) -> str:
    first = alarm["alerts"][0]
    at = datetime.fromisoformat(first.get("fired_at") or first["started_at"]).astimezone(UTC)
    return f"{at.day} {'Sept' if at.month == 9 else f'{at:%b}'}, {at:%H:%M}"  # as a browser writes it


def _chips(numbers: list[int]) -> str:
    return " ".join(f"R{number}" for number in numbers) or "nothing"


def _claims(claims: list[dict]) -> str:
    return " ".join(f"{claim['text']} [{_chips(claim['receipts'])}]" for claim in claims)


def _urgency(alarm: dict[str, Any]) -> str:
    """Of the most urgent alarm in it, as in the waiting line."""
    return min(one["severity"] for one in alarm["alerts"])


def step_lines(step: dict, receipt: dict | None) -> list[str]:
    """What was asked or done, and under it what came back."""
    if receipt is None:
        return [step["text"] or step["kind"]]
    value = receipt["value"]
    return [receipt["question"], "Nothing is recorded" if value is None else str(int(value) if isinstance(value, float) and value.is_integer() else value), receipt["tool"]]


def answer_lines(body: dict[str, Any]) -> list[str]:
    """The finished answer, in the same order as on the page. An empty line stands between two parts."""
    case, steps, causes = body["case"], body["steps"], body["causes"]
    alarm, alert, state = case["alarm"], case["alarm"]["alerts"][0], case["state"]
    since = max((place for place, step in enumerate(steps) if step["kind"] == "started again"), default=0)
    picked = sum(step["kind"] in ("picked", "tries to sink it") for step in steps)
    lines = [f"{alarm['incident']}   {_urgency(alarm)}   {alert['service']}   {_when(alarm)} UTC   {STATES[state]}", ""]
    limits = [f"{took(sum(step['seconds'] for step in steps[since:]))} of 3 min", f"{picked} of 10 picked tests", f"{case['ai_calls']} of 15 AI calls", ""]
    if went_on := [step["text"] for step in steps if step["kind"] == "went on"]:
        lines += [went_on[-1], ""]
    if hint := [step["text"] for step in steps if step["kind"] == "hint"]:
        lines += [f"{hint[-1]}.", ""]
    limits += alarm_lines(body.get("alarms"))
    if state == "waiting for the AI":
        return [*lines, f"Waiting for the AI. {steps[-1]['text']}.", "", alert["symptom"], "", *limits]
    if not body["reports"]:
        why = steps[-1]["text"] if steps and steps[-1]["kind"] == "stopped" else "This case was cut off before it was done. What's measured is saved."
        return [*lines, "The case stopped.", why, "", alert["symptom"], "", *limits]
    report = body["reports"][-1]
    if state == "checks failed":
        lines += ["Checks failed. Don't act on this answer.", "Plain code found something in it that can't be trusted. It's crossed out below.", ""]
    if state == "can't tell":
        lines += ["Can't tell.", "The receipts don't show one clear cause. So it doesn't guess.", *(f"- {one}." for one in report["missing"]), ""]
    lines.append(_claims(report["noticed"]) or alert["symptom"])
    if causes and state != "can't tell" and causes[0]["sentence"] not in [bad["text"] for bad in report["crossed_out"]]:
        lines.append(causes[0]["sentence"])
        if others := [one for one in causes[1:] if one["separate"]]:
            lines += ["", "Separate problems at the same time", *(f"- {one['sentence']}" for one in others)]
    lines.append("")
    if report["warnings"]:
        lines += ["Mind this", *(f"- {one}" for one in report["warnings"]), ""]
    if hidden := len(body.get("hidden", [])):
        lines += ["Hidden from the AI", f"{hidden} kind{'s' * (hidden != 1)} of text from the records {'was' if hidden == 1 else 'were'}n't shown to the AI. "
                  "Such a text may give orders or say who's to blame, or nobody could judge it.", ""]
    for part, title in STORY.items():
        if report[part]:
            lines += [title, _claims(report[part]), ""]
    if report["crossed_out"]:  # also if only a single sentence fell and the cause stands
        lines += ["Crossed out", *(f"- {bad['text']} {bad['why']}." for bad in report["crossed_out"]), ""]
    if state == "checks failed":
        if report["missing"]:
            lines += ["What's missing", *(f"- {one}." for one in report["missing"]), ""]
    action = report["first_action"]
    lines += ["First action", f"{ACTIONS[action['kind']]} {action['target'] or 'the team on call'}", "Before you act", *(f"- {one}" for one in action["check_before"]),
              "The agent only suggests this. It can't do it.", "", "Call"]
    for person in report["call"]:
        name, _, why = person.partition(": ")
        lines += [f"- {name}", f"  {why}"]
    lines.append("")
    if causes:
        lines.append("Every cause it weighed")
        for place, one in enumerate(causes, 1):
            lines.append(f"{place}. {one['sentence']}")
            if one["separate"]:
                lines.append("   A separate problem.")
            if one["alarms"]:
                lines.append(f"   It explains alarm {', '.join(map(str, one['alarms']))}. The fault is in {one['fault_in'] or 'an unknown place'}.")
            if one["link_only_in_code"]:
                lines.append(f"   Only the code shows this link: {one['link_only_in_code']}")
            if one["explained"]:
                lines.append(f"   What speaks against it is explained: {_claims(one['explained'])}")
            lines.append(f"   {SURE[one['certainty']]}")
            lines.append(f"   {one['why']}." if one["why"] else "   Nobody counted this yet")
            lines.append(f"   For: {_chips(one['receipts_for'])}   Against: {_chips(one['receipts_against'])}")
        lines += ["The judge ranked them. How sure each one is gets counted by plain code.", ""]
    if report["side_by_side"]:
        lines.append("Each change, next to what the errors say")
        for row in report["side_by_side"]:
            lines += [f"- Change {row['change'][:8]} by {row['author']}", f"  {row['what']}", f"  {row['touched']} [{_chips(row['receipts'][:1])}]",
                      f"  The errors: {row['errors']}", f"  {WAYS.get(row['way'], row['way'])} [{_chips(row['receipts'][1:])}]"]
        lines.append("")
    if report["checks"]:
        lines += ["Every check of this answer", *(f"- {ENDINGS[one['ending']]}: {one['name']}{' ' + one['why'] + '.' if one['why'] else ''}" for one in report["checks"]), ""]
    if report["not_checked"]:
        lines += ["What we couldn't check", *(f"- {one}" for one in report["not_checked"]), ""]
    return [*lines, *fix_lines(body), *limits]


def alarm_lines(joined: dict[str, Any] | None) -> list[str]:
    """Which alarms belong to this case, and why. The server says it in words."""
    if joined is None:
        return []
    return [joined["title"], *(line for one in joined["alarms"] for line in (f"- {one['rang']} {one['alarm']}", f"  {one['why']}")), joined["mind"], ""]


def fix_lines(body: dict[str, Any]) -> list[str]:
    """What the fix lab tried. The server says it in words, so the page shows exactly the same."""
    tried, lines = body.get("fix"), []
    if tried is None:
        return ["The fix", f"{body['lab']}.", ""] if body.get("lab") else []
    if fix := tried["fix"]:
        lines += ["The fix", fix["title"], fix["code"], f"{fix['for']}.", "The agent only tried it on a copy. Nothing changes in the shop without your two yeses.", "", "The exact change", *(line["text"] for line in fix["change"]), "",
                  "What goes back", *(f"- {one}" for one in fix["goes_back"]), "", "Tried on a copy first", fix["tries"][0], *fix["before"], *fix["errors"], fix["tries"][1], *fix["after"], fix["room"], "",
                  "How to undo it", fix["undo"], "", *approval_lines(body.get("approval")), *recovery_lines(body.get("recovery"))]
    else:
        lines += ["The fix", f"{tried['none']}.", ""]
    if tried["not_offered"]:
        lines += ["Not offered", *(f"- {one}" for one in tried["not_offered"]), ""]
    if tried["call"]:
        lines += ["Who can help now", *(f"- {one}" for one in tried["call"]), ""]
    return lines


def approval_lines(now: dict[str, Any] | None) -> list[str]:
    """How your two yeses stand. You give them on the page: the terminal only shows them."""
    if now is None:
        return []
    first = now["ask"] == 1
    lines = ["Your two yeses", *([f"The cause: {now['cause']}"] if first and now["cause"] else []), *(["Mind this before you say yes", *(f"- {one}" for one in now["warnings"])] if first and now["warnings"] else [])]
    lines += [f"{one['what']}, {one['who']} {one['at']}{'' if one['counts'] else ', void'}" for one in now["signed"]]
    return [*lines, now["title"], *(f"- {one}" for one in now["look"] or []), *now["says"], now["code"], ""]


def recovery_lines(now: dict[str, Any] | None) -> list[str]:
    """Whether the change helped, counted from real checkouts."""
    return ["Did it help?", now["title"], *now["says"], ""] if now else []


# How it's printed

BARE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")  # a log line could hold codes that change what a terminal shows


def _print(text: str = "", red: bool = False) -> None:
    text = BARE.sub("", text)
    print(f"\033[31m{text}\033[0m" if red and sys.stdout.isatty() else text, flush=True)


def fold(line: str) -> list[str]:
    """Long lines go on below, under the first word."""
    lead = re.match(r" *(?:- |\d+\. )?", line)[0]
    return textwrap.wrap(line, WIDE, subsequent_indent=" " * len(lead), break_long_words=False, break_on_hyphens=False, drop_whitespace=True) or [""]


def print_answer(body: dict[str, Any]) -> None:
    titles = {*STORY.values(), "Mind this", "Separate problems at the same time", "Crossed out", "What's missing", "First action", "Call", "Every cause it weighed", "Each change, next to what the errors say", "What we couldn't check", "Hidden from the AI", "Every check of this answer", "The fix", "The exact change", "What goes back", "Tried on a copy first", "How to undo it", "Your two yeses", "Did it help?", "Not offered", "Who can help now"}
    for line in answer_lines(body):
        for part in [line.upper()] if line in titles else fold(line):
            _print(part, red=line.startswith(("Checks failed.", "The case stopped.")))


def print_step(step: dict, receipt: dict | None) -> None:
    first, *under = [part for line in step_lines(step, receipt) for part in textwrap.wrap(line, 54) or [""]]
    tag = f"R{receipt['number']}" if receipt else "AI" if step["tokens"] else ""
    _print(f"  {tag:<4}{first:<56}{took(step['seconds']):>8}{usd(step['usd']) if step['usd'] else '':>8}".rstrip())
    for line in under:
        _print(f"      {line}")


# Asking the server

class NoServer(Exception):
    pass


class Server:
    def __init__(self, link: str) -> None:
        self.link = link.rstrip("/")
        self._open = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar())).open  # the cookie is the pass

    def ask(self, method: str, path: str, sent: bytes | None = None) -> tuple[int, Any]:
        request = urllib.request.Request(self.link + path, sent, method=method)
        try:
            with self._open(request, timeout=30) as answer:
                status, text = answer.status, answer.read()
        except urllib.error.HTTPError as error:
            status, text = error.code, error.read()
        except OSError:
            raise NoServer from None
        try:
            return status, json.loads(text) if text else None
        except ValueError:
            return status, text.decode(errors="replace")

    def watch(self, name: str) -> Iterator[tuple[str, Any]]:
        """The same steps the page gets. If the connection breaks, it comes back and asks only for what it missed."""
        last, lost = 0, 0
        while True:
            try:
                with self._open(f"{self.link}/api/cases/{name}/live?after={last}&replay={str(name.startswith('INC-')).lower()}", timeout=60) as lines:
                    event = ""
                    for line in lines:
                        text = line.decode().rstrip("\n")
                        if text.startswith("event: "):
                            event = text.removeprefix("event: ")
                        elif text.startswith("data: "):
                            data = json.loads(text.removeprefix("data: "))
                            if event == "end":
                                return
                            if event == "step":
                                last, lost = data["step"]["number"], 0
                            yield event, data
            except (OSError, ValueError):  # ValueError: cut off in the middle of a step
                pass
            lost += 1
            if lost > TRIES:
                raise NoServer
            yield "lost", None
            time.sleep(TRY_AGAIN_AFTER)


def _each_alone(whole: bytes) -> list[bytes]:
    """The alarms of one message, each in a message of its own, in the order they rang."""
    sent = json.loads(whole)
    return [json.dumps(sent | {"alerts": [one]}).encode() for one in sorted(sent["alerts"], key=lambda one: datetime.fromisoformat(one.get("fired_at") or one["started_at"]))]


def send(server: Server, file: Path, passcode: Callable[[], str], one_by_one: bool = False) -> int:
    try:
        alarm = file.read_bytes()
    except OSError:
        _print(f"There's no file {file}", red=True)
        return 1
    try:
        alarms = _each_alone(alarm) if one_by_one else [alarm]
    except (ValueError, TypeError, KeyError, AttributeError):
        _print("These alarms can't be read one by one. Nothing was started.", red=True)
        return 1
    status, _ = server.ask("POST", "/api/passcode", passcode().encode())
    if status != 204:
        _print("Wrong passcode" if status == 401 else NO_ANSWER, red=True)
        return 1
    cases = set()
    for alarm in alarms:
        if (number := _send_one(server, alarm)) is None:
            return 1
        cases.add(number)
    if one_by_one:
        _print(f"{len(alarms)} alarm{'s' * (len(alarms) != 1)}, {len(cases)} case{'s' * (len(cases) != 1)}")
    for number in sorted(cases):
        _print(f"  uv run aisre watch {number}{'' if server.link == LIVE_LINK else f' --at {server.link}'}")
    return 0


def _send_one(server: Server, alarm: bytes) -> int | None:
    """The number of its case, or None if it was sent back."""
    status, said = server.ask("POST", "/api/cases", alarm)
    if status == 422:
        _print("Sent back", red=True)
        for reason in said["detail"]:
            _print(f"  {reason}")
        _print("Nothing was started.")
        return None
    if status not in (200, 201):
        _print(f"That didn't work. {said['detail'] if isinstance(said, dict) else NO_ANSWER}", red=True)
        _print("You can safely try again: the same alarm never opens a second case.")
        return None
    if joined := said.get("joined"):
        _print(f"It belongs to case {said['number']}: {joined['why']}.{' The work there had begun, so it only gets listed.' if joined['late'] else ''}")
    else:
        _print(f"Case {said['number']} is open. Watch it work." if said["new"] else f"You already sent this one. It's still case {said['number']}. Nothing new was started.")
    return said["number"]


def watch(server: Server, name: str) -> int:
    status, body = server.ask("GET", f"/api/cases/{name}")
    if status != 200:
        _print(body["detail"] if isinstance(body, dict) and isinstance(body.get("detail"), str) else NO_ANSWER, red=True)
        return 1
    alarm = body["case"]["alarm"]
    _print(f"{alarm['incident']}   {_urgency(alarm)}   {alarm['alerts'][0]['service']}   {_when(alarm)} UTC")
    _print(alarm["alerts"][0]["symptom"])
    if recorded := body.get("recorded"):
        _print(f"A replay of a real run on {recorded['at'][:10]}. It's faster, but the seconds and the costs are the real ones.")
        for line in fold(recorded.get("note", "")):
            _print(line)
    _print()
    seconds = cost = 0.0
    for event, data in server.watch(name):
        if event == "step":
            print_step(data["step"], data["receipt"])
            seconds, cost = seconds + data["step"]["seconds"], cost + data["step"]["usd"]
        elif event == "lost":
            _print("  Lost the connection. The case goes on without it. Trying again.", red=True)
    _print(f"\n  {'TOTAL':<60}{took(seconds):>8}{usd(cost):>8}\n\n{'-' * WIDE}\n")
    print_answer(server.ask("GET", f"/api/cases/{name}")[1])
    _print(f"Open a receipt on the page: {server.link}/#/cases/{name}")
    return 0


def main(words: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aisre", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    both = argparse.ArgumentParser(add_help=False)
    both.add_argument("--at", default=LIVE_LINK, metavar="LINK", help="another server")
    commands = parser.add_subparsers(dest="command", required=True)
    sends = commands.add_parser("send", parents=[both], help="send an alarm")
    sends.add_argument("file", type=Path)
    sends.add_argument("--one-by-one", action="store_true", help="each alarm in the file alone, as monitoring would send them")
    commands.add_parser("watch", parents=[both], help="watch a case").add_argument("name", help="its number, or a saved one such as INC-010")
    asked = parser.parse_args(words)
    server = Server(asked.at)
    try:
        if asked.command == "watch":
            if not re.fullmatch(r"[0-9]{1,18}|INC-[0-9]{3}", asked.name):
                _print(f"There's no case {asked.name}", red=True)
                return 1
            return watch(server, asked.name)
        return send(server, asked.file, lambda: load_settings().passcode.get_secret_value(), asked.one_by_one)
    except NoServer:
        _print(f"{NO_ANSWER} Try again in a moment.", red=True)
    except SettingsProblem as problem:
        _print(str(problem), red=True)
    except KeyboardInterrupt:
        _print("\nYou stopped watching. The case goes on without you.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
