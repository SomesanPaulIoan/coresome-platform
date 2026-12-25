---
document_id: COR-PRIV
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/privacy
---

# Coresome Privacy Policy

## 1. Controller, scope and contact

**ZECE LA GRILE S.R.L.**, Romanian trade-registry number `J2025100876005`,
tax identification number `53193948`, registered at Str. Împăratul Traian nr.
27, Mun. Bistrița, Județul Bistrița-Năsăud, România, controls personal data
used to operate Coresome accounts, the public website, billing, support,
security and the Service.

Privacy requests may be sent to `support@coresome.eu` with the subject “Privacy
request”. Billing-data requests may also use `billing@coresome.eu`. Coresome
has not appointed a Data Protection Officer unless a current lawful record
states otherwise; no such appointment is claimed here.

This Policy explains Coresome's controller processing. An individual customer
and all users of its Account also remain responsible for their own use of the
Service. For personal data that a customer stores or processes inside its
Workspace as part of its own activity, the customer is generally the controller
and Coresome acts as processor when it handles that data on the customer's
documented instructions. The Data Processing Agreement applies to that
processing for business customers and may be made available on request where
the customer is another controller.

## 2. Personal data we process

Coresome may process:

- **Account and identity data:** name or display name, email address, account
  role and status, email-verification state, password hash, account preferences,
  approval state, session metadata and communication preferences.
- **Authentication and security data:** session and token hashes, timestamps,
  expiry and revocation state, login and password-reset events, hashed network
  addresses, user-agent strings, rate-limit records, administrative audit
  events and suspected-abuse signals. Coresome avoids storing plaintext session
  tokens or passwords.
- **SSH and access data:** customer public keys, key fingerprints and labels,
  deployment host-key fingerprints, connection authorization metadata and
  short-lived browser-workspace grants. Private SSH keys are not requested or
  stored.
- **Billing and finance data:** billing and invoice contact details, customer
  type, company name, tax or VAT identifier, billing and service address,
  country, transaction and payment status, currency, tax treatment, Order and
  invoice identifiers, credit-ledger entries, refund and dispute amounts and
  provider references. Payment-card data is entered directly on Revolut and is
  not received by Coresome.
- **Resource and usage data:** accepted plans, GPU UUIDs and models, allocated
  CPU, RAM and storage, lifecycle states, metering intervals, usage charges,
  balance estimates, support status, uptime and performance metadata.
- **Support data:** tickets, emails, enquiries, attachments intentionally sent
  by the customer, replies, handling status and administrative audit records.
- **Files and workload data:** Customer Content stored in `/workspace` and
  information technically necessary to mount, transfer, quota, protect or
  recover that Workspace. Coresome does not routinely inspect file contents,
  model weights, prompts, training inputs or outputs and does not record
  terminal input/output for analytics.
- **Incident and security evidence:** sanitized logs, device and agent events,
  host health, access-control decisions and bounded diagnostic data needed to
  investigate a fault, breach, fraud or prohibited use.

Coresome does not require special-category data for ordinary consumer or
business Accounts. A customer must not place special-category, criminal,
regulated-confidential or sensitive personal data into an Instance unless the
customer has independently established a lawful basis, security and contractual
need. Current native containers and the shared host trust boundary do not make
the Service suitable for such data merely because storage is encrypted.

## 3. Purposes and legal bases

| Purpose | Personal data | GDPR legal basis |
| --- | --- | --- |
| Create, verify, approve and secure an Account | Account, authentication and access data | Steps requested before a contract and performance of the contract, Article 6(1)(b) |
| Allocate, start, meter, stop and terminate resources | Resource, usage and Account data | Performance of the contract, Article 6(1)(b) |
| Process payments, credits, invoices, refunds and disputes | Billing, finance and Order data | Contract, Article 6(1)(b); legal obligation, Article 6(1)(c) |
| Keep accounting, tax and required legal records | Billing, invoice and correction records | Legal obligation, Article 6(1)(c) |
| Prevent fraud, payment abuse, promotion abuse and Account misuse | Account, device, payment and security data | Legitimate interests in protecting customers and the Service, Article 6(1)(f), after a balancing assessment |
| Monitor, diagnose, secure and improve reliability | Security, resource, performance and bounded audit data | Legitimate interests in operating a secure and reliable service, Article 6(1)(f) |
| Respond to support, privacy and legal requests | Account and support correspondence | Contract where the request concerns the Service; legal obligation where Article 6(1)(c) applies; otherwise legitimate interests or consent where required |
| Send essential service, security, billing and incident notices | Account and contact data | Contract and legitimate interests, Article 6(1)(f), or legal obligation where required |
| Send optional marketing or community messages | Contact and preference data | Consent, Article 6(1)(a), where consent is required; withdrawal is available at any time |
| Comply with sanctions, export-control, court, regulator or law-enforcement obligations | Identity, Account, transaction and relevant resource data | Legal obligation, Article 6(1)(c), and, where applicable, substantial public interest or legal claims |

