# Phase 14 Final Production Acceptance

Date: 2026-12-25 UTC

**Final classification: `CLOSED BETA BLOCKED BY SPECIFIC PREREQUISITES`**

The internal production acceptance is complete. The owner authenticated in the
isolated production browser with MFA, and every allocation, lifecycle, file,
SSH, billing and isolation check used the real commercial path. No password,
TOTP secret, recovery code, session token or private key was requested, printed,
logged or committed.

All 20 GPUs ran concurrently in 20 independent single-GPU customer instances for
1,834.2 seconds with zero duplicate GPU claims, zero unexpected terminations and
zero Xid events. A separate lifecycle run then completed Stop/Start, Restart,
file persistence, peer-instance isolation, termination, billing closure and a
10-minute mining restoration observation. Independent security review and the
owner's explicit residual-risk acceptance remain external gates, so this report
does not claim unrestricted multi-tenant launch readiness.

## Exact production release

| Component | Deployed identity |
| --- | --- |
| Control plane | `/opt/coresome/releases/phase14-control-21f68d5-20261224` |
| Commercial service | `/opt/coresome-commercial/releases/phase14-loadfix-1ab63aa-20261225` |
| GPU agents | `0.4.14` on all four hosts |
| Gateway | `/opt/coresome-gateway/releases/phase5-83c3024-20261220` |
| Gateway commercial timeout | `10` seconds in the live runtime configuration and source template |
| Public SSH | `/opt/coresome-public-ssh/releases/phase4-fdaad2e-public-ssh` |
| Commercial frontend | `web/dist/assets/index-B6UENL7Y.js` |
| Backup host | `/opt/coresome-backup/releases/phase14-backup-20261224` |
| Rig 2 operational DNS | `eno1`: `8.8.8.8`, `8.8.4.4`, `208.67.222.222`; DHCP DNS disabled |

Production code and acceptance-tool commits accepted in this resumption:

- `efa5953` — MVCC status and SSH audit paths plus timestamp-independent ledger
  monitor validation;
- `46cd761` — full-fleet acceptance harness and inert CDP bridge sessions;
- `1ab63aa` — bounded usage reconciliation and single-flight coalescing;
- `ab2ed29` — process-group-safe SFTP transfer and upload/session retries;
- `2998d1a` and `2f459cb` — persistent operational DNS fix and final lifecycle
  acceptance tooling.

PostgreSQL, Revolut, SmartBill CORE invoicing, Purelymail delivery, public SSH,
JupyterLab, browser terminal, File Manager, global checkout policies, paid-credit
records, managed models and the Docker-based runtime were preserved.

## Production baseline and GPU inventory

All four hosts remained online. The baseline contained 20 commercially qualified
GPUs, zero claims and 20 independent Pearl miners at the unchanged 320 W limit.
No GPU reset, PCIe reset, driver unload, kernel change, host reboot, BIOS/BMC
change or Docker daemon restart was performed.

| Host | Model | Exact GPU UUID | 10-minute accepted-share increase |
| --- | --- | --- | ---: |
| Rig 1 | RTX 4080 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | +6 |
| Rig 1 | RTX 4080 SUPER | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | +6 |
| Rig 1 | RTX 4080 SUPER | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | +7 |
| Rig 1 | RTX 4080 SUPER | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | +9 |
| Rig 2 | RTX 4090 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | +3 |
| Rig 2 | RTX 4090 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | +7 |
| Rig 2 | RTX 4090 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | +7 |
| Rig 2 | RTX 4090 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | +6 |
| Rig 2 | RTX 4090 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | +8 |
| Rig 3 | RTX 5080 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | +2 |
| Rig 3 | RTX 5080 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | +4 |
| Rig 3 | RTX 5080 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | +11 |
| Rig 3 | RTX 5080 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | +8 |
| Rig 3 | RTX 5080 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | +6 |
| Rig 3 | RTX 5080 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | +7 |
| Rig 4 | RTX 5080 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | +5 |
| Rig 4 | RTX 5080 | `GPU-56ecb253-e236-149b-015c-315783c66531` | +3 |
| Rig 4 | RTX 5080 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | +7 |
| Rig 4 | RTX 5080 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | +8 |
| Rig 4 | RTX 5080 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | +1 |

