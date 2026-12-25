---
document_id: COR-PAY
package_version: commercial-2026-12-25-phase17-2
version: commercial-2026-12-25-phase17-2
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/payment-billing-credit-policy
---

# Coresome Payment, Billing and Service Credit Policy

This Policy forms part of the Coresome Terms of Service and explains how
prepaid USD service credits are purchased, recorded, consumed, adjusted and
reversed. It also states when each implemented Instance and storage state is
billable. The accepted quote and immutable pricing snapshot govern the amount
and resources for that transaction.

## Included resources for new deployments

The included-resources policy applies to new deployments quoted from the effective UTC timestamp shown with the applicable pricing policy. Each rented GPU includes up to 8 vCPU, based on the host’s reserved and usable CPU capacity, and system RAM equal to its nominal VRAM unless the quote specifies a different package for that location. The current RTX 4090 location includes 8 vCPU and 20 GiB system RAM per GPU, with 24 GB of VRAM on each GPU. The accepted quote shows the exact allocation, and current workloads keep their allocated resources. Coresome assigns encrypted local SSD from the host’s measured capacity after reservations, infrastructure requirements and a minimum 20% filesystem reserve. The accepted quota is preserved for the instance through Stop and Start. Filesystem and encryption metadata reduce usable file space within the quota. Only GPU compute is charged after readiness and until confirmed shutdown. A stopped workspace under this policy incurs no ongoing charge and remains subject to the disclosed retention and deletion rules. Earlier accepted quotes and recorded charges retain their original terms.


## 1. Service credits and their legal character

Coresome customers purchase prepaid USD-denominated service credits for
eligible computing and storage services. A paid credit balance is an internal
service entitlement recorded in the customer's ledger. It is not a bank
deposit, electronic-money account, investment product, security, interest-
bearing balance or general-purpose payment instrument. Coresome does not pay
interest and does not provide a general cash-withdrawal function.

Paid service credits are personal to the Account. They cannot be transferred,
traded, resold, assigned or exchanged between customers, except by a valid
legal succession approved by Coresome and consistent with applicable law.

Populated paid and promotional balances are recorded separately. Paid credit
comes from a verified payment or a documented paid-balance correction.
Promotional credit comes from an approved invitation or campaign and retains
its campaign expiry, restrictions and non-cash character. Promotional credit
is not money paid by the customer and is not refundable merely because it is
unused.

## 2. Paid-credit purchases

Before checkout, Coresome presents:

- the requested USD credit amount;
- the checkout currency and final amount payable;
- the subtotal and tax amount or approved tax treatment;
- any USD/RON conversion rate, publication date and source snapshot;
- the billing-profile information used for the quote;
- the applicable credit limits and payment method; and
- the terms and policy versions that the customer must accept or acknowledge.

Romanian billing profiles pay in RON using the official BNR USD/RON reference
rate captured for the immutable quote. The rate is an official reference used
for the disclosed conversion, not an estimate of a card scheme's own exchange
rate. Profiles outside Romania pay directly in USD. Coresome does not infer a
customer's tax residence or classification from IP address or browser
language. The customer must provide accurate billing and tax information.

The quote fixes the credit amount, currency, subtotal, tax treatment, final
amount, tax-policy record, exchange-rate snapshot and expiry. A later exchange
rate or tax-policy change does not alter an accepted quote. An expired or stale
quote must be recalculated and reviewed again before Order creation.

Card details are entered only on the Revolut Hosted Checkout page. Coresome
does not collect or retain payment-card numbers, card security codes or Revolut
login credentials. Returning from the hosted page, receiving a browser success
message or opening another tab does not prove payment and does not create
credit.

## 3. Payment verification and duplicate protection

Coresome credits a balance only after the payment provider's authoritative
server-side status confirms the exact Order, currency and amount and the local
payment records are reconciled. Provider webhooks are authenticated. Customer
redirects and client-side claims are not financial authority.

Payment orders use unique references and idempotency controls. A replay,
duplicate webhook, browser refresh, repeated return page or retried provider
request must not create duplicate credits. A correctly completed purchase
creates one credit effect, one matching invoice record and, where enabled, one
invoice. Ambiguous provider responses are held for reconciliation rather than
credited twice or treated as final failure.

