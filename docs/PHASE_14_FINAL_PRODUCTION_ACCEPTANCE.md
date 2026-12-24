# Phase 14 Final Production Acceptance

Date: 2026-12-24 UTC

**Final classification: `CLOSED BETA BLOCKED BY SPECIFIC PREREQUISITES`**

The owner authenticated interactively in an isolated production browser, including
MFA, and all commercial acceptance work then used that authenticated customer and
administration session. No password, TOTP secret, recovery code or session token
was requested, printed, logged or committed.

The fleet is structurally healthy and the authenticated commercial path was
exercised through a complete 20-instance allocation. All 20 customer instances
reached `READY`, received 20 unique GPU UUIDs in the required 4/5/6/5 host split,
and were billed at the exact $5.50/hour total. The full 30-minute occupancy and
post-window lifecycle portion did **not** complete. The attempt failed while the
test harness opened eight simultaneous public SSH sessions; one timed out. The
single-session canary had already passed. The harness now limits startup/SSH
concurrency to two, but a further run could not be started within the owner's
$4.00 cumulative test-consumption ceiling. Section 12 gives the exact additional
authorization required.

Two genuine production defects were found and fixed during acceptance:

- termination could leave a zero-length stopped-storage gap open and unbilled;
- the independent monitor treated 2,243 historical imported ledger rows with one
  shared timestamp as unordered snapshot mismatches.

Both fixes are deployed and the fleet, ledger, monitor and encrypted backup are
currently clean. Independent security review and explicit owner residual-risk
acceptance remain external launch gates.

## Exact production release

| Component | Deployed identity |
| --- | --- |
| Production code through billing-gap fix | `c48f80f` |
| Production code through monitor fix | `72b011b` |
| Inherited Phase 14 security fixes | `f619079`, `21f68d5`, `7808769`, `74ce94c` |
| Control plane | `/opt/coresome/releases/phase14-control-21f68d5-20261224` |
| Commercial service | `/opt/coresome-commercial/releases/phase14-billing-72b011b-20261224` |
| GPU agents | `0.4.14` on all four hosts |
| Gateway | `/opt/coresome-gateway/releases/phase5-83c3024-20261220` |
| Public SSH binary | `/opt/coresome-public-ssh/releases/phase4-fdaad2e-public-ssh` |
| Commercial frontend | `/assets/index-B6UENL7Y.js` |
| Backup host | `/opt/coresome-backup/releases/phase14-backup-20261224` |

PostgreSQL, Revolut, SmartBill, Purelymail, public SSH, browser terminal,
File Manager, JupyterLab, global checkout policies, paid-credit records, managed
models and the established Docker-based runtime were preserved.

## Production baseline and exact GPU inventory

All four hosts were online with 20 commercially qualified GPUs, zero claims,
zero active instances, 20 independent Pearl miner containers and all GPUs at the
unchanged 320 W limit. Rig 3 had no outstanding network defect: its default route
was through `eno2` via `192.168.1.1`, DNS resolved the Pearl pool, public TCP 443
was reachable, and all six GPUs produced accepted shares. No GPU reset, PCIe reset,
driver unload, kernel change, host reboot, BIOS/BMC change or Docker daemon
restart was performed.

| Host | Model | Exact GPU UUID | Final 10-minute accepted-share increase |
| --- | --- | --- | ---: |
| Rig 1 | RTX 4080 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | +4 |
| Rig 1 | RTX 4080 SUPER | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | +2 |
| Rig 1 | RTX 4080 SUPER | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | +7 |
| Rig 1 | RTX 4080 SUPER | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | +6 |
| Rig 2 | RTX 4090 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | +4 |
| Rig 2 | RTX 4090 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | +8 |
| Rig 2 | RTX 4090 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | +5 |
| Rig 2 | RTX 4090 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | +9 |
| Rig 2 | RTX 4090 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | +7 |
| Rig 3 | RTX 5080 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | +12 |
| Rig 3 | RTX 5080 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | +6 |
| Rig 3 | RTX 5080 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | +4 |
| Rig 3 | RTX 5080 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | +1 |
| Rig 3 | RTX 5080 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | +2 |
| Rig 3 | RTX 5080 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | +4 |
| Rig 4 | RTX 5080 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | +5 |
| Rig 4 | RTX 5080 | `GPU-56ecb253-e236-149b-015c-315783c66531` | +6 |
| Rig 4 | RTX 5080 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | +6 |
| Rig 4 | RTX 5080 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | +9 |
| Rig 4 | RTX 5080 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | +5 |

The 607.5-second post-acceptance observation preserved all 20 miner container
IDs, recorded a +112 total accepted-share delta, kept every GPU at 320 W and
recorded zero Xid events. Evidence: [`fleet-health.json`](evidence/phase14/fleet-health.json).

