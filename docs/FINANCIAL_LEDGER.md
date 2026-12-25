# Financial Ledger

## Scope

The financial ledger is the authoritative record of paid and promotional service-credit movements. It is separate from provider dashboards, browser state, invoices and infrastructure usage records.

Coresome uses exact integer arithmetic in units of `10^-8 USD`. Floating-point values are never accepted as the source of a posted charge or credit.

## Paid credit

Paid credit is funded by verified Revolut payments or audited administrative adjustments. Each entry records:

- account;
- entry type;
- exact amount units;
- resulting balance;
- provider/order or adjustment reference;
- idempotency key;
- audit actor when applicable;
- UTC timestamp and immutable metadata.

One completed payment order can produce at most one `CREDIT_PURCHASE` entry. Refund corrections and audited adjustments are new entries and never edit prior history.

The operational system has no alternate simulated funding source. Retired pre-production balances are isolated in an immutable archive with no commercial-application access and cannot fund compute.

## Promotional credit

Promotional credit is a separate expiring service entitlement. It:

- is created only from a valid redeemed invitation;
- records campaign, grant, expiry and exact amount;
- is consumed before paid credit according to the active policy;
- cannot be converted to paid credit, transferred, withdrawn or refunded as cash;
- expires on the recorded boundary.

Campaign row locks, unique constraints and triggers enforce invitation count, redemption count, per-grant value and maximum cumulative face value.

## Usage and corrections

Usage is calculated from confirmed infrastructure intervals and the deployment's immutable pricing snapshot. The commercial service stores snapshots and idempotent meters so a retry charges only the delta since the last accepted amount.

- A positive delta creates a usage entry.
- A downward correction creates a distinct correction entry with a new key.
- A closed interval cannot be reopened by a duplicate reconciliation.
- Provisioning before READY has no running interval.
- Stop closes compute usage and retains the storage-only component.
- Terminate closes all instance usage at the confirmed cleanup boundary.

## Integrity controls

- entries are append-only at the database layer;
- idempotency keys are unique;
- provider and adjustment references are unique where applicable;
- balances cannot become negative through normal customer usage;
- balance-change history must reproduce the current balance;
- monetary calculations use exact Decimal or integer conversion at explicit precision boundaries;
- administrative corrections require MFA, confirmation and audit;
- the ledger monitor verifies the complete balance edge chain.

A tied or out-of-order timestamp is not by itself proof of corruption. Validation follows account balance semantics, unique keys and exact amounts instead of assuming monotonic row timestamps.

## Reconciliation

Reconciliation compares:

1. Revolut provider orders and verified events;
2. durable payment orders and quote snapshots;
3. paid-credit ledger entries;
4. usage snapshots and meters;
5. invoice records and collection state;
6. customer balance and transaction history.

Any unexplained difference blocks silent correction. Provider lookup or accounting confirmation determines the valid state before an audited correction is appended.

## Reporting

Administrative views derive revenue, outstanding credits, consumption, refunds, disputes, invoice status and account balances from the database. Exports are authenticated and audited. They do not include card data, provider secrets or private keys.

## Current evidence

The 2026-12-25 acceptance reconciled 42 full-run snapshots, 23 meters and 7,082 ledger entries with unique idempotency keys and exact net consumption. A separate lifecycle run reconciled 20 snapshots exactly, and no completed payment or invoice record changed during acceptance.

See [billing reconciliation evidence](evidence/phase14/billing-reconciliation.json), [PAYMENT_ARCHITECTURE.md](PAYMENT_ARCHITECTURE.md) and [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md).