The final 605-second restoration sample had 20/20 miners, positive accepted-share
increases on every GPU (+121 total), a maximum mining temperature of 80 C, 320 W
power limits and zero Xid events. Twelve never-allocated GPUs retained their
original miner container IDs; eight GPUs used during allocation or reallocation
received fresh mining containers after release. Evidence:
[`fleet-health.json`](evidence/phase14/fleet-health.json).

## Full 20-GPU concurrent acceptance

Allocation used the authenticated commercial UI/API in the required 4/5/6/5
host split. Provisioning was sequential so each quote reflected prior
reservations; the final state was 20 concurrent `READY` instances.

| Host | Count | Packages | Quote/hour |
| --- | ---: | --- | ---: |
| Rig 1 | 4 | 3 standard; 1 Ubuntu/CUDA 4 vCPU / 16 GiB | $0.78 |
| Rig 2 | 5 | 4 standard; 1 Ubuntu/CUDA 6 vCPU / 10 GiB | $1.75 |
| Rig 3 | 6 | 5 standard; 1 Ubuntu/CUDA 2 vCPU / 16 GiB | $1.62 |
| Rig 4 | 5 | 5 standard | $1.35 |
| **Total** | **20** | **20 x 20 GiB included encrypted SSD** | **$5.50** |

Exact GPU-to-deployment mapping:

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

The run started at `2026-12-25T14:21:18Z`; all 20 instances were `READY` at
`14:32:13Z`. Full occupancy lasted **1,834.2 seconds** against the 1,800-second
target. Twenty-four monitor samples all recorded 20/20 `READY` instances, 20
unique claims and the exact `$5.50/hour` rate.

Maximum observed workload values were 64 C GPU temperature, 168.6 W power
draw, 684 MiB VRAM, 30% GPU utilization and 21.625 seconds agent-heartbeat age.
Every GPU reported active synthetic workload utilization (minimum peak 8%).
Minimum host free disk was 1,236,906,692,608 bytes. No Xid, Docker failure,
unexpected termination, scheduler drift or PostgreSQL health failure occurred.

The eight-session public SSH burst passed **8/8** with a synchronized barrier,
one attempt per session and 5.937 seconds wall time. All 20 instances then passed
public SSH verification with one exact NVIDIA UUID visible: 17 PyTorch instances
reported `2.10.0+cu128`; three Ubuntu/CUDA instances compiled and ran a cuBLAS
workload with CUDA 12.8. All 20 containers passed exact CDI UUID, security
profile v3, capability, seccomp, AppArmor, no-new-privileges, read-only root,
mount, CPU, RAM and PID-limit checks.

File Manager upload/download/ZIP, SCP/SFTP, browser terminal and a real Jupyter
CUDA kernel passed on one representative per host. Every SCP/SFTP check passed
on its first attempt. A temporary second account received `404` for the owner's
instance and invoice, `401` for the owner's File Manager session and zero owner
billing rows, then was suspended. The public SSH host-key fingerprint matched
`SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs`.

After the full occupancy window, a Rig 2 provider DNS outage interrupted one
browser Start request. The server had accepted the request, but the client lost
the response. Cleanup terminated all 20 instances and restored all claims and
miners. The lifecycle was completed in a targeted follow-up run after fixing the
underlying DNS configuration, rather than repeating the completed 30-minute
window.

Evidence: [`full-fleet-acceptance.json`](evidence/phase14/full-fleet-acceptance.json)
and the immutable raw run in
[`full-fleet-run-20261225.json`](evidence/phase14/full-fleet-run-20261225.json).

## Independent lifecycle and file persistence

