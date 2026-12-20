# Tax and RO e-Factura Review — Phase 5

## Status

This document records the issues that require review by Romanian tax counsel
and the company accountant. It is not legal advice and does not approve a tax
rate, exemption, invoice time or e-Factura position. The software therefore
requires an explicit, versioned `tax_policies` row with status `APPROVED`
before it produces a quote or invoice. The deployed row remains `DRAFT`.

## Verified company facts at 2026-12-20

The official ANAF public taxpayer response checked on 2026-12-20 returned:

- legal name: `ZECE LA GRILE S.R.L.`;
- taxpayer identifier: `53193948`;
- Trade Registry: `J2025100876005`;
- registered office: Str. Împăratul Traian nr. 27, Bistrița, Bistrița-Năsăud;
- VAT registration: not registered in that response;
- RO e-Factura register: not listed in that response.

Those are time-specific public-register observations. They are not hardcoded
as permanent VAT or e-Factura rules. A change in registration, activity or
legislation must update the approved policy and evidence.

## Services being sold

Coresome sells prepaid USD service credits used for GPU compute, AI
applications, additional local SSD and retained encrypted storage. This is a
cloud/GPU infrastructure service. The treatment used for the Zece la Grile
educational site or the meditation business must not be copied without a new
fact-specific analysis.

## Questions requiring professional determination

### Fiscal event and document type

- Is the legally appropriate customer document an invoice for an advance or
  prepaid service credit at the successful payment, or another permitted
  document/treatment?
- If VAT becomes applicable, does VAT arise on receipt of the advance even
  before consumption?
- How should unused or partially used credits be treated at year-end or after
  a price change?
- If invoices are issued per consumption rather than at credit purchase, how
  should the purchased credit receipt and customer-facing statement be labelled
  to avoid representing a document as an invoice when it is not one?

### Place of supply and customer classification

The platform stores explicit billing country, individual/business status,
tax ID and optional VAT ID. It does not infer residence from IP address. The
accountant must decide the evidence required to accept a self-declared status,
especially for EU B2B customers claiming a VAT identifier.

| Customer category | Decisions requiring review |
|---|---|
| Romanian individual | Applicable consumer rules, fiscal event, VAT status, invoice currency and wording |
| Romanian company | CUI validation, VAT payer determination and place-of-supply evidence |
| EU individual | Customer-location evidence, OSS/place-of-supply treatment and tax reporting currency |
| EU company with valid VAT ID | VIES/evidence validation, reverse-charge or other applicable treatment and invoice wording |
| EU company without validated VAT ID | Whether it may be treated as business, which location evidence is required and applicable tax |
| Non-EU individual/company | Place of supply, local tax obligations, reporting amounts and contract/tax-residence evidence |

No blanket `VAT-exempt` or `0%` rule should be approved from this document.

### Currency and exchange rate

- Romanian checkout and invoice currency is RON using the official BNR
  USD/RON rate. The requested credits and invoice line description remain
  clearly denominated as a USD service-credit purchase.
- Outside Romania the payment and invoice currency is USD.
- Counsel/accounting must confirm how the USD credit value, RON invoice amount,
  any tax reporting amounts and exchange differences are recorded.
- The BNR XML rate is an official reference, not a provider conversion markup.
  The exact applied rate, BNR publication date and final amount are frozen on
  the payment order and invoice snapshot.

### RO e-Factura

- Confirm current B2B/B2C scope, exemptions, timing and transmission method for
  Coresome's service and customer types.
- Confirm whether the company must register during Phase 5.
- Determine whether the e-Factura XML must be generated from the same immutable
  invoice snapshot and whether a grace period applies.
- Add a separate transmission status, provider response, UBL XML hash and
  retry/reconciliation audit before claiming e-Factura compliance.

The current implementation does not claim to submit to SPV/e-Factura.

### Refunds, chargebacks and credit notes

- Determine when a paid credit refund requires a credit note/storno, and how
  that interacts with tax already reported on an advance invoice.
- Determine treatment of unused credits when there is no cash refund.
- Confirm evidence required for a bank/Revolut chargeback and the timing of a
  reversing document.
- Prevent double invoicing: one purchase invoice and, where required, one
  correction/credit note for the refunded amount.

## Configurable policy model

`tax_policies` stores a versioned combination of country, customer type, VAT
registration state, treatment name, rate in basis points, inclusive/exclusive
handling, reverse-charge flag, invoice note, status, approver, approval time and
evidence reference. Quote selection prefers the most specific approved policy
and otherwise fails closed.

The production database initially contains only:

```text
id: ro-draft-accountant-review
status: DRAFT
treatment: PENDING_ACCOUNTANT_REVIEW
rate: 0 basis points (not an approved tax rate)
```

This draft cannot be selected by checkout.

## Required approval evidence

Before setting `fiscal_gate_approved=true` or enabling invoicing, record:

1. accountant and counsel identities and review date;
2. approved treatment for each country/customer/VAT combination offered;
3. applicable rate, inclusive/exclusive status and invoice wording;
4. evidence requirements for VAT IDs and tax residence;
5. RO e-Factura applicability and transmission procedure;
6. refund and credit-note procedure;
7. approved legal document versions and company/bank details;
8. sample invoices reviewed for RON and USD, individual and business.

The current Phase 5 deployment keeps checkout, invoice issuance and e-Factura
inactive until this evidence exists.
