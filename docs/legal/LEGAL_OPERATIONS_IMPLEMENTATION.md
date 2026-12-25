# Legal operations technical implementation

**Date:** 25 December 2026

**Scope:** implementation of the independently actionable items in the legal
policy-to-implementation matrix

**Binding status:** `commercial-2026-12-25` was approved by the owner on
25 December 2026 and is the active public framework. The prior version and all
historical acceptance records remain preserved.

## 1. Versioned acceptance and immediate performance

Migration `commercial/migrations/047_legal_operations.sql` and its PostgreSQL
counterpart `024_legal_operations.sql` add:

- `legal_documents`, with immutable slug, title, language, version, public path,
  content hash, registration/checkout scope, publication/effective time and
  retained retired versions;
- append-only `legal_acceptances`, tied to a user, document version, content
  hash, registration or checkout context, order reference and request metadata;
  and
- append-only `immediate_performance_consents`, with a separate statement,
  statement hash, contract reference and separate request/acknowledgement
  evidence.

Registration (`POST /api/v1/auth/register`) requires unchecked-by-default Terms
acceptance and Privacy acknowledgement at the current server-provided versions.
Checkout records acceptance of every active incorporated policy with an
immutable order reference. The checkout's optional immediate-performance request
is visually and legally separate from Terms acceptance. Neither action calls a
payment provider or changes existing checkout eligibility.

Existing approved customers whose records do not cover the active Terms and
Privacy versions receive an in-account warning and one deduplicated contractual
change email. `POST /api/v1/account/legal/reacceptance` records separate
`REACCEPTANCE` events for those versions while leaving every earlier acceptance
unchanged. The email template is enabled by additive migration
`048_legal_contract_notices.sql` / PostgreSQL `025_legal_contract_notices.sql`.

Public read-only metadata is available at
`GET /api/v1/public/legal-documents`, with public document content at
`GET /api/v1/public/legal-documents/{language}/{slug}`. DB triggers reject update/delete of
acceptances, consent evidence and withdrawal receipts. Existing Orders continue
to use the existing immutable payment-order versions and snapshots.

## 2. Consumer withdrawal and durable receipt

The public Legal Center/footer exposes `/withdraw`. An authenticated customer
can also use `/dashboard/legal`. `POST /api/v1/consumer-withdrawals` accepts an
explicit confirmation and effect acknowledgement, requires the covered contract
reference and service description, rate-limits submissions and stores:

- `consumer_withdrawal_requests`;
- append-only `consumer_withdrawal_events`; and
- immutable `consumer_withdrawal_receipts`, including a random receipt reference,
  receipt JSON and SHA-256 content hash.

When the account email and payment/instance reference match, the receipt is
also queued through the existing transactional-email security notification
path. Unmatched submissions receive the same neutral accepted/receipt response
without exposing whether an account or contract exists. The initial receipt
records receipt; it does not automatically decide the statutory period or
deduction.

Administrator review records factual/legal basis. A matched approval creates a
`WITHDRAWAL` compensation case, where mandatory monetary remedies remain
separate from promotional credit. No general cash-withdrawal function was added.

## 3. Account closure, privacy rights and legal holds

Customer `/dashboard/legal` and `GET /api/v1/account/legal` show immutable
acceptances, consents, withdrawal receipts, closure requests and privacy cases.

### Export

`POST /api/v1/privacy/requests` with `EXPORT` or `ACCESS` produces a temporary
JSON artifact containing Coresome controller records for the authenticated
account. The artifact excludes passwords, session secrets, private SSH keys and
Workspace files (which use the normal File Manager export path). Downloads are
authenticated, ownership-checked, logged and expire after the configured TTL.

### Account closure

`POST /api/v1/account/closure-requests` records a customer request but does not
pretend that cleanup happened. Active compute or stopped retained storage blocks
completion until the customer explicitly terminates it. Administrator
completion revokes sessions, workspace grants and account tokens, deletes
unreferenced SSH keys and marks `users.closed_at`; retained deployment history
keeps a redacted public-key placeholder where the FK still requires one.
Financial, tax, acceptance, privacy and audit evidence is retained.

### Deletion/erasure and scoped holds

Deletion/erasure requests record an outcome that distinguishes temporary account
contact data from statutory finance/tax/security evidence. Completion is blocked
by active instances, open support records or a blocking security/litigation/
authority hold. After execution, the account identity and billing profiles are
pseudonymised, pending account email is cancelled, terminal email variables are
redacted, sessions/tokens/workspace grants are revoked and eligible support
records are deleted.

`legal_holds` is a scoped register with actor, classification, authority and
evidence references, mandatory review within 90 days, and append-only events.
The outcome identifies external Purelymail mailbox cleanup because the public
mail server is a separate provider store; it is never represented as already
erased by local SQL alone.

## 4. Incident, billing and remedy casework

`compensation_cases`, `compensation_case_actions` and append-only case events
back `/admin/legal-operations`. A case identifies the account, type, incident,
summary, evidence and requested remedy. Its actions support:

