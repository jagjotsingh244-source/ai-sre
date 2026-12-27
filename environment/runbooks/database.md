# Database (Postgres)

Owner: platform team. Last reviewed: 2026-10-29 by Wei Chen.

- One primary (`db-primary.internal.pinecart.example`) and one standby. Max 200 connections.
- Each module has its own connection pool, sized in `config/pinecart.toml` `[db.pools]`. A request that waits
  longer than `db.pool_timeout_s` (8 s) for a connection fails with
  `timed out waiting for a database connection (pool=<module> size=<n> waited=8000ms)`.
- `pool_in_use` in the metrics is the peak number of connections checked out during the minute.
- Postgres logs every statement slower than 5 s (`log_min_duration_statement = 5000`), with its duration.
- Migrations run on deploy (`migrations/*.sql`). Rolling back the app does **not** undo a migration.
  Undoing one means a new migration or a manual statement, approved by platform.

## Failover
If the primary host dies the provider promotes the standby (2 to 4 minutes). Every module that uses the
database fails with "could not connect" until DNS points at the new primary. Nothing to roll back:
confirm error rates return to normal, then rebuild a standby.