If a customer believes a payment is missing, duplicated or incorrectly
calculated, they should not immediately open a second payment. They should use
the original Order reference and contact `billing@coresome.eu`.

## 4. Consumption and credit application (earlier pricing snapshots)

Consumption is deducted from service credits according to the authoritative
metering records and accepted price snapshot. GPU prices, included CPU and RAM,
included storage and additional SSD follow the exact quote shown for the
Instance. CPU and RAM are included in the GPU package and are not billed as
separate per-hour add-ons unless a future written order expressly says so.

The currently implemented pricing engine may offer the following service
components, as reflected in each quote:

| Component | Running treatment | Stopped treatment |
| --- | --- | --- |
| GPU compute | Charged at the accepted USD GPU rate for billable GPU-seconds | No GPU, CPU or RAM charge after confirmed Stop |
| CPU and system RAM | Included in the accepted GPU package | Released at confirmed Stop; no charge |
| Included local SSD | Included while the corresponding GPU reservation is active | Included allowance no longer applies after Stop |
| Additional local SSD | Charged for reserved capacity above the included amount, prorated by hour | Becomes part of full retained SSD capacity and follows stopped storage |
| All retained local SSD | No separate full-capacity charge while the GPU reservation is active | Charged on the entire reserved SSD at the stopped-storage rate |

The public rate of `$0.03` per GiB per documented 720-hour month is a policy
rate for local SSD only when that rate is also present in the accepted quote.
It is not a promise of a permanent price. Storage is measured in bytes at the
ledger boundary and charged for reserved capacity, not merely bytes used.
Coresome does not overcommit storage beyond the scheduler's qualified capacity
and infrastructure margin.

Active promotional grants are applied before paid credit where the recorded
campaign rules permit. Expiring promotional credit with the earliest valid
expiry is consumed first. Expired, revoked or ineligible credit is excluded
from spendable balance. If a consumption correction reverses a charge, the
ledger restores paid usage before promotional usage only where the original
source rules and campaign record support that result.

## 5. Billing by lifecycle state (earlier pricing snapshots)

The implemented service-credit model is:

| State or event | Compute and running-storage billing | Retained-storage billing |
| --- | --- | --- |
| Invitation, account registration, quote and rejected payment | None | None |
| Provisioning before `READY` | None | None |
| Failed provisioning before `READY` | None | Only an already existing Workspace subject to the Storage Policy |
| `READY` | GPU rate for billable time plus billable additional SSD | No separate stopped-storage charge |
| `STOPPING` pending confirmed shutdown | Continues only until confirmed shutdown is recorded | Full stopped-storage charge begins at confirmed Stop for a storage-only Instance |
| `STOPPED` with retained storage | None | Entire reserved SSD at the accepted stopped-storage rate |
| Failed Start from `STOPPED` | None | Storage-only billing continues; no compute interval opens |
| Start reaches `READY` | New compute interval and running-storage treatment begin | Stopped-storage interval closes without a gap or duplicate charge |
| `RESTARTING` / restart transition of a running Instance | The current compute interval closes at confirmed shutdown; a new one begins only on return to `READY` | Stopped-storage applies during the confirmed stopped phase and ends on return to `READY` |
| `TERMINATED` | Closed at confirmed shutdown or termination boundary | No further storage charge; the selected workspace is removed under the Storage Policy |

Grandfathered pricing snapshots retain the stop and billing terms accepted for
those Instances. They are not silently repriced or converted to a later model.

Reserved resources can be billable while the customer's application is idle,
waiting for data, blocked by its own code or unable to use the GPU. The
customer remains responsible for using Stop when compute is no longer needed.
Stop does not by itself remove retained storage; permanent removal requires
Terminate or an approved retention action described in the Storage Policy.

## 6. Metering precision and ledger records

Coresome uses exact decimal or integer-unit arithmetic for service credits and
prices. Compute is calculated from verified billable intervals and GPU-seconds.
Running and stopped storage use independent lifecycle intervals. Open usage is
an estimate and can change until its interval closes; closed usage is
idempotent and cannot be posted twice for the same interval and charge type.

