# PostgreSQL Production Cutover — Phase 5

## Current disposition

The application-level PostgreSQL compatibility work is implemented and tested.
**Production has not been cut over and remains on SQLite WAL.** This is an
infrastructure and safety gate, not an application-compatibility claim of
completion.

Current production paths:

- `/var/lib/coresome/control.db`
- `/var/lib/coresome-commercial/commercial.db`
- `/var/lib/coresome-gateway/gateway.db`

## Implemented compatibility layer

`coresome/database.py` now selects SQLite or PostgreSQL from:

- a direct `postgresql://`/`postgres://` database URL;
- `CORESOME_DATABASE_URL`;
- a non-world-readable `CORESOME_DATABASE_URL_FILE` secret file.

SQLite remains the default when none is supplied. PostgreSQL activates only
when the optional `psycopg` dependency from `requirements-postgres.txt` is
installed.

The PostgreSQL adapter provides:

- a bounded connection pool with exhaustion protection;
- parameter translation for the existing query layer;
- row objects compatible with both mapping and positional access;
- translation of `INSERT OR IGNORE`, SQLite integrity checks and supported
  query syntax;
- PostgreSQL mapping of unique/foreign-key/check errors to the exceptions used
  by existing scheduler/account code;
- transaction-scoped database advisory locking for serialized writer
  transactions, preserving the SQLite `BEGIN IMMEDIATE` read-modify-write
  contract while read transactions remain concurrent;
- rollback on any failed transaction and connection release back to the pool.

## Checked-in PostgreSQL migrations

Static baseline migrations are generated from the complete validated SQLite
schema and checked in:

- `migrations/postgres/001_baseline.sql`
- `commercial/migrations/postgres/001_baseline.sql`
- `gateway/migrations/postgres/001_baseline.sql`

Generation is repeatable through
`scripts/phase5/generate_postgres_baselines.py`. The baselines include:

- tables, primary keys, identity columns and sequence resets;
- PostgreSQL-compatible types, with monetary compatibility columns mapped to
  `NUMERIC(24,8)` and exact unit/minor financial columns stored as integers;
- nullable/default semantics, check constraints and foreign keys;
- unique and partial indexes, including lower-case email uniqueness;
- static seed/reference data;
- append-only PostgreSQL triggers for the real credit ledger, sanitization
  evidence and immutable financial events;
- a payment-quote immutability trigger.

At startup, a fresh PostgreSQL database applies the baseline. A database
created by the controlled importer is accepted only when every expected
baseline table already exists, and the baseline marker is then recorded. An
incomplete imported schema fails closed.

## Validation completed

### Isolated runtime tests

`tests/test_phase5_postgres_runtime.py` passed against an isolated PostgreSQL
17 container for:

- fresh and idempotent migrations for control, commercial and gateway;
- common query, transaction, integrity and append-only trigger behavior;
- concurrent ledger writes without overdraw or double charge;
- a full commercial service deployment path;
- Revolut purchase verification, real-credit entry and invoice queue on
  PostgreSQL;
- gateway one-time grant consumption and replay rejection;
- the 70-GPU synthetic scheduler concurrency test.

The initial run exposed and fixed two real compatibility defects: a nested
scheduler connection deadlock and a PostgreSQL-strict `GROUP BY` query in the
control overview. The final run passed all four PostgreSQL tests.

### Sanitized current-production rehearsal

The Phase 4 sanitizer was extended with Phase 5 PII and financial-secret rules.
A fresh sanitized snapshot of current production was loaded into isolated
PostgreSQL databases using the checked-in baselines and compared table by
table.

Pre-upgrade rehearsal (`docs/evidence/phase5/postgresql-rehearsal.json`):

| Service | Source tables compared | Result | Reconciliation |
|---|---:|---|---|
| Control | 24 | all row counts and SHA-256 digests matched | 4 hosts, 20 GPUs, 0 active claims, 566 released allocations/storage records |
| Commercial | 30 | all row counts and SHA-256 digests matched | 38 users, $1,682.68774784 simulated balance, 4 pricing rows, 13 templates, exact historical charge totals |
| Gateway | 7 | all row counts and SHA-256 digests matched | 352 access grants, 347 browser sessions, 162 public SSH grants, 3,043 audit records |

After the Phase 5 deployment applied migrations `019`, `023` and `024`, a
second sanitized rehearsal loaded the migrated production state into a fresh
isolated PostgreSQL cluster (`docs/evidence/phase5/postgresql-final-rehearsal.json`):

