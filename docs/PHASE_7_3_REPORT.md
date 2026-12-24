# Coresome.eu Phase 7.3 - Billing UI Polish and International Payment Activation

Date: 2026-12-24
Functional commits: 4a1cd8b, 57c13bd
Production release: phase7_3-57c13bd-20261224

## Outcome

The broken default-profile checkbox is fixed globally across customer and
administration forms. International checkout is now prepared end to end:

- Profiles explicitly declare business VAT status instead of inferring it
  from the presence of an ID.
- Checkout eligibility is calculated before review from approved policies and
  verified provider currencies.
- Unavailable profiles are marked in the selector, show a concise reason and
  cannot proceed to an order.
- Administrators with MFA can record a concrete owner/accountant-approved
  country policy and activate it without a code deployment.
- International calculations, USD invoices, SmartBill USD currency fields,
  tax-inclusive/reverse-charge treatment, official BNR reporting snapshots,
  invoice PDFs, email delivery, webhooks and exactly-once credit remain in the
  same transactionally protected flow.

No unapproved international tax category was activated. The UAE individual
profile saved by the owner remains unavailable until the accountant confirms
the UAE fiscal treatment and registration obligations, and until production
Revolut USD and SmartBill USD configuration are explicitly verified.

## Checkbox fix

Root cause: the generic .billing5-form-grid input selector applied text-input
styling to every descendant input. The default profile checkbox sits inside
that grid and inherited width 100 percent, a 39px minimum height, input
padding and text-field borders.

Fix:

- Text-field selectors now exclude checkbox and radio inputs.
- One global checkbox style gives every checkbox an 18x18px box, 4px radius,
  Coresome-blue checked state, centered white checkmark and consistent
  disabled state.
- The checkmark uses a centered CSS pseudo-element with no external assets.
- Keyboard focus uses the shared accessible focus ring.
- Label alignment is centered with a 9px gap.
- Light and dark themes use the existing theme variables.
- The same global rule applies to customer, workspace and administration
  checkbox controls; legacy full-width selectors no longer win.

The production-bundle browser test verifies the dimensions, checked colour,
centered checkmark, keyboard Space toggle, focus state and dark-mode size.

## UAE root cause

The previous UAE individual checkout queried:

    _approved_tax_policy(
      country_code="AE",
      customer_type="INDIVIDUAL",
      vat_registered="NO"
    )

No APPROVED AE row existed. Checkout failed before currency, order creation or
Revolut. Phase 7.2 changed the message but did not supply a fiscal decision.
Phase 7.3 now:

1. exposes approved checkout contexts to the customer UI;
2. marks the saved UAE profile unavailable in the selector;
3. disables Review final amount before a provider request;
4. keeps profile saving independent;
5. provides an MFA/evidence-gated activation form for the approved country
   policy;
6. requires Revolut and SmartBill currency-readiness confirmations before a
   USD category becomes eligible.

## International fiscal preparation

The complete six-category matrix is in
docs/PHASE_7_3_INTERNATIONAL_ACTIVATION_MATRIX.md with the non-secret
accountant worksheet in config/tax-policy-proposals.phase7_3.json.

Proposed treatments:

| Category | Proposed treatment | Rate | Payment / invoice | Remaining approval |
|---|---|---|---|---|
| Romania Individual | Seller not VAT registered; no VAT charged | 0%, no charge | RON / RON | Convert owner-test row to general RO individual wording |
| Romania Business | Seller not VAT registered; no VAT charged | 0%, no charge | RON / RON | Approve RO business VAT/non-VAT customer rules and reporting |
| EU Individual | Article 58 customer-location rules; Union OSS where applicable | Destination rate if OSS applies; no blanket zero | USD / USD | Confirm Romanian VAT/OSS registration, threshold position and destination rates |
| EU Business, VAT registered | Article 44 customer place; reverse charge | 0% supplier VAT; customer accounts | USD / USD | VIES evidence, Romanian registration/reporting, reverse-charge wording |
| EU Business, non-VAT | Must not receive reverse charge by default | Consumer/destination treatment if approved | USD / USD | Confirm lawful classification and country treatment |
| Non-EU Individual | Article 59 outside EU; destination VAT/GST may still apply | UAE proposed 5% only if registered and in scope | USD / USD | UAE FTA registration/return decision; other countries individually |
| Non-EU Business, VAT registered | Local reverse charge where approved | 0% supplier VAT; customer accounts | USD / USD | Country-specific TRN/VAT evidence, reverse charge and reporting |
| Non-EU Business, non-VAT | Destination consumer rules may apply | Country-specific | USD / USD | No TRN invented; confirm registration and treatment |

The seller remains ZECE LA GRILE S.R.L., CIF 53193948, not registered for
standard Romanian VAT. No OSS, VIES or UAE registration evidence exists.
Official sources include the EU VAT Directive, European Commission OSS
guidance, ANAF form 085/EUR 10,000 guidance and UAE FTA VAT guidance.

## International invoice and provider readiness

- Currency and tax are separate. The owner-approved currency policy is final:
  RON payment/invoice only for Romania; USD payment/invoice everywhere else.
- International checkouts do not convert the customer amount.
- SmartBill foreign-currency invoices send top-level currency USD, exact line
  currency, tax-inclusive mode, SmartBill tax name, reverse-charge wording
  and an explicit RON reporting exchange rate.
