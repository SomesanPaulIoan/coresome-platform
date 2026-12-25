# Coresome internal legal handbook

> **Restricted internal working material.** This file belongs in the private
> repository. It does not authorize publication, payment changes, account
> deletion or infrastructure work. It must not be copied into a public build.
> It contains no customer data, credentials, private infrastructure addresses or
> secret values.

## 1. Purpose, authority and recordkeeping

This handbook turns the legal framework into reviewable operating procedures.
It covers Coresome's directly operated GPU infrastructure, local encrypted
Workspaces, prepaid USD service credits, promotional grants, Romanian and
international billing profiles, browser/SSH access and administrative support.

The operating company is ZECE LA GRILE S.R.L., CIF 53193948, Trade Registry
J2025100876005, registered in Bistrița, Romania. Company identity is evidenced
in `docs/COMPANY_IDENTITY_VERIFICATION.md`. Tax status and registration evidence
must be refreshed before publication or a change of transaction eligibility.

An operator must record a decision without copying secrets into a legal file.
Use the smallest record needed to explain who decided, what document/version was
in force, the facts checked, the action taken, the result, the date and where
the protected evidence lives. Do not create a new infrastructure development
phase to satisfy a legal policy.

## 2. Policy ownership and review roles

| Area | Accountable role | Required review partners | Authority boundary |
| --- | --- | --- | --- |
| Terms, consumer notices, Legal Center and version registry | Owner + legal counsel | Product, finance, security/privacy | Owner/counsel approve publication; product cannot change binding meanings in UI copy. |
| Payment, billing, credits and invoices | Finance owner | Legal counsel, accountant/tax counsel, engineering | Engineering preserves existing gates; a document does not activate checkout or tax treatment. |
| Refunds and compensation cases | Finance owner | Legal counsel, support, operations | Mandatory remedy and accounting review precede payment; no support agent promises an unrecorded cash refund. |
| Privacy, cookies and DPA | Privacy owner | Legal counsel, security, vendor owners | Publish only after recipient/role/retention evidence is current. |
| Security and shared responsibility | Security/operations owner | Legal counsel, infrastructure owner | Never weaken isolation to make a document or image pass. |
| Storage and deletion | Operations owner | Security, finance, legal counsel | Exact-path operations and legal-hold checks; never delete an unknown path. |
| Promotions and invitations | Commercial owner | Finance, legal, abuse | Campaigns are created disabled; activation requires MFA confirmation and recorded terms. |
| Account suspension and closure | Operations owner | Security, support, legal, finance | Emergency containment can be immediate; permanent balance action and deletion need documented review. |
| Vulnerability disclosure | Security owner | Legal counsel, infrastructure | No bounty, reward or public-disclosure promise without separate approval. |

No individual should be the sole reviewer of their own serious adverse decision
when role separation is practical.

## 3. Legal-change management

### 3.1 Create or change a document

1. Open a focused internal change record naming the trigger: law, regulator,
   provider, product, incident, customer complaint, owner decision or periodic
   review.
2. Verify current consolidated Romanian/EU law and the actual implementation.
   Record official source links and the date checked in
   `docs/legal/research/LEGAL_SOURCES.md` when the source changes.
3. Update the English draft and Romanian consumer counterpart together. Compare
   headings, exceptions, deadlines, remedies, cross-references, prices, company
   facts and legal effect.
4. Update `docs/legal/manifest.json` with the proposed version. Do not reuse a
   version for different text. Content hashes, publication/effective dates and
   approval references are added only from the real approval record.
5. Determine whether the change is clarification, non-material operational
   update or material change. A material change that increases obligations,
   reduces rights, changes withdrawal/refund, liability, payment, storage,
   processing, termination or dispute terms requires counsel/owner approval and,
   where applicable, renewed affirmative acceptance.
6. Review the policy-to-implementation matrix. If the software cannot perform
   the promise, either keep that product unavailable, implement the needed
   behavior in a focused change or omit the claim. A legal document must not
   manufacture an unimplemented feature.
7. Run `python3 scripts/legal/validate_legal_package.py`, review every public
   link, and build/test the Legal Center in desktop and mobile light/dark views.
8. Obtain the recorded owner/counsel approval. Publish immutable content with its
   unique version and effective time. Preserve the old version and existing
   acceptances. Never rewrite a historical page or acceptance.
9. Record a release change with the document versions, content hashes,
   publication/effective dates, aggregate impact and rollback method. Do not
   deploy an infrastructure change as part of a legal release.

