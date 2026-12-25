# Policy-to-implementation matrix

**Review date:** 25 December 2026

**Base:** current `main` plus the production behavior recorded in the repository
on 24–25 December 2026

**Meaning:** “implemented” describes code and evidence, not a legal conclusion
or the availability of an obligation under every customer category.

## 1. Contracting identity, checkout and versioning

| Policy statement | Implementation evidence | Status | Required resolution |
| --- | --- | --- | --- |
| Operator is ZECE LA GRILE S.R.L., CIF 53193948, Trade Registry J2025100876005, office in Bistrița | `AGENTS.md`, `docs/COMPANY_IDENTITY_VERIFICATION.md`, `commercial/config.py`, deployed legal pages | Verified | Recheck identity, VAT and e-Factura status on publication day; do not add bank/representative data without evidence. |
| Account is invitation-only; email verification and operator approval are separate | `commercial/service.py` registration/auth/deploy gates; `docs/INVITATIONS_AND_PROMOTIONS.md`; generated docs | Implemented | Policy may state the current gate. |
| Terms and Privacy must be accepted before payment and recorded with unique versions | `BillingPage.tsx` has unchecked boxes; `billing.py` requires `accept_terms`, `acknowledge_privacy` and exact config versions; `payment_orders` stores both versions/timestamps | Implemented for checkout | Keep separate acknowledgement distinct from contractual acceptance; add the additional voluntary/consumer notices below. |
| Unique document versions, publication/effective dates and historical pages exist | Billing config has unique terms/privacy strings; checkout Orders store versions. Public Legal Center uses one `LEGAL_VERSION`, but no general legal-document registry or immutable public version archive exists | Partial | Add a versioned legal registry with status, language, publication/effective dates, content hash and immutable historical pages. Do not overwrite the current public content before approval. |
| New material terms require affirmative acceptance | Current checkout checks configured versions; there is no general change-notice/re-acceptance workflow for existing Accounts | Partial | Define which changes require reacceptance; store account-level acceptance events and notify affected customers. |
| Terms acceptance occurs at registration/account activation | Registration currently records invitation, email, password and verification; no legal version acceptance | Missing | Add registration-time clickwrap after translating the exact accepted version and before account creation. Existing Accounts need a reviewed transition, not fabricated history. |
| Consumer immediate-performance request is separate | No separate checkbox/record exists in `BillingPage.tsx` or `payment_orders` | Missing, blocking for immediate consumer supply | Add express request and acknowledgement per transaction before opening compute/withdrawal-sensitive supply. Do not reuse the terms checkbox. |
| Online withdrawal function and durable receipt exist | No `/withdraw` route, function or receipt record; `docs` and source searched | Missing, blocking for online consumer checkout under OUG 18/2026 | Implement UI/API, identity proof, durable acknowledgement, exact contract data and audit. Test Romanian and English content. |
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
| Genuine incident has evidence, interval, charge correction and no double remedy | Monitoring, metering intervals, billing corrections and support tools exist; no single end-to-end legal-compensation case workflow is documented | Partial | Add an internal case template and audited link from incident/usage/correction/refund records before publication. |
| Mandatory monetary remedy is not replaced exclusively by promo credit | Policy preserves it; code supports paid refund/credit paths | Policy determined; operational workflow needs review | Legal review must define withdrawal and digital conformity/refund execution for each consumer product. |
| Invitation is single use, hashed, email-bindable, expiring and limited | `commercial/promotions.py`, migration 046, tests, `docs/INVITATIONS_AND_PROMOTIONS.md` | Implemented | Preserve separate paid/promotional values. |
| Campaign disablement does not delete valid grants | promotion code/migrations preserve grants; disabling affects new redemptions | Implemented | Keep immutable grant terms. |

## 5. Account lifecycle, suspension and deletion

