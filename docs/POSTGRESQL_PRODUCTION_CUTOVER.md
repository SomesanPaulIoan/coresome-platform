# PostgreSQL Production Cutover — Phase 5

> Historical cutover evidence. Phase 7 subsequently archived the retired
> legacy funding rows and removed their operational tables; the current
> application accepts only paid and promotional service credit.

## Status

- **IMPLEMENTED**
- **AUTOMATED TESTS PASSED**
- **LIVE VERIFIED**
- **DEPLOYED** on 2026-12-20 from release commit `178922c`

Production Coresome services now use a dedicated PostgreSQL 17 database
service on the existing Hostinger VPS. The previous SQLite databases remain in
place as the controlled rollback baseline. The protected `zle-prod-*`
containers and the educational PostgreSQL database were not modified.

## Production topology

| Component | Value |
|---|---|
| Host | `srv1988733`, existing 1-vCPU / 3.8-GiB Coresome VPS |
| Database container | `coresome-postgres` |
| Image | `postgres@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325` (PostgreSQL 17) |
| Listener | `127.0.0.3:55432` only |
| Data volume | `coresome-postgres-data` |
| Network | dedicated `coresome-postgres-internal` bridge; host publication restricted to loopback |
| Control database | `coresome_control` |
| Commercial database | `coresome_commercial` |
| Gateway database | `coresome_gateway` |
| Control/Commercial pool | `CORESOME_POSTGRES_POOL_MAX=8` each |
| Gateway pool | `CORESOME_POSTGRES_POOL_MAX=4` |
| Service credentials | per-service `0400` DSN files under `/etc/coresome*` |

The container has a read-only root filesystem, all Linux capabilities dropped,
`no-new-privileges`, a 384 MiB memory and swap cap, a 0.25-vCPU quota, low CPU
and block-I/O shares, a 64-process limit and `oom_score_adj=500`. PostgreSQL is
configured with `max_connections=40`, `shared_buffers=48MB`, `work_mem=2MB`,
`maintenance_work_mem=16MB`, `effective_cache_size=128MB`, `max_wal_size=512MB`,
`fsync=on`, `full_page_writes=on` and `synchronous_commit=on`. Host connections
use SCRAM; the Unix socket exists only inside the container.

The non-login owner roles are `coresome_control_owner`,
`coresome_commercial_owner` and `coresome_gateway_owner`. Application login
roles receive connect/schema usage and DML/sequence privileges only. They do
not own database objects and cannot create tables or databases.

## Capacity assessment of the existing VPS

Measured before the cutover:

- 1 vCPU, AMD EPYC 9354P under KVM;
- 3,910 MiB RAM total, about 2.0 GiB available; no swap;
- 50.8 GB root filesystem, about 29 GiB free after deployment;
- 93–98% CPU idle with the existing educational services before PostgreSQL;
- low-priority 64 MiB direct-I/O probe: write 0.13 s / about 492 MiB/s, read
  0.06 s / about 1 GiB/s;
- protected container memory: `zle-prod-app-1` about 158–166 MiB,
  `zle-prod-caddy-1` about 30–34 MiB and `zle-prod-postgres-1` about 29–36 MiB.

After cutover and the full 20-GPU regression, host memory remained about
1.86–2.0 GiB available. A separate 30-second production sample while agents and
the administration UI were active measured:

- host CPU 40.45% busy / 59.55% idle, with 1.82 GiB memory available;
- `coresome-postgres` at 11.469% of the single host vCPU, below its 0.25-vCPU
  quota, with 245.95 MiB current / 263.39 MiB peak against the 384 MiB cap;
- zero memory-full pressure and near-zero I/O-full pressure;
- elevated CPU `some` pressure (31.90% avg10), which is why resource pressure
  remains continuously monitored.