### 3.2 Acceptance and publication controls

- A legal document is text, a unique identifier, language, content hash,
  publication date, effective date, status and public route.
- Active, staged, superseded and withdrawn are distinct states. A staged file
  cannot be accepted by checkout or presented as effective.
- Checkout acceptance names the exact Terms and incorporated policy versions.
  Privacy acknowledgement is recorded separately and does not stand in for
  contractual acceptance or consent to a different legal basis.
- Registration/account activation acceptance, checkout acceptance and any
  separate consumer consent are separate records.
- The active public framework is `commercial-2026-12-25`, published and
  effective 2026-12-25 after explicit owner approval. A future version changes
  only through the same immutable publication record and customer-notice path.
- A legal change does not modify an existing immutable price/resource snapshot
  unless required by law or expressly accepted.

## 4. Document inventory and classification

| ID | Document | Primary classification | Canonical public route |
| --- | --- | --- | --- |
| COR-TOS | Terms of Service | Business and consumer contract | `/legal/en/terms` |
| COR-PAY | Payment, Billing and Credit Policy | Integrated commercial policy | `/legal/en/payment-billing-credit-policy` |
| COR-REF | Refund and Service Compensation Policy | Integrated remedy policy | `/legal/en/refund-service-compensation-policy` |
| COR-AUP | Acceptable Use Policy | Integrated security/conduct policy | `/legal/en/acceptable-use` |
| COR-PRIV | Privacy Policy | Controller notice | `/legal/en/privacy` |
| COR-COOK | Cookie and Browser Storage Policy | Electronic-privacy notice | `/legal/en/cookie-browser-storage-policy` |
| COR-DPA | Data Processing Agreement | Business Article 28 contract + annexes | `/legal/en/data-processing-agreement` |
| COR-STOR | Storage, Retention and Data Deletion Policy | Integrated lifecycle notice | `/legal/en/storage-retention-deletion-policy` |
| COR-AVAIL | Service Availability and Support Policy | General objective, no numerical SLA | `/legal/en/service-availability-support-policy` |
| COR-SEC | Shared Responsibility and Security Policy | Transparent security-boundary notice | `/legal/en/shared-responsibility-security-policy` |
| COR-IP | Intellectual Property and Customer Data Policy | Ownership/licence/takedown policy | `/legal/en/intellectual-property-customer-data-policy` |
| COR-PROMO | Promotional Credit and Invitation Terms | Campaign and entitlement terms | `/legal/en/promotional-credit-invitation-terms` |
| COR-TERM | Account Suspension and Termination Policy | Integrated lifecycle/review policy | `/legal/en/account-suspension-termination-policy` |
| COR-VDP | Vulnerability Disclosure Policy | Security reporting process | `/legal/en/vulnerability-disclosure-policy` |
| COR-LEGAL | Legal Notice and Consumer Information | Statutory company/consumer notice | `/legal/en/legal-notice-consumer-information` |

The active `commercial-2026-12-25` pages are rendered from the approved manifest
and generated public bundle. Every canonical route has an English and Romanian
version under `/legal/{en|ro}/{slug}`. The previous `commercial-2026-12-24`
customer source is preserved under `docs/legal/archive/`.

## 5. Refund and service-compensation decision matrix

### 5.1 Record

A case may move through `OPEN`, `EVIDENCE_REQUIRED`, `UNDER_REVIEW`,
`PROPOSED`, `APPROVED`, `COMPLETED`, `REJECTED`, `WITHDRAWN` or
`PARTIALLY_GRANTED`. A case must link the Account-safe reference, applicable
document version, incident/order/usage references, reviewer, decision and
isolated evidence location. It must not paste credentials, full checkout URLs,
card data or customer file contents into a legal case.

Use distinct remedy types: no charge, charge reversal, paid-credit restoration,
promotional-credit correction, monetary refund, invoice credit note, service
extension or no compensation. One incident can have linked actions; they are
tested for overlap.

### 5.2 Decision sequence

1. Classify the request: change of mind, mistaken purchase, customer
   configuration/application, customer network, unsuccessful provisioning,
   infrastructure failure, hardware/platform fault, billing error, statutory
   withdrawal, digital non-conformity, termination/discontinuation, fraud,
   payment dispute or promotional expiry.
2. Identify the exact accepted service and customer status (consumer,
   business). Do not presume consumer classification from an IP address.
3. Read the authoritative usage intervals and lifecycle events. Provisioning
   before `READY` has no compute charge. A confirmed Stop ends compute. A failed
   Start keeps storage-only. Terminate ends retained storage.