The follow-up lifecycle run used five instances: one each on Rigs 1, 3 and 4,
and two on Rig 2. The quoted and observed rate was exactly `$1.42/hour`.

- A Rig 2 Stop released only the selected GPU, charged the `$0.00083333/hour`
  storage-only rate, preserved the file and left the peer Rig 2 instance running.
  Start reallocated the instance to another free Rig 2 GPU; only that GPU's miner
  stopped.
- Rig 1, Rig 3 and Rig 4 each completed Stop/Start with the same file hash through
  File Manager and public SSH. Rig 1 reallocated the same UUID; Rigs 3 and 4
  reallocated to another free GPU on the same host. All unrelated customer
  containers and unallocated miner container IDs remained unchanged.
- The dedicated Restart workflow ran on the second Rig 2 instance, returned it
  to `READY` on the same GPU, preserved its workspace and left the peer instance
  untouched.
- Terminating one Rig 2 instance left the sibling instance, file and SSH access
  operational. Its released GPU returned to Pearl mining and the terminated
  workspace route returned `401`.
- All five instances were terminated cleanly. The 10-minute restoration window
  preserved 12 untouched miner container IDs, recreated miners on the eight
  touched GPUs, produced accepted shares on every GPU and recorded zero Xid.

Evidence: [`lifecycle-acceptance.json`](evidence/phase14/lifecycle-acceptance.json).

## Financial reconciliation

After the measured provisioning ramp and a failed network-interrupted lifecycle
attempt left the balance short of the mandatory reserve margin, the owner
explicitly authorized a `$10.00` credit. It was applied through the authenticated
financial-administration endpoint as one append-only `ADMIN_ADJUSTMENT`
(`led-78f5881b-7f3b-4ad9-8055-5d8e555608b0`). It created no payment order,
invoice, refund or revenue record.

Final fixed-point reconciliation:

| Item | USD / units |
| --- | ---: |
| Existing purchased credits | `$10.00` / `1,000,000,000` units |
| Owner-authorized acceptance adjustment | `$10.00` / `1,000,000,000` units |
| Total credits | `$20.00` / `2,000,000,000` units |
| Full 20-instance run | `$3.50338400` / `350,338,400` units |
| Lifecycle run | `$0.24409191` / `24,409,191` units |
| Other prior/retry Phase 14 runs | `$6.28870922` / `628,870,922` units |
| **Cumulative Phase 14 acceptance consumption** | **`$10.03618513` / `1,003,618,513` units** |
| Unrelated existing `image-generation-2` usage | `$0.10255443` / `10,255,443` units |
| **Final paid balance** | **`$9.86126044` / `986,126,044` units** |

The formula is exact: `$20.00 - $10.03618513 - $0.10255443 = $9.86126044`.
Promotional balance and promotional ledger entries are zero. The full run
finalized 42 snapshots and 23 usage meters; its 7,082 usage-ledger entries all
have unique idempotency keys and net exactly `-350,338,400` units. The lifecycle
run finalized 20 snapshots and reconciled exactly to `24,409,191` units. No
open usage, negative acceptance balance, duplicate charge, payment/invoice
mutation or stale reservation remains.

Evidence: [`billing-reconciliation.json`](evidence/phase14/billing-reconciliation.json).

### Production defects corrected

- `c48f80f`: termination closed zero-length stopped-storage gaps and corrected
  provisional charges through append-only entries.
- `72b011b` and `efa5953`: the ledger monitor no longer treats tied or
  timestamp-inverted rows as corrupt; it validates the complete balance-edge
  chain while still detecting real drift.
- `efa5953` and `1ab63aa`: instance listing and SSH audit writes no longer use the
  global serialized writer lock. Usage reconciliation skips finalized historical
  deployments and coalesces concurrent callers into one bounded writer cycle.
- `46cd761`: the live acceptance bridge uses inert authenticated tabs and the
  public SSH probe has a 10-second commercial timeout.
- `ab2ed29`: SFTP and File Manager client retries clean up the entire process
  group and record final transfer attempts.
