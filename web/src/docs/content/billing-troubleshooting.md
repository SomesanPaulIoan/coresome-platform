# Billing troubleshooting

Billing states are based on the verified payment ledger and resource lifecycle. The browser return page, your bank notification and the Coresome dashboard can update at different times. Use the dashboard status before trying again.

## Payment is pending

**Symptoms:** Revolut shows a completed or processing payment, but Coresome still says pending or the balance has not changed.

**Likely causes:** provider confirmation has not arrived or has been delayed; the checkout was closed before the provider finalized it; the browser returned early; or the payment is under provider review.

**Safe steps:**

1. Refresh the billing page and wait for the order to settle.
2. Do not start another checkout for the same order while it is pending.
3. Record the payment reference, time and exact USD credit amount.
4. If the provider says completed and Coresome stays pending for longer than expected, contact `billing@coresome.eu`.

Credit is never granted from a browser redirect alone. A delayed provider event is reconciled on the server, and a duplicate event is idempotent. Do not send card numbers or authentication codes in a support request.

## Payment declined, cancelled or expired

A declined payment means the provider did not authorize it and Coresome does not grant credit. Check your billing profile and payment method, then start a new purchase when you are ready. A cancelled session means checkout was closed; an expired session means the provider session can no longer accept payment. Neither event should leave an order that can be paid twice.

If a payment method was charged but Coresome shows declined or cancelled, do not pay again. Send the provider reference and timestamp to `billing@coresome.eu` so the provider state can be reconciled.

## Wrong currency or exchange rate

Wallet credits are always USD. A Romanian billing profile pays and invoices in RON using the official BNR USD/RON snapshot shown in the checkout review. A profile outside Romania pays and invoices in USD without a USD/RON conversion. If the review screen shows a different currency or profile than you expected, go back and correct the saved billing profile before continuing. Do not proceed with a checkout quote you do not understand.

An exchange-rate snapshot is immutable for the order. A later BNR rate does not rewrite a completed order or invoice.

## Missing invoice or PDF

An invoice can be **ISSUED** while its original PDF is still **Preparing**. The payment is real even though the download button is not enabled yet. Coresome retries retrieval of the original provider document; it does not create a replacement invoice.

If **Download PDF** remains unavailable, note the invoice number and the time of the last attempt. If the PDF is available but the email did not arrive, check spam, confirm the email in the immutable billing snapshot and use **Resend invoice**. Resend sends the same original PDF and is rate limited. If the invoice is missing entirely, contact `billing@coresome.eu` with the payment reference, and never ask support to issue a duplicate invoice before reconciliation.

## Purchased $5 and received a low-balance warning

A purchase is not a low-balance event. With no running or retained billable resource, the dashboard should show no active spending rate, no depletion estimate and no low-balance banner. If a warning appears after a top-up, refresh once and check the billing page for an active instance, stopped storage or pending usage. A real ongoing charge can still produce a warning; a purchase alone cannot.

Send the account email, UTC time and screenshot of the billing summary to `billing@coresome.eu` if an idle account still shows a warning. Do not include payment authentication details.

## Balance does not match expected usage

Compare the billing summary with instance events: provisioning is not billed, running GPU time begins at readiness, Stop ends GPU charges, and retained SSD continues while stopped. Pending usage is shown before it is finalized. Check for more than one instance, a stopped instance's storage or a promotional grant that expired.

Open a reconciliation request with the affected time range, instance IDs and the amount you expect. Do not modify an invoice or create a payment to test the balance. Coresome reconciles provider, invoice and ledger records without duplicating a correct charge.

## Automatic stop or exhausted credit

Review the email or notification for the resources stopped and any storage retention still in effect. The notification explains whether only compute stopped or whether storage remains billable. Add credit only when you want to resume work. Starting after exhaustion can require compatible GPUs on the original host.

For policy details, read [Billing and payments](/docs/billing-payments), [Invoices and billing profiles](/docs/invoices) and [Credits and hourly pricing](/docs/credits-and-pricing). For an unresolved financial issue, use `billing@coresome.eu`; use `support@coresome.eu` for a CUDA, SSH or storage-access problem.

## Compare a job with its rental

A generation estimate covers the measured job time multiplied by the signed hourly rate and divided by 3,600. READY usage can also include loading, reviewing the output and time between jobs. Check the billed intervals and storage terms in your instance details. Ending a stream or closing a browser tab leaves the rental running. If a charge looks wrong, send support the time range and invoice reference. Keep credentials and project media private.
