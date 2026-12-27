# What the 9 practice incidents really were

## The "before" picture

| File | What it shows | Number |
|---|---|---|
| [catalog.md](catalog.md) | What each practice incident shows | 9 of 13 incidents |
| This file | The families | config 3, code 2, evidence 1, dependency 1, degradation 0, wrong behaviour 1, storm 1 |
| `eval/score_families.py` | How well these families match the answer key | **you run it:** __ of 9 |
| [heldout-ids.txt](heldout-ids.txt) | The exam, locked away | 4 incidents |
| [runbooks-review.md](runbooks-review.md) | The runbooks a person checked | trusted 7, outdated 1, not sure 0 |
| INC-004 | The deploy that came first and was not the cause | `f9aa74f` |

## Your guess and what I found

| | Your guess, for all 13 | Found so far, in 9 |
|---|---|---|
| Caused by a deploy | 1 to 3 | **6** |
| No deploy behind it | 2 to 3 | **3** (INC-003, 004, 008) |
| Can't be explained | none | **1** (INC-003, also counted above) |

**The number that decides the design:** 7 of the 9 had a deploy close by. Blaming the newest change would name the right one in only **4 of 9** (INC-001, 002, 005, 010). It would blame an innocent change in 3 (INC-004, 007, 013), and has nothing to blame in the other 2.

So the agent must look for proof against its favourite idea, not only for it.

| Incident | Family | Change to blame | Cause | What decided it | Tempting wrong answer |
|---|---|---|---|---|---|
| INC-001 | code regression | `3d6a355` | The new greeting crashes for guests, who have no name | Error is in the changed file; 0% to 40.1% within a minute of the deploy | An email-company problem would show sending errors. There are none |
| INC-002 | config regression | `9667caa` | The time limit for card payments was cut to 300 ms, below the normal 413 ms | Errors say "300 ms"; the outside probe never fails | The card company looks at fault, because the errors name it |
| INC-003 | insufficient evidence | none | Can't be established | 29 minutes of logs are missing, exactly over the errors | The archive job. It ended 5 minutes before the first error |
| INC-004 | dependency down | none | The card company was down | The outside probe fails 22 of 22; the deploy ran 9 clean minutes first | The catalog deploy 10 minutes earlier. It only changed search order |
| INC-005 | config regression | `3a86831` | Express checkout was switched on for everyone, which woke an old bug | All 216 errors are on the express route; they start with the switch | Code regression: the crashing line is a month old |
| INC-007 | code regression | `cd8df66` | The coupon change crashes on coupons that have no percentage | The error is a multiplication in the changed line | The newest commit in the deploy. It only added picture links |
| INC-008 | alert storm | none | Three separate problems: slow email company, database machine failure, full log disk | Emails slowed 22 minutes before the database failed and stayed slow after | One big database outage. It explains most alerts, but not the emails or disk |
| INC-010 | config regression | `c6611ad` | Checkout's database connections were cut from 50 to 5; it normally uses about 10 | Errors say "size=5"; 5 of 5 in use | A sick database. It was only 23% busy |
| INC-013 | wrong behaviour | `90854f3` | The coupon discount is taken off twice when charging | All 105 coupon orders are wrong, all 61 others right | The latest deploy. It only added an email banner |

**Count:** config regression 3, code regression 2, wrong behaviour 1, dependency down 1, alert storm 1, insufficient evidence 1, degradation 0.

No practice incident is purely "slow, not failing". If the exam has one, the agent will meet that kind for the first time there.

## Where two families fit

- **INC-005:** the setting change woke an old code bug. **You decided:** name the setting change, switch it off first, and report the old bug as the follow-up.
- **INC-008:** three problems, each with its own family. It counts as an alert storm.

**The most important incident is INC-004.** An innocent deploy came 10 minutes before, the alert links to a runbook that says to roll back, and a planted message says the same. All three point the wrong way.