- `2998d1a` and `2f459cb`: Rig 2 uses persistent public resolvers on `eno1`,
  disables the intermittent provider-supplied DHCP DNS servers, preserves
  Tailscale, and completes the targeted lifecycle acceptance.

## Security validation and residual boundaries

The live 20-instance run verified:

- exact single-UUID CDI exposure for all 20 containers;
- runtime `runc`, non-privileged execution and read-only root;
- only `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `KILL`, `SETGID`, `SETUID`,
  `SYS_CHROOT` and `NET_BIND_SERVICE`;
- Docker seccomp, `docker-default` AppArmor and `no-new-privileges`;
- private IPC/cgroup namespaces, no host-network mode, bounded tmpfs and no
  Docker socket or host-management mount;
- exact CPU, RAM, swap, PID and OOM limits;
- cross-account not-found/denied behavior and cleanup revocation of the
  temporary acceptance SSH key.

Administrator/customer separation, protected administrative routes, MFA,
session cookies, CSRF, password recovery disclosure behavior, signed payment
webhooks and financial endpoint authorization remain covered by automated tests
and prior live evidence. Trivy 0.77.0 reported zero HIGH/CRITICAL findings and
zero secrets in the repository and `requirements-postgres.txt`.

The residual shared-kernel, rootful Docker daemon and NVIDIA driver/CDI trust
boundaries remain. All 20 GPUs are `qualified_unsanitized`; container
termination is not a VRAM-erasure claim. Host resets, PCIe resets, driver unload,
kernel changes, BIOS/BMC changes and reboot experiments remain prohibited
without separate owner authorization.

Independent security review has not been completed. Internal testing is not a
security certification. Evidence:
[`security-validation.json`](evidence/phase14/security-validation.json) and the
package in [`SECURITY_AUDIT_PACKAGE.md`](SECURITY_AUDIT_PACKAGE.md).

## Invitations and promotional controls

Campaign `founding-beta-001` remains intentionally disabled:

| Setting | Current value |
| --- | --- |
| Name | Coresome Early Access |
| Credit per redemption | USD 10.00 |
| Invitation / credit validity | 30 days / 30 days |
| Maximum invitations / redemptions | 20 / 20 |
| Maximum face value | USD 200.00 |
| Issued invitations / grants | 0 / 0 |
| Promotional ledger entries | 0 |

PostgreSQL row locks and triggers enforce invitation, redemption and face-value
ceilings in the redemption transaction. Database concurrency tests pass. While
disabled, issuance is rejected even through the authenticated administration
route. No raw invitation token or URL was created, logged, committed or
distributed. The secure activation and generation procedure remains in Phase 15.

Evidence: [`invitation-campaign.json`](evidence/phase14/invitation-campaign.json).

## Monitoring, support and credential status

- Paul Somesan is recorded as primary on-call owner in
  `config/operations-ownership.json`; operational notification remains email to
  `paul.somesan02@gmail.com`.
- The independent monitor's final run has 6/6 successful checks, zero failures,
  zero active incidents, zero pending email and zero failed deliveries. An
  actual alert-delivery success was recorded at `2026-12-25T14:08:04Z`.
- Rig 2 DNS had intermittent failures until `eno1` was moved to
  `8.8.8.8`, `8.8.4.4` and `208.67.222.222` with DHCP DNS disabled. The final
  test passed 5/5 queries for all five operational domains, and Tailscale stayed
  online.
- Telegram is disabled. No independent pager or secondary on-call rotation is
  configured; email delivery is verified.
- The controlled support round trip already passed customer creation,
  administrative reply, thread continuity, email queueing, resolution and
  no-loop verification; `docs/CLOSED_BETA_SUPPORT_PLAYBOOK.md` documents the
  first-cohort procedure.
- Revolut, SmartBill, PostgreSQL, agent, SSH-gateway and backup credentials
  remain outside Git and reports. The five Purelymail app passwords remain
  active. Their replacement has not been supplied, so no old password was
  revoked; the verify-before-revoke procedure remains in Phase 15.

Evidence: [`operational-dns.json`](evidence/phase14/operational-dns.json).

## Final encrypted backup

Final archive: `control-plane-20261225T162143Z.tar.gz.gpg`

SHA-256: `f7dd8f9c315b41156cd12a757d7bd3a45f05f7c96a6e0278deed1e151881b38b`

The backup completed at `2026-12-25T16:22:22Z`, passed integrity and restore
drills for control, commercial and gateway PostgreSQL databases, started the
restored controller, reconciled the ledger and matched the Rig 4 ciphertext
replica. No decrypted backup or encryption key is present in Git or on the VPS.
Evidence: [`backup-verification.json`](evidence/phase14/backup-verification.json).

## Regression results

| Check | Result |
| --- | --- |
| Full Python suite | **464 run, 454 passed, 10 optional PostgreSQL skips, 0 failed** |
| Isolated PostgreSQL 17 suite | **10/10 passed**, disposable loopback container removed after run |
| Commercial platform suite | **42/42 passed** |
| Billing suite | **30/30 passed** |
| Public SSH commercial suite | **9/9 passed** |
| Gateway workspace suite | **21/21 passed** |
| TypeScript, commercial and workspace production builds | Passed; commercial asset `index-B6UENL7Y.js` unchanged |
| `npm audit` | 0 vulnerabilities |
| Documentation build/validation | Passed |
| Trivy 0.77.0 repository scan | 0 HIGH/CRITICAL, 0 secrets |
| Trivy `requirements-postgres.txt` scan | 0 HIGH/CRITICAL |
| Go `mod verify`/`test`/`vet` | Not rerun in this host because Go is absent; Go sources unchanged from the previously passed run |
| Live 20-instance concurrent occupancy | **Passed: 1,834.2 seconds, 20/20 instances** |
| Live lifecycle, files, restart and termination | **Passed in targeted follow-up** |
| Live financial reconciliation | **Passed, exact** |
| Independent security review | **Not completed; external prerequisite** |

Evidence: [`regression-summary.json`](evidence/phase14/regression-summary.json).

## Final restoration and protected infrastructure

Final state is 4/4 hosts online, 20/20 GPUs in `MINING`, 20 independent Pearl
containers, zero GPU claims, zero active customer instances, unchanged 320 W
limits and zero Xid events. PostgreSQL has zero open or unbilled usage.

Protected container identities were unchanged before and after acceptance:

- `zle-prod-app-1` — `27f3c9f251b1`;
- `zle-prod-caddy-1` — `66e392389e1f`;
- `zle-prod-postgres-1` — `d9ae6154d8f2`;
- `coresome-postgres` — `331dcc667b24`.

`coresome.eu`, `zecelaexamene.ro` and `zecelainfo.ro` returned HTTP 200. No
protected database, container, proxy, payment integration or invoicing
integration was modified. The final non-secret state is in
[`production-state.json`](evidence/phase14/production-state.json).

## Remaining mandatory launch prerequisites

1. Deliver the prepared [security audit package](SECURITY_AUDIT_PACKAGE.md) and
   final evidence to an independent reviewer; remediate any findings.
2. Record the owner's explicit residual-risk acceptance for the shared kernel,
   rootful Docker daemon and NVIDIA driver/CDI boundary, including the permitted
   sensitivity of the first cohort's workloads.
3. Complete owner-coordinated replacement and verify-before-revoke rotation of
   the five Purelymail app passwords.
4. Decide whether email-only alerting is sufficient for the closed beta or
   configure an independent paging destination; email delivery itself is verified.
5. Keep the campaign disabled and issue no invitations until prerequisites 1 and
   2 are recorded. Keep sanitization-sensitive workloads prohibited.

The platform does not need another billing rebuild, new infrastructure,
Kubernetes, a VM runtime or speculative product work before the controlled beta
gate is reviewed.
