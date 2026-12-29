"""A tried fix, in the words that the page and the terminal both show. So they can't say different things."""

from typing import Any

from aisre.foundation.forms import Fix, Tried
from aisre.lab.fingerprint import short

TITLES = {"go back": "Go back to version {}", "undo one change": "Undo only change {}", "switch off": "Switch off {}", "undo the fix": "Undo the fix, and go to version {} again"}


def exact_change(diff: str) -> list[dict[str, str]]:
    """Every line that changes, under the name of its file. git's own bookkeeping stays out."""
    shown, old = [], ""
    for line in diff.splitlines():
        if line.startswith("--- "):
            old = line[4:].removeprefix("a/")
        elif line.startswith("+++ "):
            new = line[4:].removeprefix("b/")
            shown.append({"kind": "file", "text": f"{old}, deleted" if new == "/dev/null" else new})
        elif line[:1] in "+-" and line:
            shown.append({"kind": "plus" if line[0] == "+" else "minus", "text": line})
    return shown


def _fix(fix: Fix) -> dict[str, Any]:
    if fix.undoes:
        return _undone(fix)
    target = fix.target if fix.kind == "switch off" else fix.target[:8]
    before, after = fix.before, fix.after
    came = (f"The first customers had no trouble, because this failure only comes when it's busy. So {before.customers} came, one right after the other."
            if fix.rush else f"The same {before.customers} customers bought before and after the fix.")
    return {
        "title": TITLES[fix.kind].format(target), "code": f"Fix {short(fix.fingerprint)}", "for": f"Only for {fix.shop}, and only for version {fix.for_version[:8]}",
        "change": exact_change(fix.diff),
        "goes_back": [f'{one.author} made change {one.change[:8]} for a reason: "{one.why}". That goes back too.' for one in fix.goes_back] or ["Nothing else goes back."],
        "before": [f"{before.failed} of {before.customers} failed", "With the same error as in the shop"], "errors": before.errors, "tries": ["Without the fix", "With the fix"],
        "after": [f"{after.failed} of {after.customers} failed", f"The shop's own {after.tests} tests pass" + (", but they did before too" if before.tests_passed else "")],
        "room": f"{came} The copy had no keys and no internet. It's deleted now.",
        "undo": fix.how_to_undo,
    }


def _undone(fix: Fix) -> dict[str, Any]:
    before, after = fix.before, fix.after
    return {
        "title": TITLES[fix.kind].format(fix.target[:8]), "code": f"Fix {short(fix.fingerprint)}", "for": f"Only for {fix.shop}, and only for version {fix.for_version[:8]}",
        "change": exact_change(fix.diff), "goes_back": ["What the fix took back comes back. If that was the cause, the failure comes back too."],
        "before": [f"{before.failed} of {before.customers} failed", "This is what runs now"], "errors": [], "tries": ["Now, with the fix", "After undoing it"],
        "after": [f"{after.failed} of {after.customers} failed", "This is what comes back", *after.errors],
        "room": "Nothing was tried again. These are the two tries on the copy from before the fix, the other way round.", "undo": fix.how_to_undo,
    }


def in_words(tried: Tried) -> dict[str, Any]:
    return {"fix": _fix(tried.fix) if tried.fix else None, "none": None if tried.fix else "No fix is offered",
            "not_offered": [f"{one.what}. {one.why}." for one in tried.not_offered], "call": tried.call}
