# Phase 5 Report — Commercial Readiness, Payments, Invoicing, PostgreSQL and GPU Sanitization

Date: 2026-12-20

> Phase 5.1 subsequently implemented and deployed the Purelymail email
> integration. The transactional-email status in this historical Phase 5
> report is superseded by [`PHASE_5_1_REPORT.md`](PHASE_5_1_REPORT.md); payment,
> checkout and invoicing gates remain unchanged.

## Outcome

Phase 5 is implemented, committed, deployed and live-verified across all four
physical rigs and all 20 GPUs. Production Coresome now runs on a dedicated,
bounded PostgreSQL 17 service on the existing Hostinger VPS. The migration
preserved all accounts, historical deployments and billing, scheduler state,
GPU inventory, qualification data, gateway grants, pricing and audit events.

The following live-commercial gates remain intentionally closed:

- production `funding_mode` remains `SIMULATED`;
- `payments.enabled`, `payments.checkout_enabled`, invoicing and live
  transactional email remain disabled behind their separate gates;
- no real payment, real customer credit or real invoice was created;
- no GPU was reset or hardware-sanitized; all 20 remain
  `qualified_unsanitized`;
- unrestricted public registration and hostile public multi-tenancy remain
  disabled.

The shared-kernel Docker/NVIDIA security boundary still requires independent
review and explicit owner risk acceptance. Functional validation is not
represented as independent security certification.

## Production deployment

| Component | Deployed release / version | Verified state |
|---|---|---|
| Control plane | `phase5-a8fb657-20261220` | active, health 200, PostgreSQL `coresome_control`; access-key command boolean fix |
| Commercial API/UI | `phase5-2e517f0-20261220` | active, health 200, PostgreSQL `coresome_commercial`, Coresome.eu branding and cutover tooling |
| Browser/public SSH gateway | `phase5-83c3024-20261220` | active, Tailscale TLS and both listeners healthy, PostgreSQL `coresome_gateway`, Coresome.eu branding |
| Backup and restore drill | `/opt/coresome-backup/current` at `phase5-178922c-20261220` | PostgreSQL backup, isolated restore and Rig 4 replica verification passed |
| Host agents | `0.4.13` | 4/4 ONLINE, no update or restart required |
| Public SSH ingress | `phase4-fdaad2e-public-ssh` | retained; host key unchanged |

The official Coresome origin is live at **https://coresome.eu** with
`https://www.coresome.eu` redirecting to the apex and
`https://jupyter.coresome.eu` serving the isolated application origin.
Let's Encrypt certificates for all three hostnames validate successfully, and
IPv4/IPv6 HTTP and HTTPS routes were verified. The legacy
`https://31.97.46.227:8443` origin remains available for rollback and
continuity. Private administration remains Tailscale-only.

Protected educational containers retained their exact IDs:

```text
zle-prod-app-1       27f3c9f251b1
zle-prod-caddy-1     66e392389e1f
zle-prod-postgres-1  d9ae6154d8f2
```

`zecelaexamene.ro` and `zecelainfo.ro` returned HTTP 200 after the cutover.
No `zle-prod` container, educational database, Docker daemon, host, Tailscale
daemon or global firewall table was modified or restarted.

## Company identity, SmartBill and CORE series

The verified operating company is **ZECE LA GRILE S.R.L.**, CIF `53193948`,
Trade Registry `J2025100876005`, registered at Str. Împăratul Traian nr. 27,
Bistrița, Bistrița-Năsăud. The checked public register response did not list
VAT registration or RO e-Factura registration; tax treatment remains subject
to accountant approval before live invoicing.

The separate tutoring company **ZECE LA INFORMATICA S.R.L.**, its `ZLI`
series and its payment/invoicing credentials are excluded from Coresome.

The owner has created the dedicated `CORE` invoice series in SmartBill under
ZECE LA GRILE S.R.L. A read-only SmartBill API check from the Coresome VPS on
2026-12-20 returned HTTP 200, CIF `53193948`, and the series list
`CORE`, `GAM`, `ZLB`, `ZLG`. The Coresome configuration now contains:

