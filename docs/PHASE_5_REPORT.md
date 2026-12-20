# Phase 5 Report — Commercial Readiness, Payments, Invoicing, PostgreSQL and GPU Sanitization

Date: 2026-12-20

## Outcome

Phase 5 implementation is committed, pushed, deployed to the Coresome VPS, and
live-validated across all four physical rigs and all 20 GPUs. The deployment
preserved the Docker-only architecture, existing application/model catalog,
SSH/SCP/SFTP/VS Code access, browser workspace, mining fallback, existing GPU
prices and resource policies, and unrelated `zecelaexamene.ro` / `zecelainfo.ro`
services.

The live commercial controls remain intentionally closed:

- production `funding_mode` is still `SIMULATED`;
- `payments.enabled`, `payments.checkout_enabled`, invoicing and live
  transactional email are false;
- no real payment was initiated;
- no real customer credit or real invoice was created;
- PostgreSQL application compatibility is implemented and rehearsed, but
  production has not been switched off SQLite;
- no production GPU was reset or hardware-sanitized; all 20 remain
  `qualified_unsanitized`.

## Production deployment

Committed and pushed release: `44abeaa`.

| Component | Deployed release | Health/data |
|---|---|---|
| Control plane | `phase5-44abeaa-control` | active, health 200, SQLite `ok`, migration `019_phase5_gpu_sanitization` |
| Commercial API/UI | `phase5-44abeaa-commercial` | active, health 200, SQLite `ok`, migrations `023` and `024` |
| Browser/public SSH gateway | `phase5-44abeaa-gateway` | active, Tailscale TLS and both listeners healthy, SQLite `ok` |
| Host agents | `0.4.13` retained | 4/4 ONLINE |
| Public SSH ingress | `phase4-fdaad2e-public-ssh` retained | stable host-key fingerprint unchanged |

The public bundle `assets/index-Ce85GTxY.js` is serving on
`https://31.97.46.227:8443`. The public `/admin` route returns 404 while the
private Tailscale administration origin remains available.

Protected containers remained byte-for-byte unchanged by ID:

```text
zle-prod-app-1       27f3c9f251b1
zle-prod-caddy-1     66e392389e1f
zle-prod-postgres-1  d9ae6154d8f2
```

`zecelaexamene.ro` and `zecelainfo.ro` both returned HTTP 200 after rollout.
No Docker daemon, host, Tailscale daemon, firewall table, `zle-prod` container
or unrelated educational service was restarted or reconfigured.

Evidence: `docs/evidence/phase5/production-rollout.json`.

## Company identity and provider mapping

The operating entity was verified against the official ANAF public taxpayer
service and the read-only provider discovery:

- **ZECE LA GRILE S.R.L.**;
- tax ID `53193948`;
- Trade Registry `J2025100876005`;
- registered office: Str. Împăratul Traian nr. 27, Bistrița, Bistrița-Năsăud;
- not VAT-registered in the checked 2026-12-20 public response;
- not listed in the checked RO e-Factura register response.

The main Zece la Info SmartBill account maps to CIF `53193948` and invoice
series `ZLG`; the meditation integration uses separate credentials and `ZLI`.
Revolut's main webhook is registered for the Zece la Info application and the
meditation merchant is separately configured. `ZECE LA INFORMATICA S.R.L.`,
`ZLI`, and educational payment/invoicing credentials are excluded.

Coresome proposes the dedicated `CORE` SmartBill series. It is not yet created
or activated. Revolut's Merchant API does not expose a legal-entity lookup by
secret key, so final merchant-owner confirmation remains an activation action.
No provider secret was copied into Git or evidence.

See `COMPANY_IDENTITY_VERIFICATION.md` and
`docs/evidence/phase5/company-provider-verification.json`.

## Real credit system and financial ledger

Implemented in `commercial/financial_ledger.py`, `commercial/money.py`,
`commercial/billing.py` and commercial migration `023`:

- USD balances derive from an append-only `real_credit_ledger`;
- exact 1e-8 USD integer units and exact Decimal quote/tax arithmetic are used;
- purchase, GPU usage, storage usage, promotional credit, admin adjustment,
  refund, chargeback, correction and reversal entry types are distinct;
- deterministic idempotency keys and unique constraints block duplicate charges
  and double credit;
- SQLite and PostgreSQL triggers reject ledger updates/deletes;
- existing simulated `credit_accounts` / `billing_entries` are untouched and
  never converted;
- deployment records carry `funding_mode=SIMULATED|REAL`;
- real usage is charged incrementally through `real_usage_meter` and reconciled
  with corrections rather than mutable balances;
- production has zero `REAL` deployments, zero payment orders and zero real
  ledger entries.

