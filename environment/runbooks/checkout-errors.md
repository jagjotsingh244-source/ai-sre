# Checkout and cart errors

Owner: payments team (checkout), storefront team (cart). Last reviewed: 2026-08-12 by Priya Nair.

## When this fires
`CheckoutErrorRateHigh`, `CheckoutErrorRateCritical`, `CartErrorRateHigh`, `CheckoutLatencyHigh`.

## First ten minutes
1. Open the deploy log. Was there a deploy in the 30 minutes before the error rate rose? Note its sha, author and config diff.
2. Read the error lines for checkout and cart in the window. Group them by message. One message usually dominates.
3. Check the checkout pool: `pool_in_use` against `pool_size` in the metrics. A pool at 100% with
   "timed out waiting for a database connection" means requests are queueing for connections, not that Postgres is down.
4. Check Postgres CPU and connections. If Postgres is healthy and only one module suffers, the cause is in that module.
5. If errors mention the card processor, go to `payment-errors.md` / `cardproc-outage.md`.

## Fixes we have used
- Roll back the last deploy (`deploys-and-rollback.md`). Needs a second engineer from the owning team.
- Turn a feature flag off (a config commit plus a deploy).
- Never resize pools or change timeouts by hand on a host. Every config change goes through a commit and a deploy.