- provider `smartbill`;
- company key `zlg-coresome`;
- series `CORE`;
- company tax ID `53193948`;
- root-protected SmartBill credential files outside Git;
- `enabled=false` and `fiscal_gate_approved=false`.

Live invoice issuance therefore remains disabled pending accountant/tax
approval. No invoice was issued and no SmartBill write operation was sent.

Evidence: `docs/evidence/phase5/company-provider-verification.json`.

## Financial platform, checkout and invoicing

The USD service-credit platform is implemented with exact fixed-point/Decimal
accounting and a strictly separate append-only real-credit ledger:

- entry types for purchases, GPU/storage usage, promotional credit, admin
  adjustment, refund, chargeback, correction and reversal;
- unique idempotency keys and append-only SQLite/PostgreSQL triggers;
- existing simulated balances are never converted into paid credits;
- immutable quotes, exact amounts/currencies and duplicate-payment protection.

The customer Usage & Billing experience includes real balance, pending usage,
current hourly spend, GPU/storage breakdown, Add Credits modal, billing
profiles, transaction and invoice history, usage charts and mobile/light/dark
states. Theme controls are icon-only and toggle only Light/Dark; legacy
`system` values migrate to Dark and are no longer accepted by the API. The
private Financial administration tab exposes revenue, payments,
refunds/disputes, invoices, customer balances, adjustments, per-GPU/per-rig
revenue, utilization, reconciliation, FX history, integration health and
audited CSV exports, with administrator MFA and sensitive-action confirmation.

Revolut Merchant API integration is pinned to `2025-12-04` and implements
server-side orders, hosted checkout redirect, signed webhook verification,
replay/duplicate/out-of-order handling, independent order lookup, exact
amount/currency/reference checks, pending reconciliation, refunds and disputes.
Coresome never collects or stores card details. Production checkout remains
disabled until legal, fiscal and provider-credential gates close.

The BNR service uses the official `https://curs.bnr.ro/nbrfxrates.xml` feed,
validates HTTPS and XML securely, caches the publication date/rate, detects
stale data and creates immutable RON quotes for Romanian customers. The live
read-only check returned the official 2026-12-18 publication at
`4.9910 RON/USD` with SHA-256
`9e3067ded7907a3ffc94fcb34286c261be3cc7c99d64f4e1b041124b0be2d5e1`;
no live checkout was enabled.

The SmartBill client, durable queue, bounded retry, ambiguous-result handling,
PDF proxy, customer invoice history and administrative retry/reconciliation
are implemented and validated with controlled clients. Live issuance remains
behind the accountant approval gate.

See `PAYMENT_ARCHITECTURE.md`, `REVOLUT_INTEGRATION.md`,
`FINANCIAL_LEDGER.md`, `BILLING_AND_INVOICING.md`,
`BNR_EXCHANGE_RATE_POLICY.md` and `TAX_AND_EFACTURA_REVIEW.md`.

## PostgreSQL production migration

The existing VPS was measured before deployment: 1 vCPU, 3,910 MiB RAM, no
swap, about 29 GiB free disk, low educational-service load and strong direct-I/O
throughput. The bounded deployment was assessed as safe on that host:

- container `coresome-postgres`, pinned PostgreSQL 17 image digest;
- loopback-only `127.0.0.3:55432`, dedicated Docker bridge and volume;
- 384 MiB memory/swap cap, 0.25-vCPU quota, low CPU/I/O shares, 64-PID cap,
  read-only root, all capabilities dropped, `no-new-privileges` and raised OOM
  preference;
- `max_connections=40`, service pools `8 + 8 + 4`, SCRAM host authentication
  and least-privilege application roles;
- databases and owner/app roles for control, commercial and gateway.