4. Compare the customer's safe evidence with host/control evidence. Limit access
   to Customer Content and record any privileged support access.
5. For a Coresome failure, calculate the actual disrupted or unsupported interval
   and the exact monetary/credit delta. Do not infer it from an alert alone.
6. Determine the remedy right: mandatory law first, then contract, then approved
   discretionary remedy. A consumer's statutory monetary right cannot be met
   solely with promotional credit.
7. Check whether a prior credit, refund, invoice note, promo adjustment or
   provider reversal exists. Avoid duplicate compensation.
8. Route monetary refund to finance/provider and fiscal correction to finance.
   A ledger correction is not proof of a bank refund; a card refund is not proof
   that an invoice was corrected.
9. Obtain required approval. For a voluntary refund of unused paid credit,
   record the commercial reason and authorizing role. Do not create many small
   refunds intended to bypass policy.
10. Complete the provider/ledger/invoice state, notify the customer, and record
    the decision. Reopen if the provider state becomes ambiguous or inconsistent.

### 5.3 Response discipline

Do not impose a short contractual deadline that extinguishes a statutory right.
For ordinary support, answer in a reasonable sequence based on impact. For a
consumer complaint, track the statutory response/remedy clock that applies to
the exact request and remedy. If evidence is delayed, state the next action and
do not treat silence as consent.

## 6. Infrastructure incident compensation workflow

### 6.1 Detect and contain

Security and operations confirm the affected Instance, physical GPU UUIDs,
host, time window, lifecycle state, current container and storage state. Contain
only the affected resource where possible. Do not restart the host, Docker
daemon, NVIDIA driver or unrelated mining containers during ordinary customer
stop/termination compensation. Preserve an incident reference and the narrow
evidence needed for the period.

### 6.2 Reconstruct the service

Collect:

- accepted resource and pricing snapshot;
- `READY`, Stop, Start, Restart, failure and Terminate timestamps;
- billed GPU seconds and storage intervals;
- trusted host/agent/control events, measured hardware/network state and error
  messages; and
- safe customer observations.

Calculate the unsupported interval. Separate a platform failure from customer
code, an unsupported topology, an external model host, client Internet or a
provider incident outside Coresome's responsibility. A platform-caused issue
still receives correction even if another unaffected part of the Account used
the service successfully.

### 6.3 Decide and apply

Finance prepares a compensation calculation. Legal checks consumer/mandatory
rights. Operations confirms the technical interval. The case may reverse the
unsupported charge, restore the source (paid or promotional) credit or issue a
monetary refund where required or approved. Finance updates the invoice/credit-
note record using the approved tax workflow.

Never compensate profits, lost research time, expected model outcomes or
unrelated successful usage. Never use a promotional grant to replace money when
the consumer is entitled to a refund. Never double-count a provider refund and
ledger restoration.

### 6.4 Close and learn

The case closes only when the ledger, provider refund (if any), invoice record
and customer message agree. Record a corrective action separately. A high-value
or recurring incident is reviewed by a person who did not make the original
decision.

## 7. Consumer request and withdrawal handling

### 7.1 Identify the contract

For each request, identify whether the contract is a paid-credit purchase, a
specific compute reservation, retained storage, a managed application, a
restart/start or another paid digital service. Record the accepted versions,
quote, amount, date, billing profile and performance requested.

### 7.2 Withdrawal

Accept the submission through the implemented public/authenticated `/withdraw`
function and send the stored durable receipt without undue delay. Do not publish
a binding consumer notice until counsel approves the effective documents. A
consumer can still use another unambiguous durable statement to exercise an
existing right.

The withdrawal log records receipt, identity/account confirmation, contract,
document version, time, requested effective action, supplied portion (if any),
immediate-performance consent, refundable calculation, service action and
durable response. Do not require a reason. Do not use preselected consent or a
single “start” click as permission to waive all unused credits.

Stop the affected future service as lawfully required and avoid damaging unrelated
resources. Finance calculates any lawful proportionate deduction from verified
actual performance and records it. Legal decides a complex classification.

### 7.3 Digital conformity, repair and remedies

For a consumer digital service that lacks conformity, record the objective and
subjective characteristics promised, the defect date, customer configuration,
interoperability information and whether the service can be repaired
proportionately. Do not offer a promotional credit as the only solution to a
mandatory price reduction or termination/refund. Counsel defines the exact
Romanian remedy path for each managed application and storage surface.

