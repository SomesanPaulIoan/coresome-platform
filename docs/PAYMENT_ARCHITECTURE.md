# Payment Architecture — Phase 5

## Scope and activation state

The financial implementation is deployed behind separate server-side flags:

| Control | Default | Purpose |
|---|---|---|
| `payments.enabled` | `false` | Allows quote and payment APIs to operate |
| `payments.checkout_enabled` | `false` | Allows a Revolut hosted checkout |
| `payments.checkout_restrict_to_allowlist` | `false` | Restricts checkout to explicitly listed test accounts when enabled |
| `payments.checkout_allowed_user_ids` | `[]` | Bounded allowlist of internal user IDs; never exposed publicly |
| `invoicing.enabled` | `false` | Enables the SmartBill submission worker |
| `invoicing.fiscal_gate_approved` | `false` | Requires accountant/owner approval before issuance |
| `email_delivery.enabled` | deployed `true` in Phase 5.1 | Sends Purelymail transactional mail; live delivery and received authentication are verified independently from payment gates |

Production funds workloads only from verified paid USD service credits and
active promotional grants granted through approved invitations. There is no
alternate funding mode. Phase 6 keeps checkout and invoicing disabled until
their owner, fiscal and security prerequisites are complete; email transport
is configured independently.

## Trust boundaries

The browser never supplies a trusted price, currency, tax rate, exchange rate,
provider order ID, merchant reference, or account identity. The backend derives
them from authenticated identity, the approved billing profile, verified
company identity, approved tax policy, the BNR cache, and the configured
merchant account.

Card details are entered only on Revolut hosted checkout. Coresome does not
receive or store card numbers, CVV values, or Revolut login credentials.

## Data model

Migration `023_phase5_financial_platform.sql` adds:

- `billing_profiles`: country-aware individual/business profiles;
- `tax_policies`: versioned, approval-gated tax treatments;
- `bnr_exchange_rates`: verified official BNR rate snapshots;
- `payment_orders`: immutable quote plus mutable provider lifecycle fields;
- `payment_order_events`: append-only order state audit;
- `payment_webhook_events`: replay and duplicate tracking;
- `real_credit_ledger`: append-only exact-unit service-credit ledger;
- `real_usage_meter`: idempotent open-interval usage accrual;
- `invoice_records` and `invoice_events`: durable invoice queue and audit;
- `payment_refunds` and `payment_disputes`: provider refund and dispute state;
- `billing_notification_events`: durable payment/billing notifications.

Phase 7 archives the retired legacy balance and billing rows in an isolated,
immutable audit schema with no commercial application access, removes the
operational tables and deletes them from all customer and normal administration
views. No archived value can fund a workload. New customers start with zero
paid and zero promotional balance unless they redeem a valid promotional
invitation.

## Customer flow

1. The customer selects a USD credit amount within configured limits.
   When `checkout_restrict_to_allowlist` is enabled, the backend rejects
   quote and payment-order requests from every account outside the configured
   internal user-ID list with `403 CHECKOUT_NOT_ALLOWED`. An empty allowlist is
   rejected at configuration validation so the gate fails closed.
2. The customer supplies an individual or business billing profile explicitly.
   Country and tax residency are not inferred from IP address.
3. Coresome validates the profile and selects an approved tax policy. Missing
   approval returns `TAX_POLICY_PENDING`; no hardcoded VAT rule is used.
4. For Romania, the backend loads an official BNR USD/RON publication and
   creates an exact Decimal RON quote. Elsewhere it creates a direct USD quote.
5. The final amount, currency, tax treatment, BNR publication and expiry are
   displayed. Terms acceptance and Privacy acknowledgement are unchecked.
6. The browser submits an idempotency key and billing profile. The backend first
   persists an immutable order and `CORESOME-...` merchant reference.
7. The backend creates or recovers the Revolut order and returns its hosted
   checkout URL.
8. Revolut redirects the customer to the configured `coresome.eu` return page.
   The billing page asks the backend to reconcile, while the prepared
   `payment=cancelled` state tells the customer no credit was added. Neither
   browser URL is proof of payment.
9. The backend retrieves the order directly from Revolut with the server secret
   and verifies ID, amount, currency, state and merchant reference.
10. One serialized transaction marks the order completed, appends one
    `CREDIT_PURCHASE` ledger entry with key `payment:<order-id>`, queues an
    invoice record and queues a payment-confirmation notification.

## Webhook processing

The public Revolut webhook is handled before browser authentication, origin and
CSRF checks because it is server-to-server. It requires a valid raw-body
signature and bounded timestamp. The order ID and merchant reference are lookup
hints only; the verified Revolut API response is the financial authority.

Duplicate and replay protection uses:

- a `UNIQUE` SHA-256 event fingerprint;
- idempotent order state transitions;
- unique provider order IDs and merchant references;
- the ledger idempotency key;
- unique refund and dispute provider identifiers;
- provider-side refund idempotency keys.

Out-of-order cancellation or failure events cannot regress a completed order.
An `ORDER_COMPLETED` event can complete an order previously observed as expired
if Revolut authoritatively reports captured funds, preventing the platform from
withholding credits for money actually received.

## Reconciliation safeguards

The background worker reconciles creating/pending orders, pending refunds and
provider disputes. It never credits from a success URL, client state, webhook
payload amount, or unverified redirect.

Server verification checks authenticated merchant-account order ownership,
exact integer minor-unit amount, exact currency, merchant reference when
returned, completed/outstanding state, cumulative refunds, and dispute
amount/currency/final state. Mismatches never change the wallet. A retry can
only produce one credit entry.

## Real usage charging

For a deployment whose immutable funding mode is `REAL`, usage snapshots are
converted to exact 1e-8 USD integer units. `real_usage_meter` stores the amount
already charged for the interval. Each reconciliation appends only the positive
delta; a later downward correction appends a distinct `CORRECTION` entry.
Compute, running additional SSD and stopped full-SSD usage use distinct ledger
or reference semantics.

## Low-balance protection

Before deployment or Start, the service checks paid USD balance against the
configured minimum reserve. Running workloads reconcile open usage. At zero
available real credit, the worker requests controlled Stop for the exact
instance, releases compute, restarts that GPU's mining unit, and preserves
encrypted storage. A short bounded debt can occur from a final metering tick or
asynchronous chargeback; it blocks new deployments and is surfaced to
administration rather than allowing unbounded compute.

## Administration

Financial administration is private-origin only and requires an MFA-enrolled
administrator. Refunds, manual adjustments and invoice retries require explicit
confirmation and create audit events. CSV exports are authenticated and
audited. Revenue, outstanding credits, consumed GPU/storage value, refunds,
chargebacks, invoice state, balances, per-rig/GPU revenue, BNR history,
reconciliation findings and integration health come from the authoritative
database. Processing fees remain unavailable until a reconciled Revolut fee
statement is imported.