Where Coresome relies on legitimate interests, it considers necessity,
proportionality and the individual's rights. It does not use Customer Content
for advertising, model training or unrelated product development. No automated
decision produces a solely automated legal or similarly significant effect
without a lawful basis and required safeguards; ordinary fraud or technical
risk flags are reviewed in context and do not by themselves determine a
customer's legal rights.

## 4. Cookies and browser storage

The Cookie Policy describes the actual cookies and browser storage technology
observed in the deployed website. Current public pages use first-party
security and preference storage and do not load identified third-party
analytics, advertising, social-media or session-replay services. No cookie
consent banner is shown merely to hide a non-essential tracker; Coresome will
introduce a suitable consent control before enabling non-essential tracking.

## 5. Recipients and service providers

Coresome may disclose personal data to the following categories of recipients,
limited to the role, data and purpose described in the DPA subprocessor
register:

- **Revolut:** hosted checkout and payment processing. Revolut may act as an
  independent controller for payment, financial-crime and regulatory duties
  and as a processor for configured payment features; its exact role depends
  on the service and contract.
- **SmartBill / Intelligent IT S.R.L.:** invoice-document processing and access
  to the original invoice PDF under Coresome's account configuration.
- **Purelymail / Add Rabbit LLC:** sending and receiving official transactional,
  support, billing, verification and operational email and providing those
  mailboxes.
- **Hostinger International Ltd. or the contract-specific Hostinger affiliate:**
  hosting the Coresome control-plane VPS and associated infrastructure.
  Customer encrypted Workspaces remain on directly operated GPU rigs and are
  not ordinarily hosted on that VPS.
- **Tailscale Inc.:** private-network transport and identity metadata used for
  administrative and host-agent communication. Tailscale's public policy
  identifies processing in Canada, Germany, the United States and the United
  Kingdom. Customer workloads do not rely on Tailscale for public access.
- **Public DNS providers and destinations requested by a workload:** when a
  customer's workload resolves an external name or connects to an Internet
  destination, the relevant DNS resolver and destination may receive DNS or
  network-connection metadata. The current host resolver configuration may use
  public providers such as Google and OpenDNS for operational resolution;
  customer Internet use must remain within the approved egress policy.
- **Professional advisers, auditors, insurers and transaction advisers:** only
  where necessary, subject to confidentiality and proportionality.
- **Authorities and courts:** where disclosure is required by law or necessary
  to establish, exercise or defend legal claims.
- **A successor entity:** in a reorganisation, merger, financing or transfer of
  all or part of the Service, subject to appropriate confidentiality and
  continuity protections and any required notice.

Coresome does not state that it never shares personal data: account, billing,
security, support and vendor metadata necessarily pass to the recipients
needed to provide those functions. Coresome does not sell personal data or use
customer Workspace contents for advertising.

## 6. International transfers

Coresome is established in Romania. Some providers or technical support may
process account, support, security or provider metadata outside the European
Economic Area or provide a service from another jurisdiction. A transfer is
made only where an Article 45 adequacy decision applies, an Article 46
mechanism such as the European Commission's Standard Contractual Clauses is in
place, or a specific Article 49 derogation applies. The DPA subprocessor
register records the known vendor, role, location and transfer mechanism that
is contractually verified. The operator will not rely on an unexecuted SCC, an
unsupported adequacy claim or an employee's remote access as an unreviewed
loophole.

Public DNS requests created by an Internet-connected workload can reach providers
outside the EEA when the customer directs that workload to a global destination.
The customer remains the controller for its own personal-data transfers inside
an Instance and must not use the baseline environment for transfers that require
controls the customer has not implemented.