See `FINANCIAL_LEDGER.md` and `PAYMENT_ARCHITECTURE.md`.

## Revolut checkout and BNR FX

Implemented against the official Revolut Merchant API version `2025-12-04`:

- server-side order create/recover/retrieve/cancel/refund and dispute reads;
- namespaced `CORESOME-...` merchant references;
- immutable payment quotes protected by a database trigger;
- raw-body webhook HMAC signature, timestamp window, event fingerprint and
  duplicate/out-of-order handling;
- independent server-to-server order verification before any credit;
- exact amount, currency, merchant-reference and ownership checks;
- pending order, refund, chargeback and dispute reconciliation;
- card data never enters Coresome.

BNR support uses the current official endpoint discovered from BNR's 2026
relocation notice: `https://curs.bnr.ro/nbrfxrates.xml`. A live read-only call
on 2026-12-20 validated HTTPS fetch, secure XML parsing and returned the
official publication dated 2026-12-18 at `4.9910 RON/USD`
(SHA-256 `9e3067ded7907a3ffc94fcb34286c261be3cc7c99d64f4e1b041124b0be2d5e1`).
That live value is evidence only; no live checkout was enabled.

Romanian orders use the official BNR snapshot and pay in RON while crediting
the requested USD service-credit amount. International orders pay directly in
USD. BNR failure/staleness disables Romanian quotes; no estimate/markup is
substituted.

See `REVOLUT_INTEGRATION.md`, `BNR_EXCHANGE_RATE_POLICY.md` and
`docs/evidence/phase5/bnr-official-source.json`.

## Customer billing and financial administration UI

The Usage & Billing page was redesigned and deployed with:

- real USD available balance, pending usage, current hourly rate and runway;
- 30-day purchases/usage chart based on ledger data;
- GPU/storage spending breakdown;
- Add Credits responsive modal with suggested/custom USD amounts;
- explicit Individual/Business billing profile, ISO countries, Romanian county
  dropdown and country-aware validation;
- final RON/USD quote review, BNR publication, tax treatment and unchecked
  Terms/Privacy controls;
- payment orders, invoice history/PDF download, billing profiles and ledger
  transaction history;
- separate non-monetary simulated-credit section;
- balance indicator in the customer header;
- light/dark/system themes and mobile layouts.

The private Financial administration tab uses real database data for collected
funds by currency, outstanding credits, consumed GPU/storage value, refunds,
chargebacks, payment orders, invoices, customer balances, per-rig/GPU revenue,
GPU utilization, BNR history, reconciliation issues and integration health. It
requires an MFA-enrolled administrator, exposes audited CSV exports, and leaves
processing fees explicitly unavailable until reconciled Revolut statements
are imported.

Synthetic-data browser validation passed 12/12 checks and produced ten
verified screenshots under `screenshots/phase5/`. The live production browser
smoke passed 12/12 checks with no unexpected errors, confirming the simulated
mode, closed checkout gate, mobile layout, legal pages and private financial
MFA gate.

Evidence:

- `docs/evidence/phase5/billing-browser.json`
- `docs/evidence/phase5/production-browser.json`

## Billing profiles, tax and invoicing

Implemented:

- country-aware billing profiles without IP-based residency inference;
- versioned `tax_policies` with approved/draft/retired states;
- no hardcoded VAT rate or exemption;
- SmartBill client, durable invoice queue, bounded retry, ambiguous-outcome
  quarantine, PDF proxy, customer history and admin retry;
- unique invoice record per payment order;
- invoice currency equals the actual immutable payment currency/amount;
- payment and invoice failures are independent and cannot duplicate wallet
  value;
- automatic invoice email queueing remains behind the sender credential gate.

Live invoicing remains disabled. The proposed `CORE` series, company/bank/tax
configuration, VAT/e-Factura treatment and real invoice samples require
accountant/owner review. No real invoice was issued.

See `BILLING_AND_INVOICING.md` and `TAX_AND_EFACTURA_REVIEW.md`.

## PostgreSQL implementation and rehearsal

Implemented:

- SQLite/PostgreSQL selection from a URL or protected URL-file secret;
- bounded connection pool;
- parameter/query compatibility layer and mapping-row compatibility;
- serialized PostgreSQL writer transaction guard preserving the scheduler and
  ledger write contract;
- checked-in PostgreSQL baselines for control, commercial and gateway;
- PostgreSQL append-only ledger/evidence and payment-quote immutability
  triggers;
- current-production sanitized rehearsal with the checked-in baselines;
- 70-GPU scheduler benchmark and isolated `pg_dump`/restore drill.

Validation results:

- the pre-upgrade rehearsal matched all row counts and SHA-256 digests
  (control 24 tables, commercial 30, gateway 7);
