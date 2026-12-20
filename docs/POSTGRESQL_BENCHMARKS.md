# PostgreSQL and Scheduler Benchmark Status

## Benchmark honesty boundary

No PostgreSQL production migration has been executed, so there are no
post-migration production numbers to compare. Reporting a PostgreSQL result
from the conversion rehearsal or from a different schema would be misleading.

The existing measured baseline is the Phase 4 synthetic 70-GPU SQLite run.
It is synthetic scheduler/API capacity under one CPU, not real hardware GPU
throughput.

## Existing SQLite baseline

Tool: `tools/phase4_load_test.py`  
Evidence: `docs/evidence/phase4-load-test.json`

Run conditions: 4 synthetic hosts, 70 GPUs, 32 concurrent clients, 10
heartbeat rounds, 400 public commercial requests, 20 duplicate idempotency
requests and 40 overflow requests, constrained to one CPU.

| Metric | Measured |
|---|---:|
| Initial/final exact GPU claims | 70 / 70 |
| Duplicate GPU claims | 0 |
| Overcommitted hosts | 0 |
| Duplicate idempotency requests / unique instances | 20 / 1 |
| Overflow requests rejected | 40 / 40 |
| Public API 2xx responses | 400 / 400 |
| Public API P50 / P95 / P99 | 364.2 / 909.0 / 1,092.0 ms |
| Scheduler create P50 / P95 / P99 | 90.5 / 1,056.5 / 1,260.0 ms |
| Duplicate idempotency P50 / P95 / P99 | 13.3 / 24.4 / 35.7 ms |
| Heartbeat P95 | 4.0 ms |

The key result is correctness: no double allocation, oversell or duplicate
claim. SQLite write serialization produced the tail latency and remains a
scale limitation before 70-GPU commercial billing.

## PostgreSQL benchmark required after adapter work

The same harness must run against PostgreSQL only after the real application
adapter is implemented. It must measure:

- database write throughput and connection-pool behavior;
- concurrent quote generation;
- concurrent GPU/CPU/RAM/storage reservations and transaction latency;
- duplicate idempotency handling;
- billing interval/ledger writes;
- agent heartbeat ingestion;
- reconciliation performance;
- CPU and RAM consumption of database and services;
- P50/P95/P99 for scheduler create, quote, stop/start/terminate and billing;
- overcommit, duplicate-claim and unique-constraint rejection.

The failure matrix must include:

- database interruption and reconnect;
- temporary agent disconnection;
- duplicate/delayed events;
- controller restart;
- stale claims and recovery fencing;
- concurrent Stop/Start/Terminate;
- model-cache capacity pressure;
- backup/PITR restore and failover.

## Required reporting fields

Each run must record:

- repository commit and image/runtime versions;
- database version, topology, CPU/RAM/disk/storage latency and role limits;
- host/GPU/client counts, connection-pool size and transaction isolation;
- exact success/rejection counts and invariant checks;
- raw XML/JSON latency samples plus P50/P95/P99;
- distinction between synthetic scale results and the real 20-GPU fleet;
- any failed invariant, retry or rollback observed.

## Current disposition

The benchmark has not been repeated on PostgreSQL. Production remains SQLite,
and the real 20-GPU fleet remains at 20 mining GPUs with zero active claims.
No unmeasured PostgreSQL performance claim is made.
