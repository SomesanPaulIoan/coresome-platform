# Coresome Phase 7 — Simulated Funding Removal Report

Date: 2026-12-23 UTC
Final production release: `phase7-final-f000486-20261223`
Deployed application commit: `f000486`
Production host: `srv1988733` (`100.119.169.43`)

## Outcome

Simulated funding functionality has been removed from the production
application, APIs, administration, customer experience and deployment path.
Production now supports only:

1. paid USD service credits funded through verified real payments; and
2. promotional credits granted by authorized, one-time invitation campaigns.

The 38 historical legacy balance rows totaling **`$1,682.41655777`** are in an
immutable, non-spendable archive outside the commercial application role's
accessible schema. They are absent from customer wallets, customer history,
normal administration and API responses. The retired operational tables,
top-up endpoint, configuration switch and administrator credit-generation
control are gone.

| Area | Classification |
|---|---|
| All `simulated funding` production logic and flags | **DEPLOYED** |
| Top-up and simulated account-credit endpoints | **REMOVED / LIVE VERIFIED HTTP 404** |
| Legacy balance/billing/usage archive | **LIVE VERIFIED / IMMUTABLE / NON-SPENDABLE** |
| New accounts start at zero paid and zero promotional credit | **AUTOMATED TESTS PASSED** |
| Paid and promotional ledgers stay separate | **AUTOMATED TESTS PASSED / DEPLOYED** |
| Public, customer and administrator terminology cleanup | **DEPLOYED / BROWSER VERIFIED** |
| Generated production bundles | **CLEAN — 0 retired terms** |
| Production GPU prices | **Published commercial rates; unchanged** |
| PostgreSQL migration/remediation | **LIVE VERIFIED** |
| Fleet, mining and protected containers | **LIVE VERIFIED** |
| Revolut and SmartBill integrations | **PRESERVED / FLAGS UNCHANGED** |
| Independent/owner launch gates | **UNCHANGED — STILL REQUIRED** |

## Code and data changes

### Backend

- Removed `commercial/service.py::topup_test_credit` and
  `admin_adjust_credit`.
- Removed `/api/v1/billing/topup`,
  `/api/v1/admin/accounts/<id>/credit`, and the simulated CLI
  `adjust-credit` command.
- Removed the `funding_mode` property, configuration option and all
  simulated branches. Service configuration rejects any non-real legacy mode.
- Removed `credit_balance_usd`, simulated transaction arrays, simulated usage
  labels and funding-mode fields from customer/admin API contracts.
- Removed `test_pricing`/`pricing_test_data` from current snapshots and API
  responses; historical snapshots are sanitized before display.
- New customers receive no legacy balance row. Paid and promotional balances
  are derived only from their separate append-only ledgers.
- Usage synchronization and billing both exclude historical non-real
  deployments. This is a permanent audit filter; new deployments are guarded
  at the database level to accept only `REAL` internal funding state.

### Frontend

- Deleted the obsolete simulated billing panel and top-up workflow.
- Removed every simulated funding/pricing badge, translation, empty state,
  notification and error branch from customer and administrator UI.
- Wallet UI displays paid balance, active promotional balance, combined
  spendable credit and real usage.
- Unavailable checkout is stated explicitly as **Credit purchases paused**.
- Removed the administrator simulated-credit column and action. Real
  adjustments remain only in the MFA-gated Financial panel.
- Updated customer legal and help pages to describe paid and promotional
  entitlements only.

### PostgreSQL and SQLite migrations

| Deployment | Migration | Result |
|---|---|---|
| PostgreSQL | `postgres:009_phase7_remove_simulated_funding` | Applied |
| PostgreSQL | `postgres:010_phase7_remediate_legacy_rebill` | Applied |
| PostgreSQL | `postgres:011_phase7_remove_recreated_legacy_usage` | Applied |
| SQLite test schema | `032`, `033`, `034` | Automated migration tests passed |

Migration `009` copied exact historical rows into the isolated
`coresome_audit_archive` schema, revoked application access, removed
`credit_accounts` and `billing_entries`, and added database guards rejecting
new non-real deployments.

## Historical archive

The immutable archive manifest records:

| Archived data | Count | Exact USD amount |
|---|---:|---:|
| Legacy funding account balances | 38 | `$1,682.41655777` |
| Legacy billing entries | 562 | `$1,682.41655777` |
| Legacy usage snapshots | 508 | `$2.66714278` |
| Simulated funding audit events | 56 | — |
| Simulated exhaustion deployment events | 1 | — |

`has_schema_privilege('coresome_commercial_app', 'coresome_audit_archive',
'USAGE')` is `false`. Both retired operational tables are absent. The archive
is never joined to wallet, deployment, payment, pricing or usage calculations
and cannot fund compute.

## Remediation incident and reconciliation

Immediately after the first cleanup release, an older in-memory application
process briefly accrued real-ledger usage for historical retired deployments
before the fixed process took over. The release audit detected it before final
acceptance.

The service was stopped immediately. Impact and resolution:

- affected legacy accounts: **26**;
- erroneous real-ledger rows: **421** (360 GPU usage, 61 storage usage);
- erroneous amount: **`-$2.26076193`**;
- recreated legacy usage snapshots and meters: **421 / 421**;
- compensating append-only ledger reversals: **421**;
- final real-ledger net: **0 units / `$0.00`**;
- accounts with negative balances: **0**;
- operational legacy usage snapshots/meters after cleanup: **0 / 0**;
- historical ledger entries deleted: **none**.

