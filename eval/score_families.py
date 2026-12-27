"""Compare our V0 families with the answer key. Only the human runs this, in their own terminal.

    python3 eval/score_families.py "<answer key folder>/labels.jsonl"

Prints totals for the practice incidents only. Never prints a cause or an exam incident.
"""
import collections
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
if len(sys.argv) != 2:
    sys.exit(__doc__)
practice = set((root / "docs/v0/visible-ids.txt").read_text().split())
ours = {}
for line in (root / "docs/v0/families.jsonl").read_text().splitlines():
    row = json.loads(line)
    ours[row["id"]] = row["family"]

truth, skipped = {}, 0
for line in Path(sys.argv[1]).expanduser().read_text().splitlines():
    if not line.strip():
        continue
    try:
        row = json.loads(line)
        incident, family = row["id"], row["family"]
    except (ValueError, KeyError, TypeError):
        skipped += 1
        continue
    if incident in practice:
        truth[incident] = family

pairs = collections.Counter((truth[i], ours[i]) for i in truth)
agree = sum(n for (theirs, mine), n in pairs.items() if theirs == mine)
print(f"Agree: {agree} of {len(truth)} practice incidents (expected {len(practice)})")
for (theirs, mine), n in sorted(pairs.items()):
    if theirs != mine:
        print(f"  key says {theirs}, we said {mine}: {n}")
if skipped:
    print(f"Lines I could not read: {skipped}")
