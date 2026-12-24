# Credits and hourly pricing

Coresome uses prepaid USD service credits. Credits pay for running GPU time and reserved encrypted storage. The price shown in the accepted deployment quote is the price attached to that reservation.

## Published commercial rates

The table below is read when the page loads from the public pricing endpoint. It is a live view rather than a separate price list embedded in the documentation.

:::pricing-table

Each GPU-hour includes the standard package: up to 8 vCPU, system RAM equal to nominal GPU memory and 20 GiB of encrypted local SSD. CPU and system RAM do not have separate line items. Storage above the included amount is billed per GiB over a documented 720-hour month.

## How the wallet is calculated

Spendable paid credit includes verified purchases, refunds and approved service adjustments. Promotional credit is tracked separately, subject to its grant expiration and consumed before paid credit. Pending usage is the uncharged amount accumulated for active metered resources.

The billing page presents three ideas separately:

- **Paid credit:** prepaid funds from verified payments.
- **Promotional credit:** expiring service credit from an eligible invitation campaign.
- **Pending usage:** metered consumption not yet posted as a final ledger entry.

Available credit is not simply the largest number on the page. It accounts for spendable sources, expiring promotional value and pending usage. When current hourly spending is greater than zero, the dashboard also estimates remaining runtime. If there are no active billable resources, no depletion estimate is invented.

## Running, stopped and terminated states

Provisioning is not charged. GPU billing begins only after the environment is verified and becomes ready for customer use.

While an instance is running, charges follow the immutable pricing and standard-package snapshot in its accepted deployment. Stopping confirms workload shutdown, releases GPU, CPU, RAM and compute ports, and ends GPU billing. The encrypted workspace remains on the same host, and the entire reserved SSD is billed at the storage-only rate.

Starting reacquires compatible GPUs on that host and resumes GPU billing. Terminating ends all billing for the instance and destroys the encrypted workspace. A failed start does not create a fictional running charge; billing reconciliation follows the recorded state transitions and metering intervals.

## Current commercial price

For a current estimate, use the [cost planning calculator](/docs/pricing-calculator) or review the quote in the deployment flow. Quotes include the selected GPU model and count, included package and additional storage. If pricing changes before submission, the old quote is rejected and a fresh one is shown for confirmation.

## Payment currency

Wallet balances and compute prices are always denominated in USD. The billing country determines checkout currency:

| Billing profile | Payment when category is available | Invoice | Conversion shown before checkout |
| --- | --- | --- | --- |
| Romania | RON | RON | Official BNR USD/RON rate and publication date |
| Outside Romania | USD | USD | No USD/RON conversion |

Currency does not determine tax treatment. The checkout review explains whether the selected billing category can be purchased. A profile can be saved for later even if checkout for that category is not currently available, and no order is created in that case.

The active international launch groups are EU individual and non-VAT-registered business profiles under the initial cross-border limit, plus individual and business profiles in Oregon or New Hampshire. VAT-registered EU business reverse-charge profiles are enabled only after the seller's intra-EU VAT registration is recorded. Other destinations are enabled only when their mandatory local registration or tax rule is established.

## Balance notifications

Low-balance messages are usage-aware. They are sent only when active billable workloads or retained storage consume credit. A purchase below a fixed threshold is not, by itself, a low-balance event. An idle workspace with a small or zero balance receives no depletion warning.

During active use, Coresome can warn as available credit falls below the configured threshold, when the estimated remaining runtime is near three hours, and again when it is near one hour. If multiple conditions are crossed during one billing cycle, the highest-priority message is sent instead of a burst. A successful top-up clears resolved warning state; genuine spending that later approaches exhaustion can trigger a new warning.

The dashboard header, billing summary and notification center use the same calculation. The message includes available credit, current hourly spending, estimated runtime, the contributing resources and a link to **Add credits**.

## Exhaustion behavior

When usable credit cannot support continued billing, Coresome applies its exhaustion policy to the affected resources. GPU and compute resources can be stopped while retained storage remains subject to the storage policy. The notification names the resources that were stopped and explains any storage retention that remains. Do not rely on an API call to bypass an exhausted balance; the ledger remains authoritative.

## Refunds and adjustments

Refunds and payment disputes follow provider confirmation and the published [refund policy](/refund-policy). A platform-caused charging error is reconciled against the recorded usage and ledger. Credit adjustments do not rewrite historical invoices. For a payment question, contact `billing@coresome.eu` and include the payment reference, but never include card numbers, CVV values or authentication codes.
