# Severity and escalation

Owner: platform team. Last reviewed: 2026-08-01 by Wei Chen.

| Severity | Meaning | Who |
|---|---|---|
| P1 | Customers cannot buy, or money is wrong | owning team's on-call + platform lead as incident commander |
| P2 | A part of the shop is broken or slow | owning team's on-call |
| P3 | Degraded, no customer-visible break yet | owning team's on-call, working hours |
| P4 | Housekeeping | ticket |

- The owning team comes from CODEOWNERS. The on-call schedule and leave are in `team.json`.
- **If the scheduled on-call person is on leave, page the team lead.** Leave is not always swapped in the schedule.
- The author of the commit that caused an incident is the best person to fix it, but do not page someone on leave.
- Money wrong (over- or under-charging): page the payments lead even at P2, and tell finance.
- Any change to production (rollback, revert, flag, config, migration) needs a human approval from the owning team.
  Nobody, and nothing automated, changes production without it.
- Vendor problems: contacts are in `team.json` under `vendors`.
