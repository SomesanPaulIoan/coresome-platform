# Coresome Customer Onboarding — Phase 6

This is the customer-facing operating procedure for the current
invitation-only release. Public registration, unrestricted onboarding and
public commercial checkout remain closed.

## Before the customer starts

An administrator must use **Administration → Invitations & promotions** or the
existing private invite control to create an invitation for the approved
person. When a promotional campaign is authorized, the invitation link has the
form:

```text
https://coresome.eu/register#invite=<one-time-code>
```

The code works once, may be bound to the recipient's email address, and
expires. Do not post the code in a public channel. Coresome automatically
removes it from the address bar after the registration page loads.

## Create an account

1. Open the personalized invitation link.
2. Confirm the invitation code is filled in, enter the recipient's name, email
   and a password of at least 12 characters using three character classes.
3. Submit the registration.
4. Verify the email using the one-time verification link or token delivered by
   Coresome.
5. Wait for an administrator to approve infrastructure access. Registration
   does not itself enable compute.

Accounts are `PENDING` until approval. If a promotional campaign supplied the
invitation, the grant is recorded once in a separate ledger and expires on the
date shown in the wallet. It is not cash, cannot be transferred or withdrawn
and cannot be converted into paid credit.

## Fund the wallet

During the current restricted release, the wallet uses real service-credit
accounting. Production checkout remains limited to the owner-approved account
allowlist. A customer can deploy only when an administrator-approved credit
balance exists.

When checkout is activated with owner approval:

1. Open **Dashboard → Billing → Add credits**.
2. Enter a saved or new billing profile. Romanian profiles pay in RON using the
   official BNR USD/RON rate at quote time. International profiles pay in USD
   under the approved tax treatment.
3. Review the exact credit amount, payable currency, subtotal, tax, total,
   exchange-rate date and quote expiry before continuing.
4. Continue to Revolut Hosted Checkout and enter card details only on
   Revolut's page. Never send card, CVV, banking or authentication data to
   Coresome support.
5. Return to Coresome. The return page asks the server to verify the provider
   order, but credit is granted only after authoritative signed webhook or
   provider reconciliation proves completion. A browser redirect alone never
   funds an account.

Successful, pending, failed, cancelled, expired, refunded and disputed payment
records remain visible in billing history. An invoice appears only after the
approved fiscal event and SmartBill workflow create it.

## Manage billing profiles independently

Open **Dashboard -> Usage & billing -> Add billing profile**. This modal saves
profile details only; it does not select a credit amount, create an order,
start a quote or open Revolut.

Customers can save multiple Individual and Business profiles, choose an
optional label, set a default, edit a profile or remove/archive it. Removing a
profile never changes historical orders, invoices or billing snapshots.

Business profiles declare their actual VAT status. VAT identification numbers
are requested only for VAT-registered categories where applicable; UAE TRNs
are requested only for the VAT-registered UAE business category. A business is
not assumed to be VAT registered because its country is outside Romania.

International profiles can be saved even when checkout is not yet available
for that country. The Add credits flow always starts at step one with no
preselected amount. A selected amount remains unchanged when moving backward
and forward or when saving a new profile during checkout.

The saved-profile selector marks categories that are not yet approved for
checkout and disables Review final amount. Selecting another eligible profile
clears the unavailable notice. Currency and tax are separate: Romania pays
and invoices in RON using BNR; approved countries outside Romania pay and
invoice in USD without checkout conversion.

After payment verification:

- the success message appears only after server verification and can be
  dismissed;
- the invoice initially shows "Your invoice is being prepared." until a valid
  original PDF is available;
- Download PDF uses a CORE-xxxx.pdf filename;
- Resend invoice is rate-limited and sends another copy to the account email;
- the balance header, billing page and notification bell show a warning only
  when billable usage is actually consuming credit;
- an idle balance at or below $5.00 does not generate a warning.

## Deploy compute

1. Open **Dashboard → GPU Cloud** and select a location, GPU model and
   supported quantity on one physical host.
2. Choose a qualified environment such as Ubuntu + CUDA, PyTorch + CUDA,
   JupyterLab, vLLM, ComfyUI, Ollama, audio transcription or fine-tuning.
3. Review the standard package: up to 8 vCPU, RAM equal to nominal GPU VRAM
   and 20 GiB encrypted local SSD per GPU. Additional SSD is billed while it
   remains reserved.
4. Review the signed hourly quote and expected storage cost before deployment.
   CPU and RAM are included in the GPU price.
5. Deploy. Compute charges begin only after the host agent validates SSH and
   the instance reaches `READY`.

The selected GPU UUIDs are injected by exact NVIDIA CDI device name. Sharing
an IOMMU group does not relax the scheduler's exact allocation, but native
Docker remains a shared-kernel runtime and this release is not approved for
untrusted public multi-tenancy.

## Connect and work

- Use the deployment's authenticated Web Terminal, File Manager or supported
  application tool from the private dashboard.
- Public SSH is available only when the deployment is `READY`, the template
  supports SSH, the route is enabled and the customer has an active public key.
  Verify the deployment's unique host-key fingerprint before accepting it.
- Keep durable files and environments under `/workspace`. `/root`, `/etc` and
  the container root are read-only.
- Jupyter and model-serving tools stay private with authentication. Customer
  SSH forwarding remains disabled.

## Understand stop, start and termination

- **Stop** confirms workload shutdown, releases GPU, CPU, RAM and compute port,
  stops GPU charges and restores the released GPU to its independent Pearl
  miner. The encrypted workspace remains and the entire reserved SSD continues
  at the storage-only rate.
- **Start** requires enough available compatible capacity and credit. It
  reacquires compatible GPU capacity on the storage host.
- **Terminate** permanently deletes the encrypted workspace after explicit
  acknowledgement and ends storage billing. This cannot be undone.
- When available spendable credit reaches zero, running compute is stopped
  automatically. The platform does not delete the workspace because of a
  failed payment or zero balance.

The wallet shows paid credit, active promotional credit, pending usage,
remaining runway, finalized usage, invoice and payment history. Promotional
credit is consumed before paid credit.

## Promotional credit terms

- One initial promotional grant is allowed per eligible account.
- The grant has a fixed expiry shown in the wallet and is consumed before paid
  service credit.
- Promotional credit is non-transferable, non-withdrawable, has no cash value,
  is not refundable in cash and cannot be converted into paid credit.
- An invitation may be revoked before first use. A disabled or archived campaign
  cannot be redeemed.

These software controls do not replace customer-facing promotional terms,
which require owner/legal approval before general distribution.

## Support and security

Use **Dashboard → Support** for account, deployment, billing or security
issues. Include the instance ID or payment reference; never include passwords,
private keys, recovery codes, card numbers, CVVs or provider secrets.

Contact addresses reserved for this release are:

- `support@coresome.eu` — customer support;
- `billing@coresome.eu` — invoices and billing communication;
- `contact@coresome.eu` — general and commercial enquiries;
- `noreply@coresome.eu` — transactional mail that does not accept replies;
- `alerts@coresome.eu` — internal operational sender.

If an account, SSH key or browser session is suspected to be compromised,
revoke the key or sign out immediately and open a security support ticket.
