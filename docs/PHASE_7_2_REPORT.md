# Coresome.eu Phase 7.2 - Billing Profile Management and International Checkout Readiness

Date: 2026-12-23  
Functional commit: 11bef26  
Deployment/compatibility commits: e58c5ae, 73f59eb  
Production release: phase7_2-73f59eb-20261223

## Outcome

Billing profiles are now managed independently of credit purchases. Add billing
profile opens a dedicated details-only modal and cannot create a quote, payment
order, credit, invoice or Revolut checkout. Add credits always starts at step
one with no amount pre-selected; a custom amount is preserved through
back/forward navigation and through optional inline profile saving.

International profiles can be saved regardless of checkout availability.
Checkout remains fail-closed until an exact accountant-approved policy exists
for the country, customer type and VAT status. The UAE individual request now
receives a clear customer message, with no payment or order created.

The commercial release and additive migration were deployed incrementally.
Only coresome-commercial.service was restarted. Protected container IDs,
CORE-0001, the existing $5.00 paid balance, the one accepted invoice email,
Revolut webhooks, SmartBill issuance and both protected websites were
preserved.

## Exact UAE restriction root cause

For an AE individual profile the quote engine evaluated:

    _approved_tax_policy(
      country_code="AE",
      customer_type="INDIVIDUAL",
      vat_registered="NO"
    )

It searched tax_policies for an APPROVED AE row matching INDIVIDUAL/ANY and
NO/ANY. No such policy exists. The failure occurred before currency, BNR,
order creation or Revolut.

Phase 7.2 keeps checkout closed and replaces the internal response with:

> Online checkout is not yet available for this billing profile. You can
> still save it and use it later; no payment will be taken.

The response code is CHECKOUT_REGION_UNAVAILABLE. The profile is saveable.
UAE validation requires an emirate and accepts a blank postal/P.O. box field
because the UAE has no general postal-code system. UAE business profiles
require a 15-digit Tax Registration Number. None of these validations creates
a tax approval.

## Implemented changes

### Independent billing profile management

- Dedicated Add/Edit billing profile modal containing only billing details.
- Individual and Business profiles; customer/contact name, legal company name,
  billing email, country, region, city, postal code where applicable, address
  lines, company tax/VAT/registration fields, optional profile label and
  default selection.
- Multiple profiles are supported.
- Set default, edit and soft archive/remove actions are available.
- Profiles are archived rather than deleted. Payment orders and invoices keep
  their existing foreign keys and immutable billing/customer snapshots.
- Historical invoices and orders are never edited by profile changes.
- Saving a profile never calls quote, payment order, Revolut or wallet code.

### Checkout state separation

- Add credits always opens step 1 with no suggested amount selected.
- Closing and reopening Add credits resets stale checkout state.
- Back/forward navigation keeps the entered amount and billing form.
- Step 2 can reuse a saved profile or enter new details.
- A new checkout profile can be saved inline without closing checkout or
  losing the selected amount.
- Choosing not to save a checkout profile stores only an archived
  order-snapshot profile and excludes it from future profile choices.
- Modal state, errors and source data are separate for profile management and
  checkout.
- A shared BillingProfileFields component owns the repeated form fields while
  both workflows retain independent state.

### International profile validation and fail-closed checkout

- Address rules are exposed as customer-facing country requirements.
- Romania requires a valid county and six-digit postal code.
- UAE requires an emirate and allows the postal field to be blank.
- US ZIP and Canadian postal formats remain validated.
- EU business profiles outside Romania require a syntactically valid
  country-prefixed VAT ID. Live VIES validation remains an explicit launch
  requirement.
- Business profiles require legal company name and tax identification.
- Saving a valid profile works even when checkout is unavailable.
- Unsupported checkout fails before order creation with a friendly message.
- Currency or country selection never chooses tax treatment.
- Customer-facing UI contains no fiscal-gate or tax-policy terminology.

### International tax-policy preparation

- Added config/tax-policy-matrix.phase7_2.json with all six categories:
  Romania individual, Romania business, EU individual, EU business, non-EU
  individual and non-EU business.
- Added docs/PHASE_7_2_INTERNATIONAL_TAX_MATRIX.md with official EU, ANAF and
  UAE FTA references, currency policy, required identifiers, unresolved
  decisions and fail-closed runtime behavior.
- No international policy row was invented or marked approved.

## Live production verification

Machine-readable evidence is in
docs/evidence/phase7_2/live-billing-profile-readiness-2026-12-23.json.

