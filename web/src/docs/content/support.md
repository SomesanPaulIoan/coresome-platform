# Contacting support

Choose the mailbox that matches the problem and include enough non-sensitive detail to reproduce it. Coresome does not publish a guaranteed response time or service-level commitment.

## Public contact options

- **`support@coresome.eu`** — account access, GPU deployment, SSH, File Manager, JupyterLab, application, storage and security reports.
- **`billing@coresome.eu`** — payments, credits, invoices, PDF delivery, refunds, disputes and balance reconciliation.
- **`contact@coresome.eu`** — general company, partnership and product questions.

The public [contact page](/contact) and support ticket interface in the dashboard can also start a conversation. Do not send the same incident to every mailbox unless you were asked to do so.

## What to include

For a compute issue, include:

- the account email used for the request;
- the instance ID and state shown in the dashboard;
- template or application name, GPU model and GPU count;
- UTC date and time of the first failure;
- the exact safe error text and a screenshot if it hides no secrets;
- whether Web Terminal works and whether the problem began before or after Stop, Start, Restart or a package change.

For a billing issue, include the purchase or invoice reference, USD wallet amount, payment amount/currency shown, status, and the time of the last refresh. Do not include a full card number, CVV, bank password, one-time authentication code or complete checkout URL with a token.

For a security report, follow [Responsible vulnerability disclosure](/docs/responsible-disclosure). Send the minimum reproducible detail first; Coresome can request a safe channel for additional evidence.

## Information to keep out of email

Never send:

- passwords or session cookies;
- private SSH keys or provider API tokens;
- payment-card numbers, CVV values or authentication codes;
- another customer's files or personal data;
- full environment dumps that may contain credentials.

If an attachment is necessary, redact unrelated account data and confirm that the file contains no local secrets. A screenshot of the relevant state card is usually more useful than a full browser capture.

## Diagnose before you send

Start with the matching article:

- [SSH troubleshooting](/docs/ssh-troubleshooting);
- [CUDA and GPU troubleshooting](/docs/cuda-troubleshooting);
- [Billing troubleshooting](/docs/billing-troubleshooting);
- [Storage and data persistence](/docs/storage-and-persistence).

If you need to stop a workload while investigating, use **Stop** to retain the workspace and stop GPU billing. Do not repeatedly Terminate or redeploy while a support case is open; that can remove the evidence and make recovery harder. A support reply should be verified against the dashboard and official provider messages before you act on a financial or credential request.
