# Phase 9 Commercial Activation Report

Date: 2026-12-24 UTC  
Release commit: `d773902`  
Production release: `/opt/coresome-commercial/releases/phase9-d773902-20261224`  
Public documentation: [https://coresome.eu/docs](https://coresome.eu/docs)

## Outcome

The restricted commercial payment system is active for the Romanian customer categories approved by the owner. The release also enables automatic SmartBill collection recording, adds durable usage-aware fiscal threshold monitoring, records CORE-0001's collection without modifying the financial history, and exposes an audited manual e-Factura evidence workflow.

The production checkout allowlist remains enforced with one owner-approved account. Public registration and unrestricted online onboarding remain closed. No new real payment, refund, invoice or credit was created during Phase 9.

## Payment categories and currency

| Category | Status | Payment / invoice currency | Tax treatment recorded |
| --- | --- | --- | --- |
| Romanian Individual | **ACTIVE / LIVE VERIFIED** | RON / RON | Supplier not registered for standard Romanian VAT; no VAT charged; no reverse charge |
| Romanian Business — customer not VAT registered | **ACTIVE / LIVE VERIFIED** | RON / RON | Same non-VAT supplier treatment; customer business/CUI fields retained |
| Romanian Business — customer VAT registered | **ACTIVE / LIVE VERIFIED** | RON / RON | Same non-VAT supplier treatment; customer VAT ID retained; no domestic reverse charge |
| EU Individual | **BLOCKED — OWNER/ACCOUNTANT** | USD policy set; invoice USD once approved | Not activated |
| EU Business | **BLOCKED — OWNER/ACCOUNTANT** | USD policy set; invoice USD once approved | VAT and non-VAT classifications require separate decisions |
| Non-EU Individual | **BLOCKED — OWNER/ACCOUNTANT** | USD policy set; invoice USD once approved | Country-specific registration/tax decision required |
| Non-EU Business | **BLOCKED — OWNER/ACCOUNTANT** | USD policy set; invoice USD once approved | Country-specific VAT/TRN and reverse-charge decision required |

The owner-approved currency policy is implemented and unchanged:

- Romanian profiles pay and invoice in RON with an immutable official BNR USD/RON snapshot.
- International profiles pay and invoice directly in USD with no USD/RON checkout conversion when their tax category is approved.
- All wallet balances, GPU prices, storage prices and promotional credits remain USD-denominated.

Currency does not activate a tax category. The existing MFA-protected policy administration remains the only path for approving another country/customer/VAT context, and each policy is independent. The UAE restriction is therefore not a global international switch: an approved country/category can be activated without changing other countries.

## Verified provider readiness

### Revolut

A fresh production USD probe was created and immediately cancelled:

- provider: Revolut Merchant API, production;
- currency and amount: USD 1.00 pending probe;
- initial state: `pending`;
- final state: `cancelled`;
- real charge created: **no**;
- dedicated Coresome webhook registered: **yes**;
- webhook events subscribed: **13**;
- signed `ORDER_CANCELLED` webhook arrived and was stored as `IGNORED` because it belonged to the cancelled non-payment probe; no credit or payment order was created.

Evidence: `docs/evidence/phase9/provider-readiness.json` and `docs/evidence/phase9/webhook-probe.json`.

### SmartBill

- Existing production credentials and company identity verified for **ZECE LA GRILE S.R.L., CIF 53193948**, series **CORE**.
- Official SmartBill OpenAPI document (`sha256:b5354e3ba54da83184da13c9751fae3de5268483a6225d4f20bfe38b4965d5a4`) lists `USD` in the accepted invoice-currency schema.
- Production adapter builds USD invoices with top-level USD, exact line currency, tax treatment and an official BNR reporting conversion where SmartBill requires a RON reporting equivalent.
- No live USD invoice was issued because no USD customer tax category is approved and no USD purchase was authorized. The first authorized USD purchase will provide the provider document verification.
- The official OpenAPI document exposes no e-Factura submission endpoint.

Evidence: `docs/evidence/phase9/provider-readiness.json`.

## Financial reconciliation — CORE-0001

| Field | Reconciled production value |
| --- | --- |
| Revolut/local payment status | `COMPLETED` |
| Purchased credit | `$5.00` USD (`500,000,000` ledger units) |
| Actual payment | `RON 25.04` |
| BNR USD/RON snapshot | `5.0073` |
| Invoice | `CORE-0001`, `ISSUED`, RON 25.04, tax RON 0.00 |
| SmartBill provider payment after collection | `paid=true`, paid 2504 minor, unpaid 0 |
| Collection rows | exactly 1 — `RECORDED`, `CARD:CORE-0001`, RON 2504 |
| Original PDF | `AVAILABLE`, 39,971 bytes, `%PDF-` verified |
| Invoice email outbox | exactly 1 `SENT`; billing identity and reply-to preserved |
| Payment orders / purchase-credit rows / invoice rows | 1 / 1 / 1 |
| Duplicate credits / invoices / collections | 0 / 0 / 0 |
| e-Factura status | `REVIEW_REQUIRED`; no submission or acceptance claimed |

The collection processor read the existing CORE-0001 payment status before posting, posted the existing invoice as a Card collection, and verified the exact paid amount afterward. It did not create a new invoice, alter the original payment or change the credit ledger.

The e-Factura record explicitly states that SmartBill V1 has no submission endpoint and that no SPV/manual evidence has been recorded. This is an unresolved owner/accountant action, not a claimed completion.

Evidence:

- `docs/evidence/phase9/activation.json`
- `docs/evidence/phase9/core-0001-reconciliation.json`
- `docs/evidence/phase9/core-0001-provider-status-after-collection.json`

## Fiscal threshold monitoring

A durable monitor now evaluates completed Coresome checkout subtotals for the current Bucharest calendar year. It persists state and notification history in PostgreSQL, converts USD values with official BNR USD/RON and EUR/RON rates when required, and queues one private billing email for the highest newly crossed band. Worker restarts and repeated ticks do not resend the same band.

Configured policies:

- **EU cross-border B2C services threshold:** enabled at EUR 10,000 with 70/85/95/100% warning bands and the documented VAT/Union OSS resolution requirement. Current sales: zero, so no alert is due.
- **Romanian small-business platform turnover:** present but disabled until the accountant records the exact current RON threshold, whether other ZECE LA GRILE S.R.L. revenue counts and the reporting scope. The product does not hardcode an unconfirmed amount.

Administrators can update threshold amount, currency, warning bands, enabled state and evidence through the MFA-protected Financial administration. Each update creates audit records and resets only the affected threshold's notification high-water mark when the amount/currency changes.

## Production verification

| Check | Result |
| --- | --- |
| Commercial service | active |
| Release | `/opt/coresome-commercial/releases/phase9-d773902-20261224` |
| Migration | `postgres:017_phase9_commercial_activation` applied |
| Real funding mode | real-only; no simulated funding |
| Checkout | enabled with allowlist restriction; one allowed account |
| Approved checkout contexts | exactly the three Romanian contexts |
| Automatic collection recording | enabled and verified on CORE-0001 |
| Fleet | **4/4 hosts**, **20/20 GPUs**, all 20 in `MINING` |
| GPU claims / active instances | 0 / 0 |
| Protected Docker IDs | `27f3c9f251b1`, `331dcc667b24`, `66e392389e1f`, `d9ae6154d8f2`, unchanged |
| `coresome.eu`, `/docs`, sitemap, public status API | HTTP 200 |
| `zecelaexamene.ro`, `zecelainfo.ro` | HTTP 200 |
| Selected production frontend asset | `/assets/index-7PVcJ0Kv.js`, matches local release SHA-256 |

Evidence: `docs/evidence/phase9/production-state.json` and `docs/evidence/phase9/deployment.json`.

## Backup, restore and rollback

Before applying migration 017, a supplemental encrypted all-service backup was created outside Git and the VPS:

- file: `coresome-all-services-20261224T091507Z.tar.gz.gpg`;
- size: 2,935,617 bytes;
- SHA-256: `2c96ecf9bc0820979f468875cbab8274de23b6902b5f41b6f012c93248de4ad3`;
- encryption key never entered Git or the VPS;
- decryption, PostgreSQL 17 restore, financial checks and isolated controller live-start passed;
- restored state: 4 hosts, 20 GPUs, zero claims, 38 commercial users, 357 gateway grants, one payment order, one invoice and the unchanged archived simulated-funding audit of `$1,682.41655777`.

The existing Rig 2 daily offsite backup remains unchanged. The supplemental key is outside Git and the VPS and should be escrowed with the owner before long-term retention of this additional archive.

Evidence: `docs/evidence/phase9/backup-verification.json`.

## Test results

| Suite | Result |
| --- | --- |
| Python backend suite | **430 tests passed**, 9 optional PostgreSQL tests skipped in the base run |
| PostgreSQL runtime suite | **9/9 passed** in a disposable PostgreSQL 17 container, including migration 017 and PostgreSQL fiscal-threshold operations |
| Documentation validation | **38 articles, 282 headed sections, 38 search records, 54 sitemap URLs, 57 code examples** |
| TypeScript and production builds | commercial and workspace builds passed |
| `npm audit --omit=dev` | 0 vulnerabilities (10 production dependencies); no runtime dependency versions changed |
| Phase 9 admin browser suite | 5/5 checks, 2 screenshots, zero browser errors |
| Phase 7.1 billing/notification browser suite | 7/7 checks |
| Phase 7.3/7.2 billing profile browser suite | 23/23 checks |
| Phase 8 documentation browser suite | 15/15 checks |
| Simulated-funding removal browser suite | 6/6 checks; production bundle scan clean |

The workstation browser runner could not complete a fresh live Playwright session after deployment because local DNS timed out. The deployed asset and routes were independently verified from the production VPS; the local production-build browser suites above passed. No failed or unexecuted live browser check is reported as passed.

## Documentation updated

The existing Phase 8 portal/design was preserved. Updated customer documentation:

- [Billing and payments](https://coresome.eu/docs/billing-payments) — approved Romanian categories, currency/account eligibility, post-payment invoice/collection/PDF/email behavior.
- [Invoices and billing profiles](https://coresome.eu/docs/invoices) — international category availability, separate payment collection and e-invoicing submission status, original PDF delivery.
- [Credits and hourly pricing](https://coresome.eu/docs/credits-and-pricing) — currency policy is conditional on an approved billing category.
- [Quickstart](https://coresome.eu/docs/quickstart) and [Billing troubleshooting](https://coresome.eu/docs/billing-troubleshooting) — direct USD wording corrected to avoid advertising unsupported categories.

The live production JavaScript asset contains the updated billing/currency wording and the private fiscal-threshold controls; local and remote asset SHA-256 match. Evidence: `docs/evidence/phase9/live-docs-check.json`.

Internal documentation updated with [PHASE_9_OPERATIONS_RUNBOOK.md](PHASE_9_OPERATIONS_RUNBOOK.md), including collection, threshold, e-Factura, deployment and rollback procedures.

## Remaining international fiscal requirements

The following approvals are the only remaining blockers to international checkout. They must be recorded with concrete evidence through the existing MFA-protected policy administration; no blanket zero-VAT rule is valid.

1. **EU Individual:** confirm the seller's Romanian small-business treatment for cross-border digital services, Union OSS/VAT registration status, current EUR 10,000 threshold position, destination rates, customer-location evidence, invoice wording and return/reporting owner.
2. **EU Business, VAT registered:** confirm Article 44 place of supply, the supplier VAT registration requirement, VIES evidence, reverse-charge wording, customer VAT ID rules, Romanian reporting and EC Sales List obligations.
3. **EU Business, non-VAT registered:** confirm the lawful customer classification and whether to apply an approved destination treatment or keep the category restricted.
4. **Non-EU Individual:** approve each country's digital-service/local tax treatment and mandatory registration. For the UAE, confirm whether the service is in scope, whether FTA registration is mandatory, the rate (the proposal is 5% only after the legal test), Arabic/English invoice fields, currency presentation and return/payment owner.
5. **Non-EU Business, VAT registered:** confirm each country's local VAT/TRN evidence, reverse-charge applicability, invoice wording and reporting obligation.
6. **Non-EU Business, non-VAT registered:** confirm the applicable consumer/destination treatment or evidence that the category is outside local scope; never assume reverse charge from a missing identifier.

For the Romanian threshold alert itself, the accountant must also provide the exact current statutory RON threshold and whether other ZECE LA GRILE S.R.L. revenue counts toward it. The Coresome platform monitor is ready to be enabled as soon as that amount and scope are recorded.

## e-Factura — outstanding action

The official SmartBill V1 OpenAPI specification exposes no e-Factura submission endpoint. CORE-0001 is therefore recorded as `REVIEW_REQUIRED` with an explicit note; no submission or acceptance is claimed. The owner/accountant must:

1. confirm whether CORE-0001 or future Coresome invoices require Romanian e-Factura/SPV submission;
2. manually complete submission through the approved SmartBill/ANAF process if required;
3. record the actual reference and result in the MFA-protected invoice administration.

Recording payment collection does not satisfy this action, and the invoice email/PDF is not evidence of e-Factura acceptance.

## Final classification

| Area | Classification |
| --- | --- |
| Romanian individual and business checkout | **IMPLEMENTED / AUTOMATED TESTS PASSED / LIVE VERIFIED / DEPLOYED** |
| CORE-0001 collection reconciliation | **LIVE VERIFIED / DEPLOYED** |
| Revolut production USD readiness | **LIVE VERIFIED — pending probe cancelled, signed webhook verified, no charge** |
| SmartBill USD invoice support | **IMPLEMENTED / OFFICIAL-PROVIDER-SCHEMA VERIFIED**; live USD invoice awaits authorized USD purchase |
| Fiscal threshold monitor | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED**; EU policy active, Romanian policy awaits exact accountant amount/scope |
| e-Factura manual status tracking | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED**; CORE-0001 status is `REVIEW_REQUIRED` |
| International tax categories | **BLOCKED — OWNER/ACCOUNTANT APPROVAL REQUIRED** |
| Public registration and unrestricted onboarding | **BLOCKED — REMAINING SECURITY/ONBOARDING GATES** |
| Independent security review | **BLOCKED — EXTERNAL REVIEW REQUIRED** |

## What the owner can purchase now

The only account currently allowed to create a real checkout is the configured owner-approved test account. That account can manually purchase service credits using a Romanian individual or Romanian business billing profile, paying in RON through Revolut Hosted Checkout and receiving a RON SmartBill CORE invoice.

The next manual acceptance purchase can be the authorized **$10.00 USD service-credit purchase** using either approved Romanian profile type. The checkout review must be checked before payment; its RON amount and BNR snapshot are authoritative. No international USD purchase can be completed until the exact fiscal category is approved and activated. Do not use the $1 USD provider probe as a customer purchase; it was cancelled and created no charge or credit.