The PostgreSQL quota and lower CPU shares prevent it from taking the CPU
capacity needed by `zle-prod`, and its higher OOM score makes it the first
candidate if host memory ever became exhausted. The bounded deployment is safe
for the measured workload without changing or restarting any `zle-prod`
component. The KVM 2 fallback above is triggered if normal operation (not the
synthetic 32-worker benchmark) sustains pressure that threatens those
educational services.

If sustained normal operation later causes host CPU PSI, memory pressure or
database throttling that threatens the protected educational services, the
exact upgrade is **Hostinger KVM 2: 2 vCPU, 8 GB RAM, 100 GB NVMe**. That
upgrade was not required for the measured bounded deployment and was not
purchased. A separate VPS is not required solely for high availability at this
stage.

Evidence: `docs/evidence/phase5/postgresql-production-pre-cutover-capacity.json`,
`docs/evidence/phase5/postgresql-production-host-capacity.json` and
`docs/evidence/phase5/postgresql-production-steady-state.json` and
`docs/evidence/phase5/postgresql-production-70-gpu-benchmark.json`.

## Shared failure domain

PostgreSQL and Coresome share the same VPS and failure domain as
`zecelaexamene.ro`. A host outage, hypervisor failure or local root compromise
can affect all of them. PostgreSQL now has its own container, data volume,
credentials, resource limits and database, but that is isolation, not high
availability.

The current recovery design is encrypted logical backup replicated to Rig 2
and Rig 4, with an automated restore drill. There is no synchronous replica,
automatic failover, continuous WAL archive or tested cross-site failover, and
no high-availability claim is made. Disaster recovery would restore the latest
verified ciphertext into a replacement PostgreSQL instance.

## Controlled cutover performed

1. Recorded the pre-cutover Git/deployment state, protected educational
   container IDs, four-host inventory, 20 GPUs and zero active claims.
2. Verified no pending commands, no active browser sessions or SSH leases and
   no nonterminal commercial deployments.
3. Stopped the control authority first, then commercial and gateway.
4. Created consistent, checksummed SQLite snapshots in
   `/var/backups/coresome-postgres-cutover/20261220T135516Z`.
5. Encrypted and backed up those snapshots before import, verified the backup
   by restoring and live-starting the control plane, and replicated the
   ciphertext to Rig 4.
6. Imported all three SQLite snapshots into the dedicated PostgreSQL
   databases with foreign keys, indexes, append-only triggers and sequence
   values.
7. Compared every table row count and SHA-256 row digest, plus primary keys,
   foreign keys and index counts:

| Service | Tables | Primary keys | Foreign keys | Non-PK indexes | Row digests |
|---|---:|---:|---:|---:|---|
| Control | 25 | 25 | 24 | 26 | matched |
| Commercial | 44 | 44 | 45 | 68 | matched |
| Gateway | 7 | 7 | 2 | 16 | matched |

The import preserved the 4 hosts, 20 GPUs, zero claims, 574 historical
allocations/storage records, 38 users, `$1,682.58750562` simulated balance and
all historical billing and gateway records at the cutover checkpoint.

8. Activated the control plane first, verified its health and database state,
   then activated commercial and gateway. The live activation exposed and fixed
   two PostgreSQL compatibility defects before final validation: least-privilege
   startup attempted `CREATE TABLE IF NOT EXISTS schema_migrations`, and the
   control overview did not coerce PostgreSQL's numeric `SUM(BIGINT)` result.
   Commit `178922c` contains both fixes and regression tests.
9. Re-ran the full live fleet regression through PostgreSQL. It exercised all
   four rigs and all 20 GPUs, preserved Rig 2's fifth miner during a four-GPU
   allocation, verified stop/start/restart, retained-storage billing,
   cross-account denial, termination and final 20/20 mining restoration.

The import evidence is
`docs/evidence/phase5/postgresql-production-import.json`. The cutover snapshot
manifest is `docs/evidence/phase5/postgresql-production-snapshot-manifest.json`.
The pre-cutover encrypted backup is
`control-plane-20261220T135516Z.tar.gz.gpg`; its encrypted replica was verified
on Rig 4.

