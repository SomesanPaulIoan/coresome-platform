# Financial Ledger — Phase 5

## Principles

Real Coresome balances are USD prepaid service credits. They are not a bank
account, stored-value wallet with cash redemption rights, or transferable
asset. Simulated internal balances remain in separate tables and are never
converted into real credits.

The real ledger is append-only and authoritative. There is no writable balance
column that may be changed without a ledger entry. A user's balance is the sum
of all entries for that user.

## Exact arithmetic

Financial settlement uses Python `Decimal` with ROUND_HALF_UP for defined quote
rounding. The authoritative internal USD unit is 1e-8 USD, stored as a signed
64-bit integer:

```text
1 USD = 100,000,000 ledger units
```

The purchase amount is validated to at most two decimal places and converted
to integer units. RON and USD checkout amounts are stored in integer minor
units (cents/bani). No floating-point value participates in ledger addition,
credit verification, tax calculation or exchange-rate conversion. Floating
point appears only as a display number in JSON responses after exact data has
been stored.

## Entry types

| Type | Direction | Meaning |
|---|---|---|
| `CREDIT_PURCHASE` | positive | Verified Revolut purchase |
| `GPU_USAGE` | negative | Finalized or reconciled compute usage |
| `STORAGE_USAGE` | negative | Additional SSD while running or full SSD while stopped |
| `PROMOTIONAL_CREDIT` | positive | Explicit audited promotion |
| `ADMIN_ADJUSTMENT` | signed | Confirmed administrator adjustment |
| `REFUND` | negative | Verified provider refund or approved credit refund |
| `CHARGEBACK` | negative | Lost dispute |
| `CORRECTION` | signed | Exact correction/reversal of a metering mistake |
| `REVERSAL` | positive | Reversal of a chargeback or erroneous charge |

Each row records its idempotency key, reference type/ID, description, safe
metadata, creator, timestamp, and balance-after value calculated inside the
same serialized transaction.

## Database enforcement

`real_credit_ledger` has:

- a primary key and unique `idempotency_key`;
- a non-zero amount check;
- foreign-key ownership to `users`;
- SQLite triggers that abort every UPDATE and DELETE;
- PostgreSQL `coresome_append_only()` triggers that abort UPDATE and DELETE.

Payment order quote fields are likewise protected by a trigger. PostgreSQL
baselines and SQLite migrations implement the same append-only intent.

## Idempotency

Financial operations use deterministic keys:

- payment purchase: `payment:<payment-order-id>`;
- running usage progression: `real-usage:<snapshot-id>:<target-units>`;
- usage decrease/correction: `real-usage-adjust:<snapshot>:<from>:<to>`;
- provider refund: `refund:<order-id>:<provider-refunded-minor>` or a unique
  provider refund request key;
- dispute loss: `chargeback:<provider-dispute-id>`;
- dispute win/reversal: `dispute-won:<provider-dispute-id>`;
- administrator adjustment: caller-supplied bounded idempotency key.

If a key already exists, `FinancialLedger.append` returns the existing entry
only when user, type and amount match; otherwise it raises a conflict. A
retry cannot create a second credit, charge, refund or chargeback.

## Concurrency

SQLite transactions use `BEGIN IMMEDIATE`. PostgreSQL transactions acquire a
database-scoped advisory transaction lock for the same serialized-writer
contract while read transactions remain concurrent. The ledger uniqueness and
append-only constraints are a second line of defense if a future application
path bypasses the intended transaction.

Concurrent tests prove:

- two simultaneous charges equal to more than half the balance cannot both
  overdraw a wallet;
- simultaneous payment reconciliation produces one purchase row;
- duplicate webhook delivery produces no second credit;
- duplicate refund/dispute reconciliation produces no second debit;
- paid and promotional ledger entries remain isolated from one another.

## Balance derivation

`real_credit_ledger` remains the source of truth. `real_usage_meter` stores
only what has already been charged for an interval; it does not replace the
ledger. Wallet balances and administration summaries sum the ledger.

## Negative balances

Usage and confirmed chargebacks may create a small or proportional negative
balance because service was already consumed or provider funds were reversed.
Normal purchase/refund guards block an ordinary negative result. A negative
balance blocks new deployments and causes active compute to stop at the next
reconciliation; it does not by itself delete encrypted storage.

## Reconciliation and exports

The private administration overview compares completed payment orders with
purchase entries and invoices, reports pending webhooks, identifies negative
wallets, and exposes exact ledger totals. CSV exports cover ledger,
payment orders, invoices, balances, exchange rates and adjustments; every
export requires an MFA-enrolled administrator and writes an audit event.

## Current status

- Ledger schema, exact arithmetic, idempotency, concurrency behavior,
  append-only triggers and SQLite/PostgreSQL tests: **IMPLEMENTED and
  AUTOMATED TESTS PASSED**.
- Live production real-credit activity: **none**. Customer funding uses the
  real and promotional ledgers only; checkout and invoicing remain disabled by
  launch gates. Historical retired funding rows are archived outside the
  application schema and are never promoted or reclassified.
