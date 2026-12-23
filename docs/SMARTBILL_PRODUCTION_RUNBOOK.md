# SmartBill Production Runbook

## Approved company and contract

- Issuer: **ZECE LA GRILE S.R.L.** CIF `53193948`
- Invoice series: **CORE**
- SmartBill API V1 base URL: `https://ws.smartbill.ro/SBORO/api`
- Official contract used: <https://api.smartbill.ro/> and its OpenAPI document
- Code: `commercial/invoicing.py`, `commercial/billing.py`
- Confirmed document behavior: data in `errorText` is the V1 business error;
  prices are sent without VAT unless `isTaxIncluded=true`; `seriesName` and
  `taxName` must match the company account.

`ZECE LA INFORMATICA S.R.L.` and its series or credentials are prohibited.
The PII and bank details shown on a Coresome invoice must match the verified
operating company and approved legal documents.

Production preflight on 2026-12-20 verified the protected Coresome credential
against SmartBill V1:

- `GET /series?cif=53193948&type=f` returned HTTP 200 with
  `CORE`, `GAM`, `ZLB`, `ZLG` and no `errorText`;
- `GET /invoice/paymentstatus?cif=53193948&seriesname=CORE&number=__PREFLIGHT__`
  returned the expected invoice-not-found result, proving authentication and
  company access without creating a document.

Evidence: `docs/evidence/phase5_3/smartbill-credential-preflight.json`. No live
invoice or provider mutation occurred; both activation flags remain false.
Revalidated on 2026-12-21 after the production credential install: the active
Coresome configuration still uses CIF `53193948` and series `CORE`, both secret
files are regular `0600` files owned by `coresome-commercial`, and no invoice
was created. See `docs/evidence/phase5_final/smartbill-production-verification.json`.

## Hard fiscal gate

The production configuration must keep both values false until the accountant
and owner approve:

```json
{
  "invoicing": {
    "enabled": false,
    "fiscal_gate_approved": false
  }
}
```

The code refuses to issue an invoice when either flag is false. Enabling
`invoicing.enabled` without `fiscal_gate_approved` is rejected at configuration
load. `scripts/phase5/check_launch_gates.py` also requires the fiscal and
SmartBill checklist gates before activation.

The complete customer/category reasoning is in
[`FISCAL_POLICY_REVIEW.md`](FISCAL_POLICY_REVIEW.md). Do not activate using a
blanket 0% rate or by copying an educational entity's settings.

## Credential and configuration model

The commercial service loads dedicated root-protected files outside Git:

| Setting | Purpose |
|---|---|
| `invoicing.username_file` | SmartBill API user email |
| `invoicing.token_file` | SmartBill API token |
| `invoicing.company_tax_id` | Must equal `53193948` |
| `invoicing.series` | Must equal `CORE` |
| `invoicing.tax_name` | Exact approved SmartBill tax name for each rate; blank only when the accountant confirms defaults |

Secret files must be regular files, mode `0600` or `0640`, without public
access. Never print or copy values into reports, screenshots, logs, Git or
container images.

## Durable invoice lifecycle

1. A payment order reaches `COMPLETED` only after authoritative Revolut
   verification.
2. In the same database transaction, Coresome appends the exact USD credit
   ledger entry, stores the immutable billing snapshot and creates one
   `invoice_records` row keyed uniquely by `payment_order_id`.
3. While the fiscal gate is closed, the row remains
   `PENDING_FISCAL_REVIEW`; no SmartBill write is attempted.
4. After approved activation the background processor claims queued rows and
   submits `POST /invoice/v2` with the CORE series.
5. Coresome stores the returned SmartBill series, number, document ID and PDF
   URL. A unique external number and the unique payment-order key prevent a
   duplicate local invoice.
6. The billing notification is delivered from `billing@coresome.eu` with the
   verified PDF attached. If PDF retrieval fails, delivery retries through the
   durable email outbox.
7. Customers see only their own invoices and can download an issued PDF through
   authenticated owner-scoped routes.

Financial values are serialized without binary floats. The JSON encoder writes
`Decimal` prices and tax percentages as exact JSON numbers; the internal
ledger uses integer 1e-8 USD units.

## SmartBill operations used by Coresome

| Operation | Endpoint | Usage |
|---|---|---|
| Create invoice | `POST /invoice/v2` | Final CORE invoice for a verified purchase |
| Payment status/check | `GET /invoice/paymentstatus` | Verify an existing manually reported invoice total during ambiguity resolution |
| Download PDF | `GET /invoice/pdf` | Owner-scoped download and billing email attachment; response must start with `%PDF-` |
| Full storno/reverse | `POST /invoice/reverse` | Implemented for approved full corrections; not automatically issued while fiscal policy is unapproved |

The API does not expose a general search by Coresome payment reference. A
timeout can therefore leave the provider state uncertain. Coresome marks that
as `AMBIGUOUS` and does **not** retry automatically.

## Resolving an ambiguous response safely

