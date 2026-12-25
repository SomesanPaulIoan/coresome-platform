---
document_id: COR-PROMO
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/promotional-credit-invitation-terms
---

# Coresome Promotional Credit and Invitation Terms

## 1. Character of a promotional grant

Coresome may issue invitations linked to promotional USD service credit for an
approved campaign or cohort. Promotional credit is a limited service
entitlement. It is not money paid by the customer, a bank balance, a
withdrawable deposit, an investment product or a general-purpose payment
instrument. A promotional grant does not represent a customer payment and does
not create a right to cash redemption.

Promotional credit is recorded separately from paid USD service credits. When
paid and promotional credit are both available, valid active promotional credit
is generally consumed before paid credit under the implemented campaign and
ledger rules. Earlier-expiring eligible promotional grants are applied first.

## 2. Invitation redemption

An invitation may be created for a specific campaign with:

- a promotional amount;
- an invitation-expiry period;
- a separate promotional-credit-expiry period;
- an optional email binding;
- a campaign invitation limit, redemption limit and aggregate face-value limit;
  and
- notes, eligibility restrictions and internal controls appropriate to the
  campaign.

The invitation code is a one-time secret. Only a hash is retained. A customer
must not publish, sell, forward or reuse an invitation code. Registration with
an invitation may create a pending Account; compute remains unavailable until
email verification and operator approval are satisfied. Redemption and
eligibility are checked in one database transaction so that a duplicate or
concurrent request cannot create a second grant.

An invitation can be revoked before use, may expire, and may fail if the email,
campaign, Account status or eligibility requirement does not match. One Account
is generally limited to one initial promotional grant. Coresome may reject a
duplicate Account or false identity created to repeat a promotion.

## 3. Expiry and use

The invitation expiry controls when the code must be redeemed. The
promotional-credit expiry controls when the resulting credit must be consumed.
They are separate dates. The applicable campaign records both, and the customer
should review the dates in the dashboard before use.

Promotional credit may be used only for services and pricing categories that
the campaign permits. It cannot be exchanged for money, converted into paid
credit, transferred to another customer, used as a deposit, or represented as
the customer's own payment. A refund to the payment method that funded a
mixed balance is calculated only for money actually paid and not for
promotional value.

Unused promotional credit expires at the recorded time. Expiry creates a
separate ledger event and does not create a monetary refund claim. Expired or
revoked credit is removed from spendable balance and estimated runtime.

## 4. Consumption priority and corrections

The active promotional ledger records grants, consumption, reversals and
expiry. If a usage correction restores a charge, Coresome follows the source
record so the original funded and promotional portions are not moved into
paid credit merely to avoid expiry. The correction must preserve the customer's
lawful rights and must not create duplicate value.

A promotional grant cannot be used to defeat a mandatory monetary remedy. If a
legal refund or credit correction relates to an earlier mixed purchase, the
calculation distinguishes verified paid money from promotional entitlement.

## 5. Campaign controls and abuse prevention

Campaign parameters may limit:

- eligible dates and email domains;
- total invitation codes and redeemed grants;
- aggregate promotional face value;
- one grant per Account, person or eligible organisation; and
- the credit amount, expiry and service scope.

The limits protect campaign budgets and prevent duplicate or inflated grants.
They do not limit mandatory consumer rights. A change to a campaign is not
applied retroactively to a validly issued grant unless law requires it. An
administrator must record campaign activation, disablement, archive, grant and
revocation with an audit event.

Abuse includes creating duplicate Accounts, forging an invitation, sharing a
personal campaign in breach of its terms, automating redemption after a
restriction, using another person's identity or exploiting an error to obtain
more credit than intended. Proportionate controls may include rejection,
revocation of unused invitations, restriction of promotional credit,
investigation and suspension or termination under the Account Policy.

A validly redeemed promotional balance is not confiscated solely because an
unrelated campaign ends. Unused invitations and grants can be affected only
under the recorded campaign terms, a justified anti-abuse decision or law.

## 6. No cash redemption and account termination

Promotional credit cannot be redeemed, sold, inherited, transferred or
exchanged for cash. It has no standalone monetary value on account closure.
Coresome may remove unused promotional credit when the ending campaign date
arrives, when the Account is closed, when the grant is lawfully revoked for
abuse or when a legal restriction prohibits continued use. This does not reduce
a customer's unused paid balance or mandatory monetary rights.

If Coresome discontinues a campaign before an otherwise valid grant expires,
it will state the reason and treat affected customers consistently. It will
not falsely describe the promotional grant as refundable money.

## 7. Changes and campaign termination

Coresome may add, pause, disable or terminate a future or unclaimed campaign
when the budget, eligibility, product qualification or legal basis changes.
No new invitation is issued from a disabled campaign. Existing auditable ledger
records remain, and a valid grant is handled under its recorded terms unless
modification is required by law or necessary to prevent continuing abuse.

A promotion is not a guarantee that capacity, price, model availability or
technical eligibility will remain unchanged. Promotional credit does not
override a host's capacity, security gates, export/sanctions restrictions or
safe-minimum resource policy.
