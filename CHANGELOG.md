# Changelog

## Unreleased

- **Security:** the client no longer follows a `nextLink` or a redirect to another address, which
  would send the token there. If your server really uses another address, for example behind a
  proxy, list it in `trusted_origins` (or `ODATA_TRUSTED_ORIGINS` in the job).
- A server that repeats the same `nextLink` now stops with an error instead of looping forever.
- `odata-sync-job`: a PostgreSQL password with a space or a quote now works.
- Security policy with a private contact.
- The code goes through Bandit on every push, and the check for known flaws in the libraries now
  fails when it finds one (before, it always passed).

## 1.0.0 (2026-11-26)

First release.

- `ODataClient`: `$top`/`$skip` and `@odata.nextLink` paging, OData v2 and v4 responses,
  `max_top`, retries on 429/5xx/network errors honoring `Retry-After`, clear 401/403 errors.
- `sync_incremental`: checkpoint that only moves after the sink confirms, lookback window,
  keyset paging that survives edits during the run.
- `reconcile_by_keys`: per-day key listing and download of missing records in chunks limited by
  count and filter length, `in` or `or` filters.
- Checkpoints: JSON file (atomic), SQLite, any SQL connection, memory.
- Sinks with idempotent upsert: SQLite, MySQL, PostgreSQL.
- Explicit time zones everywhere, four literal styles.
- Container entry point `odata-sync-job`, Dockerfile and a Cloud Run guide.
- Fake OData server for demos and tests.
