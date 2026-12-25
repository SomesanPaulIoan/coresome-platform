---
document_id: COR-TOS
package_version: commercial-2026-12-25-phase17-2
version: commercial-2026-12-25-phase17-2
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/terms
---

# Coresome Terms of Service

These Terms of Service (“Terms”) govern access to and use of Coresome at
`https://coresome.eu`, related documentation and customer environments operated
by **ZECE LA GRILE S.R.L.**, Romanian trade-registry number
`J2025100876005`, tax identification number `53193948`, with its registered
office at Str. Împăratul Traian nr. 27, Mun. Bistrița, Județul
Bistrița-Năsăud, România (“Coresome”, “we”, “us” or “our”).

These Terms are intended for both business customers and consumers. A
**consumer** is a natural person acting outside their trade, business, craft or
profession. A **business customer** acts in the course of its trade, business,
craft or profession. If a person uses the Service for both purposes, consumer
protection applies to the consumer transaction and not automatically to every
use made by that person.

## Included resources for new deployments

The included-resources policy applies to new deployments quoted from the effective UTC timestamp shown with the applicable pricing policy. Each rented GPU includes up to 8 vCPU, based on the host’s reserved and usable CPU capacity, and system RAM equal to its nominal VRAM unless the quote specifies a different package for that location. The current RTX 4090 location includes 8 vCPU and 20 GiB system RAM per GPU, with 24 GB of VRAM on each GPU. The accepted quote shows the exact allocation, and current workloads keep their allocated resources. Coresome assigns encrypted local SSD from the host’s measured capacity after reservations, infrastructure requirements and a minimum 20% filesystem reserve. The accepted quota is preserved for the instance through Stop and Start. Filesystem and encryption metadata reduce usable file space within the quota. Only GPU compute is charged after readiness and until confirmed shutdown. A stopped workspace under this policy incurs no ongoing charge and remains subject to the disclosed retention and deletion rules. Earlier accepted quotes and recorded charges retain their original terms.


## 1. Contracting documents and order of precedence

The contract consists of these Terms and the policies incorporated into them:

- the Payment, Billing and Credit Policy;
- the Refund and Service Compensation Policy;
- the Acceptable Use Policy;
- the Privacy Policy and Cookie and Browser Storage Policy;
- the Storage, Retention and Data Deletion Policy;
- the Service Availability and Support Policy;
- the Shared Responsibility and Security Policy;
- the Intellectual Property and Customer Data Policy;
- the Promotional Credit and Invitation Terms, when an invitation or
  promotion applies; and
- the Account Suspension and Termination Policy.

For business customers who use the Service to process personal data on behalf
of another controller, the Data Processing Agreement applies. A deployment
quote, checkout confirmation, promotional campaign confirmation or written
order may add transaction-specific terms. If a conflict exists, the following
order applies: mandatory law; an individual written order signed by Coresome;
the applicable transaction-specific terms; the Data Processing Agreement for
processing matters; these Terms; then the remaining policies. A business term
does not override a non-waivable consumer right.

## 2. Definitions

**Account** means the authenticated customer record administered through
Coresome.

**Service** means the hosted platform and physical GPU infrastructure made
available through Coresome, including GPU compute, qualified application and
development environments, encrypted local storage, SSH and browser-based
access, provisioning, monitoring and lifecycle controls.

**Instance** or **deployment** means one customer-controlled environment
created from an accepted configuration, including its allocated GPUs, CPU,
memory, storage, network and access resources.

**GPU allocation** means the temporary exclusive assignment of one or more
specified physical NVIDIA GPUs to an Instance for the duration of the relevant
reservation, subject to successful provisioning and security checks.

**Workspace** means the customer-writable encrypted local filesystem associated
with an Instance and mounted under `/workspace`.

**Customer Content** means source code, datasets, weights, fine-tuned models,
files, prompts, outputs and other content supplied to or generated in an
Instance by the customer or its authorised users.

**Service credit** means a prepaid or promotional USD-denominated entitlement
to consume eligible Coresome services under the applicable policy.

**Stop** means a confirmed lifecycle action that shuts down compute, releases
the allocated GPUs, CPU, memory and compute ports, and retains the Workspace on
the original host under the Storage Policy.