- the final post-rollout rehearsal included migrations `019`, `023` and `024`
  and matched all row counts/digests across control 25, commercial 44 and
  gateway 7 tables;
- final reconciliation preserved 4 hosts, 20 GPUs, 0 active claims, 38 users,
  the exact `$1,682.58750562` simulated balance after live fleet tests,
  historical charges, 574 released allocations/storage records, pricing/model
  catalog and gateway grants;
- PostgreSQL 70-GPU benchmark: 70 successful allocations, 70 unique claims,
  0 duplicate/overcommitted GPU claims, 0 unexpected errors, p95 6,242.456 ms
  in the isolated local run;
- isolated backup/restore matched 44 tables, 38 users, 266 deployments, 523
  billing entries and exact simulated balance;
- four PostgreSQL runtime tests passed for fresh migrations, append-only
  ledger concurrency, commercial payment flow and gateway one-time grants.

Production remains on SQLite. The current VPS has 1 vCPU and 3,910 MiB total
RAM (~2 GiB available) while hosting protected `zle-prod`; no second database
was installed or shared with the educational service. A dedicated PostgreSQL
failure domain and owner approval are required before cutover.

See `POSTGRESQL_PRODUCTION_CUTOVER.md` and the PostgreSQL Phase 5 evidence
files.

## GPU sanitization

Implemented:

- append-only per-GPU `gpu_sanitization_evidence`;
- complete measured evidence contract for a `PASSED` isolated canary;
- automatic commercial quarantine for `FAILED`, `RECOVERY_REQUIRED` or
  `UNSUPPORTED`;
- manual-quarantine preservation;
- credential-field rejection in evidence;
- per-request/config `require_gpu_sanitization` scheduler gate;
- read-only topology/process/mining preflight tool.

Read-only preflight ran on all four rigs: all 20 GPUs were actively mining,
none was safe to reset, Rig 3's two group-32 GPUs share a reset domain, and
Rig 2's historical Remapped Rows condition remains recorded. The exact driver
and topology evidence is under `docs/evidence/phase5/gpu-sanitization-preflight-rig*.json`.

No reset, bus reset, driver reload, reboot, synthetic marker write or
destructive memory test was executed. All 20 GPUs remain
`qualified_unsanitized`; the independent hardware/canary gate is still open.

See `GPU_SANITIZATION_MATRIX.md`.

## Fleet and recovery validation

The deployed fleet passed a controlled sequential live test:

| Scenario | Result |
|---|---|
| Rig 1, 4 GPUs | READY, restart cycle, terminate, mining restored |
| Rig 2, 4 GPUs | READY, fifth mining container ID preserved, terminate, all 5 restored |
| Rig 2, 5 GPUs | READY, Stop, retained full-SSD billing at `$0.00416667/h`, Start, terminate |
| Rig 3, 6 GPUs | READY, terminate, all 6 mining restored |
| Rig 4, 5 GPUs | READY, terminate, all 5 mining restored |

Additional checks:

- cross-account instance and workspace-grant access returned 404;
- every unrelated rig's mining container IDs stayed unchanged during each
  scenario;
- every agent restarted while its rig's miner container IDs remained identical;
- gateway restart recovered with public health 200 and unchanged `zle-prod`
  container IDs;
- final state: 4/4 hosts ONLINE, 20/20 mining, zero GPU claims, zero active
  instances, zero retained test volumes, zero active workspace grants/browser
  sessions/public SSH leases.

Evidence:

- `docs/evidence/phase5/fleet-live-validation.json`
- `docs/evidence/phase5/recovery-validation.json`

## Regression and verification

- Python suite: **310 passed, 0 failed, 0 skipped** with the isolated
  PostgreSQL test server enabled.
- PostgreSQL-specific runtime tests: **4 passed**.
- Frontend strict TypeScript and both Vite production builds: **passed**.
- `npm audit --audit-level=high`: **0 vulnerabilities**.
- Synthetic billing/admin browser walkthrough: **12/12 checks**, 10
  screenshots, zero browser/network/CSP errors.
- Live production browser smoke: **12/12 checks**, zero unexpected errors.
- Live fleet validation: **9/9 checks**, all 20 GPUs sequentially exercised.
- Recovery validation: **passed**.
- Pre-change and post-validation encrypted backups passed restore drill and
  Rig 4 ciphertext replica verification.

Evidence summary: `docs/evidence/phase5/test-summary.json`.

## Legal and domain preparation

The placeholder legal pages were replaced by structured, review-gated pages
for Terms, Privacy, Acceptable Use, Payment and Credit, Refunds, Storage
Retention and Deletion, Security/Shared Responsibility, and Legal Company
Information. They identify ZECE LA GRILE S.R.L. and explicitly state that
professional review and live-billing approval are pending.

