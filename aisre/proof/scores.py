"""The scoreboard's numbers. Everything is counted from the saved runs, and nothing is typed in by hand.

    uv run python -m aisre.proof.scores       writes the same numbers into the README and docs/v3/results.md
"""

import json
import sys
from pathlib import Path
from statistics import median
from textwrap import shorten
from typing import Any

from aisre.proof import exam, promises, run_all
from aisre.proof.fingerprint import PASSES
from aisre.proof.practice import INCIDENTS

BREAKS = Path(__file__).with_name("breaks.jsonl")  # what aisre.proof.breaks and breaks_real saw
BEGIN, END = "<!-- the scores: written by aisre.proof.scores -->", "<!-- the end of the scores -->"
WHO = {"agent": "Our agent", "rival": "One simple prompt"}
IN_EXAM = {"agent": "Our agent, version 1", "v3": "Our agent, version 3", "rival": "One simple prompt"}
VERSIONS = {"v1": "Our agent, version 1", "v2": "Our agent, version 2", "v3": "Our agent, version 3, only the four locked ones", "rival": "One simple prompt"}
HARD = {
    "INC-001": "Only guests are hit", "INC-002": "One wrong number in the settings", "INC-003": "The logs are gone",
    "INC-004": "An innocent change just before", "INC-005": "A new switch and an old bug", "INC-007": "Two changes in one version",
    "INC-008": "20 alarms, 3 problems", "INC-010": "Fails only with many customers", "INC-013": "No error, but a wrong price",
}
V2_FROM = "2026-12-29T07:00"  # UTC. Every run before that was made by version 1
NOT_AGAIN = "Not repeated"
SMALL = "With 4 incidents, one more or less right moves the score by 25 points."


def _rows(file: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in file.read_text().splitlines()] if file.is_file() else []


def _total(rows: list[dict[str, Any]]) -> dict[str, Any]:
    marks = [row["mark"] for row in rows]
    return {"runs": len(rows), "named": sum(row.get("state") == "cause found" for row in rows), "right": marks.count("right"), "wrong": marks.count("wrong, but sure"),
            "seconds": median(row["seconds"] for row in rows), "usd": median(row["usd"] for row in rows)}


def _bad(rows: list[dict[str, Any]], who: str) -> list[dict[str, Any]]:
    return [{"who": who, "incident": row["incident"], "mark": row["mark"], "why": shorten(row["why"] or (row["causes"][0]["sentence"] if row.get("causes") else "It named no cause"), 260, placeholder=" ...")}
            for row in rows if row["mark"] != "right"]


