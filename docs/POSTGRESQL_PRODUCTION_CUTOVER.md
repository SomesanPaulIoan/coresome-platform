# PostgreSQL Production Cutover Status

## Current production state

Production **has not been switched to PostgreSQL**. The control plane,
commercial service and gateway remain on their existing isolated SQLite WAL
databases:

- `/var/lib/coresome/control.db`
- `/var/lib/coresome-commercial/commercial.db`
- `/var/lib/coresome-gateway/gateway.db`

All three returned `PRAGMA integrity_check = ok` before and after the Phase
4.1 rollout. No production SQLite file was replaced and no historical balance,
charge, pricing snapshot, inventory row or deployment record was recalculated.

The protected `zle-prod-postgres-1` service belongs to `zecelaexamene.ro` and
is outside the Coresome blast radius. It was not inspected for reuse, modified,
restarted or connected to Coresome.

## Prerequisites already completed

- Phase 4 converter and sanitized production-compatible rehearsal loaded all
  57 tables into isolated PostgreSQL 17 databases.
- Row counts and digest comparisons matched for the rehearsed control,
  commercial and gateway data.
- The rehearsal preserved account/balance/pricing/deployment evidence and
  exact monetary values using fixed-precision numeric fields.
- Service-specific database boundaries and least-privilege roles are defined
  in `POSTGRESQL_MIGRATION.md` and `scripts/phase4/postgres_rehearsal.py`.
  Evidence: `docs/evidence/phase4-postgres-rehearsal.json`.

## Exact blockers to production cutover

1. **Application database adapter is incomplete.** Production modules still
   open `sqlite3.Connection`, use `sqlite3.Row`, SQLite placeholders, `BEGIN
   IMMEDIATE`, `INSERT OR IGNORE`, SQLite integrity pragmas and SQLite-specific
   migrations/error handling. Running the converter alone would not safely
   operate the application against PostgreSQL.
2. **No dedicated Coresome PostgreSQL service exists.** PostgreSQL and the
   Python PostgreSQL driver are not installed for Coresome production. The
   only current database service is protected `zle-prod-postgres-1`.
3. **Current VPS capacity is unsafe for an additional production database.**
   At inspection it had 1 vCPU, approximately 3.8 GiB RAM, no swap and roughly
   2 GiB available memory while already operating the protected `zle-prod`
   stack. Adding a second database there would risk the protected application
   and would not provide an independent failure domain.
4. **No HA/replication/fencing target exists.** A local PostgreSQL process on
   the same VPS would not supply genuine failover or improve the scheduler's
   single physical failure domain.

No cutover was forced. Production correctness and `zecelaexamene.ro` take
precedence over a schedule-driven database switch.

## Required adapter and qualification work

Before any cutover:

1. Introduce a database interface/adapter used by control, commercial and
   gateway services; preserve transaction boundaries and parameter semantics.
2. Translate placeholders and SQLite-specific DDL/DML without changing
   scheduling, claim, port, storage, billing or idempotency semantics.
3. Run the complete test suite against an isolated disposable PostgreSQL 17
   cluster, including concurrency, restart, duplicate event and billing tests.
4. Rehearse a final production-compatible snapshot, record row counts/digests,
   balances, pricing snapshots, active claims and storage allocations.
5. Build and test a write-quiescent cutover procedure: stop the old
   controller, take a final consistent snapshot, import/verify, start only one
   PostgreSQL-backed authority, then move agents sequentially.
6. Prove rollback before activating writes: preserve the final SQLite files
   and previous immutable releases; never restore stale SQLite after
   PostgreSQL has accepted new writes without an explicit reconciliation gap
   decision.
7. Provision an independent, encrypted, backed-up PostgreSQL failure domain
   with WAL archiving/PITR, TLS/private networking, connection pooling and
   leader fencing.
8. Run a real backup/restore and failover drill and repeat the 70-GPU synthetic
   benchmark before claiming production readiness.

## Cutover acceptance criteria

- 100% row count and row digest match at the quiescence checkpoint;
- zero foreign-key or unique-constraint violations;
- exact reconciliation of credit balances, historical charges, pricing
  snapshots, GPU inventory, claims and storage allocations;
- zero active controllers except the new single leader;
- agents reconnect with unchanged local fences and mining containers;
- no duplicate allocation, double charge, lost billing interval or wrong
  mining restoration under concurrent tests;
- rollback rehearsal completed and last-good SQLite snapshots retained for the
  documented rollback window;
- complete public/customer/admin browser regression and fleet reconciliation
  pass after cutover.

## Current disposition

Production remains on SQLite. This document records a blocker and a safe
continuation plan; it does not claim PostgreSQL/HA completion.