### 7.4 Complaints

Record the complaint, contract, desired outcome, facts, remedy and response. A
complaint to ANPC or another authority is not treated as misconduct. The Legal
Notice must remain live and point to current competent authorities. Do not add a
defunct ODR link.

## 8. Data-subject request workflow

1. Receive the request through support or the authenticated Account and open a
   restricted privacy case. Do not include excessive health/financial data in a
   public ticket.
2. Determine whether Coresome is controller or processor for the data.
   Account/billing/security data: controller. Workspace data supplied by another
   controller: processor, notify the customer controller without undue delay.
3. Verify identity proportionately. An authenticated request is strong evidence;
   additional information is requested only when genuinely necessary. Never ask
   for a password, SSH private key or full card number.
4. Identify the right and lawful exceptions: access, rectification, erasure,
   restriction, portability, objection, consent withdrawal or other.
5. Search Account, billing, support, security and applicable audit stores without
   broad unrelated access. Do not disclose another customer's record.
6. Record receipt on the GDPR clock. Respond without undue delay and normally
   within one month where GDPR applies. A lawful two-month extension for complex
   or numerous requests requires notice and reasons within the first month.
7. If a refusal or statutory exception applies, explain it, the right to
   complain and the right to seek a judicial remedy without unnecessary
   disclosure.
8. Deliver securely and confirm completion. Record what was exported or deleted,
   what remains under legal retention, why and when it is reviewed again.

The Account-data export, privacy case record, response clock and deletion
request workflow are implemented. A Workspace export or Instance Terminate does
not by itself satisfy an Account-wide GDPR access or erasure request, so use the
separate privacy case.

## 9. Account termination workflow

### 9.1 Voluntary closure

1. Verify the authenticated Account or registered-email request and record the
   closure scope.
2. Present the customer with its Instances, retained Workspaces, open usage,
   Orders, invoices, credited balances and known dispute/legal holds.
3. Require the customer to download or terminate data it wants removed. A
   support request by itself is not confirmation to destroy an active Workspace.
4. Calculate the treatment of unused paid credit under the Terms, Refund Policy
   and law; promotional credit has no cash value.
5. Stop access/deployments and complete the selected Workspace cleanup through
   the normal permanent-termination path. Preserve only retained records.
6. Send closure completion only after state and cleanup are confirmed.

The customer request and administrative completion state are implemented.
Terminal instance cleanup remains an explicit prerequisite, and new binding
policy wording still requires owner/counsel approval.

### 9.2 Termination for customer misconduct

Record the policy, facts, evidence, Account owner, affected resource and
immediate harm. If emergency action is necessary, restrict first and notify as
soon as safe. For non-emergency conduct, give the customer a reasonable chance
to explain or cure. Preserve paid balances unless a specific, proportionate
payment/fraud decision reverses affected value. Protect any legitimate data
download window. Send a reasoned notice and review route.

### 9.3 Termination by Coresome without customer fault

Identify whether the affected service can be restored, replaced compatibly or
must cease. Give lawful notice, keep affected resources within the contract and
settle unused paid consideration and mandatory rights. Do not characterize the
termination as customer misconduct to avoid a refund.

### 9.4 Cleanup proof

A completed case records access revocation, compute release, exact GPU/port
cleanup, storage/key cleanup, mining recovery on released GPUs, unrelated
container/power preservation, paid/promotional balance action and final notice.

## 10. Abuse and security-incident handling

### 10.1 Triage

Use the smallest affected scope. Preserve safe evidence, not customer contents
by default. Emergency containment may stop the Instance, revoke browser/SSH
access or suspend the Account. Do not release a GPU or storage fence until
cleanup is safely confirmed. Abuse detection does not itself release ownership.

### 10.2 Escalate proportionately

Observe/warn; temporarily restrict; suspended Account; permanent termination.
Legitimate AI research, training, open-source work and authorized security
testing are not misconduct merely because of compute intensity. An attack,
malware, credential theft, data breach, sanctions/export prohibition, imminent
host risk or illegal content supports rapid intervention.

### 10.3 Review

A different reviewer checks the reason, evidence, proportionality, data access,
billing and corrective action. A support ticket reply is not automatically a
final appeal. Do not disclose another customer's data to prove an access event.

### 10.4 Vulnerability reports

Receive through `support@coresome.eu`, validate without unsafe proof, preserve
minimal metadata and coordinate a fix. The initial channel is not a reward
program or legal immunity statement. If public surfaces change, reassess DSA
notice/reason/complaint requirements.