Migration `010` preserved all original entries and appended exact
`REVERSAL` rows with stable idempotency keys and an immutable remediation
manifest. Migration `011` archived and removed the recreated empty snapshots.
The final 25-second live soak showed no change:

```text
ledger_rows=842  ledger_units=0  reversals=421  negative_users=0
usage_snapshots=0  usage_meters=0  legacy_usage=0
```

This incident is recorded in
`docs/evidence/phase7/remediation-incident.json`; it was fully compensated and
did not change any paid purchase, payment order or invoice.

## Production state

| Component | Observed state |
|---|---|
| Commercial release | `/opt/coresome-commercial/releases/phase7-final-f000486-20261223` |
| Commercial service | active and healthy |
| Control plane / gateway / public SSH | active; unchanged |
| Payments / checkout / invoicing / fiscal gate | false / false / false / false |
| `funding_mode` configuration key | absent |
| Registration | `invite` |
| Real payment orders / invoices | 0 / 0 |
| Promotional ledger entries / grants | 0 / 0 |
| Hosts | 4/4 online |
| GPUs | 20/20 accounted and commercially qualified |
| Health diagnostics | 19 `ok`; 1 documented historical Remapped Rows warning, unchanged |
| Independent miners | 20/20 active |
| Power limits | 20/20 at 320 W |
| GPU claims / active instances / orphans | 0 / 0 / 0 |
| Protected containers | all four IDs unchanged |
| Public sites | `coresome.eu`, `zecelaexamene.ro`, `zecelainfo.ro` HTTP 200 |

Evidence: `docs/evidence/phase7/production-final.json` and
`docs/evidence/phase7/deployment-phase7-final-f000486-20261223.json`.

## Verification

| Check | Result |
|---|---|
| Full default Python suite | 371 passed; 8 PostgreSQL-only skipped for separate run; 0 failed |
| Isolated PostgreSQL 17 suite | 8/8 passed including all migrations through `011` |
| Combined unique Python result | **379/379 passed; 0 failed; 0 unrun** |
| Frontend TypeScript and commercial/workspace builds | Passed |
| Generated bundle terminology scan | **0 retired terms** |
| Frontend source terminology scan | **0 retired terms** |
| Backend runtime terminology/endpoints scan | **0 retired terms or endpoints** |
| Production public browser | Passed: desktop/mobile, light/dark, pricing, register fragment, bundle/API terminology |
| Customer/admin production-bundle browser | Passed: real balances, no top-up/generation control, mobile/theme checks |
| npm audit | 0 vulnerabilities in production and all dependencies |
| Go public SSH | `go mod verify`, tests and vet passed |
| Trivy | 0 HIGH/CRITICAL vulnerabilities and 0 secrets |
| Production endpoint removal | `/billing/topup` and admin credit endpoint return HTTP 404 |
| Stability soak | Stable for 25 seconds after migration `011` |

Evidence:

- `docs/evidence/phase7/validation-summary.json`
- `docs/evidence/phase7/terminology-audit.json`
- `docs/evidence/phase7/remediation-incident.json`
- `docs/evidence/phase7/stability-soak.json`

## Preserved production services

- All 20 GPUs remain installed, qualified and accounted for; no rig was
  rebooted or modified.
- All 20 independent Pearl miners remained active at 320 W after zero active
  allocations were confirmed.
- Existing customer/user data, deployment ownership and historical deployment
  records remain intact.
- Revolut and SmartBill integrations, credentials and disabled activation
  flags are unchanged.
- Promotional invitations, grants, expiry and separate ledger behavior are
  unchanged.
- `zecelaexamene.ro`, `zecelainfo.ro` and their protected containers were not
  modified.

## Screenshots

Production public pages:

- [Homepage desktop light](evidence/phase7/screenshots/production-home-desktop-light.png)
- [Homepage desktop dark](evidence/phase7/screenshots/production-home-desktop-dark.png)
- [Homepage mobile light](evidence/phase7/screenshots/production-home-mobile-light.png)
- [Homepage mobile dark](evidence/phase7/screenshots/production-home-mobile-dark.png)
- [Pricing mobile](evidence/phase7/screenshots/production-pricing-mobile.png)
- [Invitation registration mobile](evidence/phase7/screenshots/production-register-mobile.png)

Customer and administrator production bundle with real-only mocked APIs:

- [Customer dashboard](evidence/phase7/screenshots/customer-dashboard-light-desktop.png)
- [Customer billing mobile dark](evidence/phase7/screenshots/customer-billing-dark-mobile.png)
- [Administrator accounts](evidence/phase7/screenshots/admin-accounts-light-desktop.png)
- [Administrator promotions mobile dark](evidence/phase7/screenshots/admin-promotions-dark-mobile.png)

## Launch gates

This cleanup closes the simulated-funding acceptance criterion. It does not
change the remaining owner, fiscal, legal, MFA, real-payment acceptance,
independent security review, 20-simultaneous live test, public registration or
Rig 4 BMC gates in `COMMERCIAL_LAUNCH_GATES.json`.

No real payment, real invoice, public registration or hostile multi-tenant
activation was performed or claimed.
