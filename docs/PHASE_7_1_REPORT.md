# Coresome.eu Phase 7.1 - Production Billing, Invoice Delivery and Smart Notifications

Date: 2026-12-23  
Commit: 8f3151c081c4840e3d5cbd4591cde92c74c6d00a  
Release: phase7_1-8f3151c-20261223

## Outcome

The existing real purchase was repaired without creating another payment,
credit, invoice, collection, refund or dispute. CORE-0001 is now cached from
the original SmartBill provider record, downloadable from the authenticated
customer endpoint as CORE-0001.pdf, and was emailed once as an original PDF
attachment through Purelymail. The erroneous idle low-balance path is removed.
The owner's $5.00 balance remains $5.00 with no active spending and no
low-balance warning.

The production commercial release was deployed incrementally. Only
coresome-commercial.service was restarted. The PostgreSQL migration was
additive. All four protected Docker container IDs remained unchanged, and
coresome.eu, zecelaexamene.ro and zecelainfo.ro remained HTTP 200.

## Exact root causes

1. **SmartBill PDF retrieval used the wrong HTTP content negotiation.**
   The adapter sent Accept: application/pdf. SmartBill's documented
   /invoice/pdf operation returns application/octet-stream; the provider
   rejected the PDF request with HTTP 406. Live probes also confirmed that the
   leading-zero invoice number 0001 must be retained exactly and that the
   configured CIF 53193948 and credentials were correct. There was no durable
   PDF cache or independent PDF retry state, so every failure appeared as
   "Invoice PDF is not available."

2. **Invoice email depended on the failing PDF path and used the retired
   notification queue.**
   The initial INVOICE_ISSUED billing notification retried three times, failed
   at PDF download, and never reached SMTP. The Purelymail billing identity
   itself was authenticated and healthy.

3. **Low-balance warnings were based only on a static amount threshold.**
   Wallet reads inserted LOW_BALANCE whenever available credit was at or below
   $5.00; the background enforcement path repeated the check without requiring
   ongoing hourly spending. The customer boolean and its header dot followed
   the same static rule. A $5.00 purchase with no workloads therefore created
   a false warning.

## Implemented fixes

### Original invoice PDF retrieval and cache

- Changed /invoice/pdf to use Accept: application/octet-stream and preserve
  the exact series/number string, including 0001.
- Validate provider HTTP status, response content type, the %PDF- signature,
  trailing %%EOF, and the 5 MiB size limit before accepting bytes.
- Added pdf_status, cached PDF bytes, SHA-256, attempt count, next-attempt,
  lock and sanitized error fields to invoice_records.
- Invoice issuance status remains ISSUED; PDF availability is independent.
- A bounded-backoff worker retrieves and caches the original provider PDF.
- Customer download reads only the verified cache and never exposes SmartBill
  credentials or external_pdf_url.
- The response is application/pdf, Cache-Control: no-store, with exact
  Content-Disposition: attachment; filename="CORE-0001.pdf".
- Ownership is checked before cache access; another account receives 404.
- Administrator downloads are MFA-gated and audited.

### Durable invoice email delivery

- Invoice delivery now uses transactional_email_outbox, not the retired
  INVOICE_ISSUED billing queue.
- Each original delivery has the unique key
  invoice-delivery:<invoice-id>:original; retries, restarts and webhook
  redelivery cannot create another original delivery.
- The outbox stores a runtime attachment descriptor. The worker resolves the
  verified cached PDF when sending and attaches it as CORE-0001.pdf.
- Sender is Coresome Billing <billing@coresome.eu>; Reply-To is
  billing@coresome.eu.
- HTML and plain-text messages include the customer name, invoice number/date,
  purchased USD credits, actual RON payment, immutable BNR rate/publication
  date, tax treatment, final total, payment-success confirmation, and an
  authenticated billing dashboard link.
- Temporary PDF/SMTP failures retry through the durable queue. A possible
  post-acceptance SMTP disconnect is moved to DELIVERY_UNCERTAIN and is not
  retried automatically.
- Customer resend is account-scoped and limited to one request per 15 minutes.
  Administrator resend requires explicit confirmation and a reason, is
  rate-limited, and is audited.