**Terminate** means the permanent, irreversible deletion action described in
the Storage Policy.

**Order** means an accepted deployment, credit purchase or other transaction
recorded by Coresome, including its immutable quote or pricing snapshot.

## 3. Eligibility and account registration

Registration is invitation-based. A valid invitation permits registration but
does not by itself approve access to compute. Coresome may require email
verification, accurate account details, a verified billing profile and manual
approval before deployment or purchase.

The customer must be legally able to enter into a binding contract. A person
accepting for an organisation represents that they have authority to bind it.
The customer must provide accurate, current and complete registration,
contact, billing, tax and identity information and update material changes
without avoidable delay.

An Account is personal to the named customer or organisation. Credentials and
invitation codes must not be sold, published or shared except with authorised
users acting for the same customer. Coresome may reject or close duplicate,
deceptive or abusive registrations and may use reasonable checks to prevent
fraud, sanctions violations and promotion abuse.

## 4. Contract formation and electronic acceptance

Access to public documentation is informational. Registration, approval of an
Account, acceptance of an Order and the opening of a paid checkout each occur
through a recorded electronic step. Coresome records the document identifiers,
versions and acceptance time associated with the relevant transaction.

A deployment request becomes binding when the authoritative scheduler accepts
the exact configuration and quote. A paid-credit purchase becomes binding when
Coresome records the acceptance of the displayed quote and versioned policies
before redirecting the customer to the payment provider. An Order is not
formed merely because a page displays availability, a browser form is opened,
or a customer returns from an unsuccessful or pending payment.

For consumers, the pre-contract information, total price, currency, taxes,
recurring or non-recurring nature, cancellation and withdrawal information,
and the relevant legal notices are presented in a clear and comprehensible
manner before the customer submits the binding order. Where immediate
performance is requested during a statutory withdrawal period, Coresome will
seek a separate express request and acknowledgement only for the specific
service requested. That request does not automatically waive withdrawal rights
for unrelated unused service credits.

## 5. Scope of the Service

Coresome provides temporary computational capacity on directly owned and
operated physical GPU infrastructure. The Service includes the current
dashboard, qualified environments, local encrypted storage and access tools
described in the applicable documentation. The exact features, GPU models,
counts, resource limits and compatibility rules are those accepted in the
relevant quote or deployment snapshot.

A GPU reservation allocates computing resources for a defined period. It does
not sell, lease, transfer or confer ownership of any physical GPU, server,
network device, host filesystem, underlying infrastructure or Coresome
software. The customer receives only the limited right to use the allocated
resources and platform interfaces during the active reservation and in
accordance with these Terms.

Availability shown in a catalogue is an invitation to request a quote. A
displayed GPU count does not guarantee availability until the scheduler has
committed the exact GPU UUIDs and other resources in one authoritative
transaction. Coresome does not promise that a workload will achieve a
particular performance, training speed, inference latency, benchmark or
external-service outcome.

## 6. Account security and authorised access

The customer must use strong, unique authentication, protect passwords,
session credentials and SSH private keys, and configure its own authorised
users. Public SSH keys, temporary browser grants and application credentials
must be kept under the customer's control. Coresome does not need and should
not receive private SSH keys, passwords, payment authentication codes or full
payment-card details.

The customer must notify `support@coresome.eu` promptly after discovering
unauthorised access or a suspected compromise. Coresome may revoke sessions,
access keys, browser grants and credentials when necessary to contain a
security incident. The customer remains responsible for activity carried out
through its Account unless caused by Coresome's breach, unlawful conduct or
failure to exercise reasonable care.

## 7. Customer responsibilities

The customer is responsible for:

- the lawfulness, accuracy and licensing of Customer Content;
- applications, packages, operating commands, scripts, models and data
  installed by the customer;
- configuring authentication, application services and network listeners
  inside its environment;
- complying with third-party software, dataset and model licences;
- maintaining independent copies of important data;
- selecting an environment and resources suitable for its workload;
- stopping, restarting or terminating resources it no longer needs; and
- respecting sanctions, export-control, privacy, intellectual-property,
  consumer-protection and other laws applicable to its use.

