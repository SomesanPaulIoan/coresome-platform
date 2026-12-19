# Phase 3C Billing Lifecycle

## Pricing engine v4

Pricing engine version 4 keeps the existing rates and standard package:

- RTX 4080: $0.18/GPU-hour;
- RTX 4080 SUPER: $0.20/GPU-hour;
- RTX 5080: $0.27/GPU-hour;
- RTX 4090: $0.35/GPU-hour;
- local SSD: $0.03 per GiB per 720-hour month;
- included package while running: 8 vCPU, nominal-VRAM-equivalent system RAM,
  and 20 GiB local SSD per GPU.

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

Snapshots with engine version 3 retain their original itemized rates and old
`STOPPED_RESERVATION` behavior. They are never re-priced or converted
silently. New deployments receive engine version 4 and storage-only stop
terms. Historical usage rows and transactions are immutable.

## Simulated-balance exhaustion

The reconciler checks simulated balance against open compute and storage
usage. When exhausted it requests the existing scheduler Stop. For v4, Stop
releases GPUs and compute resources after confirmed shutdown; the workspace
continues storage-only billing and remains downloadable. No automatic
termination or data deletion occurs. Real payment processing remains disabled.
