# Phase 12 Global Checkout Without Geographic Allowlists

> Historical release record. Phase 13 removed the seven static exceptions
> introduced below and activated shared global rules for all customer
> categories. See [PHASE_13_UNRESTRICTED_GLOBAL_CHECKOUT.md](PHASE_13_UNRESTRICTED_GLOBAL_CHECKOUT.md).

Date: 2026-12-24

Issuer: ZECE LA GRILE S.R.L., CIF 53193948, SmartBill series `CORE`.

## Behavior

- Romania individual and business profiles use RON checkout and RON invoices.
- Every other billing profile uses direct USD checkout and a USD invoice.
- Individual and business profiles use the same Revolut Hosted Checkout and
  SmartBill `CORE` workflow already in production.
- A country does not need its own approved `tax_policies` row. Shared EU and
  non-EU groups expand over the complete ISO country set at runtime.
- Only an explicit active row in `checkout_policy_exceptions` can block a
  category for a country or region. Absence of a country-specific policy is
  never a checkout block.

## Shared policies

| Shared policy | Scope | Treatment |
| --- | --- | --- |
| Romanian exact policies | `RO` | RON payment and invoice under the verified non-VAT supplier status |
| EU consumer group | 26 EU countries outside Romania; individuals and non-VAT businesses | Direct USD; Romanian small-business treatment under the current/prior-year threshold and hard EUR 10,000 checkout guard |
| EU business reverse-charge group | VAT-registered EU businesses | Direct USD reverse charge with live VIES after the targeted supplier-registration exception is resolved |
| Non-EU individual group | Every non-EU country | Direct USD; no Romanian VAT or local destination tax collected by Coresome |
| Non-EU business non-VAT group | Every non-EU country | Direct USD; same shared rule as individuals |
| Non-EU business VAT group | Every non-EU VAT-registered business | Direct USD; customer accounts for applicable local tax under self-assessment |

The non-EU wording states only what Coresome collects. It does not claim that a
foreign tax registration or exemption has been obtained, and it does not turn
the absence of a country policy record into a payment block.

## Targeted exceptions

The following exceptions are stored as data in `checkout_policy_exceptions`:

| Category | Scope | Required fact before removal |
| --- | --- | --- |
| VAT-registered EU business | All EU countries | Seller Romanian intra-EU services VAT registration, then activate the group policy with live VIES enforcement |
| United Kingdom individual and non-VAT business | `GB` consumer treatment | UK VAT registration for a non-established supplier making taxable digital supplies |
| United Arab Emirates individual and non-VAT business | `AE` consumer treatment | UAE VAT registration where no local person accounts for the tax |
| India individual and non-VAT business | `IN` unregistered-recipient treatment | Establish whether the service is OIDAR and record the required foreign-provider registration |

VAT-registered businesses in the United Kingdom, United Arab Emirates, India
and other non-EU countries remain available under the shared customer
self-accounting policy. An audited exact-country policy can override a group
when the legal treatment genuinely differs; shared-country allowlists are
rejected by the administration API.

Primary sources used for the targeted exceptions:

- [UK VAT Notice 700/1: non-established taxable persons and digital services](https://www.gov.uk/government/publications/vat-notice-7001-should-i-be-registered-for-vat/vat-notice-7001-should-i-be-registered-for-vat)
- [UK VAT registration manual VATREG37050](https://www.gov.uk/hmrc-internal-manuals/vat-registration-manual/vatreg37050)
- [UAE Federal Tax Authority VAT registration guidance](https://tax.gov.ae/en/taxes/Vat/vat.topics/registration.for.vat.aspx)
- [India GST OIDAR registration guidance](https://tutorial.gst.gov.in/userguide/registration/Non-Resident_Online_Services_Provider.htm)

## Preserved financial workflow

The global policy change does not alter the payment or accounting pipeline:
signed Revolut webhook verification, authoritative status check, exact
currency/minor-unit validation, one idempotent paid-credit entry, one SmartBill
`CORE` invoice, read-first collection registration, original PDF retrieval and
cache, billing email attachment, authenticated download and transaction
history.

Existing immutable orders and invoices keep their policy snapshots. The legacy
`XX` any-VAT business policy is retired instead of edited so historical orders
remain auditable.

## Production deployment

Release `phase12-fe9c979-20261224` deployed migration
`postgres:020_global_checkout_exceptions` on 2026-12-24. Production now exposes
715 computed checkout contexts from the shared groups while retaining only the
seven explicit legal exceptions. The legacy non-EU any-VAT policy is retired.

Live PostgreSQL-backed quotes passed for Canada, Japan, California, Australia,
the United Kingdom VAT-registered business, the United Arab Emirates
VAT-registered business, Romania and the existing EU consumer group. The
expected targeted exceptions returned customer-facing unavailable messages
before order creation.

Revolut remains registered once with all 13 production events, SmartBill still
reports `CORE-0001` paid, and the financial snapshot is unchanged: one payment
order, $5.00 purchased credit, one invoice, one collection, seven webhook
events and zero promotional ledger entries. Protected container IDs and the
4-host/20-GPU control-plane state were unchanged.

Evidence: [`deployment.json`](evidence/phase12/deployment.json),
[`production-state.json`](evidence/phase12/production-state.json) and
[`backup-verification.json`](evidence/phase12/backup-verification.json).