## 11. Promotional grant management

Campaigns start disabled. An authorized MFA-protected administrator records the
credit, invitation expiry, credit expiry, eligibility, invitation/redemption/value
limits and campaign notes before activation. Codes are returned once and stored
as hashes. The customer receives paid and promotional values separately.

Disabling a campaign blocks unclaimed links and new batches while preserving
valid grants and ledger rows. The ledger consumes eligible promotional value by
expiry before paid credit. Revocation and corrections need a reason. Unused
promotional value is never reported as money paid or refunded by the customer.

## 12. Proposed liability and commercial-limit decisions

### 12.1 Business customer

The proposed aggregate cap is the greater of:

- total amount paid, or consumed from paid service credits, for the affected
  Service in the 12 months before the event; or
- USD 100.

The affected Service is the particular Order or Account-level service to which
the claim relates. Claims from one event share the cap. Direct death/personal
injury caused by negligence, fraud, wilful misconduct, non-limitable law and
the customer's own properly accrued charges remain outside the limitation.
Indirect loss, lost profit, opportunity, revenue, goodwill and anticipated
savings are excluded to the extent law permits. The customer can review the
definition before approval. This is a proposal, not an approved cap.

### 12.2 Consumer

The business cap and consequential-loss exclusion must not be mechanically
applied to consumers. The consumer section uses a foreseeable-loss standard,
subject to mandatory rights, and preserves digital-service conformity, price
reduction, termination, reimbursement, personal injury, fraud and unfair-term
law. Counsel must perform a Romanian clause-by-clause reasonableness check
before publication.

### 12.3 Indemnity

Business indemnity is mutual in the narrow areas described: customer unlawful
content/conduct and Coresome-owned platform software infringement. It is
proportionate, notice-based, cures and excludes the other party's breach. It is
not used against a consumer.

## 13. Regular review schedule

| Trigger / interval | Minimum review | Record |
| --- | --- | --- |
| Every 6 months | Company identity/VAT, active tax groups, terms, privacy, recipient register, DPA, retention schedule, liability cap | Signed internal review with owner/counsel decision |
| Every 12 months | Full consumer-law, ePrivacy/cookie, digital-service, DSA, sanctions/export and benchmark review | `LEGAL_SOURCES.md`, benchmark update, manifest revision |
| Any new vendor/subprocessor | Role, data, location, contract, security, transfer mechanism, retention | DPA register + vendor review |
| Any new customer/application feature | Consumer classification, licence, data, network, safety, support, retention and claims route | Feature legal review attached to release |
| Any new cookie/tracker/third-party script | Consent necessity, purpose, recipient, lifespan and policy update | Cookie inventory + browser/network verification |
| Any payment/tax/currency/billing change | Quote, term, invoice, refund, tax and customer-eligibility review | Finance/counsel approval + implementation matrix |
| Any security-boundary or isolation change | Shared-responsibility, DPA Annex II, certification/sanitization language, incident plan | Security review + independent/owner gate |
| A material incident | Compensation, retention, breach, abuse, customer notice and policy accuracy | Case record + corrective change |
| A regulator, court or authority notice | Immediate legal preservation and owner/counsel notice | Restricted case record; no secrets in Git |

The first calendar review after an effective publication should be recorded even
if no change is needed.

## 14. Professional review checklist

Romanian counsel must specifically review the following and may change the
staged text:

1. classification of paid credits, compute, applications and storage under OUG
   34/2014, OUG 18/2026 and OUG 141/2021;
2. online withdrawal UI, any immediate-performance request, receipt, deductions
   and digital conformity remedy;
3. consumer liability wording and the proposed business cap;
4. whether any feature is a DSA intermediary/hosting service and required
   notice, reason, complaint and transparency procedures;
5. controller/processor map, legitimate-interest analysis, transfer contracts,
   retention schedule, processor DPA acceptance and privacy request workflow;
6. current VAT status, place of supply, reverse charge, OSS, invoice/e-Factura
   retention and correction by customer category;
7. financial-distress/conclusion of a business or consumer Account, forfeiture,
   unused credit and legal-hold treatment;
8. sanctions/export screening and controlled end-use refusal;
9. intellectual-property notice and any safe-harbour conditions;
10. the independent multi-tenant threat and hardware-sanitization limitations.

The final publication record must name the reviewer/firm, review date, approved
document versions, conditions and approval evidence location outside secrets.
The actual signature or client identifying material should not be committed.