- **Credit restoration:** calls the existing exact-precision paid-credit ledger
  with a case-derived idempotency key. Promotional credit is never converted
  into paid credit.
- **Monetary refund:** validates the customer's original payment order and
  amount, then calls the existing Revolut refund primitive with explicit
  confirmation and the action idempotency key.
- **Invoice correction:** requires an invoice belonging to the case account and
  a verified external storno/credit-note/corrected-invoice reference. It records
  the fiscal evidence and explicitly does not claim a provider-side correction.
- **Charge reversal / no action:** recorded through the audited case model.

Every action passes through proposed, review, case approval and execution.
A case cannot complete while an action is pending. Matching executed remedies on
the same account/reference/amount are rejected to avoid duplicate compensation.

## 5. Configurable retention

`retention_policies` defines a closed set of handlers. Safe handlers for expired
authentication rate limits, sessions, account tokens, workspace access and
privacy-export artifacts are enabled with conservative minimums. Email outbox,
billing-notification and non-financial operational-audit handlers are
configurable but disabled by default pending owner approval and a production dry
run. Finance/tax evidence is preserve-only and cannot be enabled for disposal.

Each run records a policy snapshot, per-class candidate/deleted/held-skipped
counts and is append-only. Dry runs never delete. Apply runs exclude active held
users. Security failures, finance, invoice, ledger and legal-acceptance records
are not in an automatic deletion handler. Automatic scheduling is disabled by
default (`retention_apply_enabled=false`) and, when enabled, is bounded to one
run per configured interval through the existing background reconciliation.

## 6. Verified vendor and data-processing register

`data_processing_vendors` is seeded and maintained through the admin UI/API. It
records the following public facts verified on 25 December 2026 and keeps
unverified Coresome contract facts explicit:

| Vendor | Verified public fact | Remaining external evidence |
| --- | --- | --- |
| Hostinger | Public DPA states processor role and names Hostinger International Ltd., Hostinger UK Limited or Hostinger Global S.a r.l. as possible contracting entity | Coresome affiliate, VPS location, executed DPA/SCC and TIA |
| Revolut | Public checkout notice states controller-and-processor roles; EEA Business privacy notice identifies Revolut Bank UAB as primary controller | Final merchant/processor contract, payment entity and location |
| SmartBill | Official privacy notice identifies Intelligent IT S.R.L. | Coresome account processing terms and location confirmation |
| Purelymail | Official policy identifies Add Rabbit LLC and describes logging/backup retention | Actual mailbox location, DPA/SCC or adequacy evidence |
| Tailscale | Official policy states processor/service-provider role; processing locations include Canada, Germany, US and UK | Accepted Coresome DPA, transfer assessment and current account evidence |
| Google Public DNS / OpenDNS | Public resolver recipients; not Coresome customer-file subprocessors | Confirm resolver logging/transfer notice as actual workload path changes |
| EU VIES | Public authority verification source; Coresome discards name/address and retains result metadata | None beyond final tax approval |

The admin register requires a protected evidence reference before a vendor can
be marked `VERIFIED_EXECUTED` or `VERIFIED_CORESOME_EVIDENCE`. No credential or
customer-identifying evidence value belongs in the register.

## 7. Validation evidence

- `tests/test_legal_operations.py`: 17 isolated tests covering acceptance
  immutability, catalog versions, checkout consent, withdrawal receipt and
  idempotency, neutral unmatched response, export isolation, hold blocking,
  pseudonymisation, closure resource checks, credit restoration idempotency,
  provider-refund invocation, invoice references, retention exclusion, vendor
  evidence, MFA, HTTP boundaries and PostgreSQL/SQLite schema pairing.
- Existing regression suites for billing, promotions, billing profiles and
  email integration passed after the registration migration expectation was
  updated for `047_legal_operations`.
- `web/e2e/legal-operations.mjs`: production-bundle browser checks for
  registration consent, public withdrawal receipt, customer export/deletion/
  closure UI and administrative case/vendor workflow.
- `web/e2e/phase7_2-billing-profiles.mjs`: production-bundle checkout check
  proves the immediate-performance controls are separate and initially unchecked.
- Full frontend and workspace builds must pass before commit.

## 8. Remaining external or owner actions

No further independent software work is required to operate the new records and
workflows in their conservative defaults. Publication and production activation
still require:

1. owner and Romanian counsel approval of the new binding English/Romanian legal
   versions;
2. real protected contract/location/SCC/TIA evidence for the vendors listed
   above;
3. owner approval of final enabled retention days for email, billing-notification
   and operational-audit classes after a production dry run;
4. accountant/tax-counsel approval of current VAT, place-of-supply, e-Factura and
   correction-document wording;
5. counsel determination of DSA and digital-service conformity scope;
6. owner risk acceptance and independent security review for hostile commercial
   multi-tenancy; and
7. a separately authorized controlled deployment of the approved legal version
   and application release, with no GPU-host or mining restart.
