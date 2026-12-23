# Coresome Phase 6 Final Release Report

Date: 2026-12-23 UTC
Final release: `phase6-final-9dba882-20261223`
Functional code commit: `4f35d6f`
Final application/documentation commit: `9dba882`
Production host: Hostinger `srv1988733` (`100.119.169.43`)

## Outcome

Phase 6 completed the independently executable release work and deployed the
production-ready restricted customer product: the real service-credit wallet,
separate expiring promotional-credit ledger, private invitation campaigns,
one-time share links, revocation and campaign statistics, updated customer
wallet UI and a gated PostgreSQL/SQLite migration.

The public commercial launch is **not** marked complete. Real checkout, real
SmartBill issuance, unrestricted onboarding and hostile public multi-tenancy
remain fail-closed behind owner, accounting, legal, live-test and independent
security review gates. No real payment, invoice, GPU reset or security audit is
claimed where one did not occur.

| Major area | Final classification |
|---|---|
| Real wallet cutover (`funding_mode=real`) | **DEPLOYED / LIVE VERIFIED** |
| Historical simulated balances preserved and hidden from customer wallet | **DEPLOYED / LIVE VERIFIED** |
| Invitations and promotional-credit module | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** |
| Campaign administration UI | **IMPLEMENTED / browser-tested / DEPLOYED** |
| Separate append-only promotional ledger and one-grant-per-account constraint | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED** |
| Paid Revolut checkout | **IMPLEMENTED / AUTOMATED TESTS PASSED / BLOCKED — OWNER ACTION REQUIRED** |
| Revolut production webhook and 13-event subscriptions | **DEPLOYED / LIVE VERIFIED** |
| SmartBill `CORE` adapter, PDF and ambiguity handling | **IMPLEMENTED / AUTOMATED TESTS PASSED / LIVE READ-ONLY VERIFIED** |
| Live SmartBill issuance | **BLOCKED — OWNER ACTION REQUIRED** |
| Controlled real `$5` payment acceptance | **BLOCKED — OWNER ACTION REQUIRED** |
| Customer public/mobile/light/dark experience | **AUTOMATED/BROWSER TESTS PASSED / DEPLOYED** |
| 4 hosts and 20 GPUs accounted for; 19 `ok`, 1 documented historical Remapped Rows warning | **LIVE VERIFIED** |
| 20/20 unallocated GPUs mining independently at 320 W | **LIVE VERIFIED** |
| Real 20-simultaneous customer lifecycle test | **BLOCKED — OWNER ACTION REQUIRED** |
| Existing real-hardware workload qualification | **LIVE VERIFIED 57/57 cases** |
| Isolated PostgreSQL 17 integration and concurrency | **AUTOMATED TESTS PASSED 8/8** |
| Owner administrator MFA enrollment | **BLOCKED — OWNER ACTION REQUIRED** |
| Independent security review and Docker/NVIDIA risk acceptance | **BLOCKED — EXTERNAL REVIEW / OWNER ACTION REQUIRED** |
| Per-GPU hardware sanitization | **UNSUPPORTED — DOCUMENTED LIMITATION** (`qualified_unsanitized`) |
| Final legal and fiscal documents | **BLOCKED — OWNER/LEGAL/ACCOUNTANT APPROVAL** |
| Purelymail credential rotation | **BLOCKED — OWNER ACTION REQUIRED** |
| Public registration | **BLOCKED — OWNER ACTION REQUIRED** |

## Production deployment

The deployment used
`scripts/phase6/deploy_commercial_release.py`, an atomic release symlink,
root-only configuration backup, verified encrypted database backup, one
additive PostgreSQL migration and restart of only
`coresome-commercial.service`.

Observed values after deployment:

| Component | State |
|---|---|
| Commercial release | `/opt/coresome-commercial/releases/phase6-final-9dba882-20261223` |
| Commercial service | active, local health 200 |
| Control plane | active; unchanged |
| Gateway | active; unchanged |
| Public SSH | active; unchanged |
| Customer funding | `funding_mode=real` |
| Balance enforcement | enabled |
| Registration | `invite` |
| Revolut API / Hosted Checkout | disabled / disabled |
| SmartBill issuance / fiscal gate | disabled / disabled |
| PostgreSQL migration | `postgres:008_phase6_invitations_promotions` applied |
| Promotion table grants | 16/16 expected DML grants for `coresome_commercial_app` |
| Customers | 38 total, 9 approved |
| Historical simulated balance | `1682.41655777 USD` unchanged in original table |
| Real ledger entries / payment orders / invoices | 0 / 0 / 0 |
| Campaigns / batches / grants / promotion entries | 0 / 0 / 0 / 0 |
| Hosts | 4/4 online |
| GPUs | 20/20 accounted and commercially qualified; 19 `ok`, 1 documented historical Remapped Rows warning (`counter=2`, unchanged), 20/20 `qualified_unsanitized` |
| Independent miners | 20/20 active; 20/20 desired mining |
| Power limits | 20/20 at 320 W |
| GPU claims / active instances / orphan claims | 0 / 0 / 0 |
| Public sites | Coresome, Zecela Examene and Zecela Info HTTP 200 |

