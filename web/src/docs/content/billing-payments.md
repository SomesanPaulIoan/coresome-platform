# Billing and payments

Coresome uses a prepaid USD wallet. You purchase service credit before launching paid resources, and usage is deducted from the eligible credit sources as the instance is metered. The wallet is separate from a bank or card stored by Coresome: card and bank authentication happen on Revolut's Hosted Checkout page.

## Wallet model

The billing dashboard shows these components separately:

- **Paid credit:** verified money placed into service credit.
- **Promotional credit:** an expiring service entitlement from an eligible invitation or campaign.
- **Pending usage:** consumption recorded for running resources that has not yet become a finalized ledger entry.
- **Available credit:** spendable value after applying credit-source rules and pending usage.

Paid and promotional credit are never merged into a single opaque balance. Promotional credit is consumed before paid credit where the approved commercial policy applies, and its expiry is included when calculating available value. Neither kind is withdrawable or transferable.

![Coresome wallet and billing summary](/docs/screenshots/billing-dashboard-light.png)

## Buying credits

1. Open **Usage & billing** and choose **Add credits**. The flow starts with the credit amount, not a saved payment method or credit purchase assumption.
2. Choose an amount of USD service credit and continue.
3. Select an existing billing profile or enter billing details.
4. Review the exact checkout quote: service credits, payment amount and currency, tax treatment where applicable, exchange-rate snapshot for Romania and the accepted terms.
5. Continue to **Revolut Hosted Checkout**. Complete payment on Revolut's page.

![Add credits amount selection](/docs/screenshots/add-credits-dark.png)

The checkout return page is not proof of payment. Credit is added only after Coresome receives and verifies the authoritative server-side payment state, checks currency and amount, matches the order to the immutable quote, and posts an idempotent ledger entry. Refreshing or repeating the browser return cannot add the same credit twice.

## What happens after verified payment

After server verification completes, Coresome adds the purchased credit once, queues the corresponding SmartBill invoice, records the provider-confirmed invoice collection, retrieves the original SmartBill PDF and sends the billing confirmation email with that original document attached. Invoice issuance, PDF retrieval and email delivery have separate statuses, so a temporary PDF delay does not imply that the payment or invoice is missing. The billing dashboard shows the exact state and enables **Download PDF** only after the verified original file is available.

## Currency rules

The service-credit denomination is always USD.

| Billing profile | Payment currency | Invoice currency | Exchange rate |
| --- | --- | --- | --- |
| Romania | RON | RON | Official BNR USD/RON snapshot shown before checkout |
| Outside Romania | USD | USD | No USD/RON conversion |

Currency does not decide tax treatment. The review step shows the final tax and total for the selected billing category. A billing category that is not currently available cannot proceed to payment; no order is created. You can still save a profile for another purchase later.

:::note Checkout availability follows the billing category
The currency table describes Coresome's currency policy. An approved account can currently use Romanian individual and business profiles with RON checkout; EU individual profiles and non-VAT-registered EU business profiles with direct USD checkout under the initial cross-border limit; and individual or business profiles whose U.S. state is Oregon or New Hampshire. VAT-registered EU business reverse-charge checkout remains unavailable until the seller's intra-EU VAT registration is recorded. Other destinations remain unavailable until their mandatory local registration or tax rule is established. When a profile is not available, the selector says so and keeps **Review final amount** disabled.
:::end

## Payment outcomes

Payments have explicit states:

- **Completed:** the provider has verified the successful payment and the matching credit has been posted once.
- **Pending:** the provider has not yet given a final successful outcome. Do not submit another payment for the same order while it is pending; refresh the payment history or wait for the session to resolve.
- **Declined:** the provider rejected the payment and no credit is added.
- **Cancelled:** the customer left or cancelled the checkout. No credit is added.
- **Expired:** the checkout session is no longer payable. Start a new purchase if you still need credit.

Only one active checkout attempt should be used for an order. Repeating a form submission, opening several checkout tabs or replaying a provider event must not create duplicate credits. A duplicate order is not the same as a pending payment; review transaction history before retrying.

## Pending usage and balance notifications

Running resources can have pending usage between reconciliation cycles. The billing summary shows that amount separately and explains the available balance after pending usage. A small wallet balance by itself is not a warning when no resource is spending money.

Low-balance notifications are based on ongoing billable usage:

1. a balance that falls below the configured warning level while consumption is active;
2. estimated remaining runtime near three hours;
3. estimated remaining runtime near one hour;
4. exhaustion when the actual policy is executed.

If several thresholds are crossed in one cycle, the highest-priority warning is sent. An idle account with zero hourly spending receives no low-balance warning simply because its balance is $5 or less. After a top-up, the resolved warning state is cleared. Genuine later spending can rearm the warning.

When hourly spending is greater than zero, the dashboard shows an estimate based on available credit divided by current hourly spending. The estimate includes the active GPU, retained storage and other billable resources currently recorded. It is an estimate, not a promise of exact runtime: usage, storage and timing can change. The message also links to **Add credits** and names the resources contributing to the rate.

## What happens when credit runs out

The exhaustion policy acts on the actual billable resources. Running compute is stopped when usable credit cannot sustain it, and the notification explains which resources were stopped. Storage may remain subject to the retention and storage-only policy; it is not silently converted into free credit. Use the dashboard and notification details to understand what happened before restarting or purchasing more credit.

## Payment history and requests

Payment history records the date, USD credit purchased, actual amount and currency paid, provider status and matching invoice. Invoice rows provide download or resend actions when the original document is available. This history is customer-scoped; another account cannot obtain it by changing an identifier.

If you open a billing request, use `billing@coresome.eu`, include your payment reference and the exact symptom, and omit card numbers, CVV values, bank passwords or one-time authentication codes. Refund and dispute handling is described in the [refund policy](/refund-policy) and requires provider confirmation before a ledger correction is final.
