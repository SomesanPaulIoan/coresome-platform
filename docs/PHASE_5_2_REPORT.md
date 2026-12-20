# Phase 5.2 — Commercial Readiness Report

Date: 2026-12-20

## Outcome

Phase 5.2 hardens the existing commercial payment, billing, fiscal-integration
and monitoring paths without activating real money movement. The implementation
and synthetic browser evidence are complete. Production checkout, real
invoicing and public onboarding remain disabled by the documented owner and
accountant gates.

| Area | Final Phase 5.2 classification | Evidence / remaining gate |
|---|---|---|
| Legal entity configuration | **IMPLEMENTED / LIVE READ-ONLY VERIFIED** | ZECE LA GRILE S.R.L., CIF `53193948`; separate ZECE LA INFORMATICA credentials prohibited |
| Revolut order, quote and webhook lifecycle | **IMPLEMENTED / AUTOMATED TESTS PASSED** | `commercial/revolut.py`, `commercial/billing.py`, Phase 5.2 billing tests |
| Revolut production credentials and webhook registration | **IMPLEMENTED / BLOCKED — OWNER ACTION REQUIRED** | Dedicated merchant verification and credentials; `configure_revolut_webhook.py` ready |
| BNR USD/RON exact snapshots | **IMPLEMENTED / AUTOMATED TESTS PASSED / LIVE READ-ONLY VERIFIED** | Official XML, freshness and fail-closed tests; Phase 5 recorded `4.9910 RON/USD` on 2026-12-18 |
| Credit-purchase UI | **DEPLOYED / LIVE BROWSER VERIFIED** | Signed quote, searchable Romanian county, filters, active/retained charges, refunds, light/dark desktop/mobile screenshots |
| Financial ledger and reconciliation | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Exact 1e-8 USD units, append-only triggers, concurrent idempotency, chain monitoring |
| SmartBill CORE client and invoice queue | **IMPLEMENTED / AUTOMATED TESTS PASSED / MOCK VALIDATED** | Exact decimal JSON, PDF attachment, ambiguity stop and evidence-based reconciliation |
| Production SmartBill issuance | **BLOCKED — OWNER ACTION REQUIRED** | Accountant fiscal policy and legal document approval; `fiscal_gate_approved=false` |
| Operational financial/email monitoring | **DEPLOYED / LIVE VERIFIED** | Sanitized observation report reached control DB; Rig 2 external monitor completed with zero pending alerts |
| Controlled real payment | **BLOCKED — OWNER ACTION REQUIRED** | No real charge, ledger credit or invoice initiated; `$5` proposal in `OWNER_ACTIONS.md` |
| Public registration / unrestricted onboarding | **DISABLED** | Invitation-only and account approval preserved |

## Production deployment and live verification

The controlled Phase 5.2 rollout completed on 2026-12-20:

| Component | Deployed release / state |
|---|---|
| Control plane | `phase52-0058c91-20261220`; active; health 200; no further control change required |
| Commercial API/UI | `phase5-final-ebae460-20261220`; active; health 200 |
| Rig 2 external monitor | `phase52-0058c91-20261220`; successful run; zero pending alert events |
| PostgreSQL migrations | `postgres:002_phase5_2_commercial_observations`, `postgres:005_phase5_2_payment_hardening`, `postgres:006_phase5_2_financial_monitoring` applied |
| Pre-deployment encrypted backup | `control-plane-20261220T195837Z.tar.gz.gpg`; SHA-256 `1f63b8adfeef89189a441daef59d45cedf7f7b4e4d4ac39a036d7f7c0b8a0d93`; isolated restore/live-start and Rig 4 replica verified |
| Protected containers | `zle-prod-app-1=27f3c9f251b1`, `zle-prod-caddy-1=66e392389e1f`, `zle-prod-postgres-1=d9ae6154d8f2`, `coresome-postgres=331dcc667b24`; unchanged |
| Active work before deploy | zero GPU claims and zero active customer instances |

The final commercial rollout staged the pinned production Revolut environment
and protected secret-file paths while keeping `payments.enabled=false` and
`checkout_enabled=false`. No secret file exists yet; an unsigned production
webhook POST returned HTTP 503 `WEBHOOK_NOT_CONFIGURED` and inserted zero
events. The final encrypted backup is
`control-plane-20261220T203323Z.tar.gz.gpg`, SHA-256
`2aa3cf8c0e9232c8cf570da6082417f11c5c8d7df8074e3d4f91e326230c2a28`.

Only `coresome-control-plane.service` and `coresome-commercial.service` were
restarted. Docker, Tailscale, Caddy, PostgreSQL and every `zle-prod` container
remained up with unchanged IDs. The deployed financial flags remain
`funding_mode=simulated`, `payments.enabled=false`,
`payments.checkout_enabled=false`, `invoicing.enabled=false`,
`invoicing.fiscal_gate_approved=false`, and `registration_mode=invite`.