An administrator with MFA must first search SmartBill Cloud manually for the
CORE invoice whose observations contain the Coresome payment-order reference.
Then open **Administration → Financial → Invoice management → Reconcile** and
enter:

- the exact existing SmartBill number, for example `CORE-0042`;
- a detailed evidence note describing the manual check.

The server then:

1. queries SmartBill payment status for that exact CORE series/number;
2. requires `invoiceTotalAmount` to equal the immutable local payment total;
3. downloads the PDF and validates its `%PDF-` signature;
4. refuses if the number belongs to another Coresome invoice record;
5. associates the existing document without creating a new invoice;
6. appends an `invoice.manually_reconciled` event and administrator audit;
7. queues the invoice-issued email once.

If any check fails, keep the row `AMBIGUOUS`. Never change the local total, retry
`POST /invoice/v2`, or mark it issued from an account screenshot alone.

## Retry rules

- `FAILED` with a definite business rejection may be retried manually after
  correcting the data; automatic retries use bounded exponential backoff.
- `AMBIGUOUS`, HTTP 5xx, network interruption, invalid/truncated success
  response or a success response missing its number are never blindly retried.
- A repeated ID, client ID or payment order never creates a second invoice.
- `POST /invoice/reverse` can succeed only once for a full storno. It also
  needs manual reconciliation if its response is uncertain; SmartBill exposes
  no general document search to prove a missed result automatically.

## Refunds and chargebacks

Do not issue a SmartBill correction merely because the USD credit ledger shows
a refund. First apply the approved fiscal matrix for:

- full refund before consumption;
- partial refund of unused credits;
- refund after consumption;
- chargeback open, won or lost;
- goodwill credit versus cash refund.

For a full approved reversal, operator verification may use the implemented
`invoice/reverse` operation and must store the resulting storno number/PDF.
For partial corrections, only the accountant-approved document method may be
used. The current software intentionally does not choose a partial fiscal
document automatically.

## Activation procedure

1. Attach accountant sign-off and approved `tax_policies` rows. Every quote
   must fail closed unless a matching approved row exists.
2. Review final Terms, Privacy, Payment/Credit, Refund and Storage policy
   versions and update the config away from `phase5-draft-*`.
3. Verify the CORE series, company CIF, tax names and bank details with a
   read-only SmartBill check.
4. Approve one sample for every customer category and currency.
5. Verify SmartBill credentials by a controlled read-only check. Never run a
   live invoice from a production account as an implementation probe.
6. Create and verify an encrypted backup.
7. Keep `payments.checkout_enabled=false` while validating the invoice queue
   with controlled non-production data or an owner-approved test document.
8. Set `invoicing.fiscal_gate_approved=true` and `invoicing.enabled=true` only
   after the approval evidence is stored. Run `check_launch_gates.py`.
9. After the approved real payment, verify exactly one SmartBill CORE invoice,
   PDF attachment, download and email.

## Monitoring and reconciliation

The commercial worker reports sanitized states to the external alert pipeline:

- failed invoice rows older than five minutes;
- ambiguous invoice rows requiring review;
- completed payments missing an invoice record;
- stale queued retries.

Administrators can inspect status, attempts, last sanitized error, provider
number and reconciliation evidence in private Financial administration. CSV
exports cover invoices and payment orders and are audited.

## Rollback

1. Set `invoicing.enabled=false` immediately; retain
   `invoicing.fiscal_gate_approved` and all existing `invoice_records` for
   audit.
2. Do not delete SmartBill documents or local invoice rows.
3. Export the local invoice/payment reconciliation and inspect provider
   records for any `SUBMITTING` or `AMBIGUOUS` row.
4. Resolve each ambiguous row manually before any later retry.
5. Disable checkout separately if the incident also affects payment safety.

## Phase 7.1 live findings - 2026-12-23

The SmartBill PDF adapter now uses Accept: application/octet-stream. SmartBill
documentation and live behavior confirm that Accept: application/pdf is
rejected with HTTP 406. The exact series/number query, including leading zeros
such as 0001, and company CIF 53193948 are correct.

The original CORE-0001 invoice was recovered without creating a new one. Its
provider PDF is cached in PostgreSQL with independent PDF availability state
and is served as CORE-0001.pdf through an authenticated, account-scoped route.
The email worker uses the transactional outbox and attaches the cached original
PDF.

The official POST /payment Card workflow has been implemented with a
read-first /invoice/paymentstatus check, exact invoice linkage and ambiguous
outcome suppression. It is disabled by default because it changes accounting
records. Production currently reports CORE-0001 total 25.04 RON, paid 0.00,
unpaid 25.04 and paid=false. Do not enable collection recording until the
owner/accountant records an explicit decision.

The official spec downloaded from https://api.smartbill.ro/ contains no
e-Factura submission operation. Verify e-Factura in SmartBill/SPV manually if
required. Never use the invoice email or PDF as proof of e-Factura submission.
