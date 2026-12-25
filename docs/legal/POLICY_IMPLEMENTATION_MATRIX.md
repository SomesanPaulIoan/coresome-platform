# Policy-to-implementation matrix

**Review date:** 25 December 2026

**Base:** current `main` plus the production behavior recorded in the repository
on 24–25 December 2026, updated after the legal-operations implementation

**Meaning:** “implemented” describes code and evidence, not a legal conclusion
or the availability of an obligation under every customer category.

## 1. Contracting identity, checkout and versioning

| Policy statement | Implementation evidence | Status | Required resolution |
| --- | --- | --- | --- |
| Operator is ZECE LA GRILE S.R.L., CIF 53193948, Trade Registry J2025100876005, office in Bistrița | `AGENTS.md`, `docs/COMPANY_IDENTITY_VERIFICATION.md`, `commercial/config.py`, deployed legal pages | Verified | Recheck identity, VAT and e-Factura status on publication day; do not add bank/representative data without evidence. |
| Account is invitation-only; email verification and operator approval are separate | `commercial/service.py` registration/auth/deploy gates; `docs/INVITATIONS_AND_PROMOTIONS.md`; generated docs | Implemented | Policy may state the current gate. |
| Terms and Privacy must be accepted before registration and payment and recorded with unique versions | `AuthPages.tsx`, checkout review, `commercial/legal_ops.py`, migration 047; registration and checkout create immutable `legal_acceptances` tied to content hashes and versions | Implemented and tested | Public contractual drafts remain unapproved until counsel/owner review; do not alter the current binding version. |
| Unique document versions, publication/effective dates and historical pages exist | `legal_documents` stores immutable slug/version/language/content hash/publication/effective dates; retired versions remain; existing checkout snapshots remain intact | Implemented technically | Publish future versions only after owner/counsel approval through the existing version mechanism. Public HTML remains the current approved baseline until deployment approval. |
| New material terms require affirmative acceptance | Current checkout checks configured versions; there is no general change-notice/re-acceptance workflow for existing Accounts | Partial | Define which changes require reacceptance; store account-level acceptance events and notify affected customers. |
| Terms acceptance occurs at registration/account activation | `AuthPages.tsx` presents unchecked Terms/Privacy boxes and current versions; `CommercialService.register` rejects missing/stale acceptance and records both in the same transaction as account creation | Implemented and browser-tested | Counsel must approve the Romanian-language counterpart before the new binding consumer version is published. Existing Accounts are not assigned fabricated retroactive records. |
| Consumer immediate-performance request is separate | Checkout presents optional unchecked request and separate acknowledgement; `immediate_performance_consents` stores immutable statement hash, contract reference, evidence and version | Implemented, backend and browser-tested | Counsel must confirm the exact legal classification of each consumer transaction before publishing the new binding version. |
| Online withdrawal function and durable receipt exist | Public `/withdraw`, optional authenticated submission, rate limit, explicit effect acknowledgement and confirmation button; immutable receipt and append-only events; account view; admin review creates linked compensation case | Implemented and browser/API-tested | Counsel must approve Romanian and English wording and the final effective legal version before publishing consumer checkout under that notice. |
| A consumer can review relevant terms before payment | Billing review links to Terms and Privacy in new tabs | Partial | Link the complete incorporated policy set and accepted versions; include immediate-service and withdrawal notices in the final review. |
| Durable order confirmation exists | Payment/invoice emails and authenticated billing history exist | Implemented for paid credit | Add durable confirmation of implementation/resource contract where required, accepted versions and withdrawal/immediate-service status. |

## 2. Wallet, credits and payments

