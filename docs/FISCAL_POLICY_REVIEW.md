# Coresome Fiscal Policy Review Package

> **Owner update — 2026-12-23:** The owner confirmed ZECE LA GRILE S.R.L.,
> CIF `53193948`, SmartBill series `CORE`, and that the company is not
> registered for standard Romanian VAT. This is recorded as an owner
> attestation for the restricted owner-test activation only. It does not
> constitute accountant/tax-counsel sign-off, RO e-Factura approval, approval
> of international or reverse-charge categories, or authorization for public
> commercial onboarding. See
> [`PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-23.md`](PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-23.md).

Date: 2026-12-20

## Purpose and status

This is an accountant and Romanian tax-counsel review package for Coresome.eu,
operated by **ZECE LA GRILE S.R.L.**, CIF `53193948`. It is not legal advice and
does not approve a tax rate, VAT status, place of supply, document type,
e-Factura position or invoice wording.

The software enforces the review: production checkout and automatic invoicing
remain disabled while `payments.enabled`, `payments.checkout_enabled`,
`invoicing.enabled` or `invoicing.fiscal_gate_approved` are false or while the
applicable `tax_policies` row is not `APPROVED`. The production draft row has
zero rate and `treatment=PENDING_ACCOUNTANT_REVIEW`; it is not an approved tax
policy and cannot produce a quote.

## Verified entity facts

The Phase 5 company check is recorded in
[`COMPANY_IDENTITY_VERIFICATION.md`](COMPANY_IDENTITY_VERIFICATION.md) and
`docs/evidence/phase5/company-provider-verification.json`:

- ZECE LA GRILE S.R.L., CIF `53193948`;
- Trade Registry `J2025100876005`;
- registered office at Str. Împăratul Traian nr. 27, Bistrița;
- the public response checked on 2026-12-20 did not show current VAT
  registration or RO e-Factura registration;
- the SmartBill `CORE` series exists in that company's account and was
  verified read-only with company CIF `53193948`.

ZECE LA INFORMATICA S.R.L. is a separate entity. Its payment credentials,
SmartBill credentials, bank accounts, tax configuration and invoice series
must not be used by Coresome.

## Transaction model to be classified

Coresome records two distinct events in its platform:

1. a customer purchases prepaid USD-denominated Coresome service credits;
2. those credits are consumed for GPU compute, qualified applications,
   additional SSD, or retained encrypted storage after GPU release.

The customer also chooses an explicit billing country, individual or business
status, address, email and applicable tax/VAT identifiers. Coresome does not
infer tax residence or customer type from IP address. The accountant must
decide whether the legal supply is the purchase of credit, each later service,
a payment on account/advance, a voucher within Directive (EU) 2016/1065, or a
combination. A blanket treatment copied from the separate educational or
meditation entities is not acceptable evidence.

## Authoritative references supplied to the reviewer

- Romanian Fiscal Code and methodological norms as republished by the
  Ministry of Finance:
  <https://www.mfinante.gov.ro/static/10/Mfp/legislatie/GhidTVA_I.pdf>
- ANAF summary of Law 141/2025 VAT amendments, including the standard-rate
  change to 21% from 1 August 2025 (a time-specific statutory fact that must
  be reverified against the consolidated Fiscal Code):
  <https://static.anaf.ro/static/10/Ploiesti/modificari_tva.pdf>
- Council Directive 2006/112/EC on the common system of VAT:
  <https://eur-lex.europa.eu/eli/dir/2006/112/oj>
- Council Directive (EU) 2016/1065 on the treatment of vouchers:
  <https://eur-lex.europa.eu/eli/dir/2016/1065/oj>
- European Commission VAT One Stop Shop information:
  <https://vat-one-stop-shop.ec.europa.eu/>
- European Commission VIES VAT-number validation:
  <https://ec.europa.eu/taxation_customs/vies/>
- ANAF RO e-Factura legislative guidance checked for the 2025-2026 changes:
  <https://static.anaf.ro/static/10/Brasov/Brasov/fac_electro_2026.pdf> and
  <https://static.anaf.ro/static/3/Ploiesti/20260115111226_comunicat%20ajfp%20arges%20-%20modificari%20ro%20e-factura%20site.pdf>

The reviewer must use the consolidated law and ANAF procedural guidance in
force on the approval date, rather than relying only on these links.

## Decisions required by customer category

| Customer category | Place-of-supply / identity evidence | Fiscal event and document | VAT rate / wording / reporting |
|---|---|---|---|
| Romanian individual | Address, country, billing email and customer declarations; no IP inference | Credit purchase as invoice/advance/receipt, later usage, and annual unspent balance treatment | Whether ZECE LA GRILE is VAT registered; taxable base; RON reporting and USD credit description |
| Romanian company, VAT payer | Validate CUI and VAT status from the applicable evidence approved by the accountant | Same fiscal-event decision plus advance/consumption interaction | Standard or reduced rate only if legally applicable; invoice wording and reporting |
| Romanian company, non-VAT payer | Validate CUI/legal name; explicitly distinguish from VAT payer | Document showing supplier VAT status and consideration | Approved wording; no invented VAT identifier or rate |
| EU individual / non-taxable person | Evidence required for location under Article 58; optional two non-contradictory pieces of evidence | Whether OSS or another scheme applies; fiscal event at purchase or use | Destination-country rate via approved OSS process where applicable; USD checkout, invoice currency and exchange rate |
| EU business with valid VAT ID | VIES/VIES evidence, customer name/address match and retention record | Place of supply and reverse-charge applicability under Article 44 where legally met | Exact reverse-charge wording; invoice currency; ESL/OSS reporting; no automatic zero-rating for an unvalidated number |
| EU business with invalid/absent VAT ID | Do not silently grant business/reverse-charge treatment; define fallback evidence | Whether B2C rules or further verification apply | Applicable destination tax and customer notification |
| Non-EU individual | Country and address evidence; place-of-supply analysis outside EU special schemes | Fiscal event, receipt/invoice and export/consumption treatment | Local tax registrations or thresholds; approved invoice currency and wording |
| Non-EU business | Company registration, tax ID and country evidence; local reverse-charge rules are fact-specific | Contract, place of supply and document type | No universal 0% rule; approved USD/other-currency invoice and reporting |