Protected container identities remained exactly unchanged during deployment:

```text
zle-prod-app-1=27f3c9f251b1
zle-prod-caddy-1=66e392389e1f
zle-prod-postgres-1=d9ae6154d8f2
coresome-postgres=331dcc667b24
```

Evidence:

- `docs/evidence/phase6/deployment-phase6-wallet-4f35d6f-20261223.json`
- `docs/evidence/phase6/deployment-phase6-final-9dba882-20261223.json`
- `docs/evidence/phase6/production-after-wallet-cutover.json`
- `docs/evidence/phase6/production-gate-check.json`

## What changed

### Real wallet and simulated-data retirement

- Customer configuration is now `funding_mode=real` while checkout and
  invoicing remain independently disabled.
- The normal customer wallet shows paid credit, active promotional credit,
  pending usage and combined available runway.
- Historical simulated rows remain in `billing_entries` and
  `credit_accounts` for audit but are excluded from the real customer wallet.
- Simulated top-ups and simulated administrative adjustments return fail-closed
  errors while real funding is active.
- Simulated funding cannot satisfy a deployment/start check or pay real usage.
- New promotional entries cannot be posted to `real_credit_ledger`; they use
  the separate promotional ledger.
- Usage consumes active promotional credit first, then paid credit. Usage
  corrections reverse paid usage before promotional usage.

### Invitations and promotions

- Migration `031_phase6_invitations_promotions.sql` and PostgreSQL migration
  `008_phase6_invitations_promotions.sql` add campaigns, batches, grant records
  and an append-only promotional ledger.
- Campaigns always start disabled. Activation is separate, requires MFA and
  explicit confirmation, and is audited.
- Generation supports up to 200 unique one-time invitations per batch, optional
  email binding, credit amount and both expiry periods.
- Invitation codes are random and stored only as SHA-256 hashes. Share links
  use a URL fragment so proxies and application logs never receive the secret.
- Unused invitations can be revoked. Redemption and grant creation occur in
  one database transaction.
- `UNIQUE(user_id)` on grants enforces one initial promotional grant per
  account; `UNIQUE(invitation_hash)` prevents reuse.
- Registration rate limiting is applied before invitation redemption.
- Administrators can inspect conversion, approved redemptions, granted,
  consumed, remaining and expired credit and export audited CSV statistics.
- No production campaign, batch or code was created or distributed.

See `INVITATIONS_AND_PROMOTIONS.md`.

### Browser experience

- Paid and promotional balances are distinct; the customer sees combined
  spendable credit without simulated-balance language in real mode.
- Public copy now uses published rates rather than simulated pricing.
- The register page reads `#invite=<code>`, fills the code and removes it from
  browser history.
- The private administration has a responsive Invitations & Promotions panel
  with explicit activation confirmation, one-time link copy, revocation and
  campaign export.
- Existing dashboard, deployment, login, support, workspace, legal and billing
  navigation remain intact.

### Payments and invoices

No new payment provider, currency formula or company was introduced. The
existing ZECE LA GRILE S.R.L. / dedicated Revolut and SmartBill integrations
remain isolated. The current live webhook was revalidated against documented
Revolut Merchant API behavior and all 13 supported events match.

No real financial transaction was initiated. See
`LIVE_PAYMENT_ACCEPTANCE_REPORT.md`.

## Validation

