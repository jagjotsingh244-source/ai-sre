# Handoff: V0 is done, V1 is next

**V1's job:** an alert goes in, and a diagnosis with proof for every claim comes out. It reads, and changes nothing.

**The promise, from [build-log.md](../../build-log.md):** the right cause with measured proof, or an honest "can't tell", in under 3 minutes. On the 4 exam incidents: at least 3 exactly right, and no confident wrong cause.

## What V0 found

- 9 practice incidents: config 3, code 2, wrong behaviour 1, dependency 1, storm 1, evidence 1. See [families.md](families.md).
- 7 of the 9 had a deploy close by, but blaming the newest change is right in only 4.
- A copy of the shop can show the failure for all 6 incidents with a guilty change, and undoing that change fixes it. The shop's own tests catch none of them.
- One runbook is outdated and must never be followed. See [runbooks-review.md](runbooks-review.md).

## Where things are

| What | Where |
|---|---|
| What each incident shows | [catalog.md](catalog.md) |
| Exam incidents, never opened | [heldout-ids.txt](heldout-ids.txt) |
| Practice incidents | [visible-ids.txt](visible-ids.txt) |
| Your own words | [transcripts/v0.md](../../transcripts/v0.md) |
| The rules every session follows | [AGENTS.md](../../AGENTS.md) |
| The shop's code and history, in one file | `shop.bundle`, made from the practice copy only |

## Still open

- You haven't run `eval/score_families.py` yet, so the match with the answer key is unknown.
- The cost limit for one investigation is a draft until V1 measures real runs.
- **No agent code exists yet.** The brief and the map come first, then your changes, then your yes.