The customer must follow documented compatibility limits. A model that loads
on a GPU is not thereby qualified for sale, regulated use, distributed
training or production deployment. Coresome does not inspect or approve every
customer workload.

## 8. Platform responsibilities

Coresome is responsible for operating the platform, managing its physical
hosts, maintaining the implemented scheduling, provisioning, termination,
access, storage and isolation controls, and responding to reported service
faults in accordance with the Service Availability and Support Policy.

Coresome identifies physical GPUs by stable NVIDIA UUID and allocates only the
requested qualified devices to an Instance. Normal provisioning, restart and
termination must not restart the physical host, NVIDIA driver, Docker daemon,
unrelated customer containers or mining units on unallocated GPUs. Coresome
may take emergency action where needed to protect infrastructure, customers or
third parties.

## 9. Resource availability and service operation

Provisioning begins after the scheduler accepts an Order. An Instance becomes
`READY` only after the required infrastructure and security checks succeed.
Compute and running-storage billing begin only when `READY` is confirmed, as
described in the Payment Policy. Time spent provisioning before `READY` is not
billed.

Failures, capacity loss, host maintenance or a failed restart can prevent
provisioning or require a controlled stop. Coresome will use reasonable
efforts to restore service and to preserve the Workspace. If an Instance fails
before `READY`, no compute charge is created for that failed attempt.

Restart requires a compatible set of qualified GPUs and resources on the
Workspace's original host. Coresome does not promise cross-host migration,
aggregate GPU-memory sharing or capacity that is not recorded in an accepted
quote.

## 10. Pricing, payment and service credits

All service-credit balances and resource prices are denominated in USD. The
applicable GPU rate, CPU and memory package, included storage, additional SSD,
tax treatment, checkout currency and exchange-rate snapshot are disclosed in
the authoritative quote before payment. Changes apply only as stated in the
applicable pricing policy and accepted transaction snapshot.

Romanian billing profiles pay and are invoiced in RON using the applicable
official BNR USD/RON reference publication shown in the Order. Profiles outside
Romania pay and are invoiced in USD. Tax treatment depends on the verified
billing profile and policy applicable at checkout. ZECE LA GRILE S.R.L.'s
verified supplier VAT status is recorded in the Legal Notice; nothing in an
invoice or these Terms creates a VAT or foreign tax registration.

Paid service credits are prepaid, non-transferable entitlements for eligible
Coresome services. They are not bank deposits, electronic money, investment
products, securities or general-purpose payment instruments, and they have no
independent cash-withdrawal function. Promotional credits are separate,
expire under the campaign terms and are not customer payments or refundable
money. The Payment Policy governs consumption, expiry, failed payments,
reversals and billing corrections.

Reserved compute and storage can continue to consume service credit while the
customer's application is idle. Starting, leaving open or failing to terminate
resources is not itself a platform failure. Stopping an Instance ends compute
billing after confirmed shutdown, and the accepted quote determines the treatment of retained storage.

## 11. Storage

Each Instance has an encrypted local Workspace subject to the reserved and
configured hard quota. The customer-writable area is `/workspace`; the
container root and platform-supplied system paths are read-only. The exact
included and additional storage, running-storage calculation, stopped-storage
calculation and deletion behavior are defined in the Storage Policy and the
accepted quote.

The customer must keep independent backups of important data. Coresome's
infrastructure backups protect specified platform databases and configuration;
they are not a customer-file backup service and do not guarantee recovery of
individual Customer Content. Hardware sanitization is not claimed for any
workload where a supported reset or sanitization procedure has not been
qualified and recorded for the physical GPU.

## 12. Intellectual property and third-party materials

The customer and its licensors retain all rights in Customer Content. The
customer grants Coresome a limited, non-exclusive, revocable permission to
host, copy, transmit, process and temporarily retain Customer Content only as
necessary to provide, secure, support and maintain the contracted Service and
as instructed by the customer. Coresome does not acquire ownership of Customer
Content and does not use it to train models or for advertising simply because
it is hosted on Coresome.

Coresome and its licensors retain all rights in the Service, platform software,
interfaces, documentation, designs, know-how and infrastructure. No rights are
granted except the limited use rights expressly stated in these Terms or a
third-party licence.

