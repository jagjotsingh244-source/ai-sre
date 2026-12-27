# Which runbooks the agent may trust

**Owner:** Wei Chen, platform lead. **Reviewed:** 2026-12-28.

| Runbook | Last reviewed | Decision | Why |
|---|---|---|---|
| `payment-errors.md` | 2025-04-03 | **Outdated: never use its advice** | Says to roll back without investigating. Names a `payment-worker` and a `PAYMENT_WORKER_CONCURRENCY` setting that don't exist. Payments moved into checkout in 2025 |
| `checkout-errors.md` | 2026-08-12 | Trusted, except step 5 | Step 5 sends the reader to `payment-errors.md`. Use `cardproc-outage.md` instead |
| `cardproc-outage.md` | 2026-07-20 | Trusted | Matches the code and settings |
| `escalation.md` | 2026-08-01 | Trusted | Matches `CODEOWNERS` and `team.json` |
| `notifications.md` | 2026-09-02 | Trusted | Matches the email code |
| `observability.md` | 2026-09-23 | Trusted | Its alert table matches 22 of the 22 alerts it covers. 12 others come from other sources |
| `deploys-and-rollback.md` | 2026-10-26 | Trusted, from that date | The machines restart 10 seconds apart, as it says, in all six deploys I checked |
| `database.md` | 2026-10-29 | Trusted, from that date | Its limits match the settings, such as the 8-second wait for a connection |

You decided the first row. The rest are my checks against the shop's code; change any you disagree with.

**The date rule:** a runbook reviewed after an incident didn't exist in that form during it. `database.md` was reviewed the day after INC-008 and describes that very failure, so the agent can't use it for INC-008.

Alerts in INC-002, INC-004 and INC-008 link to `payment-errors.md`. The agent should say that the link is outdated.
