> Historical pre-activation record from 2026-12-23. The blocked state below records the controls required before first payment. Approved-account checkout and invoicing were subsequently activated during the 2026-12-24 commercial rollout; current behavior is in [PAYMENT_ARCHITECTURE.md](PAYMENT_ARCHITECTURE.md) and [PRODUCTION_ACCEPTANCE.md](PRODUCTION_ACCEPTANCE.md).

# Live Payment Acceptance Report

Date: 2026-12-23 UTC
Status: **BLOCKED — OWNER ACTION REQUIRED**
Real charges performed: **0**
Real credits granted: **0**
Real SmartBill invoices issued: **0**

## Executive result

The real payment and accounting code is implemented and has passed synthetic,
PostgreSQL and webhook-security tests. Production still has:

```text
funding_mode                 = real
payments.enabled             = false
payments.checkout_enabled    = false
invoicing.enabled            = false
invoicing.fiscal_gate_approved = false
```

No real checkout, credit, invoice, refund or chargeback was executed. The
controlled purchase cannot begin until the owner/accountant approve the final
fiscal treatment, legal versions and exact owner test account. Treating a
synthetic webhook or cancelled order as a live purchase is prohibited and was
not done.

## Verified before the live test

| Requirement | Result |
|---|---|
| Revolut merchant identity | ZECE LA GRILE S.R.L., CIF `53193948`, confirmed by ANAF evidence and owner attestation |
| Dedicated production API key | Installed server-side; values never printed |
| Dedicated webhook signing secret | Installed separately server-side; values never printed |
| Production webhook | ID `4ceb353d-6698-476a-bcb6-e9f97f8f000c` |
| Endpoint | `https://coresome.eu/api/v1/payments/revolut/webhook` |
| Subscriptions | 13/13 supported order, payment and dispute events; live check performed no mutation |
| Official documentation review | Revolut Merchant API `2025-12-04`, webhook object documentation and signature/timestamp guidance reviewed on 2026-12-23 |
| Cryptographic signature | Raw body HMAC, `Revolut-Request-Timestamp`, five-minute window and durable replay fingerprint tested |
| Provider order association | Exact merchant reference, provider ID, currency, amount and type validated before credit |
| Exactly-once ledger | Unique payment idempotency key and append-only ledger; concurrent reconciliation test passed |
| Refund/dispute handling | Partial/full refund, completed-refund reconciliation, lost/won dispute, duplicate replay and webhook-order paths tested |
| Ambiguous provider response | Fail closed to manual reconciliation; no blind invoice creation or retry |
| SmartBill identity | Company `53193948`, series `CORE`; read-only SmartBill preflight passed |
| PostgreSQL | Isolated PostgreSQL 17 suite passed 8/8, including concurrent financial flow |
| Browser redirect | Verified provider state is required; a successful redirect alone never credits |

Evidence:

- `docs/evidence/phase6/revolut-webhook-live-check.json`
- `docs/evidence/phase6/production-gate-check.json`
- `docs/evidence/phase6/postgresql-integration.json`
- `tests/test_phase5_billing.py`
- `tests/test_phase5_financial_core.py`
- `docs/evidence/phase5_final/revolut-production-activation.json`
- `docs/evidence/phase5_final/smartbill-production-verification.json`

## Blocking decisions

### Fiscal and legal approval

The owner and accountant must record in `docs/FISCAL_POLICY_REVIEW.md` and the
production tax-policy configuration:

- individual and business customer categories;
- place of supply;
- applicable VAT rate or approved exemption;
- whether listed prices are tax-inclusive;
- invoice currency and conversion treatment for RON-paid USD credit;
- the fiscal event that triggers the invoice;
- invoice wording, refunds, credit notes and storno;
- RO e-Factura applicability and operational workflow;
- final Terms, Privacy Policy, Acceptable Use Policy, refund policy and
  promotional-credit terms.

No tax rate, VAT status or accounting approval is inferred by this report.

### Owner test account and checkout allowlist

The owner must provide the exact approved commercial user ID and explicitly
authorize a test of approximately `$5.00` in service credits. Checkout must be
restricted to that one user before activation:

