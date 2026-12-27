# CardProc (card processor) problems

Owner: payments team. Last reviewed: 2026-07-20 by Priya Nair.

Since the move to the web app in 2025, charges are made synchronously inside `POST /checkout`
(`app/payment.py`). There is no payment worker any more.

## Is it them or us?
- The `cardproc-api` synthetic probe calls CardProc's live API every minute from outside our hosts.
  Probe failing too = CardProc's side. Probe fine while our charges fail = our side (config, code, keys).
- Look at the error text in payment lines:
  - `timed out after N ms` where N matches `payment.processor_timeout_ms`: CardProc did not answer in our budget.
    Compare N with CardProc's normal latency (p50 about 400 ms).
  - `returned 503`: CardProc is unavailable.
  - `returned 401` / `invalid_api_key`: the key or the host is wrong. That is our config.
- Check https://status.cardproc.example.

## If it is CardProc
- Do not roll back our deploys. It does not help and it adds risk.
- Email support@cardproc.example with the time the failures started and a few request ids.
- Ask the storefront team to show the "payments are delayed" banner.
- Keep watching the probe. Charges recover on their own when CardProc recovers.
