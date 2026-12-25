# Cost planning and calculator

The table uses the published hourly rate for each GPU. The deployment quote shows the included CPU, RAM and local SSD for the selected hardware.

:::pricing-table

## Hourly cost estimate

Select a GPU model, quantity and running time. The calculator multiplies the live GPU hourly rate by the quantity and planned running hours.

:::pricing-calculator

For two GPUs over twelve hours, multiply the GPU hourly rate by 24. Compute charges start only after the instance reaches READY.

## Stop and Terminate

Stop releases compute after confirmed shutdown. New included-resources deployments keep their encrypted workspace at zero ongoing charge under the retention policy. Earlier accepted quotes retain their original terms. Terminate permanently removes the workspace.

See [Credits and hourly pricing](/docs/credits-and-pricing), [Billing and payments](/docs/billing-payments), and the [current GPU rates](/pricing).

## From estimate to deployment

The calculator is a planning aid. Availability and compatibility depend on the exact hardware, environment and GPU count. Check available offers before planning a multi-GPU job. The same GPU model can be available in multiple locations with different free capacity. A deployment requires the selected GPUs to be available together on one host. Each GPU has its own memory, so a workload needs an environment capable of using the chosen devices.

Review the deployment quote to see the hourly GPU total, included CPU and system RAM, and encrypted workspace quota. If the quota or rate changes, review the refreshed quote before submitting again. Credit usage follows recorded compute intervals. Taxes and invoice currency are handled by your billing profile.

For repeated experiments, measure one representative run before budgeting the rest. The GPU clock includes time spent preparing data, loading model weights and waiting between requests while the instance remains ready. Download results before terminating the workspace.