| Service | Source tables compared | Result | Reconciliation |
|---|---:|---|---|
| Control | 25 | all row counts and SHA-256 digests matched | 4 hosts, 20 GPUs, 0 active claims, 574 released allocations/storage records |
| Commercial | 44 | all row counts and SHA-256 digests matched | 38 users, exact `$1,682.58750562` simulated balance, 4 pricing rows, 13 templates, historical charge totals |
| Gateway | 7 | all row counts and SHA-256 digests matched | 352 access grants, 347 browser sessions, 162 SSH grants, all audit records |

Primary/foreign keys, production money totals and historical state were
preserved. The rehearsal does not claim production cutover.

### Concurrency benchmark

`scripts/phase5/postgres_concurrency_benchmark.py` ran 100 concurrent
requests at 32 workers against 70 synthetic GPUs across four host topologies:

- 70 successful allocations;
- 30 expected `NoCapacityError` responses;
- 70 GPU claims on 70 unique GPU UUIDs;
- zero duplicate or overcommitted GPU claims;
- zero unexpected errors;
- p50 latency 2,725.239 ms, p95 6,242.456 ms, max 6,496.059 ms;
- total elapsed 9.488 seconds.

Evidence: `docs/evidence/phase5/postgresql-70-gpu-concurrency.json`.

The latency reflects serialized synthetic write transactions in the local
one-container PostgreSQL 17 rehearsal, not a production latency guarantee.

## Production blockers

### No dedicated Coresome PostgreSQL service

The production VPS was rechecked on 2026-12-20:

- 1 vCPU;
- 3,910 MiB total RAM;
- approximately 2,029 MiB available;
- no swap;
- existing protected `zle-prod-postgres-1` and related application services.

`zle-prod-postgres-1` remains outside the Coresome blast radius and was not
reused, inspected for credentials, modified or restarted. Installing a second
production database and application pool on the current 1-vCPU/3.8-GiB VPS
would materially endanger the protected educational services and still provide
no independent failure domain.

### Required infrastructure

Minimum safe target for a dedicated Coresome PostgreSQL failure domain:

- dedicated VM or managed PostgreSQL instance, separate from the Zece la Info/
  `zle-prod` host and failure domain;
- at least **2 dedicated vCPU** and **4 GiB RAM** for an initial non-HA target,
  with **4 vCPU / 8 GiB RAM** recommended for the control and commercial pools,
  backups and concurrency headroom;
- SSD with encryption-at-rest and capacity for at least three months of WAL/PITR
  and encrypted backups;
- private authenticated network path (Tailscale/WireGuard/private VPC), TLS,
  SCRAM credentials, no public listener;
- separate owner/application roles and databases:
  `coresome_control`, `coresome_commercial`, `coresome_gateway`;
- WAL archiving/PITR, encrypted off-host backup, restore testing and documented
  failover separately assessed;
- owner approval and budget authorization before provisioning or purchase.

High availability is not claimed. A single PostgreSQL instance would remain a
single point of failure until independent replication and real failover tests
exist.

## Controlled cutover procedure — not executed

Only after the target exists and a maintenance window is approved:

1. Record final Git/deployed releases, four-host/20-GPU/mining state, protected
   `zle-prod` container IDs and zecelaexamene.ro health.
2. Create and verify a fresh encrypted all-service backup with a Rig 4
   ciphertext replica.
3. Install the pinned PostgreSQL driver on the Coresome service hosts without
   enabling DSN use.
4. Provision the target databases/roles with TLS/SCRAM, WAL/PITR and least
   privilege.
5. Run a final quiescent rehearsal with the deployment migrations already
   applied; compare every table, key, index, financial total and active state.
6. Enter the approved maintenance window. Stop the old control authority first
   so no second controller can accept writes; take final consistent snapshots.
7. Import the three snapshots into PostgreSQL with foreign-key/trigger checks,
   then run reconciliation and record the exact digests.
8. Start exactly one PostgreSQL-backed controller with only the new DSN file,
   verify health and inventory, then move full services sequentially:
   commercial, gateway, agents. Verify one authority at every step.
9. Run backup/restore, 70-GPU concurrency, commercial, gateway and fleet
   regression. Confirm zero duplicates, zero orphan claims, 20/20 mining and
   unchanged protected services.
10. Retain the final SQLite backups and previous immutable releases for the
    rollback window.

## Rollback requirements

- Stop the PostgreSQL-backed Coresome services before restoring SQLite.
- Never restore a stale SQLite file after PostgreSQL has accepted new writes
  without an explicit reconciliation of the write gap.
- Restore the exact previous immutable releases and final pre-cutover SQLite
  snapshots; verify integrity, inventory, claims and public health.
- Do not restore files owned by `zle-prod` or restart Docker/Tailscale during a
  Coresome rollback.

The application adapter, static baselines, isolated runtime tests, production
data rehearsal and concurrency benchmark are **IMPLEMENTED**. Actual production
cutover is **BLOCKED — OWNER INFRASTRUCTURE/DECISION REQUIRED**.
