# Phase 10.1 EU B2C and Eligible U.S. Checkout Record — 2026-12-24

> Historical release record. Phase 12 removes the U.S. state allowlist and
> expands non-EU checkout globally through shared policies and targeted legal
> exceptions. See [PHASE_12_GLOBAL_CHECKOUT.md](PHASE_12_GLOBAL_CHECKOUT.md).

This is the administrator's factual declaration and activation record for the
six commercial fiscal groups. It extends the Phase 10 policy-gated checkout
release without replacing the existing billing, Revolut, SmartBill, ledger,
PDF or email system.

The six groups are Romanian Individual, Romanian Business, EU Individual, EU
Business, Non-EU Individual and Non-EU Business. Shared rules are stored once
per group; destination exceptions remain narrow.

## EU factual declaration

The owner declared the following facts for **ZECE LA GRILE S.R.L.**, CIF
**53193948**:

- The company is established exclusively in Romania.
- The company is not registered for standard Romanian VAT.
- The company's aggregated cross-border EU B2C electronic services and
  intra-EU distance sales turnover is below **EUR 10,000** in both the current
  and preceding calendar years.
- The company has not opted for destination-based VAT taxation of these
  supplies.
- The applicable Romanian small-business VAT exemption is to be applied.

The declaration is stored immutably as
`seller_fiscal_declarations.id = eu-b2c-below-10k-2026-12-24`. It supports one
reusable EU consumer policy for the 26 EU member states outside Romania, with
no supplier VAT charged, direct USD payment and a USD invoice. The same rule
covers an EU business profile that is not VAT registered and therefore cannot
use customer reverse charge. A VAT-registered EU business uses a separate
reverse-charge policy only after the seller's required intra-EU services VAT
registration is recorded; customer VAT numbers are checked live through VIES.
No invented destination rate is activated.

The existing `eu-tbe-b2c-10000-eur` policy becomes a hard checkout control.
Before creating an EU individual quote or converting a quote into an order, the
service:

1. verifies the immutable factual declaration is active and matches the
   company-wide current and prior-year facts;
2. loads the enabled EUR 10,000 threshold;
3. converts current sales and the proposed USD subtotal using an official BNR
   USD/EUR cross-rate publication;
4. conservatively counts current-year open and completed EU consumer orders,
   including non-VAT business profiles;
5. checks the preceding calendar year's completed sales; and
6. fails closed when the threshold is reached, the rate is unavailable or the
   declaration is missing.

Order creation is serialized around the recheck and immutable order insertion
on the single commercial billing authority, preventing concurrent requests
from overbooking the threshold. The existing worker continues to send private
70/85/95/100% alerts to the configured billing owner address.

Official bases:

- [European Commission online sellers guidance](https://taxation-customs.ec.europa.eu/online-sellers_en)
- [European Commission VAT e-commerce explanatory notes](https://taxation-customs.ec.europa.eu/system/files/2020-12/vatecommerceexplanatory_28102020_en.pdf)
- [European Commission small-enterprise VAT guidance](https://sme-vat-rules.ec.europa.eu/index_en)

## U.S. assessment and eligible states

The United States has no federal VAT. State general sales-tax rules therefore
must be assessed by destination. This release enables the states for which
the published official position is unambiguous and excludes the remaining
states until their digital-service taxability and economic-nexus requirements
are assessed.

### Enabled

| State | Official position | Checkout treatment |
| --- | --- | --- |
| Oregon | No general sales or use/transaction tax; the Oregon Department of Revenue states that *Wayfair* does not affect Oregon online purchasers because no general sales tax exists | USD payment/invoice; no U.S. tax |
| New Hampshire | The New Hampshire Department of Revenue Administration states that the state does not have a general sales and use tax | USD payment/invoice; no U.S. tax |

The shared non-EU individual and business policy rows apply only when the
billing country is `US` and the region normalizes to `OR` or `NH`. They use
direct USD payment and USD invoicing with no RON conversion, no reverse charge
and a zero transaction-tax total. The customer-facing explanation does not
expose internal policy IDs.

Official state sources:

- [Oregon Department of Revenue — Sales Tax in Oregon](https://www.oregon.gov/dor/programs/businesses/Pages/Sales-Tax.aspx)
- [New Hampshire Department of Revenue Administration — Resale and Exempt Certificates](https://www.revenue.nh.gov/licenses-certifications/resale-exempt-certificates)

### Not enabled by this record

All other U.S. states and the District of Columbia remain unavailable. In
particular:

- Delaware has no state or local sales tax but imposes seller-level gross
  receipts tax on many services, so it is not treated as a blanket no-tax
  destination without a separate assessment.
- Montana has no general statewide sales tax, but local resort-tax and other
  local rules require a separate assessment.
- Alaska has local sales taxes in many jurisdictions.
- States with general sales tax require destination taxability, economic-nexus,
  registration and marketplace rules to be assessed before activation.

This is an individual-territory exception rather than a global international
restriction. An assessed country or state can be added to the reusable non-EU
group without changing the billing architecture.

## Romanian small-business monitoring

OUG 22/2025 raised the Romanian domestic small-enterprise VAT ceiling to RON
395,000 from 1 September 2025. The Romanian threshold monitor is enabled with
that statutory amount. Administration accepts company-wide turnover from
other activities so the monitor is not limited to Coresome wallet purchases.
When other turnover has not been entered, the administrative view marks the
Coresome figure as a lower bound. Alerts are deduplicated and sent through
Purelymail to `paul.somesan02@gmail.com`.

## Provider and invoice readiness

- Existing Revolut production USD capability is preserved.
- Existing SmartBill USD invoice support and immutable BNR reporting snapshot
  are reused.
- Every verified payment continues to allocate credits exactly once, issue one
  `CORE` invoice, record one collection, retrieve the original PDF, email it
  and expose the authenticated download.
- No new payment provider, ledger, invoice processor, checkout flow or
  simulated funding mechanism is introduced.

The first live USD invoice remains subject to an actual owner-completed
purchase; this record does not represent a provider schema check as a live
transaction.

## Production activation

The grouped release was deployed on 2026-12-24 from commit `f6a1373` as
`phase11-f6a1373-20261224`, with migration
`postgres:019_eu_us_individual_checkout`. The existing production Revolut
webhook remains registered once with 13 events and the existing SmartBill
`CORE` invoice/collection records remain unchanged.

Live PostgreSQL-backed quotes verified RON for Romanian individual and
business profiles and USD for EU individual, non-VAT EU business, and eligible
Oregon/New Hampshire profiles. Live tests also verified that VAT-registered EU
reverse-charge profiles and unassessed destinations fail before order
creation. Financial counts, purchased-credit units, all four protected
containers and the 4-host/20-GPU control-plane state were identical before and
after deployment.

Evidence: [`deployment.json`](evidence/phase11/deployment.json),
[`backup-verification.json`](evidence/phase11/backup-verification.json) and
[`production-state.json`](evidence/phase11/production-state.json).