## 7. Retention

Coresome keeps personal data only for the period reasonably necessary for the
purpose, or for a longer period required by law, security, fraud prevention or
legal claims. The main rules are:

- **Account and profile data:** while the Account exists, plus the period
  needed to close or defend disputes, prevent abuse and meet lawful retention
  duties.
- **Authentication and active permissions:** for the configured validity period
  and until revoked or expired. Expired or revoked audit evidence may remain
  only as necessary for security and accountability.
- **Invoices, payments, tax, accounting and credit corrections:** for at least
  the statutory Romanian accounting and tax period, currently expected to be
  10 years from the end of the financial year in which the record was created,
  or longer where a dispute, audit or law requires it. The accountant and
  counsel must confirm the final schedule before publication.
- **Support correspondence:** for as long as needed to resolve the matter and
  for a reasonable related audit, legal-claim and customer-protection period.
- **Security, abuse and incident logs:** for the limited period needed to
  investigate, secure the Service, meet legal duties and resolve related
  claims. The implementation does not yet have final fixed deletion periods for
  every operational log category; a documented schedule must be approved before
  this Policy is published as effective.
- **Promotional grants and invitations:** for campaign administration, expiry,
  fraud checks and related financial or dispute evidence. Invitation tokens are
  stored as hashes and a used or expired secret is not treated as reusable.
- **Workspace and Customer Content:** until the customer terminates the Instance
  or an approved retention action removes it, plus any temporary technical
  copy needed for safe deletion or a legally imposed hold. Ordinary Stop keeps
  the Workspace.

When no fixed period is stated, Coresome applies documented criteria: the
active lifecycle, statutory accounting/tax period, limitation period for
claims, incident lifecycle, account-security need and deletion schedule. This
is not a promise of unlimited retention or recovery.

## 8. Security and shared responsibility

Coresome restricts staff and service access, separates administrative from
customer interfaces, uses authenticated and encrypted transport where
applicable, stores secrets outside source control, applies least privilege and
audit logging, and uses container, network, storage and platform controls
described in the Shared Responsibility Policy and public technical
documentation.

Native customer containers share the Linux host kernel and NVIDIA driver trust
boundary. They are not virtual machines and do not provide absolute isolation.
Coresome does not claim an independent security certification, regulator
approval, verified GPU hardware sanitization or immunity from kernel or driver
vulnerabilities. Customers must protect account credentials, SSH keys, own
applications, datasets, model licences, exposed ports, backups and regulated
information.

If a personal-data breach occurs, Coresome assesses the risk and makes the
notifications required by GDPR to the supervisory authority and affected data
subjects. A business customer must notify Coresome without undue delay when it
becomes aware of a breach affecting personal data processed on its behalf.

## 9. Rights

Subject to GDPR conditions, an individual may request:

- access to and a copy of personal data;
- correction of inaccurate or incomplete data;
- erasure where a legal ground applies;
- restriction of processing;
- portability of data supplied by the individual where technically feasible;
- objection to processing based on legitimate interests or direct marketing;
- withdrawal of consent, without affecting earlier lawful processing;
- information about international transfers and safeguards; and
- not to be subject to a solely automated decision with legally significant
  effects, where that right applies.

Coresome may verify identity and request a safe description before action. A
customer request for data inside its Workspace should normally be directed to
the customer as controller. Coresome will assist that customer through the DPA
or appropriate technical tools. Some data cannot be erased while Coresome must
retain it for accounting, security, fraud, legal claims or authority requests.

## 10. Complaints and changes

Individuals may complain to the Romanian National Supervisory Authority for
Personal Data Processing (ANSPDCP), at `https://www.dataprotection.ro`, or to
another competent EU/EEA supervisory authority. Coresome asks individuals to
contact it first so that the issue can be investigated, but this is not a
mandatory precondition to a complaint.

Coresome may publish a new version for a material legal, operational or
provider change. The new version has a unique identifier and effective date.
Material changes will be communicated through the Account, email or website
as appropriate. Historical versions will be retained for acceptance and
accountability evidence. This Policy does not retroactively alter the lawful
basis, notice or contractual version attached to an earlier transaction.