Third-party operating systems, libraries, applications, models, datasets and
weights remain subject to their respective licences. The customer is
responsible for checking that a licence permits its intended use, including
commercial use, modification, distribution, model training or generated
output. Coresome does not grant a licence to third-party material merely by
making it available in an environment or cache.

## 13. Confidentiality

Each party must protect confidential information received from the other with
reasonable care and use it only to perform or receive the Service, comply with
law or protect legal rights. This does not cover information that is public
without breach, independently developed without use of the disclosure, or
lawfully received from another source. Disclosure is permitted when required
by law or competent authority, subject to lawful notice where practicable and
to the extent permitted by law.

The customer must not put secrets in support messages, screenshots, public
reports or benchmark material. Coresome does not record browser-terminal input
or output or customer file contents for analytics.

## 14. Acceptable use and security

The Acceptable Use Policy is part of the contract. The customer must not
attempt to access another Account, escape a container, interfere with another
tenant or host service, bypass billing or security controls, distribute
malware, conduct attacks, exploit personal data unlawfully or infringe
third-party rights.

Legitimate artificial-intelligence research, machine learning, model training,
open-source development and authorised, non-destructive security research are
not prohibited merely because they are computationally intensive or
experimental. Security research must follow the Vulnerability Disclosure
Policy. Coresome may investigate suspected violations, preserve relevant
records and take proportionate action, including immediate restriction where
necessary to prevent ongoing harm.

## 15. Service interruptions and maintenance

Coresome may perform planned maintenance, emergency repairs, security work,
capacity rebalancing and upgrades when reasonably necessary. Planned
maintenance will be communicated through the dashboard, status page or
registered email when practicable. Emergency action may occur without advance
notice to prevent or limit harm.

Interruptions can result from hardware failure, power, network, software,
third-party services, cyber incidents, force majeure or customer-controlled
changes. The Service Availability Policy explains restoration, support and
compensation assessment. Except for an expressly signed service-level
commitment, no numerical uptime, response-time, recovery-time, hardware-erase
or data-recovery guarantee is offered.

## 16. Suspension and termination

Coresome may restrict, suspend, stop or terminate all or part of an Account or
Service for non-payment, security risk, fraud, abuse, material breach, a
legally required prohibition or an imminent risk to infrastructure or third
parties. Except in emergencies or where notice would frustrate an investigation
or legal obligation, Coresome will give notice of the reason and a reasonable
opportunity to remedy the issue.

The customer may request termination of individual Instances and closure of
its Account. Termination of an Instance immediately and permanently deletes
its Workspace and encryption key as described in the Storage Policy. Account
closure is subject to the retention of invoices, security evidence and other
records required by law or necessary for legal claims. The Account Suspension
and Termination Policy governs remaining paid credits, promotional credits,
appeals and data retrieval.

Coresome does not confiscate paid balances merely because an Account is
closed or a promotional campaign ends. Mandatory refunds and unused monetary
balances are addressed under the Refund Policy and applicable law.

## 17. Liability

Nothing in these Terms excludes or limits liability where applicable law does
not permit exclusion or limitation. This includes liability for death or
personal injury caused by negligence, fraud or wilful misconduct, breaches
that cannot lawfully be limited, and consumer rights that cannot be waived.

To the extent permitted by law, neither party is liable for loss of profit,
loss of business opportunity, goodwill, anticipated savings or revenue, or
indirect or consequential loss. For a business customer, Coresome's aggregate
liability arising from or connected with the affected Service in the twelve
months before the event giving rise to liability is limited to the greater of:

1. the total amount paid by the customer, or consumed from paid service
   credits, for that affected Service during those twelve months; and
2. USD 100.

The affected Service means the particular Order or Account-level service to
which the claim relates. Where multiple claims arise from the same event, they
form one event. These limitations do not apply to the excluded liability in
the first paragraph of this section or to the customer's obligation to pay
properly accrued charges.

For a consumer, Coresome is liable for reasonably foreseeable loss caused by
its breach or failure to exercise reasonable care, subject to all mandatory
consumer remedies and digital-service conformity rights. A consumer is not
required to prove a business-style loss calculation. The customer must take
reasonable steps to reduce loss, maintain backups and report faults promptly
so that Coresome can investigate.

