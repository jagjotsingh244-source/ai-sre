# Notifications (order emails)

Owner: growth team. Last reviewed: 2026-09-02 by Hannah Brooks.

The email worker (`app/worker.py`) takes queued emails in batches every 10 s, renders them
(`app/notifications.py`) and sends them through the Mailer SMTP relay.

- Emails are not on the checkout path. A broken email worker never blocks an order. Severity is P3 unless
  emails have been delayed for over an hour.
- `JobFailureRateHigh`: emails fail to render or send. A render error (TypeError, KeyError) is our code.
  A send error mentioning SMTP is Mailer.
- `QueueBacklog` / `SendLatencyHigh`: sending is slow. Check https://status.mailer.example. Do not restart
  the worker in a loop; it re-sends nothing and loses its place in the batch.