Each account history distinguishes purchases, compute consumption, storage
consumption, promotional grants, promotional consumption, promotional expiry,
adjustments, refunds, chargebacks, corrections and reversals. Corrections
preserve the original record and create a new linked entry where the ledger
design permits. Records required for accounting, fraud prevention, dispute
handling or statutory compliance are not erased merely because a customer
closes an Account.

## 7. Balance protection and notification

Before starting compute, Coresome checks whether the configured minimum
deployment reserve is available after open usage and immediate reserve
requirements. The exact reserve is an operational safety control; it is not a
promise that the balance will fund a particular runtime.

For active spending, Coresome may notify the customer when the balance is low,
when estimated runtime approaches a configured threshold or when spendable
credit is exhausted. An idle balance below a warning threshold is not treated
as active consumption. Remaining-runtime estimates are estimates based on the
currently open resources and can change with prices, storage, timing,
promotional expiry or corrections.

When spendable credit cannot sustain the open resource, the reconciler can
request a controlled Stop. A Stop ends compute only after shutdown is confirmed
and preserves the Workspace under the Storage Policy. Zero credit does not
silently create free compute, cancel properly accrued charges or by itself
destroy customer files. Automatic deletion for non-payment is not currently
enabled; any future non-payment deletion must use an approved, disclosed policy
and mandatory notice.

## 8. Invoices, tax and receipts

Coresome uses SmartBill to issue documents under its dedicated `CORE` series
when invoicing is enabled. An invoice records the customer, seller, Order,
currency, amount, tax treatment and document number required by the approved
fiscal policy. Coresome does not claim a tax registration that it does not
hold.

ZECE LA GRILE S.R.L. was not registered for standard Romanian VAT in the
verified company record checked on 20 December 2026 and confirmed by the owner
on 24 December 2026. The applicable invoice wording still depends on the
verified customer profile and an approved tax policy. VAT-registered customers
must provide a valid identifier where validation is required. Reverse-charge
or no-destination-tax wording does not assert that Coresome holds a foreign
tax registration or relieve the customer of tax obligations imposed on it by
law.

If an invoice is delayed, the document status, original SmartBill PDF and email
delivery status are tracked separately. A temporary email or PDF failure does
not prove that the payment or invoice is absent. The customer can retrieve an
available original through the authenticated billing page or request help.

## 9. Failed payments, cancellations and provider disputes

A failed, declined, cancelled or expired checkout does not add credit. If the
provider later supplies an authoritative successful state for a still-valid
Order, Coresome reconciles the verified result exactly once. A customer should
not retry an uncertain Order repeatedly.

When a bank, card issuer, Revolut or other authorised payment service opens a
chargeback or dispute, Coresome may hold, restrict or debit the corresponding
credit while preventing additional consumption. A confirmed reversal creates a
proportional ledger debit even if the resulting paid balance is negative. An
affected running Instance is stopped when continuous operation would increase
the unrecovered balance. Evidence and any available funds are handled through
the documented review rather than by automatic confiscation of unrelated paid
credit.

Coresome may ask for non-sensitive Order information but will not ask a customer
to disclose full card numbers, security codes, passwords or one-time codes.

## 10. Financial corrections

Coresome corrects verified metering, pricing, tax, conversion, duplicate-posting
or payment errors transparently. The correction records the original entry,
the reason, the affected account and the resulting balance. A service-credit
adjustment is made where the customer is entitled to continued use of the
service value or where the accepted policy permits it. A monetary refund is
made where the customer is legally entitled to one or where an authorised
voluntary refund is approved under the Refund Policy.

A correction is not compensation for a separate loss, a guarantee that an
external provider will reverse a transaction, or a double payment. Coresome
will avoid duplicate compensation for the same incident.

## 11. Changes to this Policy

A new price or billing-policy version applies to new quotes and Orders after
its stated effective date unless the customer affirmatively accepts a broader
change. Existing accepted pricing and standard-package snapshots remain tied
to their Orders. A change required by tax, accounting or other mandatory law
applies from the required date and may require document correction without
retroactively rewriting an unaffected Order.