## Authenticated 20-instance allocation

Allocation used the real commercial UI/API. Provisioning was sequential so every
quote reflected prior reservations. Twenty instances were then resident
simultaneously; the required concurrency is occupancy, not simultaneous HTTP
provisioning.

| Host | Count | Packages | Quote/hour |
| --- | ---: | --- | ---: |
| Rig 1 | 4 | 3 standard; 1 Ubuntu/CUDA capacity-balanced 4 vCPU / 16 GiB | $0.78 |
| Rig 2 | 5 | 4 standard; 1 Ubuntu/CUDA capacity-balanced 6 vCPU / 10 GiB | $1.75 |
| Rig 3 | 6 | 5 standard; 1 Ubuntu/CUDA capacity-balanced 2 vCPU / 16 GiB | $1.62 |
| Rig 4 | 5 | 5 standard | $1.35 |
| **Total** | **20** | **20 × 20 GiB included encrypted SSD** | **$5.50** |


Exact accepted mapping:

| Plan | Host | GPU UUID | Template | vCPU / RAM | Hourly |
| --- | --- | --- | --- | --- | ---: |
| `r1-01` | rig1 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | `jupyterlab` | 8 / 16384 MiB | $0.18 |
| `r1-02` | rig1 | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | `pytorch-cuda` | 8 / 16384 MiB | $0.20 |
| `r1-03` | rig1 | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | `pytorch-cuda` | 8 / 16384 MiB | $0.20 |
| `r1-04` | rig1 | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | `ubuntu-cuda` | 4 / 16384 MiB | $0.20 |
| `r2-01` | rig2 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | `jupyterlab` | 8 / 24576 MiB | $0.35 |
| `r2-02` | rig2 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | `pytorch-cuda` | 8 / 24576 MiB | $0.35 |
| `r2-03` | rig2 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | `pytorch-cuda` | 8 / 24576 MiB | $0.35 |
| `r2-04` | rig2 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | `pytorch-cuda` | 8 / 24576 MiB | $0.35 |
| `r2-05` | rig2 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | `ubuntu-cuda` | 6 / 10240 MiB | $0.35 |
| `r3-01` | rig3 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | `jupyterlab` | 8 / 16384 MiB | $0.27 |
| `r3-02` | rig3 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | `pytorch-cuda` | 8 / 16384 MiB | $0.27 |
| `r3-03` | rig3 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | `pytorch-cuda` | 8 / 16384 MiB | $0.27 |
| `r3-04` | rig3 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | `pytorch-cuda` | 8 / 16384 MiB | $0.27 |
| `r3-05` | rig3 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | `pytorch-cuda` | 8 / 16384 MiB | $0.27 |
| `r3-06` | rig3 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | `ubuntu-cuda` | 2 / 16384 MiB | $0.27 |
| `r4-01` | rig4 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | `jupyterlab` | 8 / 16384 MiB | $0.27 |
| `r4-02` | rig4 | `GPU-56ecb253-e236-149b-015c-315783c66531` | `pytorch-cuda` | 8 / 16384 MiB | $0.27 |
| `r4-03` | rig4 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | `pytorch-cuda` | 8 / 16384 MiB | $0.27 |
| `r4-04` | rig4 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | `pytorch-cuda` | 8 / 16384 MiB | $0.27 |
| `r4-05` | rig4 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | `pytorch-cuda` | 8 / 16384 MiB | $0.27 |

All 20 reached `READY` at `2026-12-24T16:07:09Z`. The runner verified 20 unique
claims, the exact 4/5/6/5 host split and the $5.50/hour billing rate before the
next step. The allocation attempt ran from `15:55:26Z` to `16:09:25Z` (839 seconds
wall time), including provisioning, 36 seconds of 20/20 READY overlap and cleanup. GPU-to-instance assignment evidence—including exact GPU UUID, model,
template, CPU, RAM and rate—is in
[`full-fleet-acceptance.json`](evidence/phase14/full-fleet-acceptance.json).

The attempt then started synthetic GPU workloads. Eight simultaneous public SSH
connections were attempted and one timed out. This is a harness concurrency
error: the single-session public SSH canary passed, and direct public SSH
key-scans immediately after cleanup succeeded on three consecutive attempts.
The harness now uses at most two concurrent SSH sessions. All 20 allocations were
terminated cleanly, all claims were released and 20 independent miners returned.

The 30-minute full-occupancy window and the post-window full-fleet
stop/start/restart sequence were therefore **not completed**. Roughly 36 seconds
of 20/20 `READY` overlap occurred before cleanup began. No claim of a passed
30-minute production acceptance is made.

## Lifecycle, files and GPU independence