- The reporting rate is stored as an immutable official BNR snapshot and is
  not used for the USD checkout total.
- Invoice generation now records reporting currency/rate/date/source on the
  invoice record.
- The BNR reporting rate is required before a USD invoice can be issued; a
  provider/BNR outage retries safely and cannot create a duplicate invoice.
- SmartBill receives the approved customer VAT/TRN identifier as vatCode
  and correct isTaxPayer state.
- RON provider support is live-verified by the completed CORE-0001 purchase.
- USD provider readiness is fail-closed. No USD order was created without
  authorization. An administrator must verify production Revolut USD checkout
  and SmartBill USD invoice currency/configuration, then record both checks
  during policy activation.

## Live production verification

Machine-readable evidence is in
docs/evidence/phase7_3/live-billing-checkout-readiness-2026-12-24.json.

| Check | Live result |
|---|---|
| Release | phase7_3-57c13bd-20261224 active |
| Migrations | 015 applied, then immutable 016 provider-readiness migration applied |
| Approved contexts | RO INDIVIDUAL/NO only |
| Owner RO profile | checkout available |
| Owner AE profile | checkout unavailable with concise reason |
| UAE direct quote | 409 CHECKOUT_REGION_UNAVAILABLE; no order |
| Romanian quote | $5.00 -> RON 25.04 at BNR 5.0073 |
| Approved production tax policies | restricted RO owner-test row only |
| Policy activation API | MFA-gated and live |
| Checkbox assets | 18px global rule and activation UI present in deployed bundle |
| CORE-0001 | PDF AVAILABLE, one sent invoice email |
| Financial counts | 1 payment / 1 credit purchase / 1 invoice, unchanged |
| Protected containers | four IDs unchanged |
| Public sites | coresome.eu, zecelaexamene.ro and zecelainfo.ro HTTP 200 |

## Screenshots

- [Corrected checkbox - light desktop](evidence/phase7_3/billing-profile-checkbox-light-desktop.png)
- [Corrected checkbox - dark desktop](evidence/phase7_3/billing-profile-checkbox-dark-desktop.png)
- [Add credits step one - dark desktop](evidence/phase7_3/add-credits-step-one-dark-desktop.png)
- [Billing profiles - light mobile](evidence/phase7_3/billing-profiles-light-mobile.png)

Browser evidence is in docs/evidence/phase7_3/browser-acceptance.json. These
screenshots use the generated production bundle with synthetic API data.

## Verification results

| Classification | Area | Result |
|---|---|---|
| **IMPLEMENTED** | Accessible 18px checkbox and global checkbox audit | Complete |
| **IMPLEMENTED** | Explicit business VAT classification | Complete |
| **IMPLEMENTED** | Selector availability, reason, disabled review and stale-error clearing | Complete |
| **IMPLEMENTED** | MFA/evidence-gated approved-policy activation | Complete |
| **IMPLEMENTED** | USD SmartBill invoice fields, tax modes and reporting snapshots | Complete |
| **AUTOMATED TESTS PASSED** | Full Python suite | 425 passed, 8 local PostgreSQL skips |
| **AUTOMATED TESTS PASSED** | Isolated PostgreSQL suite | 8/8 including migrations 015 and 016 |
| **AUTOMATED TESTS PASSED** | Phase 7.3 financial/checkout tests | 8/8, including all approved category shapes in isolation |
| **AUTOMATED TESTS PASSED** | TypeScript and production builds | Passed |
| **AUTOMATED TESTS PASSED** | Phase 7.3 browser acceptance | Passed, including checkbox geometry/colour/focus and zero unsupported orders |
| **AUTOMATED TESTS PASSED** | Phase 7.1 and legacy billing browser regressions | Passed |
| **DEPLOYED** | Commercial release and migrations | Applied; protected sites/containers unchanged |
| **LIVE VERIFIED** | RON checkout, profile eligibility, CORE-0001 and financial preservation | Passed |
| **BLOCKED - OWNER/ACCOUNTANT REQUIRED** | International fiscal policies | No unapproved policy activated |
| **BLOCKED - PROVIDER VERIFICATION** | USD Revolut and SmartBill production currency readiness | Fail-closed until administrator verifies both |

The latest npm audit retry could not reach the npm registry because of DNS;
the lockfile/dependencies did not change from the last clean audit. No
financial real-payment test was initiated.

## Exact consolidated confirmation required

To activate UAE individual checkout, the owner/accountant must confirm:

1. Coresome GPU cloud credits are an electronic service used/enjoyed in the
   UAE for VAT purposes.
2. ZECE LA GRILE S.R.L. must register with the UAE FTA and account for UAE VAT.
3. The approved UAE rate is 5%.
4. Exact customer invoice wording, currency presentation and reporting/return
   owner.
5. The exact SmartBill tax name and USD invoice configuration are active.
6. Production Revolut USD checkout is supported for this merchant.

The same approvals are needed per country for EU individual, EU business,
Romanian business and other non-EU categories as listed in the matrix.

After approval, use:

Administration -> Financial -> International checkout policies -> Activate
approved policy

The activation is MFA-protected, audited, idempotent for identical entries and
takes effect immediately for eligible profiles without another deployment.