## Concurrency benchmark on the production VPS

`scripts/phase5/postgres_concurrency_benchmark.py` ran 100 concurrent requests
with 32 workers against the real bounded `coresome-postgres` container and 70
synthetic GPUs:

- 70 successful allocations and 30 expected `NoCapacityError` responses;
- 70 claims on 70 unique GPU UUIDs;
- zero duplicate claims, zero overcommit and zero unexpected errors;
- p50 4.02 s, p95 9.38 s, max 10.58 s;
- 14.5 s elapsed;
- container peak memory 139.3 MiB of 384 MiB;
- host memory available stayed near 2.0 GiB.

The 0.25-vCPU quota throttled 181 of 211 cgroup periods during the worst-case
burst. That is the intended protection for the shared VPS, not steady-state
production latency.

## Backups and restore verification

The daily `coresome-control-plane-backup.service` automatically selects the
PostgreSQL path when the three Coresome services have PostgreSQL DSN drop-ins.
It runs `pg_dump --format=custom` for each database on the VPS, streams the
payload through authenticated Tailscale SSH, encrypts it with GPG on Rig 2,
verifies it, replicates the ciphertext to Rig 4 and performs a restore drill.

The final verified PostgreSQL backup is
`control-plane-20261220T142948Z.tar.gz.gpg`:

- SHA-256: `5af7c8652e0667159cf50b47ecbf1481d2386035d2c76faa113ca6d0e14fe4c3`
- Rig 2 and Rig 4 ciphertext checksums matched;
- all three custom-format dumps restored into a disposable PG 17 container;
- the restored control plane live-started and answered health/admin API checks;
- 4 hosts, 20 GPUs and 38 commercial users restored;
- simulated balance `$1,682.53304396` exactly matched its billing history;
- 279 deployments and all gateway records restored.

Evidence: `docs/evidence/phase5/postgresql-production-final-backup.json`.

## Rollback procedure

The exact pre-cutover SQLite snapshots and manifest remain root-only in
`/var/backups/coresome-postgres-cutover/20261220T135516Z`. The rollback tool is
`scripts/phase5/rollback-postgres-cutover.sh`.

It validates snapshot checksums, integrity and foreign keys, stops the
control authority first, quarantines the current PostgreSQL-era SQLite files,
restores the three snapshots with their original ownership, disables the
PostgreSQL systemd drop-ins, reloads systemd and starts the SQLite services.
`--apply` requires `--confirm-write-gap-reconciled` so a stale snapshot cannot
silently discard PostgreSQL-era writes. The PostgreSQL container is preserved
for forensics and reconciliation.

The non-mutating rollback dry run passed. An actual rollback was not executed
because production PostgreSQL is healthy and the post-cutover validation writes
must not be discarded. Evidence:
`docs/evidence/phase5/postgresql-production-rollback-validation.json`.

## Verification state after Phase 5 cutover

- 4/4 hosts online; 20/20 GPUs accounted for; 0 GPU claims; 0 active or retained
  managed instances;
- 20 independent mining containers active after the final test termination;
- Coresome control, commercial and gateway services active and healthy;
- protected IDs unchanged: `zle-prod-app-1=27f3c9f251b1`,
  `zle-prod-caddy-1=66e392389e1f`, `zle-prod-postgres-1=d9ae6154d8f2`;
- `zecelaexamene.ro` and `zecelainfo.ro` returned HTTP 200;
- no real payment, real ledger entry or invoice was created during validation.

The application compatibility, cutover, backup and rollback procedure are
**IMPLEMENTED / DEPLOYED / LIVE VERIFIED**. High availability and automatic
failover remain **BLOCKED — OWNER INFRASTRUCTURE DECISION REQUIRED**; they are
separate from the completed single-VPS production cutover.
