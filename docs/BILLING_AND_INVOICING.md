# Billing and Automated Invoicing — Phase 5

## Operating company and provider

Invoices must be issued exclusively by **ZECE LA GRILE S.R.L.**, CIF
`53193948`, under the verified identity in
[COMPANY_IDENTITY_VERIFICATION.md](COMPANY_IDENTITY_VERIFICATION.md).

The existing Zece la Info integration uses SmartBill. Coresome implements a
dedicated SmartBill client against the official `ws.smartbill.ro/SBORO/api`
contract and uses the dedicated series `CORE`. The owner created `CORE` under
the Zece la Grile SmartBill account, and the Coresome VPS configuration was
verified read-only on 2026-12-20: the provider returned HTTP 200 for CIF
`53193948` with series `CORE`, `GAM`, `ZLB` and `ZLG`. Coresome is configured
for `CORE` only. The code rejects any other series, and configuration rejects a
company tax ID that does not match the verified operating company.

The educational/tutoring company and `ZLI` series are excluded.

## Activation gates

Invoice generation is implemented but remains disabled:

- `invoicing.enabled=false`;
- `invoicing.fiscal_gate_approved=false`;
- the `CORE` series is present and configured, but company bank details,
  applicable VAT treatment and accountant approval remain open;
- the applicable tax policy remains `DRAFT` pending accountant review.

The service will not issue an invoice until all gates are satisfied. A
verified payment still produces an `invoice_records` row in
`PENDING_FISCAL_REVIEW`, so reconciliation and later activation do not lose
track of it.

## Durable queue

Each completed payment creates exactly one `invoice_records` row keyed by
`payment_order_id UNIQUE`. The queue stores an immutable customer snapshot,
invoice currency, subtotal, tax, total, tax treatment and line items. The
customer snapshot is isolated from later edits to the billing-profile table.

States:

- `PENDING_FISCAL_REVIEW`: paid, but accounting/configuration gate is not open;
- `QUEUED`: claimable by the worker;
- `SUBMITTING`: currently held by a worker with a bounded lock;
- `ISSUED`: provider returned a series/number;
- `FAILED`: provider explicitly rejected the request; retry is allowed;
- `AMBIGUOUS`: network timeout/invalid response after submission; automatic
  retry is prohibited until manual provider reconciliation;
- `CREDITED` / `VOIDED`: reserved for approved correction workflow.

The provider request includes the Coresome payment order reference in the
provider observation text. A successful response persists the exact series,
number, provider ID, PDF URL and issuance timestamp. Duplicate worker claims
are prevented by a transactionally acquired lock. A retry of an explicitly
failed request is safe because the unique local invoice row prevents a second
invoice record. An ambiguous outcome is quarantined instead of creating a
second real invoice.

## PDF and email

Authorized customers can request the PDF through
`GET /api/v1/billing/invoices/{invoice_id}/pdf`. The backend checks account
ownership, fetches the PDF from SmartBill with the server credentials, checks
the `%PDF-` signature and size bound, and streams
`Content-Disposition: attachment`. The PDF is not exposed as a public static
file and is not stored on the one-vCPU VPS.

An invoice-issued email is queued in the durable notification table. Real
delivery remains disabled until official `coresome.ai` sender credentials are
configured. No test customer email is sent to any existing Zece la Info user.

## Currency and amount

- Romanian profiles: checkout and invoice currency **RON**, reflecting the
  actual Revolut amount converted from the requested USD credit with the
  immutable BNR snapshot.
- Profiles outside Romania: checkout and invoice currency **USD**.
- EUR and other checkout currencies are not supported in Phase 5.

The invoice amount is the actual amount paid. It is not calculated again from
a later BNR rate, pricing change, or tax-policy update.

## Tax policy

Tax is not hardcoded. `tax_policies` contains country, customer type, VAT
registration state, version, treatment, rate in basis points, inclusive/
exclusive handling, reverse-charge flag, invoice note, approval identity,
approval time and evidence reference. Only an `APPROVED` row may produce a
quote. The implementation includes exact Decimal tax arithmetic and supports
0, exclusive and inclusive approved policies, but the live database contains
only a draft review row.

See [TAX_AND_EFACTURA_REVIEW.md](TAX_AND_EFACTURA_REVIEW.md) for the questions
that must be resolved by Romanian counsel and the company accountant before
approval.

## Corrections and credit notes

The data model records refunds, chargebacks and append-only ledger corrections
without silently editing an issued invoice. Provider-side credit-note/storno
submission remains gated with the invoice worker and requires an approved
accounting procedure. `AMBIGUOUS` invoice outcomes are never resolved by
blindly incrementing a provider number.

## Provider failure behavior

- explicit 4xx/5xx responses known not to issue an invoice move to `FAILED`
  with exponential backoff;
- network timeout or incomplete provider response moves to `AMBIGUOUS` and
  requires administrative reconciliation;
- a payment or credit failure never causes a duplicate credit and an invoice
  failure never causes a duplicate payment;
- the ledger credit is committed atomically before the invoice worker runs,
  so invoice retry cannot duplicate wallet value.

## Administrative controls

The private Financial tab lists invoice state, attempts and last sanitized
error. A failed invoice can be manually queued. An ambiguous invoice cannot be
blindly retried. All retry actions require an MFA-enrolled administrator,
confirmation, and are audited.

## Status

- SmartBill client, queue, retry, ambiguity handling, PDF proxy, customer
  history and admin view: **IMPLEMENTED and AUTOMATED TESTS PASSED** with a mock
  provider.
- SmartBill `CORE` series and ZECE LA GRILE S.R.L. CIF mapping:
  **CREATED / READ-ONLY LIVE VERIFIED / CONFIGURED** on the Coresome VPS.
- Live SmartBill issuance: **BLOCKED — OWNER/ACCOUNTANT ACTION REQUIRED**
  (company/bank/tax configuration, statutory review and activation).
- Real invoice validation: **not performed**. No unnecessary real invoice was
  issued.
