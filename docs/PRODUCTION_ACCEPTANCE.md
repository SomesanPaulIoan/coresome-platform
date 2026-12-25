# Coresome Production Acceptance

Date: 2026-12-25 UTC  
Status: **internal production acceptance passed; independent assurance and specified external prerequisites remain**

This is the current summary of the production acceptance evidence. The detailed release record is [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md), and the operational boundary is [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md). Raw sanitized measurements are under `docs/evidence/phase14/`.

## Scope

Acceptance exercised the real production path: the authenticated commercial application, immutable quote and scheduler transaction, PostgreSQL state, four GPU host agents, exact CDI device injection, encrypted local storage, customer access tools, usage metering, payment records, invoicing, backup and mining restoration.

No credential, session token, private key, customer file or decrypted backup was included in the evidence.

## Full-fleet concurrency

| Measurement | Observed result |
| --- | --- |
| Compute hosts | 4 online |
| Physical GPUs | 20 commercially qualified |
| Concurrent customer instances | 20 independent single-GPU instances |
| Host distribution | 4 / 5 / 6 / 5 |
| Unique allocated GPU UUIDs | 20 |
| Duplicate GPU claims | 0 |
| Sustained full occupancy | 1,834.2 seconds |
| Quoted rate at full occupancy | USD 5.50 per hour |
| Unexpected terminations | 0 |
| Xid events during full occupancy | 0 |
| Minimum observed host free disk | Greater than 1.1 TiB |
| Maximum agent heartbeat age | 21.625 seconds |

Provisioning was sequential so each quote reflected prior reservations. Every instance reached READY on the production path. The quote, claimed resources and final ledger reconciled exactly.

## GPU and container validation

All 20 instances passed:

- one exact allocated NVIDIA CDI UUID and no unrequested device;
- CUDA execution;
- runtime `runc` and non-privileged mode;
- read-only root filesystem;
- the documented eight-capability allowlist;
- Docker built-in seccomp, `docker-default` AppArmor and `no-new-privileges`;
- CPU, memory, swap, PID and OOM limits;
- no Docker socket, host-management mount or host-network mode;
- exact container security profile v3.

Seventeen PyTorch instances executed with the qualified CUDA stack. Three Ubuntu/CUDA instances compiled and ran a cuBLAS workload.

## Customer access

- Public SSH barrier burst: **8/8 successful sessions**, one attempt per session, 5.937 seconds total.
- All 20 instances passed strict public SSH and exact-GPU verification.
- File Manager upload, download and ZIP passed on one representative per host.
- SCP and SFTP passed on the representative checks.
- Browser terminal opened a real PTY.
- JupyterLab started and ran a CUDA kernel.
- The stable public SSH host-key fingerprint matched the owner-visible value.

## Account and lifecycle independence

A temporary second account received:

- `404` for the owner's instance;
- `404` for the owner's invoice;
- `401` for the owner's File Manager route;
- zero owner billing records.

The temporary account was suspended after the probe.

The targeted lifecycle run used five instances:

- Stop/Start preserved the workspace and restored a verified READY state;
- Rig 2 correctly reallocated to another free GPU on the same storage host;
- Rig 1 returned to the prior UUID while Rigs 3 and 4 safely selected another free UUID;
- Restart preserved files and left a peer instance running;
- terminating one Rig 2 tenant left its sibling operational;
- released GPUs returned to mining independently;
- twelve never-allocated GPUs retained original miner container IDs;
- eight touched GPUs received fresh independent containers;
- all 20 GPUs produced accepted-share increases during the restoration window with zero Xid events.

## Financial reconciliation

The final exact-unit reconciliation recorded:

- USD 20.00 total paid credits from existing purchased credit and an owner-authorized acceptance adjustment;
- USD 3.50338400 consumption for the 20-instance run;
- USD 0.24409191 consumption for the five-instance lifecycle run;
- USD 6.28870922 for retries and related acceptance activity;
- USD 0.10255443 unrelated existing usage;
- final paid balance USD 9.86126044;
- zero promotional balance;
- zero open usage;
- zero duplicate ledger idempotency keys;
- zero negative customer balances.

The full run finalized 42 snapshots, 23 usage meters and 7,082 ledger entries. Every ledger entry had a unique idempotency key. No payment, invoice, refund or revenue record was changed by the acceptance adjustment.

## Backup and restoration

The final encrypted backup passed:

- archive integrity and SHA-256 verification;
- restore of control, commercial and gateway PostgreSQL databases;
- restored controller health and ledger validation;
- matching ciphertext digest on the second replica;
- confirmation that no key or decrypted artifact entered Git or the primary service host.

Customer workspace files are not in platform backups. The backup restores platform state, not a failed local workspace.

## Regression and scanning

| Check | Result |
| --- | --- |
| Python suite | 464 run: 454 passed, 10 optional PostgreSQL skips, 0 failed |
| Isolated PostgreSQL 17 | 10/10 passed |
| Commercial suite | 42/42 passed |
| Billing suite | 30/30 passed |
| Public SSH suite | 9/9 passed |
| Gateway workspace suite | 21/21 passed |
| TypeScript and production builds | Passed |
| npm audit | 0 vulnerabilities |
| Repository Trivy scan | 0 HIGH/CRITICAL, 0 secrets |
| PostgreSQL dependency scan | 0 HIGH/CRITICAL |
| Documentation build and validation | Passed |
| Live 20-instance acceptance | Passed |
| Independent security review | Not completed |

Go: the host used for final acceptance lacked a Go toolchain, so `go mod verify`, tests and vet were not rerun there. Go source was unchanged from the prior passing qualification.

## Assurance classification

| Evidence class | Result |
| --- | --- |
| Functional validation | Passed on the live production path |
| Security regression testing | Passed targeted container, authorization, lifecycle and network checks |
| Vulnerability and secret scanning | Recorded policy results; not proof of absence of all defects |
| Independent assurance | Not complete; no certification is claimed |

Functional acceptance does not close the shared-kernel, rootful-Docker, NVIDIA-driver, GPU-sanitization, HA, paging, bulk-data or independent-review limitations. Those are tracked in [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md).

## Primary evidence

- [Full-fleet acceptance](evidence/phase14/full-fleet-acceptance.json)
- [Full-fleet run](evidence/phase14/full-fleet-run-20261225.json)
- [Lifecycle acceptance](evidence/phase14/lifecycle-acceptance.json)
- [Fleet health and mining](evidence/phase14/fleet-health.json)
- [Billing reconciliation](evidence/phase14/billing-reconciliation.json)
- [Security validation](evidence/phase14/security-validation.json)
- [Cross-account probe](evidence/phase14/cross-account-status.json)
- [Backup verification](evidence/phase14/backup-verification.json)
- [Regression summary](evidence/phase14/regression-summary.json)
- [Support acceptance](evidence/phase14/support-acceptance.json)