A later 30-second live sample measured 40.45% host CPU busy with 1.82 GiB RAM
available; PostgreSQL used 11.469% of the host vCPU and 245.95 MiB current /
263.39 MiB peak within its 384 MiB limit, with zero memory pressure. CPU
`some` pressure was elevated and is monitored continuously; the 0.25-vCPU cap
and lower shares keep `zle-prod` protected. If normal load sustains unsafe
pressure, Hostinger KVM 2 (2 vCPU, 8 GB RAM, 100 GB NVMe) is the exact upgrade;
it is not currently required.

The controlled cutover stopped the single controller first, then commercial
and gateway, took checksummed quiescent SQLite snapshots, created an encrypted
backup with a verified restore drill and Rig 4 replica, imported all three
databases, compared every table row count and SHA-256 digest, checked primary
and foreign keys and indexes, and activated the services sequentially.

| Service | Tables | Primary keys | Foreign keys | Non-PK indexes |
|---|---:|---:|---:|---:|
| Control | 25 | 25 | 24 | 26 |
| Commercial | 44 | 44 | 45 | 68 |
| Gateway | 7 | 7 | 2 | 16 |

All row digests matched. The import preserved 4 hosts, 20 GPUs, zero claims,
574 historical allocations/storage records, 38 users,
`$1,682.58750562` simulated balance and all historical billing/gateway data at
the cutover checkpoint.

Two defects found during live activation were fixed before final validation:

1. least-privilege startup must probe for `schema_migrations` instead of
   issuing `CREATE TABLE IF NOT EXISTS` without schema ownership;
2. PostgreSQL `SUM(BIGINT)` returns numeric/`Decimal`, so the control overview
   now emits the contracted integer MiB value.

Commit `178922c` contains both fixes and regression coverage.

The real production-VPS 70-GPU benchmark passed: 70 successful allocations,
30 expected no-capacity results, 70 unique claims, zero duplicates, zero
overcommit and zero unexpected errors. Peak container memory was 139.3 MiB of
384 MiB; p95 latency was 9.38 s during the deliberately saturating 32-worker
burst.

The daily backup service now dumps all three PostgreSQL databases, encrypts on
Rig 2, verifies a disposable-cluster restore and live control start, and
replicates the ciphertext to Rig 4. The final verified backup is
`control-plane-20261220T142948Z.tar.gz.gpg`, SHA-256
`5af7c8652e0667159cf50b47ecbf1481d2386035d2c76faa113ca6d0e14fe4c3`.

The quiescent SQLite snapshots remain available for controlled rollback.
`scripts/phase5/rollback-postgres-cutover.sh` validates checksums and integrity
and requires explicit confirmation that any PostgreSQL-era write gap has been
reconciled. The dry run passed; an actual rollback was not executed because
PostgreSQL is healthy and contains intentional post-cutover validation writes.

PostgreSQL shares the VPS failure domain with Coresome and
`zecelaexamene.ro`. This is a single-instance deployment with encrypted
off-host backups, not high availability. No automatic failover or HA claim is
made. If normal operation later exceeds the measured safe envelope, the exact
upgrade is Hostinger KVM 2 (2 vCPU, 8 GB RAM, 100 GB NVMe); it was not required
for the current bounded deployment and was not purchased.

See `POSTGRESQL_PRODUCTION_CUTOVER.md` and the `postgresql-production-*.json`
evidence files.

## GPU sanitization

The evidence/quarantine framework is implemented:

- append-only per-GPU sanitization evidence with credential-field rejection;
- automatic quarantine on failure, recovery-required or unsupported results;
- a scheduler gate for sanitization-sensitive workloads;
- read-only topology/process/mining preflight on every rig.

All 20 GPUs remain `qualified_unsanitized`. No reset, bus reset, driver unload,
reboot or marker experiment was run on production mining rigs. Isolated canary
hardware or an approved maintenance window is still required before any GPU can
be marked sanitization-qualified. Functional CUDA checks are not represented as
hardware sanitization.

## Docker security and fleet validation

The Docker-only runtime retains exact CDI GPU UUIDs, pinned local image IDs,
`--pull=never`, minimal capabilities, Docker seccomp and AppArmor profiles,
`no-new-privileges`, read-only root, bounded tmpfs, per-instance network
isolation, encrypted local workspaces, quota enforcement, public SSH hardening
and cross-account authorization.