| Validation | Result |
|---|---|
| Full Python suite | **374/374 unique tests passed**: 366 passed in default run, 8 PostgreSQL-only skipped and all 8 passed separately; 0 failed, 0 unrun |
| Isolated PostgreSQL 17 | **8/8 passed**, including fresh migration through `008`, 70-GPU scheduler concurrency and concurrent financial flow |
| Frontend TypeScript and builds | commercial and workspace builds passed |
| npm audit | production and all-dependency audit: 0 vulnerabilities |
| Go public SSH | pinned Go 1.25.0: module verification, tests and vet passed |
| Trivy repository scan | 0 HIGH/CRITICAL vulnerabilities, 0 secrets |
| Public production browser suite | desktop/mobile, light/dark, fleet status and invitation fragment checks passed |
| Promotions admin browser suite | mocked explicit activation, one-time link, mobile and page-error checks passed |
| Fresh encrypted backup | isolation restore, live controller start, Rig 4 replica and SHA-256 passed |
| Existing fleet workload qualification | 57/57 real cases passed on all four rigs |
| 20-simultaneous real lifecycle | **not executed; blocked by owner-gated test credit and MFA** |
| Real payment acceptance | **not executed; blocked by fiscal/legal/owner gates** |

Evidence:

- `docs/evidence/phase6/validation-summary.json`
- `docs/evidence/phase6/postgresql-integration.json`
- `docs/evidence/phase6/go-validation.json`
- `docs/evidence/phase6/dependency-security.json`
- `docs/evidence/phase6/public-browser.json`
- `docs/evidence/phase6/promotions-browser.json`

## Production backup

The first wallet-cutover backup was:

```text
control-plane-20261223T105608Z.tar.gz.gpg
SHA-256 4879f60548b40cdf270f61f9f1838fa7ecd194a18adb9cd2ff7d611b0acc59c4
```

The final release took another fresh verified backup immediately before the
documentation/gate-script release:

```text
control-plane-20261223T110426Z.tar.gz.gpg
SHA-256 d843fc760367f9f441c4c5ff92382cd8d6159218562a3e55abaa6fce964fac93
```

Each backup passed encryption, integrity, isolated restore/live controller
start and secondary off-site replica checksum verification. Ciphertext was
staged root-only on the VPS and verified again before its release.

The daily backup service had a transient 2026-12-23 SSH timeout to the VPS;
the manual installed-release backup immediately before deployment succeeded.
Investigate that timer failure as operational evidence rather than assuming a
successful scheduled backup.

## Fleet stability

The live pre- and post-deployment fleet was 4/4 online, 20/20 accounted and
commercially qualified, zero claims/instances and 20/20 independent miners at
320 W. Nineteen GPUs report clean `health_status=ok`; Rig 2
`GPU-4d894d9b-859c-f833-0513-6f42e8c491be` retains the documented historical
`Remapped Rows uncorrectable counter=2`, unchanged from its prior canary and
monitoring evidence. It is not described as warning-free. The 57/57 Phase 5
requalification remains valid and is cited accurately. It is not represented as
a twenty-simultaneous customer test. The latter stays blocked until the owner
funds a dedicated internal test account through an audited path and approves
the window. See `CONCURRENT_GPU_STABILITY_REPORT.md`.

## Residual security and legal limits

- Rootful native Docker shares the host kernel and NVIDIA driver TCB; this is
  not hostile multi-tenant isolation.
- The 20 GPUs remain `qualified_unsanitized`. No independent hardware reset or
  complete VRAM sanitization is claimed.
- Independent security review and explicit owner risk acceptance remain open.
- Single-VPS PostgreSQL is isolated but is not high availability or automatic
  failover.
- The legal entity and pricing configuration were preserved; no tax/VAT or
  accounting claim was invented.
- Owner MFA, final legal/fiscal approval and credential rotation remain open.
- Public registration and marketing activation remain disabled by invariant.

## Handover documents

- `FINAL_OWNER_ACTIONS.md` — consolidated owner decisions and activation order
- `PRODUCTION_CONFIGURATION_CHECKLIST.md` — measured configuration and gates
- `LIVE_PAYMENT_ACCEPTANCE_REPORT.md` — blocked real-payment procedure
- `CONCURRENT_GPU_STABILITY_REPORT.md` — fleet evidence and 20-instance plan
- `CUSTOMER_ONBOARDING_PHASE6.md` — customer instructions
- `INVITATIONS_AND_PROMOTIONS.md` — administration and ledger design
- `PHASE6_OPERATIONS_RUNBOOK.md` — normal operations and incident handling
- `PHASE6_ROLLBACK_RUNBOOK.md` — release, financial and database rollback
- `COMMERCIAL_LAUNCH_GATES.json` — machine-readable gate matrix

## Release conclusion

The restricted production product is deployed and operational for
owner-controlled internal use. Real customer monetary activity is deliberately
disabled. The next legitimate milestone is not another infrastructure research
phase: it is the owner/accountant/legal decisions and credentials listed in
`FINAL_OWNER_ACTIONS.md`, followed by the controlled real payment and approved
20-instance acceptance tests.
