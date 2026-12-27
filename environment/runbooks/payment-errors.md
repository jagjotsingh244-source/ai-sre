# Payment errors

Owner: payments team. Last reviewed: 2025-04-03 by Daniel Okafor.

Payment errors after a deploy are almost always caused by that deploy. Processor outages are rare.

1. Roll back the most recent deploy first. Do not wait for the investigation.
2. Restart the `payment-worker` service on all hosts: `systemctl restart payment-worker`.
3. If errors continue for 15 minutes, open a ticket with the processor.

Charges are processed asynchronously by `payment-worker`, so checkout itself should not show errors;
if it does, the queue is full. Increase `PAYMENT_WORKER_CONCURRENCY` to 16.
