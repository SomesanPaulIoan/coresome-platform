# Phase 14 Final Production Acceptance

Date: 2026-12-24 UTC

**Final classification: `CLOSED BETA BLOCKED BY SPECIFIC PREREQUISITES`**

The live fleet, backup, public application, support delivery, monitoring and
security checks were exercised. The 20-instance live allocation, lifecycle,
billing and cross-account acceptance run was not executed: the supported
commercial allocation path requires an authenticated owner account, and no
live owner MFA session or current owner credential was available in this
environment. The two stored legacy password files returned
`INVALID_CREDENTIALS`. No credential was reset, no MFA secret was read, and no
authenticated commercial API was bypassed.

No acceptance allocation was created. No GPU stopped mining, no paid or
promotional credit was consumed, and no payment, refund, credit grant or
invoice was created.

## Exact production release

| Component | Deployed identity |
| --- | --- |
| Repository baseline | `e2ebb0c` |
| Backup-host repair | `ec7ebb7` |
| Acceptance evidence and handover | `3236487` |
| Control plane | `/opt/coresome/releases/phase52-0058c91-20261220` |
| Commercial service | `/opt/coresome-commercial/releases/phase13-3ba4106-20261224` |
| Gateway | `/opt/coresome-gateway/releases/phase5-83c3024-20261220` |
| GPU agents | `0.4.13` on all four hosts |
| Commercial frontend | `/assets/index-o4CJ_iY8.js` |

The deployed control plane, commercial service, gateway and agents were not
upgraded during this phase. PostgreSQL, Revolut, SmartBill, Purelymail,
public SSH, browser workspace, global checkout and legal-policy versions were
preserved.

## Encrypted backup and restore proof

The first backup attempt failed before creating an archive. The installed
backup host was an older release that still queried the retired
`credit_accounts` table. Updating it exposed a second packaging defect: the
installer did not include the vendored `psycopg` runtime needed by the
isolated restored controller. The last known-good backup was not overwritten.

`scripts/phase2a/install-backup-host.sh` now requires a reviewed
`CORESOME_BACKUP_VENDOR_DIR`, verifies `vendor/psycopg`, copies it into the
immutable release, and refuses to activate a release without it. The corrected
release was installed and the production backup service passed its complete
encrypted restore drill.

The final backup was taken after the security remediation and support test:

- archive: `control-plane-20261224T133000Z.tar.gz.gpg`;
- SHA-256: `aa951596fa62fe27f60e59d11a8e2bbf928417471527c234f62c9e5c49416e88`;
- all three PostgreSQL databases restored in an isolated PostgreSQL 17.12
  container and passed integrity checks;
- an isolated restored controller passed `/healthz` and its authenticated host
  inventory matched the restored database;
- Rig 2 and the Rig 4 ciphertext replica have the same checksum;
- restored state: 4 hosts, 20 GPUs, 0 claims, 38 commercial users, $5.00 paid
  credit units and 0 promotional ledger entries.

Evidence: [`backup-verification.json`](evidence/phase14/backup-verification.json).

## Fleet baseline and Rig 3 connectivity

Read-only checks at the start of the acceptance window found:

- 4/4 hosts online and 20/20 GPUs visible and commercially qualified;
- 20 GPU state rows in `MINING`, zero GPU claims and zero active instances;
- 20 independent Pearl containers and 20 matching `coresome-miner@<UUID>`
  units;
- every GPU at 100% utilization, 294.04–320.13 W against the unchanged 320 W
  limits, and recent accepted shares;
- zero NVIDIA Xid events in each host's current boot.

Rig 3 now has default route `192.168.1.1` through `eno2`, resolves
`global.pearlfortune.org`, reaches public TCP 443, and is producing accepted
shares on all six GPUs. The earlier wrong-gateway/DNS condition is no longer
present. No Rig 3 network, driver, Docker or power change was made in Phase 14.

The observation window ran from `2026-12-24T13:14:02Z` to
`2026-12-24T13:29:07Z`, 905 seconds. All 20 container IDs remained unchanged,
all 20 accepted-share counters increased, and the total accepted-share delta
was 184.