## 18. Indemnification

A business customer will indemnify Coresome against third-party claims,
damages and reasonable legal costs to the extent caused by that customer's
Customer Content, unlawful use, intentional security attack against another
system, breach of third-party licences or breach of these Terms. Coresome must
promptly notify the customer, allow reasonable control of the defence and
co-operate at the customer's expense. This indemnity does not apply to the
extent a claim results from Coresome's breach, negligence or unlawful conduct.

Coresome will defend and indemnify a business customer against a third-party
claim that Coresome-owned platform software, as supplied and used in
accordance with the contract, infringes that third party's intellectual
property rights. This does not cover Customer Content, third-party software,
models or datasets, customer modifications, use outside the documented scope
or use after notice to stop. If such a claim is made, Coresome may secure the
right to continued use, modify the affected feature or terminate the affected
Service with a pro-rata refund of unused paid credit attributable to it.

## 19. Force majeure

Neither party is liable for delay or failure caused by an event beyond its
reasonable control that could not reasonably have been avoided or mitigated.
Examples include natural disaster, war, armed conflict, terrorism, civil
unrest, lawful governmental action, major utility or telecommunications
failure, or a widespread cyber incident not caused by the affected party's
security failure. A customer's inability to pay, a customer-controlled
application defect or ordinary internet trouble limited to the customer's own
network are not force majeure for the customer.

The affected party must notify the other and use reasonable efforts to resume
performance. Obligations that accrued before the event remain due, and a
consumer retains any statutory remedy that applies.

## 20. Disputes, governing law and jurisdiction

The parties should first raise the issue with the other party using the
contacts in the Legal Notice so that account and service records can be
reviewed. This step does not prevent either party from seeking urgent relief
or a statutory remedy and does not suspend any mandatory deadline.

These Terms and non-contractual obligations arising from them are governed by
Romanian law. A business customer submits to the competent Romanian courts,
subject to any mandatory jurisdiction rule. A consumer retains the protection
of mandatory provisions of the law of the consumer's habitual residence and
may bring proceedings before the competent court at the consumer's domicile
or the other competent courts available under applicable law.

There is no mandatory arbitration clause, class-action waiver or jury-trial
waiver in these Terms. The former EU Online Dispute Resolution platform closed
on 20 July 2025 and is not referenced or used as a live mechanism.

## 21. Changes to the contract

Coresome may publish a new version of these Terms or a policy for legal,
regulatory, security, operational or commercial reasons. Each version has a
unique identifier and publication date. The version accepted for an existing
Order continues to govern that Order unless a change is required by law or
the customer expressly accepts the new version.

Material changes that increase customer obligations or reduce rights require
reasonable advance notice and renewed affirmative acceptance where required.
Continuing to use the public website after a footer date changes is not used as
the sole basis for accepting a material change. Where the customer does not
accept a permitted prospective change that is not required by law, the
customer may stop new purchases and terminate affected resources as provided
in the applicable policy without losing accrued or non-waivable rights.

## 22. Notices and contact

Legal notices to Coresome may be sent to `contact@coresome.eu` and must identify
the Account, sender, affected Order and requested remedy. Account, privacy,
billing and security correspondence should use the address listed in the Legal
Notice. Notices from Coresome may be delivered through the authenticated
Account, the billing or account email address, or another durable electronic
record where permitted. A notice takes effect when reasonably expected to be
received under the circumstances.

## 23. Mandatory rights and general terms

These Terms do not exclude or restrict consumer rights under Romanian or
applicable mandatory European law, including rights relating to pre-contract
information, withdrawal, conformity, remedies, unfair terms, data protection,
complaints and access to justice. If any provision is found unenforceable, it
will be limited to the minimum extent necessary and the remaining provisions
will remain in effect.

Failure to enforce a provision is not a waiver. The customer may not assign
the contract without Coresome's prior written consent, except by operation of
law. Coresome may assign the contract as part of a reorganisation, merger or
transfer of the Service if the assignment does not reduce the customer's
statutory rights; a consumer may object where mandatory law permits. The
English and Romanian versions are intended to have equivalent meaning. If a
mandatory provision of the consumer's habitual residence gives greater
protection, that provision prevails to the extent required by law.