Post-deployment live checks:

- `https://coresome.eu`, `https://zecelaexamene.ro` and
  `https://zecelainfo.ro` returned HTTP 200 with valid TLS;
- public SSH `coresome.eu:2222` returned the same pinned Ed25519 fingerprint
  on IPv4 and IPv6;
- 4/4 host agents, GPU monitor timers and CDI refresh paths remained active;
- all 20 independent mining container IDs matched the pre-deployment capture
  and all 20 containers still exposed exactly one matching GPU UUID;
- the commercial email identities remained healthy (`billing`, `noreply`,
  `support`, `contact` authenticated; `support` and `contact` IMAP ready);
- the first sanitized commercial observation report reached
  `alert_commercial_observations` on the control database;
- the production browser smoke passed 17 checks with zero unexpected browser
  errors and preserved the closed checkout and MFA-gated financial admin;
- no payment order, real ledger entry or invoice record exists.

Evidence:
`docs/evidence/phase5_2/deployment-verification.json` and
`docs/evidence/phase5_2/production-browser.json`.

## Revolut Merchant integration

The integration is pinned to the official Merchant API version `2025-12-04`.
The current official OpenAPI contract was inspected for hosted order creation,
pending-order expiration, refunds, disputes and webhook registration.

Implemented controls:

- **Immutable signed quotes:** quote tokens contain the exact user, normalized
  billing-profile fingerprint, credit amount, currency, tax policy, BNR rate
  and expiry. They are HMAC-signed using a key derived from the service-only
  Revolut secret. The local payment order stores only the token hash, billing
  snapshot and immutable quote fields. Reusing a token cannot create a second
  order.
- **Quote changes fail closed:** changed amount, profile, account or expiry
  returns a quote-specific conflict. The browser sends the customer back to
  review instead of silently accepting a different amount.
- **Provider expiration:** the order request sends ISO duration
  `expire_pending_after` bounded by the accepted quote. Local reconciliation
  cancels expired pending orders and then confirms provider state.
- **Parallel order creation:** a time-bounded PostgreSQL/SQLite row claim
  prevents concurrent local workers from creating two provider orders. A
  network timeout retries by exact provider reference lookup before another
  create request.
- **Authoritative confirmation:** browser return only requests reconciliation.
  Credit is appended after server-side order lookup verifies provider ID,
  amount, currency, type and merchant reference, with no outstanding amount.
- **Webhook verification:** signature is computed over the actual raw body,
  exact request timestamp and `v1` prefix; a five-minute window rejects stale
  timestamps. Unique event fingerprints suppress duplicate financial effects.
- **Order association:** a signed event whose provider order ID and merchant
  reference resolve to different local orders is rejected before credit.
- **Refunds:** a local cumulative cap prevents refunds exceeding the payment;
  provider response must be a refund for the exact order/amount/currency.
  Credits are debited only after authoritative completion. Repeated idempotency
  keys produce no duplicate debit.
- **Disputes:** provider disputes are recorded by provider ID; lost disputes
  produce one proportional USD debit and won disputes one reversal.
- **Webhook registration:** `scripts/phase5/configure_revolut_webhook.py`
  registers or rotates only the exact `coresome.eu` URL, installs the signing
  secret atomically as `0600`, never prints it, never deletes educational
  webhooks and never changes activation flags.

Production legal-entity verification, credential installation and a controlled
real payment remain owner actions. No real payment or invoice was executed.

## Customer purchase and billing experience

The existing design language is preserved. The Add Credits flow now carries the
accepted quote token through payment-order creation, so the final provider
amount cannot differ from the reviewed quote without a fresh review.

Customer and administration changes:

- searchable Romanian county input with the complete county list;
- explicit country, individual/business and applicable tax/VAT information;
- RON checkout display with USD credits, BNR rate, publication date, tax and
  final amount visible before leaving Coresome;
- international USD checkout display;
- Terms and Privacy acceptance remain unchecked and tied to exact versions;
- billing history search, record/status filter and UTC date range selection;
- active GPU/storage charge view and retained-storage explanation;
- refund and dispute history;
- duplicate “GPU compute” spending row removed;
- exact monetary values kept distinct from simulated test credit;
- private financial administration adds an explicit reconciliation form for
  ambiguous SmartBill invoices requiring exact number and evidence;
- private financial pages retain the MFA gate.

Synthetic browser evidence:

- `docs/evidence/phase5_2/billing-browser.json` — 18 checks passed with zero
  browser errors;
- `screenshots/phase5_2/` — 12 desktop/mobile, light/dark wallet, checkout and
  administration screenshots;
- all displayed account, order and invoice data is explicitly synthetic.

## USD/RON and BNR rules

