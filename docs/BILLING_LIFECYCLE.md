# Phase 3C Billing Lifecycle

## Pricing engine v5

Pricing engine version 5 keeps the existing rates and adds capacity-balanced
CPU and RAM packages for allocations that would otherwise be excluded by a
fixed per-GPU resource assumption:

- RTX 4080: $0.18/GPU-hour;
- RTX 4080 SUPER: $0.20/GPU-hour;
- RTX 5080: $0.27/GPU-hour;
- RTX 4090: $0.35/GPU-hour;
- local SSD: $0.03 per GiB per 720-hour month;
- standard included package while running: up to 8 vCPU,
  nominal-VRAM-equivalent system RAM, and 20 GiB local SSD per GPU;
- safe minimum package used to preserve capacity for remaining GPUs: 2 vCPU
  and 8 GiB RAM per GPU, configurable by the administrator;
- maximum same-host allocation count: 64 by default, configurable without a
  four-host, 20-GPU or six-GPU code assumption.

The scheduler and commercial service derive an adaptive CPU/RAM allocation
from current host capacity, active reservations, actual selected GPU VRAM,
and the safe minimum needed for remaining GPUs. The exact CPU, RAM, GPU UUIDs,
pricing version and pricing snapshot are committed together. The customer
rate remains the GPU rate plus additional SSD; CPU and RAM stay included in
the GPU price.

The authoritative engine remains `commercial/pricing.py`. The React frontend
renders backend quotes and does not calculate prices independently.

## Running

When an instance reaches `READY`, a compute interval opens. Running charges
are:

1. GPU rate × billable GPU-seconds / 3600;
2. additional SSD only (total reserved GiB minus the included allowances) at
   `$0.03 / 720` per GiB-hour.

CPU, RAM and included SSD remain part of the GPU rate. Provisioning before
READY is not charged.

## Stopped

After confirmed storage-only Stop, the GPU rental interval closes. No GPU,
CPU or RAM charge accrues. The storage interval changes to `STOPPED_STORAGE`
and charges the **entire reserved SSD**, not occupied bytes and not only the
additional portion.

At $0.03 per GiB per 720 hours:

| Reserved SSD | Per hour | Per 30 days (720 h) |
|---:|---:|---:|
| 20 GiB | $0.00083333 | $0.60 |
| 40 GiB | $0.00166667 | $1.20 |
| 100 GiB | $0.00416667 | $3.00 |
| 200 GiB | $0.00833333 | $6.00 |
| 500 GiB | $0.02083333 | $15.00 |

The included SSD allowance applies only while a corresponding GPU reservation
is active. Stopped files remain readable and downloadable without restarting
the GPU.

Starting creates a new compute interval at READY. The storage charge continues
without a gap or duplicate charge: an open `STOPPED_STORAGE` row closes at the
new READY timestamp. A failed start continues storage-only billing and never
opens a GPU interval.

## Ledger identity and reconciliation

Usage snapshot IDs are deterministic:

- `compute:<interval-id>` — GPU rental;
- `running-storage:<interval-id>` — running additional SSD;
- `stopped-storage:<interval-id>` — full reserved SSD after a confirmed stop.

Closed snapshots create idempotent simulated `billing_entries` through a
unique `(user, kind, reference_id)` constraint. Open snapshots are estimates
and update in place. Commercial reconciliation reads the control plane's
usage intervals and live status, so controller restarts do not duplicate
charges.

## Grandfathered rentals

Snapshots with engine versions 3 and 4 retain their accepted resource package
and pricing terms. Engine v3 snapshots retain the old `STOPPED_RESERVATION`
behavior; engine v4 snapshots retain storage-only Stop. They are never
re-priced or converted silently. New deployments receive engine version 5 and
store the exact adaptive resource configuration in their immutable snapshot.
Historical usage rows and transactions are immutable.

## Simulated-balance exhaustion

The reconciler checks simulated balance against open compute and storage
usage. When exhausted it requests the existing scheduler Stop. For v4 and later, Stop
releases GPUs and compute resources after confirmed shutdown; the workspace
continues storage-only billing and remains downloadable. No automatic
termination or data deletion occurs. Real payment processing remains disabled.