`scripts/phase5/configure-coresome-domain.sh` and its rollback script prepare
`coresome.ai` / `jupyter.coresome.ai` ingress while preserving the public IP
origin, private Tailscale administration, public SSH and all unrelated routes.
The script has not been applied because DNS/domain purchase is an owner action.

The transactional email renderer/outbox/retry worker is implemented and
mock-tested. Official `coresome.ai` SMTP credentials, sender identity,
SPF/DKIM/DMARC and live delivery are not configured.

See `DOMAIN_AND_EMAIL_SETUP.md`.

## Remaining owner and external actions

1. **Legal and tax approval:** review/approve the final Terms, Privacy,
   acceptable-use, payment/credit, refund and storage policies; approve exact
   tax treatments for RO/EU/non-EU individual/business cases; determine RO
   e-Factura obligations; confirm refund/credit-note treatment.
2. **SmartBill setup:** create the dedicated `CORE` series under ZECE LA GRILE
   S.R.L., confirm company/bank/tax settings, and provide dedicated Coresome
   credentials via protected files outside Git.
3. **Revolut setup:** confirm legal-entity ownership in Revolut Business,
   provide a dedicated Coresome merchant secret and separate webhook secret,
   register the Coresome webhook only after the domain is live, and perform a
   small owner-controlled real purchase after all legal/fiscal gates close.
4. **Domain/DNS:** purchase `coresome.ai`, create approved A records for the
   public endpoint and Jupyter/SSH hostnames, then run the prepared domain
   script with explicit approval and verify certificates and route isolation.
5. **Official email:** provide `coresome.ai` sender identity, SMTP host/port/
   credentials, and DNS verification records; enable delivery only after
   SPF/DKIM/DMARC verification and controlled tests to the owner recipient.
6. **PostgreSQL infrastructure:** approve/provision a dedicated encrypted
   PostgreSQL failure domain with the recommended 4 vCPU / 8 GiB RAM (minimum
   non-HA 2 vCPU / 4 GiB), TLS/SCRAM, least-privilege roles, WAL/PITR, offsite
   encrypted backups and restore/failover validation; then schedule the
   single-authority cutover and repeat the 70-GPU benchmark on target hardware.
7. **GPU sanitization:** provide isolated canary hardware or a specific
   owner-approved maintenance window for a supported reset/sanitization
   procedure; keep sanitization-sensitive workloads prohibited until each
   physical GPU has measured evidence and review.
8. **Independent security review:** complete and document remediation/risk
   acceptance for the shared-kernel Docker/rootful daemon/NVIDIA TCB, ingress,
   storage, supply chain and residual HA/data-path risks.
9. **External paging/on-call:** configure and verify an independent alert
   destination outside the VPS; preserve the fixed owner operational recipient
   `paul.somesan02@gmail.com` until official branding/on-call ownership is
   approved.

## Explicit status classification

| Area | Status |
|---|---|
| Financial ledger, wallet separation, billing UI, admin exports | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** |
| Romanian RON + international USD checkout, Revolut lifecycle, BNR policy | **IMPLEMENTED / SANDBOX-MOCK VALIDATED**; live payments **BLOCKED — OWNER ACTION REQUIRED** |
| SmartBill invoice queue/PDF/retry | **IMPLEMENTED / MOCK VALIDATED**; live invoicing **BLOCKED — OWNER ACTION REQUIRED** |
| Transactional email engine | **IMPLEMENTED / MOCK VALIDATED**; live delivery **BLOCKED — OWNER ACTION REQUIRED** |
| PostgreSQL application adapters, rehearsal, benchmark, backup/restore | **IMPLEMENTED / AUTOMATED TESTS PASSED**; production cutover **BLOCKED — INFRASTRUCTURE/OWNER DECISION REQUIRED** |
| GPU sanitization evidence/quarantine/preflight | **IMPLEMENTED / READ-ONLY LIVE PREFLIGHT**; hardware sanitization **BLOCKED — OWNER CANARY/MAINTENANCE APPROVAL REQUIRED** |
| Domain migration automation | **IMPLEMENTED / DRY-RUN NOT APPLIED**; **BLOCKED — OWNER DOMAIN/DNS ACTION REQUIRED** |
| Legal pages | **DEPLOYED AS REVIEW-GATED DOCUMENTS**; professional approval and live commercial activation **BLOCKED** |
| Fleet, mining preservation, lifecycle, recovery, site isolation | **LIVE VERIFIED** |
| Full regression suite and builds | **AUTOMATED TESTS PASSED** (310 Python tests, frontend build, npm audit, browser checks) |
