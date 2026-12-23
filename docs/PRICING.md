# Pricing and Service-Credit Billing

## Status

The GPU and storage rates below are the published commercial price list. A
deployment keeps an immutable pricing snapshot. Real Revolut checkout and
SmartBill issuance remain controlled by launch gates; paying customers see an
explicit unavailable state when checkout is closed.

Prices, standard-package policy, and quote calculations are owned by the
isolated commercial database and backend. `commercial/pricing.py`, engine
version 4, is the single authoritative pricing engine. The React application
renders backend quotes and does not implement an independent pricing formula.

## Standard GPU package

Every rented GPU includes:

| Included resource | Default allocation |
|---|---:|
| vCPU | 8 per GPU |
| System RAM | Nominal GPU VRAM per GPU |
| Local encrypted SSD | 20 GiB per GPU |

The allocation scales linearly with GPU quantity. For example, 3 × RTX 5080
includes 24 vCPU, 48 GiB RAM, and 60 GiB encrypted SSD; 4 × RTX 4090 includes
32 vCPU, 96 GiB RAM, and 80 GiB encrypted SSD.

CPU and RAM are included in the GPU price and have no separate customer
charge or selection control. The included SSD is also part of the GPU price.
Customers may buy additional local SSD within the scheduler-defined limit.

## Initial configurable rates

GPU rate per GPU-hour:

| GPU | Published commercial rate |
|---|---:|
| NVIDIA GeForce RTX 4080 | $0.18 |
| NVIDIA GeForce RTX 4080 SUPER | $0.20 |
| NVIDIA GeForce RTX 4090 | $0.35 |
| NVIDIA GeForce RTX 5080 | $0.27 |

Additional local SSD is initially:

```text
$0.03 per GiB per 30-day month
```

The documented reference month is exactly 720 hours (30 × 24). Additional
storage is prorated by reservation duration:

```text
additional_storage_hour = additional_gib * $0.03 / 720
```

For the owner validation deployment, 2 × RTX 5080 with 100 GiB total SSD
means 40 GiB included and 60 GiB additional:

| Item | Per hour | 24 hours | 720 hours |
|---|---:|---:|---:|
| GPUs | $0.5400 | $12.9600 | $388.8000 |
| Additional SSD | $0.0025 | $0.0600 | $1.8000 |
| **Authoritative total** | **$0.5425** | **$13.0200** | **$390.6000** |

The per-minute equivalent is `$0.0090416667`. The 720-hour column is a
continuous 30-day usage equivalent, not a recurring invoice.

The administration dashboard configures model GPU rates, vCPU per GPU, the
RAM multiplier relative to nominal VRAM, included SSD per GPU, and the
additional-SSD monthly rate. Every change is audited, increments a policy or
pricing version, updates scheduler capacity qualification, and applies only to
new quotes and rentals.

## Itemized quote

The backend returns one itemized quote for the selected model, GPU count, and
total SSD capacity:

- GPU rental;
- included CPU, marked `Included`;
- included system RAM, marked `Included`;
- included SSD, marked `Included`;
- additional SSD quantity and its `GiB-month` unit rate;
- additional SSD cost;
- total cost per minute, hour, 24 hours, and 30 days.

The quote ID is derived from the pricing engine version, pricing version,
policy version, model rates, standard package, GPU count, and storage. The
same engine calculates the deployment quote, instance detail, and usage
charges.

## Quotation, confirmation, and immutable snapshots

Deployment requests carry the accepted pricing version, standard-policy
version, and quoted hourly total. Before reserving resources, the commercial
backend reloads current pricing and standard-package policy.

If a price or policy changed after the customer loaded the quote, the request
returns `409 PRICE_CHANGED` with the updated quote. The customer must review
and explicitly confirm the new amount before deployment continues.

Every accepted deployment stores an immutable versioned snapshot containing:

- pricing engine and pricing version;
- standard-package policy version;
- nominal VRAM and derived CPU/RAM/storage allocation;
- GPU and additional-storage rates;
- accepted quote ID and total;
- stopped-reservation policy.

