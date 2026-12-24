# Cost planning and calculator

Use the calculator below to plan from the current public price list. The figures are retrieved from Coresome's public pricing endpoint when the page loads; they are not copied into a static table that can silently become stale.

:::pricing-table

## Hourly cost estimate

The calculator applies the selected hourly GPU rate to the requested count and hours, then adds any additional SSD above the included amount at the published 720-hour storage rate. CPU and system RAM are included in the standard package and are not added as separate charges.

:::pricing-calculator

The calculator shows an estimate, not a checkout quote. A deployment quote can include a capacity-balanced CPU/RAM package, a pricing version change, additional storage and the exact metering intervals for the selected lifecycle. The accepted deployment quote is authoritative.

## Worked example

To calculate a workload by hand:

1. Find the hourly rate for the chosen GPU model.
2. Multiply by the number of same-host GPUs.
3. Multiply by the planned running hours.
4. Subtract included storage (`20 GiB × GPU count`; the live policy displays the exact included amount) from the selected total SSD.
5. Add additional storage: `extra GiB × rate per GiB per 720 hours × running hours / 720`.
6. If the instance will be stopped, add retained storage: `total reserved GiB × storage rate × stopped hours`.

For example, if the live table shows an hourly rate for your selected GPU, a two-GPU instance uses `2 × rate` while running. A 12-hour run is `2 × rate × 12`. The calculator above performs this arithmetic using the same live values so the example does not require embedding a fixed currency amount in this guide.

Daily and 30-day totals are continuous-use projections. They do not include discounts, taxes, promotional expiry, idempotent payment conversion or idle time after you forget to stop an instance. Daily and monthly values are displayed for comparison rather than as a reservation or invoice.

## Plan for Stop and Terminate

Running compute and reserved storage are different charges. Stopping releases the GPUs and stops GPU billing, but the entire reserved encrypted SSD stays on the host and continues to be billed at the storage-only rate. Terminating removes the workspace and ends storage billing.

If a workload will be idle for a long time, download the files and terminate when you no longer need them. If you want to resume later, compare the retained-storage cost with the cost of uploading the files again. Storage above the standard package can be reduced only through a supported lifecycle or storage operation; do not assume Stop reduces it automatically.

For the exact pricing and tax terms, see [Credits and hourly pricing](/docs/credits-and-pricing), [Billing and payments](/docs/billing-payments), and the public [pricing page](/pricing).
