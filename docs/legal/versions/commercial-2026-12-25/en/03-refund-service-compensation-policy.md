---
document_id: COR-REF
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/refund-service-compensation-policy
---

# Coresome Refund and Service Compensation Policy

## 1. Commercial approach

Coresome does not offer unrestricted refunds or on-demand cash withdrawals of
service credits. Correctly purchased and properly consumed services are
generally final and non-refundable. Unused paid credits normally remain
available for future eligible use and do not become cash merely because the
customer changes its mind.

This commercial rule does not limit mandatory consumer rights, statutory
reimbursement, reversal of an unauthorised or fraudulent payment, correction
of an erroneous charge or any other remedy that applicable law requires.
Coresome distinguishes:

- a **mandatory refund or correction** required by law, a binding authority,
  payment rules or a verified error;
- a **service-credit restoration**, where unused prepaid value is returned to
  the customer's eligible USD credit ledger; and
- a **voluntary commercial refund**, approved in writing by an authorised
  Coresome representative where no legal obligation to pay cash exists.

These categories are recorded separately and are never combined into a double
recovery. Approval of one form of remedy does not automatically entitle a
customer to another for the same loss.

## 2. Purchases, unused credit and customer choice

If a customer no longer wishes to use Coresome, it may stop spending, terminate
Instances and request Account closure. Stopping use does not itself convert
unused paid credit into money. The customer may retain the paid credit for a
future eligible purchase, subject to Account status and any lawful balance
hold. Closure of an Account with an unused paid balance is handled under the
Account Suspension and Termination Policy.

If a customer bought more credit than it intended, stopped without using it,
forgot to terminate an Instance, left an Instance idle, selected an unsuitable
configuration or copied an incorrect command, Coresome will review the record
transparently but will not automatically refund cash. Resources are reserved
and may be billable while the application is idle. A paid credit balance is
not a reservation guarantee, a bank balance or a right to a full monetary
refund on demand.

Coresome will correct a demonstrated duplication, unauthorised charge or
metering error. A change of mind, an unused balance or a customer-controlled
configuration choice is not by itself a billing error. Mandatory statutory
rights remain available where the legal conditions are met.

## 3. Technical and customer-controlled failures

The customer is generally responsible for its own code, scripts, dataset and
model configuration, Python environment, CUDA compatibility, third-party
licenses, unsupported package combinations, exposed application settings,
internet connection, browser configuration and local device security.

A failed customer job, CUDA out-of-memory error, NCCL error caused by an
unsupported topology, failed model download from an external provider,
timeout in customer code or inability to access a customer-controlled network
does not by itself make Coresome the cause of the failure. Coresome may help
diagnose the issue under the Support Policy, and will correct any separate
platform error found in the same incident.

## 4. Platform and infrastructure failures

For a reported failure attributable to Coresome infrastructure, Coresome will:

1. identify the affected Instance, accepted resources and applicable billing
   intervals;
2. review lifecycle events, container and network records, host telemetry,
   measured errors and the customer's safe diagnostic information, while
   minimising access to Customer Content;
3. distinguish a platform failure from a customer application or external
   network failure;
4. determine the actual disrupted period and whether a charge was created for
   service that was not supplied;
5. correct the erroneous charge or restore eligible paid service credit;
6. make a monetary reimbursement where legally required or separately
   approved; and
7. explain the outcome in non-confidential terms.

Provisioning that fails before `READY` is not charged for compute. A failed
Start does not create a new compute interval. A confirmed Stop ends GPU, CPU
and RAM billing. If a host outage, GPU hardware failure, platform networking
failure or control-plane failure prevents confirmed service after `READY`,
Coresome will exclude the resulting unsupported period to the extent it was
billed. The customer does not have to prove a speculative business loss to
obtain a charge correction.

A consumed service that was supplied correctly before an outage is not
automatically refunded. A successful unrelated workload is not a reason to
deny compensation for an affected resource, and compensation for one incident
does not extend to unrelated successful usage or loss of profits.

## 5. Incident decision matrix

The following matrix is a commercial and operational guide. Applicable law
and the facts of the individual case take precedence.

