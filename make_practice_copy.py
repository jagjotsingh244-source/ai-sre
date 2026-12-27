#!/usr/bin/env python3
"""Make a practice-only copy of the Pinecart environment, with the exam taken out.

    python3 make_practice_copy.py "<AI SRE environment folder>" "<new folder>"

The original folder is only read, never changed. Left out of the copy:
  - the incidents listed in eval/heldout.txt (the exam)
  - every shop commit that was not live by a practice incident's alert, because
    later commits contain the exam's fixes; shop.bundle too, for the same reason
  - runbooks dated after the last practice alert, or naming an exam incident
  - eval/gate_set.jsonl (a test set) and verify.py (it expects the full folder)

It prints file names, counts and practice ids only, never exam content.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

INCIDENT_FILES = ["alert.json", "logs.jsonl", "metrics.csv", "deploys.jsonl", "traces.jsonl"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def stop(message):
    sys.exit(f"STOPPED: {message}")


def when(text):
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def git(git_dir, *args, data=None):
    # Always name the git folder. Otherwise a missing shop/.git makes git climb up
    # and silently use whatever repository surrounds this folder.
    done = subprocess.run(["git", f"--git-dir={git_dir}", *args], input=data, capture_output=True)
    if done.returncode:
        stop(f"git {args[0]} failed: {done.stderr.decode().strip()}")
    return done.stdout


def first_alert(incident):
    alerts = json.loads((incident / "alert.json").read_text())["alerts"]
    return min(when(alert["fired_at"]) for alert in alerts)


def dates_in(text):
    """Dates like 2026-12-01, 1 December 2026 and December 1, 2026."""
    found = [(y, m, d) for y, m, d in re.findall(r"\b(20\d\d)-(\d\d)-(\d\d)", text)]
    month = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
    for d, m, y in re.findall(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{month},?\s+(20\d\d)\b", text, re.I):
        found.append((y, MONTHS.index(m.lower()) + 1, d))
    for m, d, y in re.findall(rf"\b{month}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d\d)\b", text, re.I):
        found.append((y, MONTHS.index(m.lower()) + 1, d))
    for y, m, d in found:
        try:
            yield datetime(int(y), int(m), int(d), tzinfo=timezone.utc)
        except ValueError:
            pass


def live_shas(incident, fired_at):
    """Every commit deployed by the time of the alert, and the one live at that moment."""
    lines = (incident / "deploys.jsonl").read_text().splitlines()
    deploys = [json.loads(line) for line in lines if line.strip()]
    deploys = sorted((d for d in deploys if when(d["ts"]) <= fired_at), key=lambda d: when(d["ts"]))
    if not deploys:
        return [], None
    shas = [d[key] for d in deploys for key in ("sha", "previous_sha") if d.get(key)]
    return shas, deploys[-1]["sha"]


def readable(git_dir, shas):
    """True if git can walk every file of these commits. Downloads often damage .git."""
    return git_dir.is_dir() and subprocess.run(
        ["git", f"--git-dir={git_dir}", "rev-list", "--objects", "--quiet", *shas],
        capture_output=True).returncode == 0


def copy_shop(source, target, shas, live, head, scratch):
    if not all(re.fullmatch(r"[0-9a-f]{7,40}", sha) for sha in shas):
        stop("a deploys.jsonl file has a commit id that is not a commit id")
    git_dir = source / "shop" / ".git"
    if not readable(git_dir, shas):
        git_dir = Path(scratch) / "shop.git"
        cloned = subprocess.run(
            ["git", "clone", "--quiet", "--mirror", str(source / "shop.bundle"), str(git_dir)],
            capture_output=True)
        if cloned.returncode or not readable(git_dir, shas):
            stop("shop/.git is missing or damaged, and shop.bundle is missing or incomplete")

    full = {s: git(git_dir, "rev-parse", "--verify", f"{s}^{{commit}}").decode().strip() for s in shas}
    # Pack only what those commits can reach, so later commits never enter the copy.
    pack = git(git_dir, "pack-objects", "--revs", "--stdout", "--quiet",
               data="\n".join(sorted(set(full.values()))).encode() + b"\n")

    shop = target / "shop"
    made = subprocess.run(["git", "init", "--quiet", "--template=", str(shop)], capture_output=True)
    if made.returncode:
        stop("could not create the shop copy")
    new = shop / ".git"
    git(new, "index-pack", "--stdin", data=pack)
    for sha in set(full.values()):
        git(new, "update-ref", f"refs/deployed/{sha[:12]}", sha)
    for incident_id, sha in live.items():
        git(new, "update-ref", f"refs/tags/live-{incident_id}", full[sha])
    git(new, "symbolic-ref", "HEAD", "refs/heads/main")
    git(new, "update-ref", "refs/heads/main", full[head])
    git(new, f"--work-tree={shop}", "reset", "--quiet", "--hard")

    before = set(git(git_dir, "rev-list", "--all").decode().split())
    after = set(git(new, "rev-list", "--all").decode().split())
    objects = git(new, "cat-file", "--batch-all-objects", "--batch-check=%(objectname)").decode().split()
    if (before - after) & set(objects):
        stop("a later shop commit got into the copy; do not share it")
    return len(after), len(before - after), git(new, "log", "--all", "--format=%B").decode()


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    source, target = (Path(arg).expanduser().resolve() for arg in sys.argv[1:])
    if not (source / "eval" / "heldout.txt").is_file():
        stop(f"no eval/heldout.txt in {source}")
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        stop(f"{target} already has files in it; choose a new folder name")
    if source in target.parents:
        stop("the new folder must be outside the original one")

    exam = set(re.findall(r"INC-\d+", (source / "eval" / "heldout.txt").read_text()))
    incidents = sorted(p for p in (source / "incidents").iterdir()
                       if p.is_dir() and not p.name.startswith("."))
    practice = [p for p in incidents if p.name not in exam]
    present = exam & {p.name for p in incidents}
    odd = [p for p in incidents if not re.fullmatch(r"INC-\d+", p.name)]
    if not exam:
        stop("eval/heldout.txt lists no incident ids")
    if odd:
        # An exam folder under another name would be copied as practice, so do not guess.
        stop(f"{len(odd)} folder(s) in incidents/ are not named like INC-001")
    if not practice:
        stop(f"incidents/ has no practice incidents, only {len(present)} exam ones")

    fired = {p.name: first_alert(p) for p in incidents}
    cutoff = max(fired[p.name] for p in practice)
    if present and cutoff >= min(fired[name] for name in present):
        stop("an exam incident happened before the last practice one, so a cut by time is not safe")

    shas, live = [], {}
    for p in practice:
        deployed, current = live_shas(p, fired[p.name])
        shas += deployed
        if current:
            live[p.name] = current
    if not live:
        stop("no practice incident lists a deploy, so the shop cannot be cut")
    head = live[max(live, key=lambda name: fired[name])]

    names_exam = re.compile("|".join(rf"\b{re.escape(name)}\b" for name in sorted(exam)))
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".practice-", dir=target.parent) as scratch:
        copy = Path(scratch) / "copy"
        copy.mkdir()
        kept, dropped, messages = copy_shop(source, copy, shas, live, head, scratch)

        for p in practice:
            (copy / "incidents" / p.name).mkdir(parents=True)
            for name in INCIDENT_FILES:
                if (p / name).is_file():
                    shutil.copyfile(p / name, copy / "incidents" / p.name / name)
        for name in ("README.md", "team.json"):
            shutil.copyfile(source / name, copy / name)
        (copy / "eval").mkdir()
        shutil.copyfile(source / "eval" / "heldout.txt", copy / "eval" / "heldout.txt")

        (copy / "runbooks").mkdir()
        held_back = []
        for book in sorted((source / "runbooks").glob("*.md")):
            text = book.read_text()
            if names_exam.search(text) or any(day > cutoff for day in dates_in(text)):
                held_back.append(book.name)
            else:
                shutil.copyfile(book, copy / "runbooks" / book.name)

        mentions = [str(f.relative_to(copy)) for f in sorted(copy.rglob("*"))
                    if f.is_file() and ".git" not in f.parts and f.name != "heldout.txt"
                    and names_exam.search(f.read_text(errors="ignore"))]
        if names_exam.search(messages):
            mentions.append("shop commit messages")
        copy.rename(target)

    print(f"Practice copy: {target}")
    print(f"  incidents copied:   {len(practice)} ({', '.join(p.name for p in practice)})")
    print(f"  exam left out:      {len(present)}")
    if present != exam:
        print(f"  exam already gone:  {', '.join(sorted(exam - present))} (not in your original folder)")
    print(f"  shop commits:       {kept} kept, {dropped} later ones left out")
    print(f"  runbooks held back: {', '.join(held_back) or 'none'}")
    print("  also left out:      shop.bundle, eval/gate_set.jsonl, verify.py")
    if mentions:
        print("CHECK BEFORE SHARING. These still name an exam incident:")
        for name in mentions:
            print(f"  - {name}")
        sys.exit(1)
    print("READY: no file or commit message in the copy names an exam incident.")


if __name__ == "__main__":
    main()