| Policy statement | Implementation evidence | Status | Required resolution |
| --- | --- | --- | --- |
| Purchases are prepaid USD service credits; no general cash withdrawal | `commercial/wallet.py` or ledger modules, billing UI, docs, migrations | Implemented | Keep language as non-transferable service entitlement. Do not call it electronic money or a bank deposit. |
| Paid and promotional credit are separate ledgers | `real_credit_ledger`, `promotional_credit_ledger`, `commercial/promotions.py`, migration 031 | Implemented | Preserve separate reversal and consumption source records. |
| Promotional credit expires per campaign; paid credit does not ordinarily expire | Campaign `credit_expires_days`, `expire_due`, no paid expiry path | Implemented | State promotional expiry clearly at redemption and checkout warning. |
| Promotional credit consumes before paid credit | `commercial/promotions.py`, `commercial/billing.py`, tests | Implemented | Continue recording eligibility/expiry order. |
| Credits cannot be transferred, traded or withdrawn | No transfer/withdraw API exists | Implemented as product design | Keep administrative adjustments audited and role-limited; never expose a public transfer feature from this policy. |
| Correct payment creates exactly one credit and one invoice | Signed Revolut webhook, server lookup, order idempotency, unique effect/invoice constraints, Phase 10/13 evidence | Implemented and live-verified | Preserve idempotency and ambiguity handling. |
| Checkout shows final amount, tax, currency and BNR snapshot before payment | `BillingPage.tsx` review step; `billing.py` quote and Order snapshot; BNR client; Phase 10/13 evidence | Implemented | Add all accepted legal versions and consumer notices to the same review. |
| Romanian profile pays/invoices RON; outside Romania USD | `billing.py`, fiscal groups, Phase 13 production report | Implemented | Keep in sync with country/rules. Do not infer from IP. |
| No tax registration is invented | Verified company record says no standard Romanian VAT; Phase 13 states registrations remain external compliance facts | Policy constrained | Counsel/accountant must confirm current registered status, tax groups and invoice wording before publication. |
| Ledger/history is immutable and corrections are linked | Append-only ledger patterns, corrections, Chargeback/Refund records, UI history | Implemented / audited | Confirm every new policy remedy has a concrete correction type and fiscal-note workflow. |
| Financial errors and duplicates are corrected without double credit/invoice | Provider reconciliation, unique constraints, invoice retry/redemption/idempotency, `SmartBillClient.reverse_invoice` | Implemented process; fiscal corrections partly gated | Production reverse-invoice/credit-note path requires approved accountant workflow before policy relies on it. |
| Chargeback freezes/debits the proportional affected amount | Provider disputes/refunds and ledger code; current policy docs | Implemented | Ensure legal review confirms no automatic confiscation of unrelated balance. |

## 3. Billing lifecycle and storage charges

| Policy statement | Implementation evidence | Status | Required resolution |
| --- | --- | --- | --- |
| Provisioning before `READY` is not charged | `docs/BILLING_LIFECYCLE.md`, pricing/service interval code, Phase 3C evidence | Implemented | Test any future state/API against this invariant. |
| Compute and running-storage begin at `READY` | Same | Implemented | Preserve exact interval boundary on failed/restarted provisioning. |
| Stop releases GPU/CPU/RAM/port only after confirmed shutdown | `docs/STORAGE_LIFECYCLE.md`, scheduler, host agent, Phase 3C two-account evidence | Implemented and live-verified | Keep Stop failure fenced; never release on timeout without acknowledged cleanup. |
| Stop ends compute billing and charges full reserved SSD | Pricing v4/v5, stopped-storage intervals, evidence | Implemented for current snapshots | Document grandfathered snapshots separately. |
| Failed Start continues storage-only and opens no compute | Storage/start transaction and evidence | Implemented | Keep test coverage. |
| Start reuses original host and does not silently migrate | `docs/STORAGE_LIFECYCLE.md`; start capacity check | Implemented | Preserve original-host contract. |
| Terminate closes charges, removes only selected Workspace/key, releases storage | storage lifecycle, termination tests, Phase 3C evidence | Implemented and live-verified | Confirm no legal/hold path prevents deleting unknown data without authorization. |
| Idle resources remain billable | Metering design and customer lifecycle docs | Implemented | No change requested; customer sees state and cost. |
| Low balance warnings and exhaustion Stop are implemented | `commercial/balance_notifications.py`, billing notifier, Phase 7.1 evidence | Implemented | Ensure warnings also reach dashboards without claiming guaranteed delivery. |
| Non-payment automatic Workspace deletion is not active | Storage docs and code; no destructive expiry workflow | Accurately constrained | Before enabling, implement an approved disclosed warning, download window, legal-hold check and audited job. |

## 4. Refunds, compensation and promotions