The following live checks passed:

- A single-GPU canary exercised exact CDI UUID visibility, public SSH, CUDA and
  PyTorch, browser terminal, File Manager upload/download/ZIP, SCP/SFTP, a
  Jupyter kernel with one GPU, termination and temporary-key revocation.
- Four simultaneous single-GPU instances—one on each host—all reached `READY`.
  Each released only its selected miner and preserved every sibling miner's
  exact container ID.
- A four-GPU Rig 2 instance reached `READY`, stopped four miners and preserved
  the fifth miner container ID `646e2315720d` throughout allocation and cleanup.
- The authenticated 20-instance attempt proved that every plan can receive a
  unique GPU concurrently and that all 20 allocations can be released cleanly.

The complete full-fleet stop/start/restart/terminate sequence and active-instance
workspace/terminal isolation were not completed in the 20-instance run and are not
counted as passed. A separate live cross-account authorization probe passed:
the temporary principal received 404 for the owner instance, 404 for the owner
invoice, 401 for the workspace route and zero owner billing rows, then was
suspended. They remain
covered by automated and earlier isolated integration suites, which are not a
substitute for the missing live acceptance.

## Billing and financial reconciliation

No new payment, invoice, refund, credit purchase or promotional grant was
created. Completed production records remain one payment order, seven webhook
events, one `CORE-0001` invoice and one invoice collection.

The exact current state is:

- purchased paid-credit face value: 500,000,000 fixed-point units ($5.00);
- current paid balance: 4.08314518 USD (408,314,518 units);
- promotional balance and ledger entries: 0;
- cumulative Phase 14 paid-credit consumption: **0.91685482 USD**;
- open usage and billable reservations: 0;
- payment orders, webhooks, invoices and promotional records: unchanged.

The final 20-instance attempt reconciled exactly. Its net cost was
0.53883482 USD, of which the measured provisioning ramp to all-20 `READY` was
0.42016547 USD. Every finalized usage snapshot matches its exact usage meter and
append-only ledger debit; no negative acceptance balance or duplicate
idempotency key remains.

### Billing defects corrected

Commit `c48f80f` fixes the termination boundary where `gap_start` was later than
the whole-second terminated timestamp. The reconciler now closes a zero-length
terminated gap and reconciles a provisional charge to zero, restoring credit via
append-only correction entries. It closed three residual snapshots and posted
three corrections totalling +107 fixed-point units ($0.00000107).

Commit `72b011b` corrects the independent monitor. The PostgreSQL import assigned
one timestamp to 2,243 historical ledger rows; ordering those rows by random UUID
could not recover their original intra-batch sequence. The monitor now skips
snapshot-order comparison only inside an identical-timestamp historical batch,
while continuing to verify the ledger net and every uniquely timed entry. The
production regression still detects real uniquely timed drift. The false
critical incident resolved and its resolution email was delivered.

### Remaining authorization requirement

A new full-fleet run needs a fresh provisioning ramp, a 30-minute window, four
stop/start checks, one dedicated restart and final cleanup. With the current
$4.00 cumulative ceiling, only $3.08314518 remains above the mandatory $1.00
reserve. The measured ramp plus the 30-minute window alone is $3.17016547, which
already exceeds that headroom by **$0.08702029** before lifecycle and cleanup.
Measured agent command durations put lifecycle and cleanup near $0.23, so the
minimum additional authorization is **$0.32**. Authorizing **$0.40** (raising
the cumulative ceiling from $4.00 to $4.40) provides operating margin. No further
paid balance was consumed.

Evidence: [`billing-reconciliation.json`](evidence/phase14/billing-reconciliation.json).

## Security validation and residual boundaries

The live canary confirmed the v3 container profile: read-only root, only the
approved eight Linux capabilities, Docker's built-in seccomp profile,
`docker-default` AppArmor, `no-new-privileges`, private IPC/cgroup/network
namespaces, bounded tmpfs, exact single-GPU CDI mapping, no host-management
mounts, and enforced CPU/RAM limits. Public SSH host-key verification, browser
grant single-use behavior, File Manager confinement, Jupyter GPU execution and
temporary-key revocation passed.

Automated/isolated coverage also checks cross-account ownership, session/cookie
security, MFA enforcement, SSH-key authorization, file path traversal,
webhook signatures and idempotency, campaign concurrency ceilings, privileged
container drift, egress policy and ledger arithmetic. The live cross-account
negative-authorization probe passed and its temporary principal was suspended.
It never received financial access or an active instance; terminal/Jupyter
isolation on a fully active fleet remains untested live.

All 20 GPUs remain `qualified_unsanitized`. Successful container termination is
not a secure VRAM-erasure claim. GPU resets, PCIe resets, driver unload, kernel
changes and BMC/headless experiments remain prohibited without separate owner
authorization.

