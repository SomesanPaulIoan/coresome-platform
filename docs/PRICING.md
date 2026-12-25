# Pricing and Resource Policy

## Authority

One backend pricing engine produces public rates, deployment quotes, instance pricing snapshots and usage calculations. Frontend components and documentation do not duplicate formulas.

Current public rates are exposed through `GET /api/v1/public/pricing` and rendered by the website and documentation. This file does not freeze live currency amounts.

## Included resources

New quotes under the included-resources policy assign up to 8 vCPU per GPU according to host capacity and
system RAM equal to the nominal VRAM of each selected GPU. For example, two
RTX 4090 GPUs require 16 vCPU and 48 GiB RAM. The scheduler rejects a count
when the physical host cannot supply the entire package.

Encrypted local SSD is included. The deployment quote shows the capacity for
the selected host and GPU count. The scheduler keeps at least 20% of the
workspace filesystem in reserve, accounts for outstanding physical
commitments and infrastructure, and assigns the resulting entitlement
proportionally by eligible GPU count. See [Storage lifecycle](STORAGE_LIFECYCLE.md).

## GPU-hour pricing

The amount charged while READY follows the accepted GPU rate and measured
GPU-seconds. Provisioning before READY and stopped workspaces under this
policy have zero ongoing charges. Permanent termination removes the workspace
after confirmed cleanup. Earlier accepted pricing and historical transactions
retain their original terms. The public pricing endpoint publishes the
effective timestamp of the active included-resources policy.

## Immutable snapshots

Accepted deployments store their exact pricing, standard-package and qualification snapshots. Later policy changes apply only to new quotes and deployments.

If pricing or policy changes between quote and deploy, the backend returns the refreshed quote. The customer must confirm it before submission.

## Metering

Usage follows confirmed lifecycle intervals and uses exact integer accounting. Provisioning before READY is not charged. Retried reconciliation charges only an unrecorded delta. Corrections are append-only.

Wallet display distinguishes paid credit, promotional credit, pending usage and available value. Low-balance alerts depend on actual running or retained charges.

## Model pricing

The model catalog displays an hourly GPU rate for the exact offer and device count. Its Configure link opens the deployment wizard with that hardware and runtime selection. The signed quote on the review step is the authority for the rate, included CPU, system RAM and SSD, and stopped terms.

## Production capacity

The live offer and environment catalog is authoritative. Physical inventory
can exceed deployable capacity when the fixed CPU/RAM package, storage
reserve, GPU health, or runtime topology prevents a given same-host count.

## Related policies

- [PAYMENT_ARCHITECTURE.md](PAYMENT_ARCHITECTURE.md)
- [BILLING_LIFECYCLE.md](BILLING_LIFECYCLE.md)
- [FINANCIAL_LEDGER.md](FINANCIAL_LEDGER.md)
- [GPU_SCHEDULER.md](GPU_SCHEDULER.md)
- [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md)