| Situation | Initial treatment | Remedy after verification |
| --- | --- | --- |
| Customer stops using the platform | No automatic cash refund | Retain eligible paid credit; explain closure choices |
| Customer bought excess credit | No automatic cash refund | Retain credit unless voluntary refund is approved or mandatory law requires one |
| Customer forgot to stop or left compute idle | Charges remain unless metering is wrong | Any verified charge correction; no speculative loss compensation |
| Incorrect customer configuration or application failure | Not a Coresome outage by itself | Support diagnosis and any separate verified platform correction |
| Python, CUDA or model error caused by customer code or unsupported software | Not compensated as platform failure | Help identify the cause; restore only verified platform-caused charges |
| Customer internet or local-device problem | Not a Coresome outage | No automatic credit; preserve workloads if Coresome continues to operate |
| Failed provisioning before `READY` | No compute charge | Confirm no interval exists; remove any erroneous pre-READY charge |
| Coresome infrastructure outage | Freeze or correct disputed interval | Restore paid credit or make mandatory/approved monetary refund for the unavailable period |
| GPU hardware failure | Confirm affected UUID, time and replacement or stop | Correct unsupported interval; no speculative downstream-loss payment |
| Platform networking failure | Distinguish from customer code and broader Internet fault | Correct affected interval and restore service where available |
| Incorrect metering or pricing | Preserve original records and calculate exact delta | Reversal, paid-credit restoration and invoice correction where applicable |
| Duplicate charge or duplicate credit | Idempotently reconcile provider and ledger | One corrective ledger effect and one appropriate fiscal correction |
| Unavailable reserved resources after accepted Order | Identify whether another compatible resource was offered or accepted | No charge for failed unsupplied service; mandatory refund or paid-credit restoration |
| Material non-conformity of a consumer digital service | Preserve mandatory remedies | Repair, proportionate reduction or termination/refund as required by law |
| Permanent discontinuation | Give lawful notice and stop new sales | Refund unused paid value where required; manage mandatory rights |
| Coresome terminates without customer fault | Preserve service and billing evidence | Restore or refund unused paid value attributable to the terminated service |
| Statutory consumer withdrawal | Assess the exact contract and service timing | Reimburse under mandatory law, accounting for any proven proportionate supplied service |
| Fraud, unauthorised payment or theft of funds | Restrict affected value without unnecessary harm | Reverse only verified amount after payment-provider review; co-operate with authority |
| Chargeback or payment dispute | Prevent additional use of disputed value | Reconcile the final provider state exactly once |
| Promotional credit expires | No cash value | Follow campaign expiry; never treat it as customer cash |

## 6. Consumer withdrawal and digital-service remedies

The statutory right of withdrawal is assessed for the specific distance
contract. A consumer may withdraw using the required online function or another
valid durable statement before the applicable period expires. Coresome will
confirm receipt without undue delay and will not require a reason or impose a
hidden obstacle.

Where a consumer expressly requests immediate performance during a withdrawal
period, Coresome may charge for the proportionate service actually supplied
before withdrawal where applicable law permits it. The consumer must have
received the legally required express request and acknowledgement. Paying for
or starting one GPU does not, by itself, waive withdrawal rights for all
remaining unused service credits. No waiver is sought for digital content
unless the statutory exception is genuinely met.

Mandatory remedies for lack of conformity, lack of supply, defective digital
services and unfair terms remain unaffected. A promotional credit cannot be
offered as the exclusive remedy where a consumer is entitled to money.

## 7. Claims procedure

A customer should contact `billing@coresome.eu`, include the Account email,
Order or Instance identifier, UTC time range, amount and concise evidence, and
state the desired remedy. Sensitive credentials and full card data must not be
sent. Support may request safe diagnostics. Coresome may investigate without
the customer's consent only to the extent permitted by the contract and
applicable data-protection law.

Coresome will:

1. acknowledge receipt in a durable channel where required;
2. document the request, affected resource, alleged period and evidence;
3. separate facts from assumptions and contact the customer for missing
   information;
4. apply the incident decision matrix and calculate exact amounts from the
   authoritative ledgers;
5. avoid compensation outside the verified affected period;
6. record the decision, amount, remedy type and reviewer;
7. issue required invoice or accounting corrections; and
8. explain the next step for internal review or an external claim.

Coresome will not use a short complaint deadline to extinguish a statutory
right. Reasonable evidence-request time may be extended to avoid an unjust
decision. A failure to respond to one message does not automatically waive a
claim where law requires a longer period.

## 8. Double compensation and intentional misuse

An incident is compensated once. If an invoice is voided, a paid credit is
restored, and a provider refund is also issued, Coresome will reconcile the
overlap and recover only the clearly duplicative amount through a documented,
proportionate process. Credits, invoices, tax documents and provider refunds
must remain consistent.

Coresome may decline a manufactured or knowingly false claim and investigate
consistent abuse. It will not automatically forfeit a customer's genuine
unused paid balance solely because of one disputed incident.

## 9. Voluntary refunds and owner approval

A voluntary refund for unused paid credit requires written approval from an
authorised Coresome representative. The approval records the Order, unused
amount, customer request, commercial reason, provider limits, invoice/credit-
note treatment and whether an earlier refund exists. A voluntary refund is
never represented as a routine withdrawal right. Coresome does not promise
that every voluntary request will be approved.