The residual shared-kernel, rootful Docker daemon and NVIDIA driver/CDI trust
boundaries remain unchanged. Internal testing does not constitute independent
certification and does not qualify unrestricted hostile multi-tenancy.

Evidence: [`security-validation.json`](evidence/phase14/security-validation.json).

## Invitations and the closed-beta campaign

The `founding-beta-001` campaign exists and was configured through the
authenticated administration interface. It is intentionally `DISABLED`:

| Setting | Current value |
| --- | --- |
| Name | Coresome Early Access |
| Identifier | `founding-beta-001` |
| Credit per redemption | USD 10.00 |
| Invitation validity | 30 days |
| Credit validity | 30 days |
| Maximum invitations | 20 |
| Maximum redemptions | 20 |
| Maximum face value | USD 200.00 |
| Issued invitations / grants | 0 / 0 |

PostgreSQL row locking and triggers enforce invitation, redemption and face-value
ceilings and preserve campaign financial terms. Concurrent SQLite and PostgreSQL
tests passed. The service correctly refuses to issue a batch while the campaign
is disabled, so no link or token was generated, printed, committed or
distributed. Secure activation and generation steps are in Phase 15.

Evidence: [`invitation-campaign.json`](evidence/phase14/invitation-campaign.json).

## Support, monitoring and credentials

A controlled support ticket passed customer creation, administrative reply,
customer thread continuity, email queueing, resolution and a 12-second no-loop
check. Existing public contact, inbound-mail and outbound provider probes remain
valid because the mail and support code was unchanged.

The independent monitor now exits successfully with zero active incidents and
zero failed checks. Alert delivery is configured and delivered to
`paul.somesan02@gmail.com`; Telegram is not used. A named independent on-call
owner and external paging destination remain unconfigured.

Revolut, SmartBill, PostgreSQL and backup encryption credentials remain in their
protected locations and are not present in Git, bundles or reports. The five
Purelymail application passwords are working, but the previously shared
credentials still require the owner-coordinated verify-before-revoke rotation.
The exact procedure is in Phase 15.

## Final encrypted backup

Final archive: `control-plane-20261224T163547Z.tar.gz.gpg`

SHA-256: `e1be2f45508de7c7f8dca0891aa57a8eb5294408bd17433c1a489cecf6652233`

The backup completed at `2026-12-24T16:36:08Z`, restored all three PostgreSQL
databases in an isolated PostgreSQL instance, passed integrity and
financial-reconciliation checks, passed isolated controller `/healthz` and
authenticated inventory checks, and matched the Rig 4 ciphertext replica.
Evidence: [`backup-verification.json`](evidence/phase14/backup-verification.json).

## Regression results

| Check | Result |
| --- | --- |
| Full Python suite | **459 run, 449 passed, 10 optional PostgreSQL skips, 0 failed** |
| Isolated PostgreSQL 17.12-compatible suite | **10/10 passed**, production DB untouched |
| Billing and promotion suites after final fixes | **36/36 passed** |
| TypeScript and commercial production build | Passed |
| Workspace production build | Passed |
| Documentation validation | 38 articles, 282 sections, 57 examples passed |
| npm audit | 0 vulnerabilities |
| Go module verify/test/vet | Passed on Go 1.25.0 before the final Python-only fixes; Go files unchanged and toolchain absent in this host |
| Trivy repository/dependency/secret scan | 0 HIGH/CRITICAL and 0 secrets before the final Python-only fixes; manifests unchanged |
| Live canary, partial allocations and 20-instance READY mapping | Passed |
| Full 30-minute 20-instance occupancy and full lifecycle | **Not completed** |
| Independent security review | **Not completed** |

Evidence: [`regression-summary.json`](evidence/phase14/regression-summary.json).

## Final restoration and protected infrastructure

Final control state is 4/4 hosts online, 20/20 GPUs in `MINING`, 20 miner
containers, zero claims, zero active instances, zero Xid events, unchanged 320 W
limits and stable heartbeats. The final 10-minute observation preserved every
miner ID and recorded shares increasing on all 20 GPUs.

Protected container identities remained:

- `zle-prod-app-1` — `27f3c9f251b1`;
- `zle-prod-caddy-1` — `66e392389e1f`;
- `zle-prod-postgres-1` — `d9ae6154d8f2`;
- `coresome-postgres` — `331dcc667b24`.

`zecelaexamene.ro`, `zecelainfo.ro` and `coresome.eu` returned HTTP 200. No
protected database, proxy, container, payment integration or invoicing
integration was changed. The full non-secret state is in
[`production-state.json`](evidence/phase14/production-state.json).