## Currency, BNR rate and rounding

The owner-requested business rule is:

- balance and GPU pricing remain denominated in USD;
- Romanian billing customers see the USD credit value and pay in RON using
  the official BNR USD/RON publication;
- the payment quote stores the exact BNR rate, publication date, retrieval
  time, source URL and response SHA-256;
- customers outside Romania pay in USD;
- the invoice currency must be the accountant-approved currency for that
  customer/category and must match the immutable payment snapshot.

`commercial/money.py` uses `Decimal` and integer 1e-8 USD units. `commercial/bnr.py`
validates the official `https://curs.bnr.ro/nbrfxrates.xml` endpoint, rejects
entities/invalid XML, handles weekend/publication lag with a bounded freshness
window and fails closed. The current BNR rate is an official reference, not a
card-scheme conversion rate. The accountant must approve:

- rounding from USD service credits to RON cents;
- the invoice line description and whether it shows both USD credits and RON
  consideration;
- exchange differences between payment, invoice and consumption;
- reporting currency and any Romanian remeasurement entries.

## Credit purchases, advances and subsequent usage

The reviewer must answer in writing:

1. Is the prepaid credit a payment on account/advance, a single-purpose or
   multi-purpose voucher, or a final supply of a stored-value service?
2. Does tax become due when payment is received even though services have not
   yet been consumed?
3. If an invoice is issued for the purchase, what document should accompany
   each later GPU/storage consumption?
4. How are unused credits, promotional credits, price changes and credits
   consumed after a VAT-rate or registration change treated?
5. What purchase description avoids representing a credit receipt as a final
   tax invoice when the approved model says the taxable service occurs later?

No software behavior commits to one of these legal characterizations.

## Refunds, chargebacks and corrections

The platform records provider-verified cash refunds and chargebacks in the
append-only USD credit ledger. It does not automatically issue a fiscal
document. The accountant must approve, by scenario:

- full refund before any credit is consumed;
- partial refund of unused credits;
- refund after some credits were consumed;
- chargeback opened, won or lost;
- commercial goodwill credit versus cash refund;
- whether a SmartBill storno/reverse invoice, credit note or other correction
  is required and in which series;
- how a prior advance invoice and consumption records are corrected without
  double invoicing.

`SmartBillClient.reverse_invoice()` implements the documented SmartBill
`POST /invoice/reverse` operation for a full storno, but no production reversal
is issued until the fiscal policy and manual reconciliation procedure approve
its use. The standard invoice model is protected by a unique
`payment_order_id`; retries are idempotent and ambiguous provider outcomes stop
for manual reconciliation.

## RO e-Factura

Before production invoicing, the accountant must confirm current B2B/B2C
scope, deadlines, exemptions and reporting for the exact customer categories.
The platform currently stores invoice records and PDFs in SmartBill but does
not claim to submit UBL XML to ANAF SPV. If applicable, the missing workflow
must add an immutable invoice snapshot, UBL XML generation and hash, ANAF
submission response, acceptance/error status, retry/reconciliation and audit.
e-Factura compliance must not be claimed until that evidence exists.

## Accounting controls to approve before activation

- ZECE LA GRILE S.R.L. SmartBill credentials and `CORE` series mapping.
- Approved `tax_policies` rows with country, customer type, VAT-registration
  state, treatment code, rate in basis points, inclusive/exclusive flag,
  reverse-charge flag, invoice note, approver, approval timestamp and evidence
  reference.
- Approved legal Terms, Privacy, Payment/Credit, Refund and Storage policy
  versions. Draft versions cannot enable checkout.
- Exact invoice samples for RON and USD, individual and business, including
  valid/invalid EU VAT-number handling.
- Journal/ledger mapping for credit purchase, consumption, refund,
  chargeback, adjustment and correction entries.
- Provider-fee treatment: Revolut fees are currently reported as unavailable
  and are not estimated or silently deducted.

## Reviewer sign-off template

Record the following in an owner-controlled document outside Git secrets:

```text
Reviewer / firm:
Review date:
Consolidated legislation and ANAF guidance version:
Approved policy rows (IDs and versions):
Rejected or conditional customer categories:
VAT registration and e-Factura status checked:
Approved credit-purchase document type and wording:
Approved consumption measurement documentation:
Approved refund/chargeback correction matrix:
Approved RON/USD invoice and exchange-rate wording:
Sample invoices reviewed:
Conditions before activation:
Signature / approval evidence reference:
```

Until this sign-off is attached and represented in the approved database rows,
real checkout and automatic invoicing remain closed.