Later configuration changes do not rewrite an existing rental. Grandfathered
legacy snapshots retain their original itemized rates and stopped-instance
terms.

## Usage authority

The control plane remains authoritative for instance usage intervals:

- an interval opens only after the instance reaches `READY`, including the
  authenticated PTY readiness probe and GPU/security validation;
- failed or still-provisioning allocations have no billable usage;
- stop/restart closes the running interval and start opens another;
- each interval records GPU seconds, GPU count/models, vCPU, memory, storage,
  start, stop, and reason.

The commercial service maps those intervals to the deployment's immutable
snapshot and stores idempotent `usage_snapshots` rows. For new standard-package
rentals, billing consists of:

1. **Running compute:** GPU rate × billable GPU-seconds / 3600 while READY;
2. **Running additional SSD:** reserved GiB above the included allowance at
   `$0.03 / 720` per GiB-hour;
3. **Stopped full SSD:** after confirmed Stop, GPU rental and CPU/RAM charges
   end and every reserved GiB, including the previously included 20 GiB per
   GPU, is billed at `$0.03 / 720` per GiB-hour;
4. **Permanent termination:** ends storage accrual and destroys the encrypted
   workspace.

Included CPU, RAM and SSD are part of the running GPU package. Stopping
releases GPU, CPU, RAM and compute ports while retaining the exclusive local
encrypted storage.

## Balance and charges

- paid credits and active promotional credits are shown separately in USD;
- checkout is discoverable only when the real payment gates are active; when
  closed, the UI reports that credit purchases are paused;
- deploy requires enough spendable service credit for the configured minimum
  runtime reserve;
- start applies the same minimum check;
- open usage is shown separately from finalized ledger entries;
- usage snapshots and transactions are inserted idempotently by snapshot ID;
- a periodic reconciliation worker updates open estimates and closes charges
  without duplicates.

## Balance exhaustion

The commercial reconciler compares paid plus active promotional balance with open usage:

1. if balance minus open usage is above zero, nothing happens;
2. if exhausted, it requests scheduler Stop for the active deployment;
3. Stop confirms workload shutdown and releases GPU, CPU, RAM and compute port;
4. files remain retained and storage-only billing continues at the full
   reserved SSD rate;
5. File Manager and downloads remain available without a GPU;
6. a `balance_exhausted_stop` deployment event and audit event are written.

The reconciler never deletes data on balance exhaustion. A future destructive
retention/grace policy requires explicit owner approval and is not enabled.

Detailed formulas and examples are in [BILLING_LIFECYCLE.md](BILLING_LIFECYCLE.md).

## Capacity qualification

The backend and scheduler qualify hosts against both the safe minimum package
(2 vCPU and 8 GiB RAM per GPU by default) and the standard package (up to 8
vCPU, nominal-VRAM-equivalent RAM and 20 GiB SSD). Every qualified GPU that can
receive the safe minimum is advertised, while the capacity-balanced package
is calculated from current free CPU, RAM, SSD and selected GPU VRAM. The
standard-package count and any capacity shortfall remain visible separately.

At the Phase 3C live baseline, **20 of 20 physical GPUs are commercially
qualified** and exposed across every same-host count: Rig 1 as one 1–4 GPU
**RTX 4080 Series** offer (one RTX 4080 and three RTX 4080 SUPER), Rig 2 1–5
RTX 4090, Rig 3 1–6 RTX 5080 and Rig 4 1–5 RTX 5080. The series catalog row
preserves the $0.18/h RTX 4080 and $0.20/h RTX 4080 SUPER rates; quotes sum
the exact models selected for the allocation. No safety reserve is removed to
advertise capacity.

## Phase 2C boundary

Before real billing:

- migrate from SQLite to PostgreSQL;
- define an authoritative immutable financial ledger;
- integrate and reconcile payments outside the GPU scheduler;
- add invoices, tax, refunds, disputes, fraud controls, receipts, and provider
  payouts;
- complete accounting review;
- define notice, grace, dunning, and service-continuation policy.
