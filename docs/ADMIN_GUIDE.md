# Coresome Administration Guide

## Access

Administration is available through the public Coresome application at `https://coresome.eu/admin`. The owner signs in with the existing account, completes TOTP MFA and opens **Administration** from the dashboard. No VPN, Tailscale connection or private-origin login is required for browser administration.

The server checks the immutable account identity, stored administrator role and MFA state on every `/api/v1/admin/*` request. Ordinary navigation reuses the authenticated session. Sensitive administrator writes require an MFA confirmation no older than the configured freshness window; when it expires, one authenticator or recovery code confirms the action in the same session and the original request resumes.

Private infrastructure connectivity remains the recovery and maintenance path for scheduler, database, agent, PCIe/BIOS, console and other infrastructure operations. Public administration never exposes those management ports or services.

Use a dedicated account and store recovery codes offline. Do not share passwords, MFA secrets, recovery codes, session cookies or access commands with other operators or in support tickets.

## Administrative areas

### Fleet overview

Review:

- host and agent online state;
- hardware-qualified, standard-package-rentable and currently available GPUs;
- active, stopped and interrupted instances;
- exact GPU claims and allocation ports;
- per-GPU miner state and validated power limits;
- capacity shortfall and infrastructure storage reserves;
- recent hardware, scheduler and reconciliation warnings.

The UI is a view of backend state. An enabled service or green tile is not by itself evidence that capacity is usable.

### Accounts and approvals

Review invitation state, email verification, approval, suspension and role. Registration cannot grant infrastructure access without explicit administrator approval.

Do not:

- approve an account without the intended identity and invitation context;
- reveal whether another invitee's account exists;
- copy invitation tokens into tickets or reports;
- grant a role to an account that does not require it.

### Catalog and qualification

The catalog derives availability and deployability from exact host, model, count, topology, driver, image and capacity rules.

Only activate a template or model rule after its current qualification evidence is recorded. Legacy images may remain cached for rollback but must not be reactivated as customer catalog entries without requalification.

### Pricing and policy

Pricing changes create new versions. Quotes and accepted rentals keep the snapshot they recorded. Never edit a quote, ledger row or invoice snapshot to repair a presentation defect.

Review the exact standard package, minimum package, storage rate and stopped policy before publication. A policy change may require updated legal/customer documentation and a browser deployment check.

### Financial administration

Financial views require MFA.

Use the private interfaces to inspect:

- payment orders, provider events and reconciliation;
- paid and promotional balances;
- usage snapshots and ledger entries;
- invoices, original PDFs, collection state and delivery;
- refunds, disputes and provider identifiers;
- BNR snapshots, tax policies and threshold alerts;
- webhook, queue and integration health.

Refund, manual adjustment, policy activation, invoice reconciliation and export actions require explicit confirmation and produce audit events. Never enter a provider response by hand in place of reconciliation.

### Promotions and invitations

Campaigns are created disabled. Before activation, verify:

- campaign name and immutable terms;
- credit amount and expiry;
- intended cohort and distribution channel.

The Founding Beta campaign has no fixed invitation, redemption or face-value
ceiling. Any optional campaign limits are administrator-controlled and absent
by default. Issue single or batch invitations from the campaign view, with an
expiration, optional recipient email, and an internal note. A generic invitation
does not require a recipient email.

Raw invitation codes are single-use secrets and are shown only at generation
time for copying or CSV download. The server stores only hashes. Customize and
save the plain-text invitation message template; `[Invitation Link]` is replaced
for each generated code. Copy or preview individual messages without storing raw
codes or rendered token-containing messages for later copying.

Use search and filters to review invitation and redemption history. Revoke an
unused invitation when a raw code is lost, then issue a replacement. Pause the
campaign or suspend redemptions when abuse or operational risk requires a
temporary stop. Leave the campaign paused when it is not actively being used.

### Support

The support view is account-scoped and audited. Reply to the ticket, do not exfiltrate customer files, terminal content or Jupyter traffic into the thread. Support may request a safe diagnostic or ask the customer to stop an affected instance, but must never request a password, MFA code, recovery code, private SSH key or live invitation token.

### Security and alerts

Review operational incident state, alert delivery, thresholds, maintenance windows and administrator MFA. Real alert delivery may be tested with explicit confirmation. Do not disable categories to hide a persistent failure.

Open **Administration → Security & alerts → Founder notifications** at
`https://coresome.eu/admin?tab=notifications`. The section provides independent
controls for registrations, Founding Beta redemption, first and subsequent GPU
launches, terminations, verified payments, refunds, disputes, invoice failures,
credit exhaustion and confirmed instance failures.

The default recipient is `paul.somesan02@gmail.com` and the default sender is
`alerts@coresome.eu`. Delivery uses the existing Purelymail integration without
copying the `alerts` credential to the VPS. The commercial service writes a
durable event and outbox entry; the authenticated control-plane relay passes the
message to the existing Rig 2 external monitor, which sends it through the local
`alerts` identity. A delivery is reported sent only after Purelymail accepts it.

Review the Founding Beta summary for generated, redeemed, unused, expired and
revoked invitations; registered, launched and paying beta customers; promotional
credit granted and consumed; and conversion rates. Promotional credit is shown
separately and is never revenue.

The daily digest defaults to 09:00 `Europe/Bucharest`. It reports previous-day
and cumulative cash receipts, refunds and disputes, paid usage, promotional
credit, administrative adjustments, GPU hours and utilization, Beta activity,
incidents and unresolved financial errors. Cash receipts remain separate from
purchased credits, consumed credits, promotional grants and accounting revenue.

Use **Send labelled test** only for clearly non-financial verification. It does
not create a customer, payment, invoice or balance change. Configuration writes,
test requests and manual retries require the existing administrator role and a
fresh MFA step-up, and are recorded in the audit log.

### Shared model cache

Inspect manifest revision, license, size, checksum, occupancy and in-use state. The cache is read-only to customers, separate from workspace quota and contains no private customer artifacts.

## Operations

Routine instance actions use the authoritative lifecycle API. Exact-ID controls exist for bounded intervention when scheduler or host reconciliation requires it.

Before an intervention:

1. identify the exact instance, allocation, host and GPU UUIDs;
2. verify scheduler, host-agent and local-claim state;
3. preserve unrelated containers, miners and storage;
4. record a reason and expected state;
5. use a fenced idempotent action.

Emergency cleanup must wait for host acknowledgement. Never drop a claim simply because a timeout elapsed.

## Safety boundaries

- Do not run Docker prune, restart the Docker daemon, reset NVIDIA GPUs or reload drivers from routine administration.
- Do not expose Docker, PostgreSQL, scheduler, mining or infrastructure-administration APIs. The commercial admin interface is reachable only through the authenticated, MFA-protected public application route.
- Do not alter unrelated co-hosted production services.
- Do not delete an unknown path or volume.
- Do not edit ledger, invoice, audit or allocation history directly.
- Do not clear quarantine without exact-UUID qualification.
- Do not approve public registration, sanitization-sensitive workloads or public launch by changing a UI toggle.

## Current remaining prerequisites

The current actions are in [OWNER_ACTIONS.md](OWNER_ACTIONS.md) and [PHASE_15_CLOSED_BETA_READINESS.md](PHASE_15_CLOSED_BETA_READINESS.md): independent assurance, residual-risk decision, sanitization policy, paging decision and pending credential rotation.

See [CUSTOMER_API.md](CUSTOMER_API.md), [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md) and [OPERATIONS_INDEX.md](internal/OPERATIONS_INDEX.md).
