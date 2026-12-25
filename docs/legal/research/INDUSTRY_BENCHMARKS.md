# Coresome GPU-cloud legal benchmarking

**Research date:** 25 December 2026

**Sources:** official Vast.ai and Runpod legal pages only

**Use:** structural and commercial-risk comparison; no provision in the Coresome
package is copied from these providers.

## 1. Sources reviewed

### Vast.ai

- [Terms of Use](https://vast.ai/terms), version date 1 September 2026.
- [Privacy Policy](https://vast.ai/privacy), page updated 18 June 2025.
- [Data Processing Agreement](https://vast.ai/data-processing-agreement).
- [Compliance](https://vast.ai/compliance).

### Runpod

- [Terms of Service](https://www.runpod.io/legal/terms-of-service), last
  updated 24 March 2026.
- [Privacy Policy](https://www.runpod.io/legal/privacy-policy), last updated
  7 August 2025.
- [Data Processing Agreement](https://www.runpod.io/legal/data-processing-agreement).
- [Billing overview](https://docs.runpod.io/accounts-billing/billing).

## 2. Structure and risk allocation observed

Both providers use a layered document set: principal terms, acceptable-use and
security rules, privacy, a separate processor agreement, billing guidance and
supporting compliance or policy pages. They make the customer responsible for
its account, content, licenses, workload configuration and backups; reserve
rights to suspend or terminate for abuse, fraud, legal risk and non-payment;
separate platform from customer responsibilities; disclaim particular uptime or
workload outcomes; and process payments and taxes under additional terms.

Both providers identify prepaid balances or credits in billing documentation and
describe how metered compute and storage consume them. Their actual refund,
transfer, expiry, suspension and service-credit rules depend on the specific
product and current page. The useful benchmark is not a promise that every
credit is refundable; it is that billing states, resource charges and limits are
made explicit and separated from promotional or marketplace value.

The Vast terms also describe a marketplace of independent providers and include
provider-side obligations. Runpod distinguishes its own offerings from
third-party marketplace/vendor materials. Coresome does not use that legal model:
it operates its own physical GPUs and remains the direct Romanian service provider.

## 3. Differences adopted for Coresome

| Topic | Benchmark observation | Coresome choice |
| --- | --- | --- |
| Company and market | Vast and Runpod use US entities and marketplace or global-hosting structures | Direct contracting party is ZECE LA GRILE S.R.L.; physical infrastructure is directly owned and operated. No invented provider or marketplace relationship is imported. |
| Dispute terms | Both reviewed provider terms include US-style arbitration or class-action mechanisms in some form | **Rejected.** Coresome uses Romanian governing law, business courts and mandatory consumer forum protection, with no mandatory arbitration, class-action waiver or jury waiver. |
| Consumer rights | US-focused documents need modification for EU protection | The package distinguishes consumers and businesses and preserves OUG 34/2014, OUG 18/2026, OUG 141/2021, Law 193/2000, GDPR and EU mandatory law. |
| Contract structure | Layered Terms, Privacy, DPA, AUP and billing pages | Adopted in original form as 15 focused documents linked through a Legal Center, with versioning and an owner/counsel review manifest. |
| GPU allocation | Compute and storage are metered; marketplace/cloud provider roles differ | Each reservation temporarily allocates exact physical NVIDIA UUIDs; the customer receives no physical ownership. Running, stopped storage, provisioning and termination are described separately from the actual Coresome state machine. |
| Prepaid value | Providers explain credit consumption and account balances | Paid credit is non-transferable and not general electronic money; paid and promotional balances are legally distinct, with no ordinary cash withdrawal. Mandatory refunds remain separate. |
| Refunds | Industry policies limit discretionary refunds while preserving applicable law and billing corrections | Coresome explicitly denies unrestricted cash withdrawal and automatic change-of-mind refunds without using that rule to displace mandatory withdrawal or service remedies. Duplicate payments and genuine infrastructure failures receive recorded corrections. |
| Liability | Providers use broad exclusions, damage caps and account/client responsibility | Coresome separates a consumer standard from a proposed business 12-month affected-service cap with a USD 100 floor. Fraud, wilful conduct, injury and non-waivable rights are excluded from the cap. |
| Data processing | Separate DPAs, SCC modules, subprocessor annexes and security schedules | Coresome uses an Article 28 DPA tailored to local encrypted Workspace processing, a role-separated recipient register and no unsupported certification or transfer claim. |
| Security/certifications | Provider compliance pages may offer SOC, ISO or HIPAA-style materials | Coresome claims none. The package states the shared Linux kernel/NVIDIA boundary, no verified hardware sanitization and no independent certification. |
| Regulatory scope | US providers must often address California/state privacy and US export regimes | US-only privacy and arbitration provisions are omitted. EU DSA scope, GDPR, ePrivacy, Romanian tax/e-Factura and EU dual-use/sanctions are identified for counsel review. |
| Storage | Cloud billing docs describe attached and stopped storage as separately metered | Coresome documents the measured behavior: Stop preserves the encrypted volume and bills full reserved SSD; failed Start continues storage-only billing; Terminate removes only that Workspace and key. |
| Abuse | Providers prohibit malware, attacks, unauthorized access and illegal use; may suspend for risk | Coresome uses an escalation ladder, immediate containment for ongoing harm, an explicit security-research boundary and a review route. Legitimate AI/ML/open-source work is not banned for compute intensity. |
| Support | Providers distinguish documentation, community or support channels | Coresome lists only real verified mailboxes and dashboard support, promises no 24/7 human service or numerical SLA and states restoration/compensation honestly. |
| Versioning | Public legal pages use last-updated/effective dates | Coresome requires immutable version identifiers, publication/effective dates, historical versions, affirmative transaction acceptance and no retroactive replacement or fabricated acceptance record. |

## 4. Commercial decisions carried into the counsel edition

1. **No unrestricted cash withdrawal.** Paid credits remain available for future
   services unless a mandatory refund, verified error/provider dispute or approved
   voluntary refund applies.
2. **Promotional credit is not customer money.** It is separately recorded, may
   expire and is consumed before paid value under the implemented order.
3. **Reserved resources can be billable while idle.** The customer controls Stop
   and Terminate; the platform explains the transition and records it.
4. **Stop and storage are separate.** Stop ends compute after confirmation; the
   full reserved SSD remains billable until Terminate or a future approved policy.
5. **Genuine failure is corrected.** Coresome calculates the actual unserved or
   unsupported interval and uses credit restoration or monetary refund according
   to law and approval, without speculative lost-profit compensation.
6. **Paid balances are not automatically forfeited.** Misconduct may justify
   restrictions and reversal of clearly affected value; it does not create a
   blanket contractual confiscation rule.
7. **Business liability is capped, mandatory liability is preserved.** The
   proposed cap is the greater of USD 100 or the paid/consumed value for the
   affected Service in the preceding 12 months, after excluding non-limitable
   matters.
8. **No US dispute mechanisms.** Romanian/EU consumer and business rights govern.
9. **No compliance marketing.** The framework states measured controls and known
   limits instead of borrowing provider certification or sanitization claims.

## 5. Issues not adopted from the benchmarks

- US arbitration, class-action and jury waivers;
- California/state-US privacy disclosures that have no indicated applicability;
- marketplace/provider liability shifting;
- blanket “we do not access any data” statements;
- broad “no refund ever” language;
- immediate customer deletion or transfer promises that the lifecycle cannot
  prove;
- unsupported uptime, support, security or sanitization guarantees;
- provider certifications copied without an independent Coresome audit; and
- automatic forfeiture of all balances on abuse or account closure.