| Policy statement | Implementation evidence | Status | Required resolution |
| --- | --- | --- | --- |
| Suspension revokes sessions and workspace access | `admin_update_account`, session revocation, workspace revocation | Implemented | Add review/appeal records and reviewer separation for serious decisions. |
| Paid balance is not automatically confiscated on suspension | User ledger remains; suspension changes user status and revokes access | Implemented | Define amount-specific holds only through audited payment/fraud records. |
| Voluntary Account closure request and verified cleanup exist | No self-service closure route; statuses are PENDING/APPROVED/SUSPENDED/REJECTED; no Account deletion job | **Missing** | Implement closure request state, identity check, Workspace export/terminate options, paid-balance treatment, record retention and completion evidence. Do not claim live completion until it does. |
| Inactivity does not currently delete an Account | No inactivity destructive job found | Implemented by absence | If future automation is added, update policy and tests. |
| Termination notice records reason and appeal | Admin suspension stores reason and sends notice; no full termination case/object | Partial | Add termination case record, final access end, resource cleanup, balance action and appeal link. |
| Legal hold can preserve specified Account records | Backend has audit/payment records but no unified legal-hold registry | Partial | Add scoped legal-hold register and deletion check before broad erasure. |
| Emergency suspension and containment | Account status, session revoke, workspace revoke, stop controls exist | Implemented | Document operator runbook and preserve evidence. |

## 6. Privacy, cookies, data rights and deletion

| Policy statement | Implementation evidence | Status | Required resolution |
| --- | --- | --- | --- |
| ZECE LA GRILE S.R.L. is controller for account/billing/security data | Current policy and company record | Determined | Validate notices, Article 30 record, legitimate-interest assessment and contact process before publication. |
| Customer is controller and Coresome processor for Workspace personal data | Architecture supports the role; Article 28 DPA is staged | Policy prepared | Execute/vendor-review DPA evidence, execute SCCs/TIAs where required, add acceptance/customer-availability flow. |
| Current recipients include Revolut, SmartBill, Purelymail, Hostinger, Tailscale, public DNS, VIES | Config/docs/source confirm technologies; exact data protection contracts and locations not all in repo | Partial | Complete role/location/transfer register and privacy notice before publication. |
| No analytics/marketing tracker is deployed | Live CSP checked 25 Dec 2026; source search found none | Verified | Recheck production bundle/network on publication. Require consent before adding any. |
| Cookie inventory lists only actual session, CSRF, preference and upload-resume storage | `commercial/config.py`, `commercial/server.py`, `gateway/server.py`, `theme.ts`, `application.js`, headers | Verified for inspected build | Jupyter cookie exact names/lifetimes need a production inspection record before publishing the Cookie Policy. |
| Privacy request intake exists | Support email/inbox and authenticated ticket workflow exist; no dedicated GDPR case table or response clock found | Partial | Add/record privacy case workflow, identity procedure, 1-month clock handling, extension and refusal record. |
| Access/export/delete individual Account personal data works end-to-end | No full customer privacy export/delete workflow found | Missing for Account data; Workspace export/termination exists | Implement account-data export and closure pipeline; distinguish statutory retained finance/security. |
| Fixed retention periods exist for all categories | Finance retention guidance and no destructive invoices; operational logs lack final class schedule | Partial / blocking | Approve a retention schedule, automate deletion/anonymisation where safe, document exceptions/legal holds. |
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
| Compensation case workflow produces consistent credit/refund/invoice result | Underlying correction/refund/invoice pieces exist; no unified policy case entity | Partial | Add a case reference linking incident, usage interval, ledger correction, provider refund and invoice note. |
| VIES validation exists for configured reverse-charge policies | `commercial/vies.py`, Phase 10/13 evidence | Implemented | Keep fail-closed; final tax registration remains counsel/accountant decision. |

## 8. Publication blockers

The following must close, or receive an express and documented owner/counsel
decision that the relevant product is unavailable, before this counsel edition
replaces the current binding public versions:

1. Implement and test the OUG 18/2026 online withdrawal function, receipt and
   transaction record if consumer online checkout remains available.
2. Add separate immediate-performance consent where legally required and keep it
   separate from general Terms/Privacy and for unused credits.
3. Implement Account closure, privacy export/delete and scoped legal-hold flows.
4. Approve fixed retention periods for every operational log category.
5. Complete the vendor/controller/processor/transfer register and executable
   SCC/TIA evidence.
6. Add a general legal-document registry/history and registration-time acceptance.
7. Define and implement the infrastructure-compensation case and invoice/refund
   correction workflow.
8. Obtain counsel/accountant approval for tax wording, e-Factura and current VAT
   status by customer category.
9. Obtain DSA-scope and digital-service conformity advice for every consumer
   surface.
10. Obtain the owner's decision on business liability cap/public multi-tenant
    risk acceptance and complete independent security review before hostile
    commercial multi-tenancy.
