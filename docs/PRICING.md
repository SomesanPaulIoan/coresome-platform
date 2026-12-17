# Pricing and Simulated Billing

## Status

Phase 2B pricing is illustrative internal test data. It is not a commercial
offer, invoice, or financial ledger. No real payment method or payment
provider is integrated.

Prices and usage calculations live in the isolated commercial database and
service. They are not hardcoded in the React application.

## Initial test rates

GPU rate per GPU-hour:

| GPU | Test rate |
|---|---:|
| NVIDIA GeForce RTX 4080 | $0.18 |
| NVIDIA GeForce RTX 4080 SUPER | $0.20 |
| NVIDIA GeForce RTX 4090 | $0.35 |
| NVIDIA GeForce RTX 5080 | $0.27 |

Configurable resource rates:

| Resource | Test rate |
|---|---:|
| vCPU | $0.006 per vCPU-hour |
| RAM | $0.0010 per GiB-hour |
| Local encrypted SSD | $0.0004 per GiB-hour |

Every price is stored in `pricing`; changes create `pricing_events` and an
audit event.

## Price snapshot

When a deployment is accepted, the backend copies the current model/resource
rates into that deployment. Later pricing changes do not rewrite existing
usage costs.

## Usage authority

The control plane owns usage intervals:

- an interval opens only when the instance reaches `READY`;
- failed or still-provisioning allocations have no billable usage;
- stop/restart closes and later opens intervals;
- each interval records GPU seconds, GPU count/models, vCPU, memory, storage,
  start, stop, and reason.

The commercial service maps those intervals to the deployment's price snapshot
and stores a `usage_snapshots` row.

## Balance and charges

- simulated credits are shown in USD;
- top-ups are limited to $10, $25, or $50 per action and $500 per account per
  rolling day;
- deploy requires enough simulated balance for at least one estimated hour;
- start applies the same minimum check;
- open usage is shown separately from finalized ledger entries;
- when an interval closes, one negative `USAGE` transaction is inserted
  idempotently using the usage interval ID;
- a daily reconciliation worker updates open estimates and closes charges
  without creating duplicates.

Estimation formula:

```text
gpu price * billable GPU-seconds / 3600
+ vCPU rate * billable seconds / 3600
+ RAM GiB rate * billable seconds / 3600
+ SSD GiB rate * billable seconds / 3600
```

## Balance exhaustion

The commercial reconciler compares simulated balance with open usage:

1. if balance minus open usage is above zero, nothing happens;
2. if exhausted, it requests scheduler stop for the active deployment;
3. the stop preserves GPU, CPU, RAM, SSD, and data;
4. a `balance_exhausted_stop` deployment event and audit event are written;
5. the customer can add test credit and start again, subject to the minimum
   balance check.

The reconciler never releases resources or deletes data on balance exhaustion.

## Phase 2C boundary

Before real billing:

- migrate from SQLite to PostgreSQL;
- define an authoritative immutable financial ledger;
- integrate and reconcile payments outside the GPU scheduler;
- add invoices, tax, refunds, disputes, fraud controls, receipts, and provider
  payouts;
- complete accounting review;
- define notice, grace, dunning, and service-continuation policy.