| Check | Live result |
|---|---|
| Release | phase7_2-73f59eb-20261223 active |
| Health | HTTP 200 |
| Migration | postgres:014_phase7_2_billing_profiles applied |
| Billing options | HTTP 200 with new country rules |
| Billing profiles | HTTP 200; existing owner profile retained with profile_label field |
| UAE rules | postal optional, emirate required, all seven emirates returned |
| UAE individual quote | HTTP 409 CHECKOUT_REGION_UNAVAILABLE; friendly saveable-profile message |
| Existing Romanian quote | HTTP 200, $5.00 credits, RON 25.04, BNR 5.0073 |
| Financial counts before/after quote checks | unchanged 1 payment / 1 purchase credit / 1 invoice |
| CORE-0001 | ISSUED, PDF AVAILABLE, 39971 bytes |
| Invoice email | one SENT row, attempt 1 |
| Paid balance | $5.00 unchanged |
| Owner profiles | one active profile; no live profile mutation required |
| Protected Docker IDs | unchanged |
| Public sites | coresome.eu, zecelaexamene.ro and zecelainfo.ro HTTP 200 |

The deployed production bundle contains the independent profile modal and
step-one checkout copy. Fiscal-gate wording remains only in the MFA-gated
private administration implementation, not in customer screens.

## Screenshots

Browser screenshots use the generated production bundle with synthetic API
state and contain no production credentials:

- [Dedicated billing profile modal - light desktop](evidence/phase7_2/screenshots/dedicated-billing-profile-modal-light-desktop.png)
- [Add credits step one with custom amount - dark desktop](evidence/phase7_2/screenshots/add-credits-step-one-dark-desktop.png)
- [Multiple billing profiles - light mobile](evidence/phase7_2/screenshots/billing-profiles-light-mobile.png)

Browser evidence is in docs/evidence/phase7_2/browser-acceptance.json.

## Tests and security results

| Classification | Area | Result |
|---|---|---|
| **IMPLEMENTED** | Independent profile modal and CRUD/default/archive | Complete |
| **IMPLEMENTED** | Separate Add credits state machine and amount preservation | Complete |
| **IMPLEMENTED** | International address/identifier validation and friendly fail-closed checkout | Complete |
| **IMPLEMENTED** | Six-category international tax-readiness matrix | Complete |
| **AUTOMATED TESTS PASSED** | Full Python suite | 417 passed, 8 local PostgreSQL skips |
| **AUTOMATED TESTS PASSED** | Isolated PostgreSQL runtime suite | 8/8, including migration 014 |
| **AUTOMATED TESTS PASSED** | Phase 7.2 regression suite | 10/10 |
| **AUTOMATED TESTS PASSED** | Existing billing and Phase 7.1 regressions | 50/50 focused |
| **AUTOMATED TESTS PASSED** | TypeScript and commercial/workspace production builds | Passed |
| **AUTOMATED TESTS PASSED** | Phase 7.2 browser acceptance | 13/13; zero payment orders from profile actions |
| **AUTOMATED TESTS PASSED** | Phase 7.1 and legacy billing browser regressions | Passed after updating legacy expectations to no default $50 selection |
| **AUTOMATED TESTS PASSED** | Dependency checks | npm audit: 0 vulnerabilities; previous pip-audit remains clean; no Python dependencies changed |
| **DEPLOYED** | Commercial release and migration 014 | Applied; protected containers and sites preserved |
| **LIVE VERIFIED** | Authenticated profile/options/quote APIs and existing transaction preservation | Passed |
| **BLOCKED - OWNER ACTION REQUIRED** | International tax-policy approvals | Exact accountant decisions listed below |
| **BLOCKED - EXTERNAL REVIEW REQUIRED** | Independent shared-kernel/NVIDIA review and broader launch gates | Unchanged and not represented as complete |

No Go files changed. Go remains unavailable in the local workspace.

## Remaining accountant decisions

1. Approve a general Romania Individual policy or explicitly keep it restricted
   and approve separate Romanian business VAT/non-VAT customer policies.
2. Approve EU individual treatment: EUR 10,000 threshold, Romanian
   VAT/Union OSS registration, destination rate, invoice currency and
   customer-location evidence.
3. Approve EU business treatment: VIES evidence, Article 44 place of supply,
   reverse-charge wording, invoice currency and periodic reporting for a
   Romanian supplier not registered for VAT.
4. Approve UAE individual treatment after confirming whether the service is a
   UAE electronic service, whether Coresome must register under UAE FTA rules,
   the VAT rate/invoice requirements and Romanian reporting.
5. Approve UAE business reverse-charge/self-accounting, valid 15-digit TRN
   evidence and invoice wording.
6. For every other non-EU country, approve a country-specific policy before
   activation. Do not apply a blanket zero VAT rate.

The second restricted owner purchase remains available; no additional real
payment was initiated by this work.
