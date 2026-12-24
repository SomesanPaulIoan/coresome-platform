# Invitations and promotional credits

Coresome can offer selected users promotional service credit through an invitation campaign. Promotional credit is a genuine USD-denominated service entitlement for qualified compute. It is not cash, a withdrawable balance or transferable property.

## How an invitation works

An administrator creates an invitation with a campaign name, credit amount, invitation expiration and promotional credit expiry. It can be bound to an email address and is intended for one redemption. The link contains a high-entropy token; treat it like a password and do not post it publicly.

When you open the invitation, register with the intended email and complete verification. The invitation can create a pending account, but compute access still requires the account to be approved. A code cannot be redeemed by a different account after it has been used.

Credits are shown separately from paid credit in the wallet and history. A grant is limited to one eligible account per campaign policy and cannot be earned again by retrying the same request, opening several tabs or replaying a redemption call. Redemption and account eligibility are checked in one transaction, so a concurrent retry cannot grant twice.

## Expiration and spending order

The invitation expiration controls how long the code can be redeemed. The promotional credit expiration controls how long the resulting credit can be spent. These are different dates and are shown in the billing dashboard after redemption.

When paid and promotional credit are both available, promotional credit is consumed first where the approved commercial policy applies. Expiring promotional value is included in the available-credit and remaining-runtime calculations, so an estimate does not assume that expired promotional value will still be usable later.

Promotional credit:

- is not withdrawable;
- cannot be transferred to another account;
- cannot be refunded as cash;
- cannot be converted into paid credit;
- cannot be used to pay taxes, invoices or an unsupported checkout category;
- expires on the recorded date even if part of the grant is unused.

## Eligibility and limits

A promotion may be limited to an email domain, a person, a campaign, a maximum number of invitations, a maximum number of redemptions or one grant per eligible account. Not every account will be eligible for every campaign. A saved billing profile and an unredeemed invitation are unrelated: saving a profile never grants promotional credit, and redeeming a code never creates a payment order.

Coresome may revoke an unused invitation before redemption or suspend a campaign if it is configured incorrectly. Once a grant is validly redeemed, the balance is governed by its recorded expiration and the commercial terms in force at redemption. Promotional credit is not a guarantee of continued capacity or future pricing.

## Using the credit

Select a qualified GPU or application and review the deployment quote. Promotional credit appears in the wallet breakdown and is applied through the normal paid-credit ledger rules. There is no separate promotional checkout shortcut and no way to turn it into a cash refund. If a promotional grant expires while an instance is running, the next billing cycle recalculates available credit and may notify you or apply the normal exhaustion policy.

The dashboard transaction history distinguishes grants, expirations and usage deductions. If an invitation link was used in error or you do not recognize a grant, contact `support@coresome.eu` without sharing the full link token. For paid funding, read [Billing and payments](/docs/billing-payments); for invoice handling, read [Invoices and billing profiles](/docs/invoices).
