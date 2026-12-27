# Logs, metrics, traces and alerts

Owner: platform team. Last reviewed: 2026-09-23 by Wei Chen.

## Logs
JSON lines. Every line: `ts`, `service`, `level`, `msg`, `request_id`, `trace_id`. Request lines add `route`,
`status`, `latency_ms`. The log shipper adds `host` and, on web hosts, `build`.
- `service` is the module (catalog, cart, checkout, payment, auth, notifications) or the system that wrote the
  line (postgres, deployctl, cron, synthetics, log-shipper, prometheus, cloud-events, app).
- **Sampling**: healthy requests (2xx/3xx) are logged 1 in 25. Every 4xx and 5xx is logged. Every warn and
  error line is logged. A request that carries a sampled trace is always logged.
- A request and the card charge it makes share one `request_id` and `trace_id`.
- The shipper buffers 30 MB in memory. When the log store is slow long enough, it drops lines and says so
  when it recovers.

## Metrics
Per minute, per service. Columns: `requests`, `errors` (5xx; failed jobs for notifications), `client_errors`
(4xx), `error_rate` (errors / requests), `p50_ms`, `p99_ms`, `pool_size`, `pool_in_use`, `queue_depth`
(notifications), `cpu_pct` (postgres). For `payment`, a request is one charge to CardProc. If a scrape fails, that
minute has no row at all.

## Traces
About 1 in 1000 requests is traced end to end (more during incidents, when the sampler is turned up).

## Alert rules
A condition is checked every minute for the minute that just ended. An alert fires when the condition has held
for its `for` window: for `5m`, six minutes in a row. `started_at` is the first minute it held.

| Rule | Services | Condition | For | Severity |
|---|---|---|---|---|
| `<Svc>ErrorRateHigh` | catalog, cart, checkout, auth, payment | error_rate > 0.05 | 5m | P1 checkout/payment, else P2 |
| `<Svc>ErrorRateCritical` | same | error_rate > 0.5 | 1m | P1 |
| `<Svc>LatencyHigh` | catalog, cart, checkout, auth | p99_ms > 2000 | 10m | P2 |
| `AuthClientErrorRateHigh` | auth | client_errors / requests > 0.2 | 5m | P1 |
| `NotificationsJobFailureRateHigh` | notifications | error_rate > 0.10 | 5m | P3 |
| `NotificationsQueueBacklog` | notifications | queue_depth > 200 | 5m | P3 |
| `NotificationsSendLatencyHigh` | notifications | p50_ms > 5000 | 10m | P3 |
| `PostgresCPUHigh` | postgres | cpu_pct > 85 | 10m | P2 |

Other sources: synthetic probes (fire after two failures in a row), Postgres and host exporters, the load
balancer, and the support desk (customer tickets).