| Host | Exact GPU UUID | Model | Container ID | Accepted before → after (Δ) |
| --- | --- | --- | --- | ---: |
| Rig 1 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | RTX 4080 | `04239a30fb91` | 5543 → 5549 (+6) |
| Rig 1 | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | RTX 4080 SUPER | `e41ca87187ab` | 5581 → 5593 (+12) |
| Rig 1 | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | RTX 4080 SUPER | `93f96c9d42fe` | 5518 → 5528 (+10) |
| Rig 1 | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | RTX 4080 SUPER | `5ca759f8e0dd` | 5621 → 5631 (+10) |
| Rig 2 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | RTX 4090 | `a1d16cc118be` | 5368 → 5370 (+2) |
| Rig 2 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | RTX 4090 | `abd5600dd739` | 5411 → 5421 (+10) |
| Rig 2 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | RTX 4090 | `2bcb6a56e87c` | 5443 → 5449 (+6) |
| Rig 2 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | RTX 4090 | `58b6c1ab7543` | 5222 → 5230 (+8) |
| Rig 2 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | RTX 4090 | `646e2315720d` | 5497 → 5510 (+13) |
| Rig 3 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | RTX 5080 | `a3435438e316` | 5438 → 5446 (+8) |
| Rig 3 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | RTX 5080 | `05acaa87b8ed` | 5494 → 5500 (+6) |
| Rig 3 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | RTX 5080 | `b21695d413da` | 5362 → 5369 (+7) |
| Rig 3 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | RTX 5080 | `9250400f4763` | 5530 → 5542 (+12) |
| Rig 3 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | RTX 5080 | `3be9ed763bb4` | 5414 → 5422 (+8) |
| Rig 3 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | RTX 5080 | `619946dd925c` | 5506 → 5518 (+12) |
| Rig 4 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | RTX 5080 | `48a2e0dc439b` | 5680 → 5698 (+18) |
| Rig 4 | `GPU-56ecb253-e236-149b-015c-315783c66531` | RTX 5080 | `7076d1a557d6` | 5555 → 5566 (+11) |
| Rig 4 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | RTX 5080 | `95c06cdf000a` | 5494 → 5501 (+7) |
| Rig 4 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | RTX 5080 | `9ac3f9c2526e` | 5695 → 5704 (+9) |
| Rig 4 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | RTX 5080 | `59cc581dc5f1` | 5662 → 5671 (+9) |

Evidence: [`fleet-health.json`](evidence/phase14/fleet-health.json).

## 20-GPU concurrent acceptance readiness and non-execution

The full-fleet configuration was calculated from fresh capacity data. The
standard package allows 17 of the 20 GPUs because of CPU/RAM limits. The
existing transparent capacity-balanced package, above every configured safe
minimum, permits all 20 GPUs while preserving the published GPU rental price.

| Host | Instances | Package allocation | GPU-only cost/hour |
| --- | ---: | --- | ---: |
| Rig 1 | 4 | 3 standard; 1 × 7 vCPU / 16 GiB | $0.78 |
| Rig 2 | 5 | 4 standard; 1 × 8 vCPU / 15,393 MiB | $1.75 |
| Rig 3 | 6 | 5 standard; 1 × 3 vCPU / 16 GiB | $1.62 |
| Rig 4 | 5 | 5 standard | $1.35 |
| **Total** | **20** | **20 × 20 GiB included SSD** | **$5.50** |

Public quotes accepted the capacity-balanced configurations at the unchanged
GPU prices. Total host disk availability exceeds 1.2 TiB per host, so 400 GiB
of included storage creates no pressure. The planned 30-minute cost is
$2.75: $2.75 below the $4.00 authorized ceiling and leaving $2.25 of the
owner's $5.00 paid balance. The configured minimum deploy-time reserve is
$1.00 per single-GPU instance.

These checks establish readiness, not execution. The supported customer
path was not run because authentication was unavailable; therefore no claim
is made that 20 simultaneous instances reached `READY`, received unique
UUIDs, ran CUDA/PyTorch, maintained exact isolation, accrued and reconciled
usage, or released back to mining.

## Lifecycle, file, billing and isolation acceptance

The following live checks are **not executed** and are not counted as passed:

- 20 concurrent commercial allocations and unique UUID-to-container mapping;
- provision, ready, start, stop, restart, terminate and timeout recovery on
  live instances;
- file upload, download, ZIP, SCP/SFTP and persistence across stop/start on
  encrypted customer workspaces;
- live cross-account instance, file, invoice, terminal and Jupyter IDOR
  checks;
- live billing-worker retry, restart recovery and final reconciliation for
  new usage;
- authenticated invitation administration, redemption and promotional grant
  consumption;
- authenticated administrator ticket reply and customer notification flow.

The complete automatic suite and targeted tests cover these control paths.
They are isolated or automated evidence and do not replace the missing live
test.

## Financial reconciliation

No financial records changed during Phase 14:

- one completed payment order and seven retained webhook events;
- one `CORE-0001` invoice and one collection;
- purchased-credit ledger total: 500,000,000 fixed-point units ($5.00);
- active usage snapshots: 0;
- final owner paid balance: $5.00;
- promotional grants and promotional ledger entries: 0;
- actual acceptance allocation consumption: $0.00;
- no refunds, new payments, invoices or credits.