The post-cutover live fleet regression passed all scenarios on PostgreSQL:

| Scenario | Result |
|---|---|
| Rig 1, 4 GPUs | READY, restart, terminate, mining restored |
| Rig 2, 4 GPUs | READY, fifth miner container ID preserved, terminate, 5 miners restored |
| Rig 2, 5 GPUs | READY, Stop with retained SSD billing, Start, terminate |
| Rig 3, 6 GPUs | READY, terminate, 6 miners restored |
| Rig 4, 5 GPUs | READY, terminate, 5 miners restored |

Final state: 4/4 hosts ONLINE, 20/20 independent miners active, zero GPU
claims, zero active or retained test instances, zero active browser/SSH leases,
and no orphaned test volumes. Cross-account access returned 404.

## Regression and verification

- Python default suite: **316 tests completed — 310 passed, 6 PostgreSQL-only
  cases skipped** when no test PG target was configured;
- domain-migration regression suite: **4/4 passed**, covering CNAME-chain DNS
  filtering, parking-address rejection, unexpected AAAA rejection and gateway
  origin separation in the configuration transform;
- isolated PostgreSQL 17 runtime suite: **6/6 passed**, including least-privilege
  startup, append-only ledger concurrency, commercial payment flow, gateway
  one-time grants and 70-GPU scheduling;
- actual VPS 70-GPU benchmark: **passed** with zero duplicate/overcommitted
  claims;
- production browser smoke: **17/17 checks**, including Coresome.eu public and
  dashboard branding, icon-only two-state theme validation, expected 403 at
  the private financial administration gate, and zero unexpected browser/API/CSP
  errors;
- domain migration browser capture: **7/7 checks and 8 screenshots** across
  public, login and invitation pages in light/dark desktop/mobile layouts, with
  zero unexpected browser or network errors;
- supplied brand kit comparison: **34/34 exact file matches** for SVG, PNG and
  favicon assets, plus generated Open Graph and web-manifest metadata;
- full post-cutover fleet regression: **9/9 checks** across all four rigs and
  all 20 GPUs;
- live domain cutover regression: **25 routes**, workspace WebSocket/File
  Manager, public SSH/SCP/SFTP and the full 20-GPU fleet passed after the switch
  to `coresome.eu`;
- encrypted PostgreSQL backup, Rig 4 ciphertext replica and disposable PG
  restore/live-start drill: **passed**;
- rollback snapshot validation and non-mutating rollback dry run: **passed**.

Evidence index: `docs/evidence/phase5/test-summary.json` and the production
PostgreSQL evidence files.

## Legal, domain and email readiness

Structured review-gated pages are deployed for Terms, Privacy, Acceptable Use,
Payment and Credit, Refunds, Storage Retention and Deletion,
Security/Shared Responsibility and Legal Company Information. They name
ZECE LA GRILE S.R.L. and do not claim unverified SLAs or security guarantees.

`coresome.eu` is purchased, branded and live with trusted HTTPS certificates,
automatic renewal, apex routing, `www` redirect, isolated Jupyter origin and
`coresome.eu:2222` public SSH. The email engine/templates/retry queue use
`coresome.eu`; Phase 5.1 completes provider configuration and live delivery in
`PHASE_5_1_REPORT.md`. No test email was sent to educational customers.

See `DOMAIN_AND_EMAIL_SETUP.md`, `DOMAIN_MIGRATION_REPORT.md`,
`docs/evidence/phase5/coresome-eu-domain-migration.json` and
`COMMERCIAL_LAUNCH_CHECKLIST.md`.

## Remaining owner actions

1. **Legal and accounting approval:** review the legal documents and approve
   VAT, place-of-supply, RO e-Factura, prepaid-credit, refund, chargeback and
   credit-note treatment for Coresome GPU/storage services.
2. **Administrator MFA:** enroll the owner's TOTP authenticator and store the
   one-time recovery codes securely. Financial administration intentionally
   fails closed until this is complete.