def _versions(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {"v1": [row for row in rows if row["at"] < V2_FROM], "v2": [row for row in rows if row["at"] >= V2_FROM]}


def _version_3() -> list[dict[str, Any]]:
    """It ran only the four incidents that every new model or prompt has to pass. Nine would have cost too much."""
    return [answer for row in _rows(PASSES) if row["real"] and row["finished"] and row["note"] == "run" for answer in row["answers"]]


def _breaks() -> list[dict[str, Any]]:
    """Each break once, with what the newest run of each version saw. None: that version was never broken like this."""
    newest: dict[str, dict[str, Any]] = {}
    for row in _rows(BREAKS):
        for one in row["breaks"]:
            newest.setdefault(one["name"], dict.fromkeys(("name", "v1", "v2", "v3"))).update({part: one[part] for part in ("name", "v1", "v2", "v3") if part in one} | {"ai": row["ai"]})
    return list(newest.values())


def scores() -> dict[str, Any]:
    runs = {"agent": [row for row in _rows(run_all.RESULTS) if row["real"]], "rival": [row for row in _rows(run_all.RIVALS) if row["real"]]}
    third = _version_3()
    every = _rows(exam.SCORES) or _rows(exam.RUNS)
    scored = exam.SCORES.is_file()
    third_exam, every = [row for row in every if row["who"] == "v3"], [row for row in every if row["who"] != "v3"]
    last_run = max((row["run"] for row in every), default=0)
    sealed, earlier = [row for row in every if row["run"] == last_run], [row for row in every if row["run"] < last_run and row["who"] == "agent"]
    before = {"answered": sum(row["mark"] != "no answer" for row in earlier), "why": sealed[0]["again"]} if earlier else None
    in_exam = {who: rows for who in IN_EXAM if (rows := [row for row in (*sealed, *third_exam) if row["who"] == who])}
    wrong = [{"who": "agent" if who == "v3" else who, "incident": f"Exam {row['exam']}{', version 3' * (who == 'v3')}", "mark": row["mark"], "why": "It's sealed, so what it said isn't shown."}
             for who, rows in in_exam.items() for row in rows if row["mark"] not in ("right", "not marked")]
    totals = {who: _total(rows) | ({} if scored else {"right": None, "wrong": None}) for who, rows in in_exam.items()} if sealed else {}
    if third_exam:
        totals["v3"] |= {"at": third_exam[0]["at"], "expected": third_exam[0]["expected"]}
    last = next((row for row in reversed(_rows(promises.RESULTS)) if row["link"] == promises.LIVE_LINK), None)
    checked = {one["number"] for one in last["promises"]} if last else set()
    broken = {one["number"] for one in last["promises"] if one["problems"]} if last else set()
    return {
        "exam": {"scored": scored, "at": sealed[0]["at"], "expected": sealed[0]["expected"], "before": before, **totals} if sealed else None,
        "wrong": wrong + [one for who, rows in (*runs.items(), ("agent", third)) for one in _bad(rows, who)],
        "practice": {who: _total(rows) for who, rows in (runs | _versions(runs["agent"]) | {"v3": third}).items() if rows},
        "breaks": _breaks(),
        "incidents": [{"incident": name, "hard": HARD[name], **{who: [row["mark"] for row in rows if row["incident"] == name] for who, rows in runs.items()}} for name in INCIDENTS],
        "promises": {"at": last and last["at"], "cases": last and last["cases"],
                     "all": [{"number": number, "text": text, "kept": number not in broken if number in checked else None, "mac": number in promises.ON_THIS_MAC}
                             for number, text in [*enumerate((text for text, _ in promises.PROMISES), 1), *promises.ON_THIS_MAC.items()]]},
    }


def _table(totals: dict[str, Any], names: dict[str, str] = WHO) -> list[str]:
    return ["| | Right | Wrong, but sure | Middle time | Middle cost |", "|---|---|---|---|---|",
            *(f"| {name} | {totals[who]['right']} of {totals[who]['runs']} | {totals[who]['wrong']} | {totals[who]['seconds']:.0f} s | ${totals[who]['usd']:.2f} |" for who, name in names.items() if who in totals)]


def _unscored(totals: dict[str, Any]) -> list[str]:
    return ["| | Named a cause | Middle time | Middle cost |", "|---|---|---|---|",
            *(f"| {name} | {totals[who]['named']} of {totals[who]['runs']} | {totals[who]['seconds']:.0f} s | ${totals[who]['usd']:.2f} |" for who, name in IN_EXAM.items() if who in totals)]


def _first_run(sealed: dict[str, Any]) -> str:
    before = sealed["before"]
    third = f"Version 3 took it on {sealed['v3']['at'][:10]}. Expected before: {sealed['v3']['expected']} of 4 right. " if "v3" in sealed else ""
    return (f"This is the second run. In the first one the agent answered {before['answered']} of 4: {before['why']}. " if before else "") + third


def _times(marks: list[str]) -> str:
    return ", ".join(f"{mark} {marks.count(mark)}×" if marks.count(mark) > 1 else mark for mark in dict.fromkeys(marks))


def as_text() -> str:
    said = scores()
    sealed, kept = said["exam"], [one["kept"] for one in said["promises"]["all"]]
    lines = ["**The exam: 4 sealed incidents.** " + (("" if sealed["scored"] else f"Run on {sealed['at'][:10]}, but not scored yet: nobody knows how many are right. ") + f"Expected before: {sealed['expected']} of 4 right. {_first_run(sealed)}{SMALL}" if sealed else f"Not run yet. {SMALL}"), ""]
    lines += [*(_table(sealed, IN_EXAM) if sealed["scored"] else _unscored(sealed)), ""] if sealed else []
    lines += ["**The 9 practice incidents, every real run.** They helped to build the agent, so they prove less than the exam.", "", *_table(said["practice"], VERSIONS), "",
              "**What went wrong**", "", *(f"- {WHO[one['who']]}, {one['incident']}, {one['mark']}: {one['why']}" for one in said["wrong"]), "",
              "| Incident | What makes it hard | One simple prompt | Our agent |", "|---|---|---|---|",
              *(f"| {one['incident']} | {one['hard']} | {_times(one['rival'])} | {_times(one['agent'])} |" for one in said["incidents"]), "",
              *(["**The same breaks, before and after.** Each one is a real run. The AI was a stand-in, except where it says so.", "", "| Break | Version 1 | Version 2 | Version 3 |", "|---|---|---|---|",
                 *(f"| {one['name'][0].upper()}{one['name'][1:]}{', with the real AI' if one['ai'] == 'real' else ''} | {one['v1']} | {one['v2'] or NOT_AGAIN} | {one['v3'] or NOT_AGAIN} |" for one in said["breaks"]), ""] if said["breaks"] else []),
              "**The twenty promises.** " + (f"1 to 10 on the live link: {kept[:10].count(True)} of 10 kept on {said['promises']['at'][:10]}. 11 to 20 can be checked only on the owner's Mac, because the practice shop runs there: "
                                              + (f"{kept[10:].count(True)} of 10 kept on the same day." if None not in kept[10:] else "not kept in a saved run yet.") if said["promises"]["at"] else "Not run on the live link yet. 11 to 20 can be checked only on the owner's Mac.")]
    return "\n".join(lines)


def between(text: str) -> str:
    return text.partition(BEGIN + "\n")[2].partition("\n" + END)[0]


def write(file: Path) -> None:
    text = file.read_text()
    if BEGIN not in text or END not in text:
        raise SystemExit(f"{file} has no place for the scores")
    file.write_text(text.partition(BEGIN)[0] + f"{BEGIN}\n{as_text()}\n{END}" + text.partition(END)[2])
    print(f"Written into {file}")


if __name__ == "__main__":
    for file in (Path("README.md"), Path("docs/v3/results.md")):
        if file.is_file():  # the second one stays on the owner's Mac
            write(file)
    sys.exit(0)
