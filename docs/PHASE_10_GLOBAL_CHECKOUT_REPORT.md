# Phase 10 Global Checkout Activation Report

Date: 2026-12-24 UTC

Release: `phase10-a963197-20261224`

Commit: `a963197`

## Outcome

The account-only production checkout allowlist is removed. Checkout is now
available to every authenticated, approved Coresome account when the selected
billing profile has an active policy for its exact country, customer type and
VAT classification. This is a policy- and registration-based boundary rather
than a hidden user-ID gate.

The release preserves the existing Revolut webhook, SmartBill `CORE`
invoicing, automatic collection registration, original PDF retrieval and
mailing, exactly-once paid-credit ledger, promotional-credit separation and all
existing customer financial records.

The owner authorized all six customer groups and the final RON/USD currency
policy. The authorization does not supply missing statutory registration or
turnover facts, so the release activates every category established by the
verified company facts and leaves the genuinely dependent categories narrowly
blocked before order creation. No tax registration, VIES result, turnover
threshold or accountant conclusion was invented.

## Production deployment

- Previous release: `phase9-d773902-20261224`
- Deployed release: `/opt/coresome-commercial/releases/phase10-a963197-20261224`
- Migration applied: `postgres:018_phase10_global_checkout`
- Restarted service: `coresome-commercial.service` only
- Checkout allowlist fields in runtime configuration: **absent**
- Active checkout scope: `all_approved_accounts`
- Commercial terms and privacy version: `commercial-2026-12-24`
- Frontend asset: `/assets/index-CSnqgNn8.js`
- Protected container IDs before and after:
  `27f3c9f251b1`, `331dcc667b24`, `66e392389e1f`, `d9ae6154d8f2`

The deployment changed only the isolated commercial service. PostgreSQL,
smartbill, Purelymail, Rig agents, mining units, CDI, Caddy and the protected
websites were not restarted or reconfigured.

Evidence: [deployment.json](evidence/phase10/deployment.json) and
[production-state.json](evidence/phase10/production-state.json).

## Exact category status

| Category | Status | Payment / invoice | What governs availability |
| --- | --- | --- | --- |
| Romanian Individual | **IMPLEMENTED / AUTOMATED TESTS PASSED / LIVE VERIFIED / DEPLOYED** | RON / RON through immutable official BNR USD/RON snapshot | Active general non-VAT supplier policy |
| Romanian Business — VAT registered | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED / READY FOR MANUAL TESTING** | RON / RON | Active policy; supplier charges no VAT and no domestic reverse charge is applied |
| Romanian Business — not VAT registered | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED / READY FOR MANUAL TESTING** | RON / RON | Active policy; supplier charges no VAT |
| EU Individual | **BLOCKED — OWNER FACT REQUIRED** | USD / USD | Company-wide current- and prior-year cross-border B2C TBE turnover and the resulting Romanian VAT/Union OSS position |
| EU Business | **BLOCKED — MANDATORY SELLER REGISTRATION REQUIRED** | USD / USD | Intra-EU services VAT registration evidence; customer VAT ID is verified live through VIES once a policy is active |
| Non-EU Individual | **BLOCKED — COUNTRY-SPECIFIC SELLER ELIGIBILITY REQUIRED** | USD / USD | Destination scope and foreign VAT/GST registration. UAE consumer sales require resolution of the FTA registration prerequisite if the service is in scope |
| Non-EU Business | **BLOCKED — COUNTRY-SPECIFIC ELIGIBILITY REQUIRED** | USD / USD | Destination treatment, customer Tax/VAT identifier verification and whether customer self-accounting removes seller registration |

The production database contains exactly three active checkout contexts, all
Romanian. No international policy is represented as active. USD is preserved
as the wallet denomination and as direct payment/invoice currency for eligible
international policies.

## Why the international categories remain isolated

### EU Individual

The EUR 10,000 simplification applies only when the supplier's aggregated
cross-border B2C supplies of electronic services remain within the threshold
in current and preceding calendar years. Coresome's billing database records
no completed international orders, but it cannot establish the legal entity's
company-wide turnover outside Coresome. Above the threshold, destination VAT
or Union OSS rules apply. Activating a zero-VAT policy from platform data alone
would invent a legal fact.

Official references:

- [European Commission online sellers guidance](https://taxation-customs.ec.europa.eu/online-sellers_en)
- [European Commission VAT e-commerce explanatory notes](https://taxation-customs.ec.europa.eu/system/files/2020-12/vatecommerceexplanatory_28102020_en.pdf)

### EU Business

The customer place-of-supply and reverse-charge rule is implemented, and an EU
business policy can require live VIES verification at both quote and order
creation. Activation still needs evidence that ZECE LA GRILE S.R.L. holds the
applicable Romanian VAT registration code required for intra-EU services. The
verified company fact supplied by the owner is non-VAT registration; no
alternate intra-EU services code was supplied.

ANAF guidance states that the supplier and beneficiary of intra-Community
services must hold the applicable VAT registration code:
[ANAF place-of-supply guidance](https://static.anaf.ro/static/10/Brasov/Brasov/tax_TVA.pdf).

### Non-EU Individual and Business

Outside the EU VAT area, each destination can impose its own digital-service
registration, tax rate, identifier, invoice and return rules. UAE FTA guidance
uses use-and-enjoyment sourcing and requires foreign suppliers to register
when they make UAE supplies in scope and no other person accounts for the VAT.
No UAE or other foreign seller registration was supplied, and the customer
service scope cannot be established from a USD price or Romanian VAT status.

Official references:

- [UAE FTA VAT registration guidance](https://tax.gov.ae/en/taxes/Vat/vat.topics/registration.for.vat.aspx)
- [VAT Directive, Articles 44, 58 and 59](https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:02006L0112-20250101)

## Implemented controls

### Policy-based checkout

- Removed `checkout_restrict_to_allowlist` and `checkout_allowed_user_ids`
  defaults, validation, quote/order gates and runtime configuration.
- Legacy allowlist fields are explicitly stripped if encountered in an old
  configuration file, so they cannot silently reactivate.
- Account identity and approval remain enforced by authentication and customer
  control. Checkout availability is decided by the exact billing category.
- The owner trial policy is `RETIRED`; the three audited general Romanian
  policies replace it in fresh and production databases.

### International VIES enforcement

- Added official VIES SOAP verification in `commercial/vies.py`.
- Only the validity result and request metadata are retained; member-state name
  and address are discarded and never logged.
- `tax_policies.vies_required` can be enabled only for VAT-registered EU
  business reverse-charge policies.
- VIES is rechecked at quote creation and again before a quote becomes a
  payment order.
- Invalid numbers return `VAT_ID_NOT_VALID`; VIES outages return retryable
  `VAT_VALIDATION_UNAVAILABLE`; neither creates an order.

### Automatic financial completion

The existing verified payment path remains the only funding path:

1. server-generated immutable quote and idempotency key;
2. Revolut Hosted Checkout;
3. signed webhook and provider verification;
4. exact currency and minor-unit amount validation;
5. one paid-credit ledger effect;
6. one SmartBill `CORE` invoice;
7. read-first collection registration;
8. original PDF retrieval and durable cache;
9. billing email with the original PDF attached; and
10. authenticated customer download and reconciliation.

## Financial and infrastructure verification

The live financial baseline is unchanged:

| Item | Production value |
| --- | --- |
| Payment orders | 1 |
| Purchased credit | `$5.00` (`500000000` units) |
| Invoices | 1 (`CORE-0001`) |
| SmartBill collections | 1 |
| Revolut webhook events retained | 7 |
| Promotional ledger entries | 0 |

The production webhook is registered at the dedicated Coresome URL with all 13
required order, payment and dispute events; the signing-secret file is present
and the read-only verification made no mutation. A live invalid-signature
request returned HTTP `401`.

The fleet remains 4/4 hosts online and 20/20 GPUs accounted for; all 20 are in
`MINING`, with zero active claims and zero active instances. Public Coresome,
documentation and the two protected websites return HTTP `200`.

## Backup and rollback

A fresh encrypted all-service backup passed checksum, archive, PostgreSQL
restore and controller-start verification before deployment:

- SHA-256: `8fad1c46437e64ea9bedfb58b68241f45a920dbdf93165d8329953227c19c159`
- size: `2,938,903` bytes
- services: control, commercial and gateway
- verification: PostgreSQL restore `ok`, restored 4 hosts / 20 GPUs / 38 users,
  two verified offsite replicas
- encryption key: outside Git and the VPS

The deployment script automatically switches the immutable release symlink
back to Phase 9 and atomically restores the prior configuration if the health,
financial, container or fleet checks fail. It does not down-migrate or delete
audit data.

Evidence: [backup-verification.json](evidence/phase10/backup-verification.json)
and [PHASE_10_OPERATIONS_RUNBOOK.md](PHASE_10_OPERATIONS_RUNBOOK.md).

## Automated and live validation

| Suite | Result |
| --- | --- |
| Python backend suite | **438 passed**, 9 optional PostgreSQL tests skipped in the base run |
| Isolated PostgreSQL 17 suite | **9/9 passed**, including migration 018 |
| VIES and isolated six-category payment sandbox | **6/6 passed** |
| Release configuration/rollback tests | **2/2 passed** |
| Documentation validation | **38 articles, 282 sections, 38 search records, 54 sitemap URLs, 57 examples** |
| TypeScript and production builds | Passed for commercial and workspace bundles |
| `npm audit --omit=dev` | **0 vulnerabilities** |
| Phase 7.1 billing/notification browser suite | **7/7 checks passed** |
| Phase 7.2/7.3 billing profile and checkout browser suite | **23/23 checks passed** |
| Phase 9 administrator browser suite | **6/6 checks passed** |
| Phase 10 commercial public browser suite | **6/6 checks passed** |
| Live public browser suite | **8/8 checks passed** |
| Live documentation browser suite | **10/10 checks passed**, all 38 routes |

The isolated sandbox activates all six category shapes only inside disposable
test databases and uses fake Revolut, SmartBill, PDF and SMTP providers. It
does not create simulated production balances or production test funding.

## Screenshots and evidence

- [Commercial terms — light desktop](evidence/phase10/screenshots/terms-commercial-light-desktop.png)
- [Payment and credit policy — dark desktop](evidence/phase10/screenshots/payment-policy-dark-desktop.png)
- [Billing documentation — dark mobile](evidence/phase10/screenshots/billing-docs-dark-mobile.png)
- [Administrator policy controls — light desktop](evidence/phase9/screenshots/admin-commercial-activation-light-desktop.png)
- [Administrator policy controls — dark desktop](evidence/phase9/screenshots/admin-commercial-activation-dark-desktop.png)
- [Public browser evidence](evidence/phase6/public-browser.json)
- [Documentation live evidence](evidence/phase8/live-acceptance.json)
- [Phase 10 browser evidence](evidence/phase10/browser-acceptance.json)

## Remaining factual and legal actions

These are the only inputs required to unlock the blocked international groups.
They do not require another approval of the company identity or currency
policy.

1. **EU Individual:** record the legal entity's company-wide current- and
   prior-year cross-border B2C TBE turnover and resulting VAT/Union OSS
   position. If both years are below EUR 10,000 and no registration is needed,
   the verified domestic small-business treatment can be recorded per EU
   country with the threshold monitor retained. If the threshold is exceeded
   or expected to be exceeded, provide the destination VAT/OSS registration and
   per-country rates before activation.
2. **EU Business:** provide the Romanian intra-EU services VAT registration
   evidence required by ANAF. Then activate the eligible EU country policies
   with `vies_required=true`; customer VIES validity is checked live.
3. **EU Business without VAT registration:** do not apply reverse charge. A
   separate destination/consumer treatment is required; the same turnover facts
   and B2C rules apply.
4. **UAE Individual:** determine whether Coresome's GPU service is in scope for
   UAE VAT and, if so, complete the foreign-provider FTA registration before a
   policy is activated.
5. **Other non-EU countries:** record destination scope, seller registration,
   rate, invoice fields, customer identifier and return owner before each
   country is enabled.
6. **UAE Business:** establish whether the VAT-registered recipient is
   responsible for UAE VAT under reverse charge, how the 15-digit TRN is
   verified, and whether that removes the foreign-supplier registration
   requirement.
7. **e-Factura:** `CORE-0001` and its `REVIEW_REQUIRED` status were not changed.
   Record the accountant/owner applicability decision and actual manual SPV
   evidence if submission is required. PDF delivery is not e-Factura evidence.

Public registration remains invitation-only and multi-tenant security launch
gates remain under their existing controls. This release does not manufacture
legal eligibility or represent internal testing as an independent audit.

## Manual testing status

The owner can test Romanian Individual and both Romanian Business VAT
classifications in production now. Each profile uses RON payment and invoice,
the official BNR conversion and the existing SmartBill/Revolut automation.
No USD category is active yet because the exact missing seller registration or
destination eligibility facts above have not been supplied. No real payment,
refund, credit, invoice or collection was initiated during this release.