The official `https://curs.bnr.ro/nbrfxrates.xml` feed remains the only source.
The service validates HTTPS, a bounded response, XML without entities, the USD
rate range, publication date and freshness. A verified cached publication may
cover weekends/public holidays, but stale or invalid data disables new RON
quotes. The code never substitutes an estimated rate and never calculates money
with binary floating point.

An accepted quote fixes the exact rate and RON total. A later BNR update does
not change that payment order. The customer receives the exact USD service
credit stored on the order after authoritative payment verification.

## Financial ledger and lifecycle audit

The implementation retains the separate simulated and real-credit accounts.
The real ledger is append-only and stores exact integer 1e-8 USD units.

Verified properties:

- unique payment-order idempotency key prevents duplicate purchase credit;
- unique usage-snapshot idempotency and a materialized usage meter prevent
  duplicate GPU/storage debit;
- PostgreSQL financial writer transactions serialize through the existing
  database-scoped advisory transaction lock; SQLite uses `BEGIN IMMEDIATE`;
- refunds and chargebacks append separate debit entries and a won dispute can
  reverse exactly once;
- administrative adjustments require an authenticated MFA administrator,
  bounded amount, reason, idempotency key and audit event;
- the operational reconciler checks completed-order credit presence, negative
  wallets and every ledger `balance_after_units` chain;
- running instances use the existing qualified GPU/CPU/RAM package and included
  storage policy; stopped instances release GPU billing and charge the complete
  retained SSD; terminated instances remove claims/access and stop billing;
- low-balance and exhausted-balance notices remain durable and deduplicated.

The owner-approved rates remain unchanged: RTX 4080 `$0.18/h`, RTX 4080 SUPER
`$0.20/h`, RTX 5080 `$0.27/h`, RTX 4090 `$0.35/h`, additional SSD `$0.03/GiB`
per 720-hour month.

## SmartBill CORE integration

The SmartBill implementation uses only ZECE LA GRILE S.R.L., CIF `53193948`,
and series `CORE`.

Implemented improvements:

- money and tax percentages are sent to SmartBill as exact JSON decimals rather
  than binary floats;
- the response maps `series` and `documentId`, and retrieves PDFs from the
  documented PDF endpoint/public document view;
- invoice creation remains in the same database transaction as the verified
  credit ledger append, with a unique payment-order invoice key;
- timeouts, 5xx, malformed success and missing invoice numbers become
  `AMBIGUOUS`, never automatic retry;
- a manual resolution path checks SmartBill payment status for the exact CORE
  number, verifies the total against the immutable local payment and validates
  the PDF before associating it;
- issued invoice email uses `billing@coresome.eu` and attaches the verified PDF;
- download remains owner-scoped and returns `nosniff`/`no-store` safe headers;
- the documented `POST /invoice/reverse` wrapper exists for approved full
  storno; partial-refund correction method remains an accountant policy gate;
- retry and reconciliation actions are private, audited and unavailable to
  non-MFA administrators.

Live issuance remains disabled until the accountant approves the fiscal policy
and the owner records the SmartBill activation gate.

## Billing email and low-balance behavior

The five Purelymail identities and protected credential split remain:

- `billing@coresome.eu` — purchases, invoices with PDF attachment, refunds,
  payment failures and chargebacks;
- `noreply@coresome.eu` — low balance, exhausted balance and account/security
  events;
- `support@` and `contact@` — threaded support/contact workflows;
- `alerts@coresome.eu` on Rig 2 — external operational alerts sent only to
  `paul.somesan02@gmail.com`.

Financial notifications have unique deduplication keys. Credentials, tokens and
billing secrets are never rendered into templates or logs. The operational
monitor detects SMTP identity errors, IMAP failures and queue age/depth.

## Operational monitoring added

The commercial background worker publishes sanitized observations through the
narrow commercial token to the controller. Rig 2 consumes them through the
existing alert lifecycle and emails `alerts@coresome.eu`:

- webhook processing failures;
- reconciliation discrepancies;
- repeated duplicate event delivery;
- SmartBill failures and ambiguous invoices;
- append-only ledger/order inconsistencies;
- SMTP/IMAP failures and email backlog;
- repeated administrator MFA failures and unauthorized SSH/workspace access;
- commercial PostgreSQL connection pressure.

Existing monitoring continues for host/GPU health, temperature, unexpected
mining/process/claim state, backup freshness/integrity, TLS expiration,
protected-site availability, controller/database and public SSH host key.

## Controlled validation required after activation approval

Automated tests use isolated SQLite databases and mock Revolut/SmartBill/BNR
clients. They cover RON and USD quotes, immutable quote tampering, BNR failure,
webhook signatures, duplicate/delayed callbacks, incorrect amount/currency/
order, parallel provider creation, partial-refund limits, disputes, invoice
ambiguity, email attachment, PostgreSQL-adapter-compatible schema and
monitoring. They do not move money or create a real fiscal document.

The owner-approved real payment remains outstanding. Until it is completed and
reconciled, the launch gate stays closed.