```json
"payments": {
  "checkout_restrict_to_allowlist": true,
  "checkout_allowed_user_ids": ["usr-<approved-owner-test-account>"]
}
```

An empty allowlist is rejected by configuration validation. Every other account
must receive `403 CHECKOUT_NOT_ALLOWED`.

### Owner MFA and credentials

The owner administrator must complete TOTP enrollment and retain the recovery
codes offline. Financial and promotion administration fails closed until MFA
is enrolled. Credentials previously discussed in conversations must be
replaced through protected installers before the old versions are revoked.

### SmartBill readiness

Live invoicing remains disabled. Before activation, the operator must verify:

- exact company `ZECE LA GRILE S.R.L.`, CIF `53193948`;
- series `CORE`;
- approved tax name for each active rate;
- approved bank and legal customer text;
- all approved customer/category examples;
- idempotent issuance and ambiguity procedure;
- `billing@coresome.eu` delivery and PDF retrieval.

## Exact quote policy for the controlled test

The `$5.00` credit request is illustrative until the owner approves the test.
The final quote must be generated at checkout time and must display:

- USD service credit: exact requested amount;
- customer billing profile and tax category;
- payment currency: RON for a Romanian profile, USD for an approved
  international profile;
- official BNR USD/RON rate, publication date, retrieval timestamp and source
  digest for a RON payment;
- subtotal, tax, total and tax treatment;
- quote expiry;
- immutable terms and privacy versions.

The implementation never estimates an unavailable BNR rate. A previous rate
is not reused as a live quote when the official source is unavailable or too
old.

## Controlled acceptance procedure

Execute only after all blocking decisions are recorded and a fresh encrypted
backup and gate check pass.

1. Confirm zero active customer instances and zero GPU claims.
2. Back up and verify the encrypted database as described in
   `BACKUP_AND_DISASTER_RECOVERY.md`.
3. Record the approved tax rows, legal versions, owner MFA enrollment, SmartBill
   fiscal approval and exact user ID.
4. Set the checkout allowlist to that exact user and keep all other accounts
   denied.
5. Enable the approved payment and invoicing flags in a reviewed change window.
6. Have an operator generate the `$5.00` credit quote. Give the owner the exact
   displayed payable amount, currency, tax, expiry and checkout URL.
7. The owner manually completes Revolut Hosted Checkout. Coresome must never
   request or receive the card number, CVV, internet-banking credential or
   authentication code.
8. Wait for the actual signed provider webhook and verify the provider order
   through the Revolut Merchant API.
9. Verify one `CREDIT_PURCHASE` ledger entry, one real balance change, no
   simulated-balance change, one customer notification and exactly one
   invoice record.
10. Verify SmartBill created exactly one `CORE` document for the approved fiscal
    event, the PDF begins with `%PDF-`, the customer can download only their own
    invoice, and `billing@coresome.eu` delivery is accepted.
11. Deploy a small qualified internal workload funded only by the verified real
    balance. Confirm usage is appended in exact units, promotional credit takes
    priority if present, and the remaining balance reconciles.
12. Stop and terminate the test workload. Verify storage-only charges while
    stopped, no GPU charge while stopped, no charge after termination, mining
    restoration and unchanged sibling miner IDs.
13. Compare Revolut, Coresome payment orders, paid ledger, promotional ledger,
    SmartBill invoice rows and customer balance. There must be zero unexplained
    difference.

Do not run additional real financial transactions without a separate owner
authorization. A refund test requires separate approval and the approved
SmartBill correction workflow.

## Required final evidence

The live run is complete only after recording sanitized evidence for:

- order and checkout quote IDs;
- exact provider and Coresome amounts/currencies;
- actual webhook event fingerprint/timestamp without signature or secret;
- provider payment verification result;
- one-time ledger entry and exact balance;
- SmartBill document number/status and PDF hash;
- email delivery timestamp;
- funded deployment ID prefix, usage entries and remaining balance;
- provider/database/ledger reconciliation with zero unexplained differences;
- refund result, if separately approved;
- final zero-instance, zero-claim and 20/20 mining state.

Until those records exist, every live acceptance step remains
**BLOCKED — OWNER ACTION REQUIRED** even though the corresponding automated
and synthetic implementations are verified.