- SENT means SMTP accepted the message. Mailbox delivery confirmation is
  reported separately as unavailable (delivery_confirmed: false).

### Usage-aware balance notifications

- Removed the unconditional low-balance insert from wallet reads and the
  static background warning path.
- Added persistent balance_notification_states and private,
  administrator-configurable thresholds.
- Forecast uses exact fixed-point arithmetic:
  paid + usable promotional credit - pending usage, divided by actual hourly
  spending from every billable GPU and storage resource.
- Promotional expiry is simulated while calculating usable runway.
- With zero hourly spending, no estimate is displayed or emailed and stale
  active warning state clears.
- LOW is emitted only during active usage when available balance crosses below
  the configured threshold from a higher balance.
- EARLY and CRITICAL are based on three-hour and one-hour runway. When several
  thresholds cross together, only the highest priority is queued.
- Episodes and notified levels persist across restarts. Top-up clears resolved
  state without turning the purchase into a low-balance warning; a later
  consumption-driven warning still works.
- EXHAUSTED is queued only after the real stop policy executes and explains
  which compute was stopped and which retained storage still bills.
- Balance notifications use Coresome Billing <billing@coresome.eu> and are
  kept separate from alerts@coresome.eu.

### Customer and administration interfaces

- Added "Your invoice is being prepared." while PDF availability is pending.
- Enabled Download PDF and Resend invoice only for the caller's available
  invoice.
- Added exact, dismissible payment-success copy that appears only after
  authoritative verification and cleans payment-return query parameters from
  the URL.
- Replaced internal tax-policy labels with customer-readable descriptions.
- Added two-decimal wallet summaries, usage-aware runtime, clearer pending
  usage copy, local billing timestamps, compact empty refund/dispute states,
  and balance notice items in the customer bell.
- Removed static yellow header warnings for idle accounts.
- Added administrator PDF/email/collection status, audited PDF download,
  confirmed manual resend, and private balance-threshold controls.

### SmartBill collection workflow

- Implemented the official POST /payment workflow using type Card,
  useInvoiceDetails: true, and an exact CORE/0001 invoice link.
- The processor checks GET /invoice/paymentstatus before any POST, never posts
  again after an ambiguous result, and only records RECORDED after the
  provider confirms the exact paid amount.
- The existing CORE-0001 payment status was read without mutation:
  invoiceTotalAmount=25.04, paidAmount=0, unpaidAmount=25.04, paid=false.
- Recording is intentionally disabled because posting a collection changes
  SmartBill accounting records and requires the owner/accountant decision in
  FINAL_OWNER_ACTIONS.md.

## Live recovery evidence - CORE-0001

The full machine-readable record is
docs/evidence/phase7_1/live-core-0001-reconciliation-2026-12-23.json.

| Check | Result |
|---|---|
| Source payment | COMPLETED, 2504 minor units RON (25.04) |
| BNR snapshot | 5.0073, published 2026-12-23 |
| Paid credit | exactly one CREDIT_PURCHASE, +500000000 units ($5.00) |
| Invoice | exactly one CORE-0001, ISSUED, 25.04 RON, tax 0 |
| Provider PDF | recovered on first attempt, 39971 bytes, valid %PDF- |
| PDF content | Seria CORE nr. 0001, issuer ZECE LA GRILE, CIF 53193948, buyer email, $5.00 service-credit line, total 25.04 Lei |
| Authenticated HTTP | 200, application/pdf, attachment; filename="CORE-0001.pdf", Cache-Control: no-store |
| Unauthenticated HTTP | 401 AUTH_REQUIRED |
| Cross-account service check | 404 INVOICE_NOT_FOUND |
| Email outbox | one row, SENT, attempt 1, identity billing |
| SMTP evidence | ACCEPTED, Message-ID <invoice-8fd25081288245a4b01582410c8f59ed@coresome.eu> |
| Balance | $5.00 paid and available, $0.00/hour, estimate null, low_balance=false |
| New low/exhausted notifications after deployment | 0 |
| Duplicate payment/credit/invoice/email/collection | 0 / 0 / 0 / 0 / 0 |

SmartBill renders the original invoice with the current creation timestamp.
The earlier read-only probe and deployed recovery therefore have different
byte hashes for the same provider record. The cached document was validated by
its PDF signature, embedded CORE-0001 number, issuer, CIF, buyer, credit line
and 25.04 total.

