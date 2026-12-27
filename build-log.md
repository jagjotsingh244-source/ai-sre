# Build log

## 2026-12-28 · V0 · guess before looking
Decision:      guessed 1 to 3 of 13 from deploys, 2 to 3 without one, none unexplainable
Why:           written before seeing any incident
I rejected:    looking first
Still unsure:  -
Worksheet:     Q3.8, Q3.26, Q3.36, Q3.37

## 2026-12-28 · V0 · what matters most in V1
Decision:      never blame wrongly, and clear proof on screen
Why:           one wrong blame makes the engineer undo an innocent change
I rejected:    fastest answer, lowest cost
Still unsure:  -
Worksheet:     Q1.8, Q1.13

## 2026-12-28 · V0 · families
Decision:      config 3, code 2, wrong behaviour 1, dependency 1, storm 1, evidence 1, degradation 0
Why:           see docs/v0/families.md. Blaming the newest change is right in only 4 of 9
I rejected:    treating every incident with a deploy as the deploy's fault
Still unsure:  agreement with the answer key: __ of 9 (you run eval/score_families.py)
Worksheet:     Q3.7, Q3.27, Q3.34, Q3.35

## 2026-12-28 · V0 · INC-005, setting or old bug
Decision:      name the setting change; switch it off first; report the old bug as follow-up
Why:           switching it off stops the crashes at once
I rejected:    naming the old bug, or both equally
Still unsure:  -
Worksheet:     Q3.7, Q3.13

## 2026-12-28 · V0 · runbooks
Decision:      trusted 7 (two only from their review date), outdated 1. Owner: Wei Chen
Why:           payment-errors.md describes a service that no longer exists
I rejected:    letting the agent quote it with a warning
Still unsure:  -
Worksheet:     Q10.54

## 2026-12-28 · V0 · outcome for V1
Decision:      for an alert, the engineer gets the right cause with measured proof, or an honest "can't tell", in under 3 minutes. On the 4 exam incidents: at least 3 exactly right, 0 confident wrong causes
Why:           6 of 9 practice incidents came from a deploy, but the newest change was to blame in only 4
I rejected:    1 minute (too few checks), 5 minutes (slow to watch)
Still unsure:  cost limit per investigation; set in V1 from real prices
Worksheet:     Q1.16, Q1.18, Q4.8
I would change the first version if most incidents had missing logs. Then better logging comes before any AI.

## 2026-12-28 · V0 · can a copy of the shop show the failure?
Decision:      every fix gets tested in a throwaway copy, and the test only counts if the copy first fails the same way
Why:           I tried it on the 6 incidents with a guilty change, using throwaway scripts. 5 failed in the copy with the same error as the real logs. INC-013 has no error, but the copy charged the wrong amount too. Undoing the guilty change fixed all 6. Undoing the innocent change in INC-007 and INC-004 fixed nothing
I rejected:    trusting "the shop's own tests pass". They pass at every broken version, so they catch none of these failures
Still unsure:  INC-010 needs traffic. At 10 checkouts a second the copy never failed; at 25 a second 39 of 300 failed, and 0 of 300 after the fix
Worksheet:     Q11.38, Q11.39, Q11.40

## 2026-12-28 · V0 · can plain code clear an innocent change?
Decision:      code, not the AI, checks whether a change can even reach the part that broke
Why:           I tried it on the 9 changes in 7 incidents. All 6 guilty ones could reach the failure, and all 3 innocent ones could not
I rejected:    letting the AI alone judge it
Still unsure:  I knew these incidents when I wrote the rule, so this isn't a fair exam. "Can reach" is not proof, only "can't reach" clears a change
Worksheet:     Q3.27, Q9.26

## 2026-12-28 · before V1 · what the mock changed (draft, change it as you like)
Decision:      a case that stopped can be started again with the passcode. It keeps its number, its old steps and its $1 limit
Why:           the mock needed a "Try again" button, and the map had no answer. The same alarm always gives the same case, so a case that stopped while the AI was down would have stayed dead
I rejected:    opening a second case for the same alarm
Still unsure:  -
Worksheet:     Q6.10, Q7.18
