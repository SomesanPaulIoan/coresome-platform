# Coresome Commercial Platform

## Scope

The commercial platform is the customer-facing control layer above the authoritative GPU scheduler. It serves the public catalog, account lifecycle, approved-account dashboard, deployment workflow, workspace grants, support and billing through one backend pricing and authorization model.

The public website and documentation are live at [coresome.eu](https://coresome.eu). Compute remains invitation-only and requires an approved, verified account. The commercial platform does not own infrastructure inventory, GPU claims, host commands or usage truth.

## Service isolation

The commercial application is a separate systemd service with its own user, sandbox, database role, configuration, release directory, loopback listener and narrow scheduler credential.

It must never receive:

- the infrastructure administrator token;
- a Docker socket or host device;
- host filesystem access;
- private registry or mining credentials;
- unrestricted access to the scheduler control-plane database.

The control-plane credential used by commerce can read a bounded public/capacity snapshot and manage compute lifecycle through typed routes. It cannot enroll hosts, change agent configuration, request updates, revoke certificates or publish infrastructure administration.

## Authority model

~~~mermaid
flowchart LR
    user["Authenticated customer"] --> commercial["Commercial service"]
    commercial --> scheduler["Scheduler lifecycle API"]
    scheduler --> database[("Authoritative resource database")]
    scheduler --> agent["Qualified GPU host"]
    commercial --> commercialDb[("Commercial database")]
    admin["MFA administrator"] --> commercial
    commercial --> providers["Revolut, SmartBill and email"]
~~~

The browser never supplies trusted host, GPU UUID, owner, availability, qualification, price or account approval. The backend derives all of them from authenticated identity, configuration and a fresh scheduler snapshot. The scheduler revalidates ownership, capacity, image identity and pricing context inside the transaction.

## Account and access lifecycle

1. A valid invitation creates a pending account bound to an intended email.
2. Email verification proves control of that address.
3. An administrator approves infrastructure access.
4. The customer signs in with an HttpOnly, SameSite=Strict session and receives a bound CSRF value.
5. Account suspension, missing approval or expired session denies infrastructure access.

Registration is not public. Administrators use TOTP MFA. Account password recovery uses generic responses and hashed, expiring one-use tokens. Account SSH keys are public-key-only and can be revoked without changing the browser session.

## Catalog and offers

The public catalog combines inventory, exact qualification and presentation:

- GPU model, VRAM, host counts and public location label;
- hardware-qualified, standard-package rentable and currently available counts;
- supported same-host counts;
- included CPU, RAM and encrypted SSD by GPU;
- public hourly and storage rates;
- qualified application/template/model configurations;
- availability and any customer-facing incompatibility reason.

Private host names and GPU UUIDs are not returned. An offer is deployable only when an exact compatible host, count, topology and image scope is available.

### Templates and models

Template compatibility is exact-scope: host, GPU family, count, topology, driver range, image identity and current capacity. A GPU-model match on another host is not deployability.

The catalog distinguishes:

- active commercially qualified templates;
- exact model configuration and revision;
- shared-cache and customer-download states;
- tensor, pipeline and independent data-parallel patterns;
- same-NUMA restrictions;
- disabled entries with actionable reasons.

Legacy images may remain cached for rollback but are not active catalog rows.

## Pricing and resource package

One backend pricing engine computes public pricing, quotes, deployment snapshots, instance detail and usage. Frontends do not duplicate pricing formulas.

Every rented GPU includes a configurable package up to 8 vCPU, system RAM equal to nominal GPU VRAM and 20 GiB encrypted local SSD by default. Full-host capacity may receive a documented capacity-balanced package between the safe minimum and standard ranges. CPU and RAM remain included in the GPU price. Additional SSD is billed per GiB over a 720-hour month and remains reserved through Stop.

Every new quote references a pricing and standard-package version. Every accepted deployment stores an immutable snapshot. A policy change affects new quotes and deployments; it does not rewrite an existing rental.

If pricing or qualification changes between review and submission, the API returns a conflict and updated quote for explicit confirmation.

## Deployment and lifecycle

The customer chooses an offer or application, compatible template/model, GPU count, storage and optional personal SSH key. The backend derives the resource package and exact configuration. A deployment transaction reserves exact GPU UUIDs, CPU, RAM, storage and one compute port on one host.

The host prepares encrypted storage, network, image and container, then verifies:

- immutable local image identity;
- exact CDI GPU UUIDs;
- security profile v3;
- CUDA or application health;
- authenticated session readiness.

Only an acknowledged READY state starts billable use.

### Stop, Start, Restart and Terminate

- **Stop** confirms shutdown, releases compute, preserves encrypted storage and bills the entire reserved SSD at the storage-only rate. Supported GPU-less file access remains available.
- **Start** revalidates account credit and same-host capacity, reacquires a qualified GPU set and resumes compute. The workspace never moves hosts implicitly.
- **Restart** preserves files and restores the verified runtime.
- **Terminate** requires explicit data-loss acknowledgement, removes only the selected instance's workspace and resources and restores mining independently on released GPU UUIDs.

Terminating one instance does not interrupt a sibling workload or change unrelated miner identities.

## Connections and customer workspace

Approved customers use browser and conventional methods supported by the READY template:

- Web Terminal: real PTY inside the workload container;
- File Manager: scoped uploads, downloads, rename, delete and streamed ZIP;
- JupyterLab: loopback notebook service through an isolated authenticated origin;
- guided ComfyUI, Ollama, audio, fine-tuning and vLLM interfaces;
- public SSH, SCP and SFTP at `coresome.eu:2222`;
- distribution-provided OpenSSH clients and supported VS Code Remote SSH shell use.

The browser grants a one-time code in the URL fragment and exchanges it for a scoped cookie. Gateway routing comes only from the authoritative deployment record. Terminal input, output and customer files are not recorded for analytics. SSH forwarding is disabled.

## Billing and payments

The wallet uses prepaid USD service credits:

- paid credit from verified provider payments;
- separate expiring promotional credit;
- pending usage before final reconciliation;
- available credit after source rules and pending usage.

Revolut Hosted Checkout collects payment. Webhook signatures, timestamps, replay fingerprints, authoritative provider lookup, exact amounts and idempotency protect the ledger. SmartBill `CORE` invoices retrieve the original PDF and track issuance, collection, PDF, delivery and tax-authority state separately.

## Support and administration

Support tickets, messages and attachments are owner-scoped in the commercial database. Customer messages are rendered as text. Support can inspect account and deployment metadata but not customer passwords, MFA secrets, private SSH keys, terminal streams or file contents.

Administration is served by the same public HTTPS application origin as the customer product. Every administrator API request checks the immutable account identity, stored administrator role and completed TOTP MFA on the server. Sensitive writes require a recent MFA proof and otherwise refresh that proof in the current session without creating another login. Exact confirmation, write-rate limits and audit apply, and financial or operational views come from authoritative database state rather than cached browser values.

The public administration path reaches only the commercial service. Scheduler, database, Docker, host-agent and infrastructure administration remain private, and the existing private recovery route is preserved.

## Current product boundaries

- No general customer deployment API, API key, OAuth client, SDK, CLI or webhook product is offered.
- Public registration remains closed.
- Customer instances use native containers and the documented shared-kernel/NVIDIA boundary.
- Sanitization-sensitive workloads are prohibited.
- Customer local workspaces are not automatically backed up or migrated across hosts.
- Bulk browser and SSH transfer capacity still traverses the shared service host.
- The deployment is not highly available.

These boundaries are exposed in product documentation and must not be hidden behind frontend availability or price checks.
