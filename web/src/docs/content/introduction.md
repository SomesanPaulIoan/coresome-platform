# Introduction to Coresome

Coresome is a European GPU compute service for running Linux workloads on physical NVIDIA GPUs in Romania. Invited customers with verified email can launch a single GPU or a supported same-host multi-GPU environment, work through a browser or public SSH, and pay for metered compute from prepaid USD service credits.

Coresome operates its own GPU hosts. The catalog is built from qualified hardware and container images; it does not resell anonymous capacity from a third-party marketplace. Each allocation is tied to exact physical GPU devices on one host, so capacity and memory are not guessed from an advertising tier.

Choose [Apps](/apps) to start with a task and compare tested setups for a model. Choose [GPU Cloud](/gpus) to select your hardware first. Both paths show the included resources and the full hourly rate before you launch.

![Coresome platform overview](/docs/screenshots/platform-overview-light.png)

## What the current service provides

- NVIDIA GeForce RTX 4080, RTX 4080 SUPER, RTX 4090 and RTX 5080 compute sold by GPU-hour.
- Encrypted local SSD on the same host as the allocated GPUs.
- Qualified Ubuntu/CUDA, PyTorch, JupyterLab, vLLM, Ollama, Coresome Image Studio, Coresome Creator Studio, standalone ComfyUI, audio and fine-tuning environments.
- A browser workspace with a real terminal, file manager and supported applications.
- Public SSH, SCP and SFTP with per-deployment host keys and public-key authentication.
- Prepaid USD credits, Revolut Hosted Checkout, automatic SmartBill invoices and billing notification email.

The live [GPU catalog](/gpus) and [pricing](/pricing) are authoritative. Capacity changes as other allocations start, stop or terminate, so the deployment flow always requests a fresh quote before it accepts a reservation.

## Who it is for

Coresome is intended for people who need NVIDIA compute for development, model evaluation, inference, image and video generation, transcription or adapter training. The first experience is designed for users who want a working environment without managing a host: choose a qualified application, deploy, open the browser workspace and start a task.

Teams that need conventional tooling can add personal SSH keys and use OpenSSH, SCP, SFTP or VS Code Remote SSH. The service does not currently expose a general-purpose deployment API, external SDK or command-line client.

## Dedicated GPUs on a shared physical host

Every allocation reserves exact GPU devices, and no other workload receives those devices at the same time. That is a dedicated GPU allocation. It is different from a dedicated physical host: other customer containers may run on the same host using other qualified GPUs.

The runtime is native Docker with NVIDIA CDI exposure, per-container limits and encrypted local storage. It shares the host Linux kernel and NVIDIA driver, so the security guide explains the isolation boundary in concrete terms. It is not presented as a hardware-isolated virtual machine.

## Access and commercial boundaries

The public catalog and documentation are available without an account. Compute access remains invitation-based: a valid invitation activates a new account, and its email must be verified before compute can launch. Public registration is not unrestricted.

Credits are real service entitlements denominated in USD. Romanian billing profiles pay in RON using an official BNR USD/RON snapshot and receive RON invoices. Billing profiles outside Romania pay and invoice in USD through shared international rules, with no country or customer-category allowlist.

## Start here

1. Read the [Quickstart](/docs/quickstart) for an end-to-end first workload.
2. Review [Supported GPU families](/docs/gpu-families) and [Storage and data persistence](/docs/storage-and-persistence).
3. Read [Security model and isolation boundaries](/docs/security-model) before running sensitive work.
4. Use [Billing and payments](/docs/billing-payments) to understand how balances, pending usage and invoices work.

If you need access or have an account-specific question, use the contact options in [Contacting support](/docs/support). Do not send passwords, private SSH keys, payment authentication codes or full payment-card details by email.