3. **SmartBill activation:** confirm company bank details and final tax
   settings in SmartBill, then explicitly set `invoicing.fiscal_gate_approved`
   and `enabled` only after approval. The `CORE` series itself is already
   created and configured.
4. **Revolut activation:** confirm the Zece la Grile merchant account,
   provide dedicated Coresome credentials and a separate Coresome webhook
   secret, register the webhook after public domain/TLS preparation, and run a
   small owner-controlled purchase only after legal/fiscal approval.
5. **Domain and DNS:** configure the approved `coresome.eu` DNS records, apply
   the prepared domain migration, and verify certificates, cookies, CORS/CSP and
   route isolation while retaining the IP endpoint during validation.
6. **Official email:** provide the approved `coresome.eu` sender/SMTP secrets
   and DNS records; verify SPF, DKIM and DMARC before enabling delivery.
7. **GPU sanitization:** provide isolated canary hardware or approve a specific
   maintenance window for a supported reset/sanitization procedure and
   independent review; keep sanitization-sensitive workloads prohibited until
   all 20 physical GPUs have real evidence.
8. **Independent security review:** review the shared-kernel Docker/rootful
   daemon/NVIDIA trust boundary, ingress, storage, supply chain and residual
   risks, then record owner acceptance or remediation.
9. **Future HA decision, separate from current production:** the shared-VPS
   failure domain is documented and no separate VPS is required for Phase 5.
   If higher availability later becomes a business requirement, approve an
   independent PostgreSQL replica, WAL/PITR and tested failover. This is not
   claimed today.
10. **Operational recipients:** preserve `paul.somesan02@gmail.com` until an
   approved operational mailbox and on-call ownership model are configured.

## Explicit status classification

| Area | Status |
|---|---|
| USD ledger, wallet separation, billing UI, financial administration, CSV exports | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** |
| Romanian RON and international USD checkout, Revolut lifecycle, BNR policy | **IMPLEMENTED / SANDBOX-MOCK VALIDATED**; live payments **BLOCKED — OWNER ACTION REQUIRED** |
| SmartBill client, durable invoice queue, PDF and retry | **IMPLEMENTED / MOCK VALIDATED**; `CORE` series **CREATED AND CONFIGURED**; live issuance **BLOCKED — ACCOUNTANT/OWNER APPROVAL** |
| PostgreSQL adapters, cutover, concurrency, backup and rollback | **IMPLEMENTED / AUTOMATED TESTS PASSED / LIVE VERIFIED / DEPLOYED** |
| Shared-VPS PostgreSQL capacity and resource bounds | **MEASURED / LIVE VERIFIED**; Hostinger KVM 2 is the documented fallback upgrade |
| PostgreSQL high availability / automatic failover | **NOT IMPLEMENTED / NOT CLAIMED**; shared-VPS failure domain documented; no separate VPS required for Phase 5 |
| GPU sanitization evidence and quarantine | **IMPLEMENTED / READ-ONLY LIVE PREFLIGHT**; hardware sanitization **BLOCKED — OWNER CANARY/MAINTENANCE APPROVAL REQUIRED** |
| Docker isolation and fleet lifecycle | **LIVE VERIFIED**; independent security review remains open |
| Transactional email engine | **IMPLEMENTED / MOCK VALIDATED**; live delivery **BLOCKED — OFFICIAL SMTP/DNS CREDENTIALS** |
| Coresome.eu brand assets, metadata and application branding | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** |
| Domain defaults, Caddy candidate, payment/email URLs and cutover tooling | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** |
| Public `https://coresome.eu` DNS/TLS cutover | **DEPLOYED / LIVE VERIFIED**; apex, `www`, IPv6, Jupyter origin, public SSH and protected-site continuity passed |
| Legal pages | **DEPLOYED AS REVIEW-GATED DOCUMENTS**; professional approval and live activation **BLOCKED** |
| Full regression | **AUTOMATED TESTS PASSED** (310 default tests passed, 6 PostgreSQL-only skips + 6 previously validated PostgreSQL runtime tests; browser and fleet checks) |
