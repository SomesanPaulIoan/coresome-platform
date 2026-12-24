# Phase 9 Commercial Operations Runbook

> Historical Phase 9 procedure. Phase 10 supersedes its checkout allowlist
> instructions; use [PHASE_10_OPERATIONS_RUNBOOK.md](PHASE_10_OPERATIONS_RUNBOOK.md)
> for current operations.

This runbook covers the controls activated for the restricted commercial launch. It must be read with [PHASE_7_1_OPERATIONS_RUNBOOK.md](PHASE_7_1_OPERATIONS_RUNBOOK.md), [REVOLUT_PRODUCTION_RUNBOOK.md](REVOLUT_PRODUCTION_RUNBOOK.md) and [SMARTBILL_PRODUCTION_RUNBOOK.md](SMARTBILL_PRODUCTION_RUNBOOK.md).

## Current operating boundary

- Public website and documentation remain available.
- Public registration remains invitation-only and accounts require approval.
- Real checkout remains restricted to the configured allowlist.
- Approved checkout categories are Romanian individual and Romanian business profiles under the supplier's confirmed non-VAT status, with RON payment and invoice.
- International currency support is USD, but every international tax category remains unavailable until its exact policy is approved and recorded through the MFA-protected administration.
- Real and promotional credits remain separate; no simulated funding can create spendable value.

Never remove the checkout allowlist or enable public onboarding as part of a payment-operations change. Those are separate security and owner gates.

## Romanian policy activation

The owner record is [PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-24.md](PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-24.md). The controlled release operation:

1. verifies the exact SHA-256 of that record;
2. uses `BillingPlatform.activate_checkout_tax_policy` with the same validation and audit events as the private administration;
3. creates separate RO `INDIVIDUAL/NO`, `BUSINESS/NO` and `BUSINESS/YES` policies;
4. retires only the previous owner-test policy label after the three general policies exist;
5. verifies the live checkout contexts contain only the three approved Romanian contexts;
6. leaves all international contexts absent.

Historical orders retain the policy snapshot and ID they accepted. Retiring the old policy label must never update an order, invoice or ledger row.

## International policy operations

Use private **Financial administration → International checkout policies**. Activation requires administrator MFA, an evidence reference, a customer-readable invoice note, a reporting note and explicit Revolut/SmartBill currency verification.

Currency and tax are separate. A USD-ready provider does not approve a country's tax treatment. To add an international category:

1. obtain the accountant's exact country, customer-type and VAT-status decision;
2. record any mandatory registration evidence and reporting obligations;
3. confirm the exact invoice wording and, for a positive rate or reverse charge, the exact SmartBill tax name and identifiers;
4. use the MFA-protected policy form with the approval evidence reference;
5. test a quote without creating an order, then run an isolated payment test before any real customer purchase;
6. verify invoice currency, reporting snapshot, collection, PDF and email delivery.

An approval for one country/category must not enable any other country/category. Never add a blanket zero rate or infer VAT registration from a tax ID alone.

## SmartBill collection recording

`invoicing.record_collection` enables the existing read-first Card collection processor. Before any POST it reads `/invoice/paymentstatus`; it posts against the exact existing CORE series/number only when unpaid, and marks the local row `RECORDED` only after the provider confirms the exact paid amount. A `VERIFYING` or `UNCERTAIN` result is reconciled read-only and is never blindly reposted.

For CORE-0001:

- local immutable order/payment: $5.00 credits, RON 25.04;
- invoice: CORE-0001, RON 25.04, tax RON 0.00;
- expected collection: one SmartBill Card payment linked to CORE/0001;
- no new invoice, credit or provider payment is allowed.

To disable collection recording during an incident, set `invoicing.record_collection=false`, back up the config, restart only `coresome-commercial.service`, and preserve every existing collection/event row for audit. Do not delete or re-post a collection record.

## Fiscal threshold monitoring

The monitor evaluates completed payment subtotals for the current Bucharest calendar year and stores state plus notification history in PostgreSQL. It sends a private billing-identity email to the configured owner recipient only when a new warning band is crossed. Repeated worker ticks, restarts and duplicate evaluation do not resend the same band.

Configured policies:

- `eu-tbe-b2c-10000-eur` — enabled at the documented EUR 10,000 cross-border B2C services threshold. USD sales are converted with official BNR USD/RON and EUR/RON values stored with the source date and response hash.
- `ro-small-business-platform-turnover` — disabled until the owner/accountant enters the current statutory RON threshold and confirms how other ZECE LA GRILE S.R.L. revenue is counted.

Do not enable a threshold merely to display a green state. Exact legal amounts and scope require confirmation. The alert is a planning control, not a tax calculation and not a checkout approval.

Warning bands default to 70%, 85%, 95% and 100%. If a calculation jumps across several bands in one cycle, only the highest crossed band is sent. Changing the threshold or currency resets the current notification high-water mark; a policy-version change keeps notification history immutable.

If BNR is unavailable or stale, the monitor records the error in private administration and does not invent an exchange rate. Review BNR retrieval, then allow the normal worker tick to recalculate.

## e-Factura workflow

SmartBill's official V1 OpenAPI document has no e-Factura submission endpoint. Coresome therefore tracks e-Factura in a separate, manual-evidence workflow:

- `REVIEW_REQUIRED` — default; no conclusion recorded;
- `NOT_REQUIRED` — accountant/operator evidence confirms why;
- `MANUAL_SUBMISSION_REQUIRED` — owner/accountant must submit through the appropriate SmartBill/ANAF process;
- `SUBMITTED` — manual submission reference recorded;
- `ACCEPTED` — external SmartBill/SPV acceptance evidence recorded;
- `REJECTED` — provider rejection recorded and correction needed.

Only an MFA-authenticated administrator may update the status. `ACCEPTED` requires at least a 12-character external evidence reference. Invoice PDF availability, billing email delivery and payment collection never satisfy that evidence requirement. CORE-0001 remains at `REVIEW_REQUIRED` until the owner/accountant verifies whether submission applies and supplies the actual result.

## Deployment and rollback

Before a commercial release:

1. verify zero active test/customer work or obtain a separately approved maintenance window;
2. create and verify an encrypted PostgreSQL backup and restore drill;
3. record current protected container IDs and the active release;
4. stop only the affected commercial service;
5. apply additive migrations with the application-owner role;
6. verify schema, financial counts and purchased-credit totals are unchanged;
7. start only the commercial service and verify health;
8. verify `coresome.eu`, protected sites and four-host/20-GPU fleet state;
9. apply owner-approved policy/collection changes through the guarded Phase 9 script;
10. verify exactly one credit, one invoice, one collection, one original PDF and one original invoice email for CORE-0001.

Rollback the code by switching `/opt/coresome-commercial/current` to the recorded previous immutable release. Additive Phase 9 tables and audit fields are retained; do not down-migrate or delete financial evidence. Disable `record_collection` separately if the provider workflow is the source of the incident.
