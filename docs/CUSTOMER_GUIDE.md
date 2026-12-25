# Coresome Customer Guide

This guide is the internal engineering overview of the current approved-account customer experience. Customer-facing instructions are published in the documentation portal.

## Access

Coresome compute is invitation-only.

1. Open the invitation with the intended email address and register.
2. Verify the email.
3. Wait for an administrator to approve infrastructure access.
4. Sign in and review the account Security page.
5. Add a personal public SSH key only if conventional SSH/SCP/SFTP is needed.

An invitation creates at most a pending account. It does not grant GPU capacity, bypass approval or authorize a second account.

## Account security

- Use a unique password and a password manager.
- Sessions use HttpOnly, SameSite=Strict cookies and CSRF-bound mutations.
- Personal SSH keys are public-key-only; private keys stay with the customer.
- Revoking a key closes grants based on that key.
- Support never requests passwords, MFA codes, private keys or live invitation tokens.

## Choosing compute

The catalog shows public offer, model configuration and application entries from authoritative backend data.

Review:

- GPU family and count;
- supported template or model configuration;
- included vCPU, RAM and encrypted SSD;
- additional storage;
- current hourly and stopped rates;
- compatibility and topology restrictions.

The request must fit on one host. RTX 5080 PyTorch, JupyterLab and vLLM configurations require same-NUMA placement where the catalog specifies it. Availability is only a snapshot until the scheduler commits the reservation.

## Deployment

The deployment flow derives the exact configuration and price. A stale quote returns a new quote for confirmation. Accepted deployments store immutable pricing, template and qualification snapshots.

The instance is not ready from a TCP connection alone. The host verifies the image, exact GPU devices, security profile, application health and authenticated session probe. Provisioning is not charged.

## Connecting

- **Web Terminal:** real PTY in the READY container.
- **File Manager:** encrypted workspace browser, upload/download and streaming ZIP.
- **JupyterLab:** separate authenticated origin and loopback in-container server.
- **Guided applications:** reviewed Ollama, ComfyUI, media, inference and fine-tuning workflows.
- **Public SSH:** `coresome.eu:2222` for shell, command, PTY, SCP and SFTP after adding a personal key.
- **VS Code Remote SSH:** only for workflows that use standard shell channels.

Verify SSH host-key fingerprints. Forwarding, SOCKS, agent and X11 channels are disabled.

## Storage

Durable customer files belong under `/workspace`. The container root, `/etc` and `/root` are read-only. The included storage is 20 GiB per rented GPU unless the accepted quote says otherwise. Additional SSD is billed per GiB over a 720-hour month.

Local encryption protects data at rest but is not a backup. Stop preserves the workspace on the original host. Terminate deletes the workspace and its key permanently.

## Lifecycle

- **Stop:** confirm shutdown, release GPU/CPU/RAM/port, preserve workspace and bill retained SSD.
- **Start:** revalidate credit and same-host capacity, then reacquire compatible GPUs.
- **Restart:** restore the verified container while preserving workspace and compatible allocation.
- **Terminate:** require explicit acknowledgement and permanently destroy the selected workspace.

Stop/Start does not promise the same GPU UUID. It does promise that the workspace stays on the same host. Sibling containers and unrelated mining units remain untouched.

## Billing and payments

Wallet balances and prices are in USD. Romanian profiles pay and invoice in RON using an official BNR snapshot. International profiles pay and invoice directly in USD under the active shared tax policy.

Revolut Hosted Checkout collects payment. A browser return does not grant credit. The server verifies the provider order, amount and currency, then posts one idempotent ledger entry. SmartBill `CORE` invoices and original PDF delivery are tracked separately.

Low-balance notifications depend on real running or retained charges. An idle small balance alone is not a warning.

## Support

Use:

- `support@coresome.eu` for account, GPU, SSH, files, Jupyter or application issues;
- `billing@coresome.eu` for payments, invoices, credits, refunds and disputes;
- `contact@coresome.eu` for general company or partnership questions;
- the authenticated support queue for an account-linked thread.

Never send passwords, session cookies, private keys, full card data, payment authentication codes, live invitation tokens or another customer's files.

## Current limits

- No general customer deployment API, SDK, CLI or webhook product.
- No custom image ingestion.
- No hardware-verified GPU sanitization claim.
- No automated customer-workspace backup or cross-host restore.
- Public registration remains closed.
- Browser and SSH data transfer shares the current service host.
