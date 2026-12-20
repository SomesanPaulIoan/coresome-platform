# Capacity and Load Testing

## Scope

Phase 4 added a synthetic control-plane benchmark for a future 70-GPU fleet.
It is explicitly **simulated capacity**, not real hardware qualification and
not a public production load. The benchmark uses a temporary SQLite database,
synthetic host/GPU UUIDs, exact resources, real scheduler transactions, and a
local commercial HTTP server on loopback. It never allocates a physical GPU
or sends requests to a shared production account.

Tool: `tools/phase4_load_test.py`  
Evidence: `docs/evidence/phase4-load-test.json`

## Measured 70-GPU result

Run date: 2026-12-20; one CPU affinity (`--single-cpu`), 32 concurrent clients,
10 heartbeat rounds, 400 public commercial requests, 20 duplicate idempotency
requests and 40 overflow requests:

| Check | Result |
|---|---:|
| Simulated hosts / GPUs | 4 / 70 |
| Initial available GPUs | 70 |
| Final exact GPU claims | 70 |
| Duplicate GPU claims | 0 |
| Overcommitted hosts | 0 |
| Unique create successes before full | 69 |
| Duplicate idempotency requests / unique instances | 20 / 1 |
| Overflow requests rejected | 40 / 40 |
| Public API 2xx responses | 400 / 400 |
| Public API P50 / P95 / P99 | 364.2 / 909.0 / 1,092.0 ms |
| Scheduler create P50 / P95 / P99 | 90.5 / 1,056.5 / 1,260.0 ms |
| Duplicate idempotency P50 / P95 / P99 | 13.3 / 24.4 / 35.7 ms |
| Heartbeat P95 | 4.0 ms |

The exact scheduler values are recorded in the JSON evidence file; the
important result is that all invariants passed while concurrent SQLite
writes accumulated latency. The run is intentionally conservative: one CPU
and a local SQLite authority. Commercial capacity should move to PostgreSQL
before accepting 70-GPU billing/concurrency.

## What was covered

- concurrent GPU reservations with exact UUID uniqueness;
- duplicate idempotency under concurrency;
- CPU, RAM and storage capacity checks against host limits;
- 40 conflicting requests after the fleet is full, all rejected;
- synthetic agent heartbeat/telemetry ingestion;
- public commercial offers, pricing, models, apps and quote requests;
- scheduling without a second authority or double allocation.

The separate automated suite additionally covers 1,000-request concurrency,
deadline rollback, provisioning/termination races, agent/controller restart,
fencing, stale events, storage-only Stop/Start, billing intervals and mining
preservation.

## Not covered by the synthetic benchmark

- real CUDA/PyTorch/NCCL/vLLM performance at 70 GPUs;
- real 70-GPU cooling, power, PCIe, NUMA and SSD capacity;
- public Internet TLS termination, DDoS, SSH handshake floods, WebSocket
  saturation, large uploads/downloads, or object/image transfers;
- unpredictable customer workloads or provider-network failures.

Those require controlled staging hardware or production-protected canaries.
The existing physical 20-GPU validation evidence remains in
`docs/evidence/phase3c-*` and `phase3d-*`.

## Recommended capacity decisions

1. **Scheduler:** migrate control scheduling to PostgreSQL with connection
   pooling and row/advisory locking before 70-GPU concurrent production.
2. **Control VPS:** keep the one-vCPU VPS for control/admin, not bulk transfer.
   Add two stateless app instances and a separate authenticated data gateway
   when model/dataset transfers become material.
3. **Storage:** reserve bytes proportionally to requested GPUs, retain the
   safe minimum per GPU and infrastructure margin, and never advertise an
   uncommitted workspace reservation.
4. **Network:** apply per-instance nftables rate enforcement and monitor
   individual plus aggregate transfer; do not expose raw rig endpoints.
5. **Observability:** move long-term metrics/alerts to independent
   Prometheus-compatible infrastructure and keep an external dead-man check.
6. **Rig rollouts:** add hosts one at a time with qualification evidence and
   compare mining container IDs/power before declaring capacity available.