| Policy statement | Implementation evidence | Status | Required resolution |
| --- | --- | --- | --- |
| Discretionary refund needs authorized admin record and provider reconciliation | `payment_refunds`, billing admin flow, `docs/PAYMENT_ARCHITECTURE.md` | Implemented control | Define written approval evidence and exact ledger/fiscal linkage in the handbook workflow. |
| Duplicate/erroneous payment is corrected once | payment verification/idempotency/ledger | Implemented | Preserve provider outcome uncertainty handling. |
| Provider refund timing/state is authoritative | `docs/REVOLUT_INTEGRATION.md`, payment refund code | Implemented | Do not promise card settlement time beyond provider guidance. |
| Genuine incident has evidence, interval, charge correction and no double remedy | `compensation_cases`, append-only events and linked actions; admin UI/API links credit restoration, existing Revolut refund primitive, verified invoice correction and no-action outcomes; duplicate-action guards and idempotency tests | Implemented and tested | Provider/fiscal execution remains explicit and audited; accountant still approves the correction document wording. |
| Mandatory monetary remedy is not replaced exclusively by promo credit | Policy preserves it; code supports paid refund/credit paths | Policy determined; operational workflow needs review | Legal review must define withdrawal and digital conformity/refund execution for each consumer product. |
| Invitation is single use, hashed, email-bindable, expiring and limited | `commercial/promotions.py`, migration 046, tests, `docs/INVITATIONS_AND_PROMOTIONS.md` | Implemented | Preserve separate paid/promotional values. |
| Campaign disablement does not delete valid grants | promotion code/migrations preserve grants; disabling affects new redemptions | Implemented | Keep immutable grant terms. |

## 5. Account lifecycle, suspension and deletion

| Policy statement | Implementation evidence | Status | Required resolution |
| --- | --- | --- | --- |
| Suspension revokes sessions and workspace access | `admin_update_account`, session revocation, workspace revocation | Implemented | Add review/appeal records and reviewer separation for serious decisions. |
| Paid balance is not automatically confiscated on suspension | User ledger remains; suspension changes user status and revokes access | Implemented | Define amount-specific holds only through audited payment/fraud records. |
| Voluntary Account closure request and verified cleanup exist | Customer `/dashboard/legal` request/cancel flow; admin completion validates terminal instances, revokes sessions/workspace/tokens, redacts unused keys, marks `closed_at`, and preserves finance/audit evidence | Implemented and tested | Workspace removal remains explicit per-instance Terminate; owner/counsel decide when the new binding policy may describe this as effective online. |
| Inactivity does not currently delete an Account | No inactivity destructive job found | Implemented by absence | If future automation is added, update policy and tests. |
| Termination notice records reason and appeal | Admin suspension stores reason and sends notice; no full termination case/object | Partial | Add termination case record, final access end, resource cleanup, balance action and appeal link. |
| Legal hold can preserve specified Account records | Scoped `legal_holds`, max-90-day review, append-only hold events, admin UI/API and erasure/retention exclusions tested | Implemented and tested | Operator must define who may authorize litigation/authority holds in production. |
| Emergency suspension and containment | Account status, session revoke, workspace revoke, stop controls exist | Implemented | Document operator runbook and preserve evidence. |

## 6. Privacy, cookies, data rights and deletion

| Policy statement | Implementation evidence | Status | Required resolution |
| --- | --- | --- | --- |
| ZECE LA GRILE S.R.L. is controller for account/billing/security data | Current policy and company record | Determined | Validate notices, Article 30 record, legitimate-interest assessment and contact process before publication. |
| Customer is controller and Coresome processor for Workspace personal data | Architecture supports the role; Article 28 DPA is staged | Policy prepared | Execute/vendor-review DPA evidence, execute SCCs/TIAs where required, add acceptance/customer-availability flow. |
| Current recipients include Revolut, SmartBill, Purelymail, Hostinger, Tailscale, public DNS, VIES | `data_processing_vendors` seeds verified public entities/roles and separations; exact Coresome contract/location/transfer gaps are explicit and admin-reviewable | Implemented register; external evidence pending | Obtain executed contracts/SCC/TIA/location evidence for Hostinger, Revolut, SmartBill, Purelymail and Tailscale before publishing the new DPA/Privacy version. |
| No analytics/marketing tracker is deployed | Live CSP checked 25 Dec 2026; source search found none | Verified | Recheck production bundle/network on publication. Require consent before adding any. |
| Cookie inventory lists only actual session, CSRF, preference and upload-resume storage | `commercial/config.py`, `commercial/server.py`, `gateway/server.py`, `theme.ts`, `application.js`, headers | Verified for inspected build | Jupyter cookie exact names/lifetimes need a production inspection record before publishing the Cookie Policy. |
| Privacy request intake exists | `privacy_requests`, append-only events, one-month due date, reasoned extension within three months, rejection/completion records and controller export workflow | Implemented and tested | Privacy owner/counsel must approve the case-handling identity procedure and enable the new public version. |
| Access/export/delete individual Account personal data works end-to-end | Authenticated temporary JSON export, scoped download, erasure/deletion request, active-resource/hold checks, pseudonymisation and explicit retained finance/audit categories | Implemented and tested | External Purelymail mailbox deletion and statutory financial retention remain operator/accountant actions shown in the outcome. |
| Fixed/configurable retention periods exist for all categories | Handler-based `retention_policies`; safe session/token/rate/workspace/export handlers enabled; email, billing-notification and operational-audit handlers configurable but disabled; finance/tax preserve-only; legal holds always skipped | Implemented engine; owner schedule approval pending | Run dry-run evidence, approve final days for email/billing/audit classes, then enable automation; preserve finance/tax and held evidence. |
| Breach workflow exists | Incident runbook, alerts, bounded evidence | Implemented technically; process needs breach clock/decision template | Add GDPR breach assessment/notification log and processor-to-controller escalation. |

