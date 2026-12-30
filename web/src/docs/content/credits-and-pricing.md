# Credits and hourly pricing

Coresome uses prepaid USD service credits. Credits pay for running GPU time under current deployment quotes. The price shown in the accepted deployment quote is the price attached to that reservation.

## Published commercial rates

The table below is read when the page loads from the public pricing endpoint. It is a live view rather than a separate price list embedded in the documentation.

:::pricing-table

GPU Cloud includes CPU, system RAM and encrypted local SSD in the GPU rate. Choose a total vCPU allocation from the live range at review or keep the balanced default. The current RTX 4090 location includes 20 GiB system RAM per GPU alongside its 24 GB of VRAM. Other offers include system RAM equal to nominal GPU VRAM. The quote gives the actual capacity for the selected hardware. Compute is the only ongoing charge while READY.

## How the wallet is calculated

Spendable paid credit includes verified purchases, refunds and approved service adjustments. Promotional credit is tracked separately, subject to its grant expiration and consumed before paid credit. Pending usage is the uncharged amount accumulated for active metered resources.

The billing page presents three ideas separately:

- **Paid credit:** prepaid funds from verified payments.
- **Promotional credit:** expiring service credit from an eligible invitation campaign.
- **Pending usage:** metered consumption not yet posted as a final ledger entry.

Available credit is not simply the largest number on the page. It accounts for spendable sources, expiring promotional value and pending usage. When current hourly spending is greater than zero, the dashboard also estimates remaining runtime. If there are no active billable resources, no depletion estimate is invented.

## Running, stopped and terminated states

Provisioning is not charged. GPU billing begins only after the environment is verified and becomes ready for customer use.

While an instance is running, charges follow the immutable pricing and standard-package snapshot in its accepted deployment. Stopping confirms workload shutdown, releases GPU, CPU, RAM and compute ports, and ends GPU billing. The encrypted workspace remains on the same host. For new included-resources quotes, the ongoing charge while stopped is zero. Earlier quotes retain their original terms.

Starting reacquires compatible GPUs on that host and resumes GPU billing. Terminating ends all billing for the instance and destroys the encrypted workspace. A failed start does not create a fictional running charge; billing reconciliation follows the recorded state transitions and metering intervals.

## Current commercial price

For a current estimate, use the [cost planning calculator](/docs/pricing-calculator) or review the quote in the deployment flow. Quotes include the selected GPU model and count, included resource package and the GPU hourly price. If pricing changes before submission, the old quote is rejected and a fresh one is shown for confirmation.

## Payment currency

Wallet balances and compute prices are always denominated in USD. The billing country determines checkout currency:

| Billing profile | Payment | Invoice | Conversion shown before checkout |
| --- | --- | --- | --- |
| Romania | RON | RON | Official BNR USD/RON rate and publication date |
| Outside Romania | USD | USD | No USD/RON conversion |

Currency does not determine tax treatment. The checkout review applies the shared tax rule for the selected country and customer classification. A VAT-registered EU business profile requires successful VIES verification before an order is created; other profiles use the applicable shared invoice rule.

International checkout uses shared EU and non-EU rules for every country and customer category. A country does not need a separate approved policy record. VAT-registered EU businesses use reverse charge after VAT-number verification; other non-EU profiles use the shared USD treatment and invoice wording that states what Coresome collects.

## Balance notifications

Low-balance messages are usage-aware. They are sent only when active billable workloads or retained storage consume credit. A purchase below a fixed threshold is not, by itself, a low-balance event. An idle workspace with a small or zero balance receives no depletion warning.

During active use, Coresome can warn as available credit falls below the configured threshold, when the estimated remaining runtime is near three hours, and again when it is near one hour. If multiple conditions are crossed during one billing cycle, the highest-priority message is sent instead of a burst. A successful top-up clears resolved warning state; genuine spending that later approaches exhaustion can trigger a new warning.

The dashboard header, billing summary and notification center use the same calculation. The message includes available credit, current hourly spending, estimated runtime, the contributing resources and a link to **Add credits**.

## Exhaustion behavior

When usable credit cannot support continued billing, Coresome applies its exhaustion policy to the affected resources. GPU and compute resources can be stopped while retained storage remains subject to the storage policy. The notification names the resources that were stopped and explains any storage retention that remains. Do not rely on an API call to bypass an exhausted balance; the ledger remains authoritative.

## Refunds and adjustments

Refunds and payment disputes follow provider confirmation and the published [refund policy](/legal/en/refund-service-compensation-policy). A platform-caused charging error is reconciled against the recorded usage and ledger. Credit adjustments do not rewrite historical invoices. For a payment question, contact `billing@coresome.eu` and include the payment reference, but never include card numbers, CVV values or authentication codes.