The invalid webhook signature probe returned 401 and stored nothing. The
support and alert tests do not create financial entries.

## Security acceptance

Live, non-destructive checks verified:

- unauthenticated instance and billing APIs return 401;
- public administrator and internal service routes return 404 at the public
  edge;
- invalid Revolut webhook signatures return 401;
- invalid invitations return 403 and nonexistent password recovery returns a
  generic 202 response;
- PostgreSQL, the control plane and the commercial service bind only to
  loopback/private addresses; Docker has no TCP 2375/2376 listener;
- 26 private production secret values had no matches in 45 deployed public
  bundle files or 10.47 MB of Coresome service journal output;
- no private secret file was world-readable or world-writable; the only
  world-readable credential-adjacent file was the public gateway certificate;
- Revolut production authentication returned its single matching webhook with
  13 events; SmartBill `CORE` authentication confirmed `CORE-0001` paid;
- Purelymail provider probes authenticated the configured identities, a
  controlled contact acknowledgement was sent once, and a controlled alert was
  delivered once to `paul.somesan02@gmail.com`.

The authorization audit found three approved administrators, two of which were
dormant `coresome.test` test principals without MFA. Both had no active
session and were suspended in one transaction with two audit records. Final
state is one approved administrator, with MFA
enrolled, and zero approved administrators without MFA.

No live customer container was available to repeat capability, seccomp,
AppArmor, CDI, egress, socket-mount or cross-account tests. Those controls are
covered by the 71-test targeted suite and prior isolated evidence. All 20 GPUs
remain `qualified_unsanitized`; no hardware reset, bus reset, driver unload or
memory-sanitization claim was made.

Evidence: [`security-validation.json`](evidence/phase14/security-validation.json).

## Invitations and promotions

Production contains no promotion campaign, campaign batch, promotional grant
or promotional ledger entry. The 21 historical invitations are all already
used and are unrelated to the planned campaign. No live invitation token or
link was printed, stored in Git, or included in a report.

The requested `founding-beta-001` campaign was not created or activated
because campaign creation and activation require the MFA-authenticated
administrator interface. Exact configuration and the secure owner procedure
are in Phase 15. One implementation limitation was identified before
activation: a campaign has no hard redemption-count column; the repository's
one-use invitation constraint bounds the campaign only through the number of
links issued. The approved launch must issue exactly one batch of 20
email-bound links and issue no additional batch without a new review.

## Regression results

| Check | Result |
| --- | --- |
| Full Python suite | 451 discovered: 442 passed, 9 optional PostgreSQL tests skipped |
| Isolated PostgreSQL 17.12 suite | **9/9 passed**, closing the skipped runtime cases |
| Targeted hardening, gateway, public SSH, promotions, billing and financial suite | **71/71 passed** |
| Backup restore unit tests | **2/2 passed** |
| TypeScript and commercial build | Passed |
| Workspace production build | Passed |
| npm audit | 0 vulnerabilities |
| Trivy repository scan | 0 HIGH/CRITICAL, 0 secrets |
| Trivy pinned PostgreSQL Python runtime | 0 HIGH/CRITICAL |
| Go 1.25.0 | `go mod verify`, `go test -count=1 ./...`, `go vet ./...` passed |
| Documentation validation | 38 articles, 282 headed sections, 57 examples passed |
| Live public browser | 8/8 checks passed; desktop/mobile, light/dark, no browser errors |
| Live documentation browser | 10/10 checks passed |
| Live HTTP security boundary | Passed; no unauthenticated access found |
| Live 20-GPU and authenticated customer flows | **Not executed; blocked by owner-authenticated production session** |

Evidence: [`regression-summary.json`](evidence/phase14/regression-summary.json).

## Final restoration and protected infrastructure

No allocation ever started, so restoration did not require a destructive
cleanup. The fleet remained continuously at 20/20 mining during the
905-second observation window. Final control state is 4/4 hosts online,
20/20 GPUs in `MINING`, zero claims, zero active instances, zero Xid events,
unchanged power limits, and stable heartbeats within seconds.

The protected container identities were unchanged before and after:
`zle-prod-app-1` = `27f3c9f251b1`, `zle-prod-caddy-1` = `66e392389e1f`,
`zle-prod-postgres-1` = `d9ae6154d8f2`, and `coresome-postgres` =
`331dcc667b24`. `https://zecelaexamene.ro/`, `https://zecelainfo.ro/` and
`https://coresome.eu/` all returned 200. No protected service, proxy, database,
TLS, payment provider or invoicing integration was modified.

The complete non-secret state snapshot is in
[`production-state.json`](evidence/phase14/production-state.json).