## 7. Security, hosting, support and claims

| Policy statement | Implementation evidence | Status | Required resolution |
| --- | --- | --- | --- |
| Exact CDI UUID, native container, minimum capabilities, read-only root, seccomp/AppArmor/no-new-privileges are enforced | `AGENTS.md`, security docs/evidence/tests | Implemented and tested | Never weaken to support an image; keep profile drift check before `READY`. |
| Shared kernel/NVIDIA boundary and no absolute isolation are disclosed | `AGENTS.md`, tenant-isolation and security reports | Accurate disclosed limitation | Counsel/product must accept for commercial tier; public hostile multi-tenancy remains gated. |
| No verified GPU hardware sanitization is claimed | Sanitization matrix, docs, AGENTS | Accurately constrained | Keep sanitization-sensitive workloads prohibited until independent evidence. |
| No independent certification is claimed | No supporting certification record found | Accurate | Do not add one without current audit evidence. |
| Platform/network blocks host, private, link-local, multicast and peer traffic | Security config/docs and tests | Implemented with verified residual limits | Rebenchmark after container/network changes. |
| Support mailboxes and dashboard tickets exist; no 24/7 or response SLA | Purelymail integration, support UI/docs, Phase 5.1 evidence | Implemented | Add case severity/queue labels without claiming guaranteed timers. |
| Status page/support incident communication exists | Public status route, monitoring/email systems | Implemented technically | Confirm customer incident publication procedure and no promise beyond actual capability. |
| Compensation case workflow produces consistent credit/refund/invoice result | Integrated `compensation_cases` and actions call the existing ledger/refund primitives and record verified fiscal references; case completion requires every action executed/rejected | Implemented and tested | Real provider refunds remain explicit; accountant performs/verifies external SmartBill correction and records its reference. |
| VIES validation exists for configured reverse-charge policies | `commercial/vies.py`, Phase 10/13 evidence | Implemented | Keep fail-closed; final tax registration remains counsel/accountant decision. |

## 8. Publication blockers

The following must close, or receive an express and documented owner/counsel
decision that the relevant product is unavailable, before this counsel edition
replaces the current binding public versions:

1. Obtain Romanian counsel approval of the new binding Terms, Privacy, DPA,
   withdrawal and immediate-performance wording, including Romanian-language
   publication.
2. Complete vendor contract/location/SCC/TIA evidence for Hostinger, Revolut,
   SmartBill, Purelymail and Tailscale in the vendor register.
3. Approve the final enabled retention days for email, billing-notification and
   operational-audit classes after a production database dry run.
4. Obtain accountant/tax-counsel approval of current VAT, place-of-supply,
   e-Factura and correction-document wording by customer category.
5. Obtain DSA-scope and digital-service conformity advice for every consumer
   surface.
6. Obtain the owner's decision on the business liability cap/public multi-tenant
   risk acceptance and complete independent security review before hostile
   commercial multi-tenancy.
7. Decide when the owner-approved legal versions are deployed; publication must
   use the existing billing/legal version mechanism and must not rewrite
   historical acceptances.
