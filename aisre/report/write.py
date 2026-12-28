"""The report, put together by code: only checked claims, one first action out of five, and who to call. Nothing is ever carried out."""

from collections.abc import Iterable
from datetime import date
from typing import Any

from aisre.check.receipts_real import Checked
from aisre.foundation.forms import Alarm, CrossedOut, FirstAction, Report
from aisre.foundation.refused import Refused
from aisre.judge.weigh import Verdict, cant_tell
from aisre.receipts.make import Blamed
from aisre.report.people import who_to_call


def first_action(verdict: Verdict, blamed: Blamed | None, team: dict[str, Any], call: list[str]) -> FirstAction:
    """Code fills in what the AI can't know: the version before, what can stay, the vendor's addresses. Refused if it names nothing real."""
    if verdict.action in ("go back", "undo one change"):
        if blamed is None:
            raise Refused("The answer blames no change, so there's nothing to undo")
        if blamed.before is None:
            raise Refused("The records don't say when this change went live, so nobody knows the version before it")
        why = f"The change had a reason: \"{blamed.why}\". Check that taking it back doesn't bring that problem back"
        others = ", ".join(blamed.others)
        if verdict.action == "go back":
            return FirstAction(kind="go back", target=f"version {blamed.before[:8]}", check_before=[
                "Check that nobody has gone back already", why, *([f"This also takes back {others}"] if others else [])])
        return FirstAction(kind="undo one change", target=f"change {blamed.change[:8]} by {blamed.author}", check_before=[
            "Check that nobody has undone it already", why, *([f"The same version also holds {others}. That can stay"] if others else [])])
    if verdict.action == "switch off":
        if verdict.switch is None:
            raise Refused("It doesn't say which switch")
        return FirstAction(kind="switch off", target=verdict.switch, check_before=["Check that the switch is still on", "Check what else it turns off"])
    if verdict.action == "wait for the vendor":
        asked = (verdict.vendor or "").lower()
        name = next((name for name in team["vendors"] if asked and (asked in name.lower() or name.lower() in asked)), None)
        if name is None:
            raise Refused(f"The vendor {verdict.vendor or '(no name)'} isn't on the list of vendors")
        vendor = team["vendors"][name]
        # Written with (at), because every address with an @ gets hidden before it's saved. This one is a company's, not a person's
        support = [f"Write to their support: {vendor['support'].replace('@', ' (at) ')}"] if vendor.get("support") else ["No support address is on the list"]
        return FirstAction(kind="wait for the vendor", target=name, check_before=[
            f"Look at their status page: {vendor['status_page']}. The agent can't open websites", *support])
    return FirstAction(kind="call someone", target=call[0].partition(":")[0] if call else None, check_before=["Send them this case with its receipts"])


def write(verdict: Verdict, checked: Checked, blamed: Blamed | None, not_checked: Iterable[str], alarm: Alarm, day: date, team: dict[str, Any], known: Iterable[str]) -> Report:
    crossed_out, sure = list(checked.crossed_out), not cant_tell(verdict)
    # Without a cause nobody owns the fault yet, so only the alarm counts
    call = who_to_call(team, alarm, day, blamed.files if blamed and sure else [], verdict.fault_in if sure else None,
                       author=blamed.author if blamed and sure else None, wrong_charges=verdict.wrong_charges, known=known)
    somebody = first_action(verdict.model_copy(update={"action": "call someone"}), None, team, call)
    action = somebody
    if sure:
        try:
            action = first_action(verdict, blamed, team, call)
        except Refused as no:
            crossed_out.append(CrossedOut(text=f"First action: {verdict.action}", why=str(no)))
        else:
            if crossed_out and action.kind != "call someone":
                crossed_out.append(CrossedOut(text=f"First action: {action.kind}, {action.target}", why="The checks failed, so somebody has to look first"))
                action = somebody
    return Report(**checked.claims, not_checked=list(dict.fromkeys([*not_checked, *verdict.not_checked])), first_action=action, call=call, warnings=[], crossed_out=crossed_out)
