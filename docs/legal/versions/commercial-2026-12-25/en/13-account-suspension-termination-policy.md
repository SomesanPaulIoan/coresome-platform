---
document_id: COR-TERM
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/account-suspension-termination-policy
---

# Coresome Account Suspension and Termination Policy

## 1. Principles

Coresome may restrict an Account or Instance to protect customers,
infrastructure, third parties and legal compliance. Action must be based on a
documented reason, proportionate to the risk and reviewable. A security or
abuse restriction is not a penalty that automatically forfeits paid credit.

This Policy distinguishes:

- a resource-level Stop or quarantine;
- temporary Account suspension or limited access;
- rejection or revocation of an unused invitation;
- voluntary Account closure; and
- permanent termination of an Account or individual Instance.

Terminating one Instance deletes only that selected Workspace and does not
terminate unrelated Accounts, Instances, mining containers or infrastructure.

## 2. Voluntary closure

A customer may request Account closure through `support@coresome.eu` from the
registered email or another authenticated channel established by Coresome.
Before closure, the customer is expected to:

1. export and verify backups of required data;
2. review open usage, Orders and invoices;
3. terminate Instances whose data should be destroyed;
4. resolve any outstanding payment, refund or dispute; and
5. confirm the Account and resources to be closed.

The current implementation has `PENDING`, `APPROVED`, `SUSPENDED` and
`REJECTED` Account states but does not yet provide an automated customer
self-closure state or deletion job. Coresome must implement and validate the
closure workflow before treating this section as complete for consumer
Accounts. Until then, support can record a verified request and perform only
authorized, documented steps; it must not falsely tell a customer that an
Account or Workspace was deleted when the technical cleanup is outstanding.

After a valid closure is completed, access is disabled and the selected
Workspaces are removed through the permanent-termination path. The following
records may remain for the required statutory or legal period: invoices and
tax/accounting evidence, payment and credit corrections, fraud and security
incidents, lawful holds and records necessary to establish or defend a claim.

## 3. Account inactivity

Coresome does not currently claim an automatic inactivity policy that closes
an Account or deletes customer files. An Account can remain approved while it
uses no compute. Inactivity by itself is not misconduct.

Any future automated inactivity closure must use a documented, reviewed period,
give clear advance warning to the Account email and dashboard, provide a
reasonable path to preserve the Account and Data, distinguish an unused public
registration from an active paid Account and preserve mandatory consumer
rights. A failed email alone cannot justify undisclosed destruction.

## 4. Payment failure and insufficient balance

A failed, cancelled or declined payment does not create credit and does not by
itself terminate the Account. If a paid balance is insufficient to sustain an
open resource, Coresome may request a controlled Stop and send the applicable
warning. The Workspace remains available under stopped storage until Terminate
or an approved retention action.

An unresolved payment dispute, chargeback or negative balance can restrict new
purchases or deployments while Coresome verifies the payment. The restriction
should be limited to the amount, Order and risk involved. A confirmed
chargeback is debited only after provider verification; paid credit unrelated
to the disputed Order is not automatically confiscated.

## 5. Security incidents and compromise

Coresome may immediately revoke sessions and keys, restrict browser tools,
stop a compute Instance, prevent new deployment or suspend the Account when:

- an Account or SSH key is compromised;
- an attacker is using reserved resources;
- an Instance is attempting to reach a host, another tenant or an internal
  service;
- a kernel, driver or container escape is suspected;
- malware, phishing, credential theft or a denial-of-service is active;
- a personal-data breach requires containment; or
- Coresome cannot safely determine which resource is causing harm.

The immediate action will be no broader than necessary in the circumstances.
Coresome will notify the customer as soon as a notice can be sent safely and
provide a secure review channel. The customer must not try to bypass the
restriction while containment is active.

## 6. Fraud, abuse and material breach

Coresome may suspend or terminate an Account for:

- payment fraud, stolen funds, repeated chargebacks or deliberate evasion;
- credential or invitation trading;
- attempts to escape isolation, attack another customer or compromise the host;
- malware, botnets, phishing, unauthorized resource use or DDoS;
- illegal content or activity, serious intellectual-property infringement or
  unlawful exploitation of personal data;
- promotion duplication or automation that defeats eligibility controls;
- deliberately bypassing billing, resource limits or security gates;
- a sanctions, export-control or legal prohibition; or
- another serious or repeated material breach after a lawful opportunity to
  cure where one is reasonably available.

Before non-emergency action, Coresome will identify the relevant conduct and
give the customer a reasonable opportunity to explain or cure where that does
not create continuing harm. A minor isolated issue should be handled through
notice, warning or temporary restriction.

## 7. Existing workloads and data

When practical before a non-emergency suspension, Coresome will allow the
customer sufficient access to stop workloads and download important files. A
suspension generally removes authenticated access to compute and may prevent
new deployment. It does not automatically delete retained Workspaces unless
the applicable Terms, a lawful retention action or a confirmed permanent
termination requires it.

In an emergency, Coresome may stop the workload immediately and preserve the
Workspace. The customer can later receive a safe file-download window if the
data is not part of the offending conduct, prohibited by law or subject to an
approved hold. A malicious payload must not be downloaded through Coresome to
create additional risk.

Coresome will record which resources were stopped, which GPU claims were
released, which storage remains retained and whether mining recovery was
confirmed. Uncertain cleanup stays fenced and is reconciled before reuse.

## 8. Remaining paid and promotional balances

Paid credit is not automatically confiscated on suspension or closure.

- **Temporary suspension for investigation or correctable breach:** paid
  credit remains on the ledger, subject to a proportionate hold only for the
  disputed or unrecovered value. After review, available credit is restored
  unless law or a verified payment reversal requires otherwise.
- **Closure without customer fault or service discontinuation:** unused paid
  credit attributable to the terminated service is restored or refunded to the
  extent required by the accepted contract and mandatory law.
- **Termination for fraud, unauthorised funds or an unlawful transaction:**
  Coresome may reverse the verified affected value and restrict related
  balances. It will not assume that all customer funds are fraudulent without
  evidence.
- **Termination for serious misconduct unrelated to payment:** Coresome will
  retain the ledger record, verify unused paid value and assess any lawful
  refund or monetary obligation. A contractual forfeiture is not imposed
  merely because this Policy uses the word “termination”.

Unused promotional credit may be removed on Account closure or termination
because it is not customer money and has no cash value. Paid credit is treated
differently and is not converted into promotional credit.

## 9. Appeals and review

A suspended customer may send a factual response to `support@coresome.eu`. A
different reviewer with appropriate authority should reassess non-emergency
decisions, including the evidence, whether the action was proportionate, the
status of paid credit, the recovery of data and the next step. The original
administrator should not be the sole reviewer of a serious adverse decision
where separation is practical.

An appeal must not create a new attack surface or delay containment. Coresome
may require verification of the Account email, a safe technical statement and
confirmation that an offending workload has been stopped. Coresome will not
require the release of another customer's data, and a review is not a waiver
of the customer's right to contact an authority or court.

## 10. Notice and completion

An enforceable termination notice identifies the Account or resource, the
material reason, effective time where practicable, access and data-recovery
steps, treatment of balances and review route. Emergency notice may be given
after initial containment.

Termination is complete only when the control plane records the desired and
confirmed result, access is revoked, the selected resource is cleaned as
authorized and any required owner notice or balance action is recorded. A
support ticket or status change alone is not used as evidence that an
encrypted Workspace was deleted.
