# Pricing and Resource Policy

## Authority

One backend pricing engine produces public rates, deployment quotes, instance pricing snapshots and usage calculations. Frontend components and documentation do not duplicate formulas.

Current public rates are exposed through `GET /api/v1/public/pricing` and rendered by the website and documentation. This file does not freeze live currency amounts.

## Resource package

The configurable standard package is up to:

- 8 vCPU per GPU;
- system RAM equal to nominal GPU VRAM;
- 20 GiB encrypted local SSD per GPU.

The package is included in the GPU-hour rate. CPU and system RAM are not independently priced.

Full-host qualified capacity can use a transparent capacity-balanced package between the safe minimum of 2 vCPU and 8 GiB RAM per GPU and the full standard package. The live offer and accepted quote show the exact values.

Hardware-qualified and standard-package-rentable counts remain separate. The scheduler reserves enough host capacity for every advertised GPU to receive its documented minimum and never silently reduces an existing resource guarantee.

## GPU-hour pricing

A deployment quote itemizes:

- selected GPU model and count;
- configured CPU, RAM and included storage;
- additional SSD;
- per-minute, hourly, 24-hour and 30-day projections;
- pricing, policy and engine versions;
- quote identity and expiry.

CPU and RAM appear as included components without an independent charge. A quote accepts only a live offer/template/count/storage combination.

## Additional and retained storage

Additional SSD is billed per GiB over a documented 720-hour month.

Stop releases GPU, CPU, RAM and compute ports after confirmed shutdown. GPU rental ends. The entire reserved SSD, not only the amount above the included package, remains billable at the storage-only rate because the workspace remains on the original host.

Terminate ends storage billing after cleanup and destroys the workspace.

## Immutable snapshots

Accepted deployments store their exact pricing, standard-package and qualification snapshots. Later policy changes apply only to new quotes and deployments.

If pricing or policy changes between quote and deploy, the backend returns the refreshed quote. The customer must confirm it before submission.

## Metering

Usage follows confirmed lifecycle intervals and uses exact integer accounting. Provisioning before READY is not charged. Retried reconciliation charges only an unrecorded delta. Corrections are append-only.

Wallet display distinguishes paid credit, promotional credit, pending usage and available value. Low-balance alerts depend on actual running or retained charges.

## Current production baseline

The fleet contains 20 commercially qualified physical GPUs and 17 GPUs that can concurrently receive the full standard package after documented infrastructure reserves. All 20 can be offered with a capacity-balanced package within the configured minimum and standard range. The live catalog remains authoritative for count and availability.

## Related policies

- [PAYMENT_ARCHITECTURE.md](PAYMENT_ARCHITECTURE.md)
- [BILLING_LIFECYCLE.md](BILLING_LIFECYCLE.md)
- [FINANCIAL_LEDGER.md](FINANCIAL_LEDGER.md)
- [GPU_SCHEDULER.md](GPU_SCHEDULER.md)
- [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md)