## Screenshots

These screenshots exercise the generated production bundle with synthetic API
state. They do not contain credentials or real customer data.

- [Invoice preparing state - dark desktop](evidence/phase7_1/screenshots/before-invoice-preparing-dark-desktop.png)
- [Original invoice available and idle $5 - light desktop](evidence/phase7_1/screenshots/after-invoice-available-idle-light-desktop.png)
- [Original invoice available and idle $5 - dark mobile](evidence/phase7_1/screenshots/after-invoice-available-idle-dark-mobile.png)
- [Administrator PDF/email/collection visibility - light desktop](evidence/phase7_1/screenshots/admin-invoice-delivery-light-desktop.png)

Browser evidence is in docs/evidence/phase7_1/browser-acceptance.json. The
generated production bundles were also scanned for the retired simulated
funding and internal fiscal-policy terms; no findings were present.

## Verification results

| Classification | Area | Result |
|---|---|---|
| **IMPLEMENTED** | PDF cache/retry, authenticated download, invoice outbox email, resend controls, usage-aware notifications, customer/admin UI | Complete |
| **AUTOMATED TESTS PASSED** | Full Python suite | 407 passed, 8 skipped in local workspace because the isolated PostgreSQL service is not local |
| **AUTOMATED TESTS PASSED** | PostgreSQL runtime suite | 8/8 passed in a temporary isolated PostgreSQL container |
| **AUTOMATED TESTS PASSED** | Phase 7.1 regression suite | 22/22, including PDF, SMTP retry/restart/ambiguity, resend limits, collection idempotency and full balance notification matrix |
| **AUTOMATED TESTS PASSED** | Frontend TypeScript and builds | TypeScript passed; commercial and workspace production builds passed |
| **AUTOMATED TESTS PASSED** | Browser acceptance | 7/7, desktop/mobile and light/dark; screenshots and zero browser errors |
| **AUTOMATED TESTS PASSED** | Dependency checks | npm audit: 0 vulnerabilities; pip-audit requirements-postgres.txt: no known vulnerabilities |
| **DEPLOYED** | Commercial release and migration 013 | Applied; protected container IDs unchanged; protected sites HTTP 200 |
| **LIVE VERIFIED** | CORE-0001 PDF, authenticated HTTP download, original content, one SMTP-accepted email | Complete |
| **LIVE VERIFIED** | $5.00 wallet, zero idle warning, no duplicate credit/invoice/email, webhook reconciliation | Complete |
| **LIVE VERIFIED** | Fleet preservation | 4/4 hosts, 20/20 available, zero claims, zero active instances |
| **BLOCKED - OWNER ACTION REQUIRED** | SmartBill collection posting for CORE-0001 | Workflow implemented and disabled pending owner/accountant approval |
| **BLOCKED - OWNER ACTION REQUIRED** | Romanian e-Factura status | Official SmartBill OpenAPI spec exposes no submission endpoint; owner/accountant must check SmartBill/SPV and complete manual submission if required |
| **BLOCKED - EXTERNAL REVIEW REQUIRED** | Independent shared-kernel/NVIDIA security review and broader launch gates | Unchanged and not represented as complete |

The Go test command could not run because go is not installed in this
workspace. No Go files were changed.

## Remaining limitations and exact owner decisions

1. Confirm whether the accountant authorizes recording the already-completed
   Revolut payment as a Card collection against CORE-0001 in SmartBill. If
   approved, enable invoicing.record_collection through a reviewed config
   change and run the read-first workflow once. Otherwise confirm the
   accountant will record the collection manually.
2. Confirm whether CORE-0001 requires e-Factura submission and, if required,
   complete and record the manual SmartBill/SPV submission. The API spec
   downloaded from SmartBill contains no e-Factura submission endpoint; email
   attachment delivery is not evidence of e-Factura submission.
3. SMTP acceptance is confirmed. Final Gmail mailbox placement or human
   confirmation can only be checked by the owner.

The second controlled owner purchase can proceed. These three items are
accounting/confirmation limitations; they do not leave the repaired invoice,
email, PDF cache or idle-warning defect open.
