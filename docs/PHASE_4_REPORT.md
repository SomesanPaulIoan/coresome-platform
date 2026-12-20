# Phase 4 Report — Production Security, Isolation, Reliability and Operations

## Outcome

Phase 4 delivered and deployed the security, observability, backup, database
rehearsal, operations-control, fleet-expansion and independent-review
foundations on the Coresome-owned fleet. The owner selected Docker as the
exclusive commercial runtime; no KVM/QEMU/Kata/VM migration was implemented.

The platform remains an **invitation-only approved-account product**. Public
hostile multi-tenancy, real payments, independent security approval and
hardware-verified GPU sanitization remain gated. This report does not claim
that Docker provides VM-equivalent isolation or that the unresolved risks were
independently accepted.

## Architecture decision

The decision is recorded in
[`PHASE_4_ARCHITECTURE_DECISION.md`](PHASE_4_ARCHITECTURE_DECISION.md).
Current architecture and security guidance were updated so VM-backed runtimes
are no longer described as a mandatory Phase 4 implementation. Vast.ai's
public Docker/host-security documentation was reviewed only as an industry
reference; Coresome does not claim identical protections.

The residual shared-kernel, rootful-Docker, NVIDIA-driver and GPU-remanence
risks are recorded in [`SECURITY_RISK_REGISTER.md`](SECURITY_RISK_REGISTER.md).
An independent reviewer may still conclude that the Docker-only boundary is
unacceptable for an unrestricted public tier.

## Implemented controls

### Runtime and workload isolation

- retained exact per-allocation NVIDIA CDI UUID injection, native `runc`, no
  privileged mode, no Docker socket/host mounts, read-only root, private
  namespaces, eight-capability allowlist, seccomp builtin, `docker-default`
  AppArmor and no-new-privileges;
- retained CPU, RAM/swap, PID, I/O, OOM, tmpfs, log and encrypted-workspace
  limits with post-create drift verification;
- enforced an IPv4-only tenant bridge and added explicit checks documenting
  why IPv6 is disabled; egress/host-input/rate policies remain independent
  iptables/nftables chains;
- documented DS-0002 (in-container root) honestly: OpenSSH/workspace startup
  requires UID 0 inside the namespace, while host privileges remain dropped
  and independently reviewable. No blanket scanner suppression was added.

### GPU handoff and sanitization gating

- collected read-only CPU virtualization, IOMMU group, PCIe, FLR/reset and
  NUMA data for all four rigs and all 20 GPUs;
- added explicit `sanitization_status` and operator quarantine state with a
  scheduler `require_gpu_sanitization` launch gate;
- all GPUs remain `qualified_unsanitized`; no production reset was executed.
  Rig 3's two GPUs sharing IOMMU group 32 and Rig 2's historical Remapped Rows
  counter are explicitly tracked in [`GPU_SANITIZATION_MATRIX.md`](GPU_SANITIZATION_MATRIX.md).
- stop/cleanup uncertainty keeps GPU claims fenced; release only restarts the
  independent miner for the exact released UUID.

### Public SSH and network isolation

- added IPv6 `/64` rate-limit grouping so address rotation cannot reset the
  connection/authentication counters;
- upgraded `golang.org/x/crypto` from `v0.47.0` to `v0.55.0`, removing ten
  HIGH SSH advisory findings; Go tests, module verification and `go vet` pass;
- validated two approved accounts, key/route ownership, host-key checks,
  SCP/SFTP, VS Code Remote SSH transport, interactive PTY, forwarding denial,
  key revocation, account suspension, stop/start/restart/terminate, stale
  routes and unrelated-account preservation;
- enforced bounded HTTP concurrency, queued backlogs and 15-second read
  timeouts; control-plane HTTP 500 responses no longer expose raw exceptions.

### Authentication and application security

- added administrator TOTP MFA (RFC 6238, 6 digits/30 seconds), replay
  prevention, ten hashed one-time recovery codes, rate limiting, two-phase
  enrollment, session revocation on enrollment and audited local break-glass
  reset;
- kept the live owner account usable until the owner deliberately enrolls an
  authenticator; this is not left as a surprise lockout;
- preserved invitation-only accounts, scrypt passwords, HttpOnly/Strict
  session cookies, CSRF binding, origin checks, CSP/security headers,
  cross-account not-found behavior and public-admin 404 restrictions;
- extended browser/API regression and added live Operations confirmation tests.

### Administration Operations

- added persisted host `NORMAL`/`DRAINING`/`MAINTENANCE` scheduling fences and
  persisted GPU operator quarantine/requalification with exact-ID
  confirmation, reason/evidence fields and audits in commercial and control
  databases;
- Operations now exposes host scheduling state, GPU sanitization/quarantine
  state, GPU/host history, failed deployment reasons, backup/monitor status,
  capacity, customers, instances, support and security/infrastructure events;
- host/GPU controls only prevent future allocations; they never stop a
  running customer workload or provide an arbitrary host shell.

### Backup, monitoring and alerting

- extended the encrypted offsite backup to control, commercial and gateway
  databases, configs, tokens and PKI, with SQLite integrity and foreign-key
  checks plus a live isolated controller restore drill;
- replicated the verified ciphertext and SHA-256 sidecar over Tailscale SSH to
  Rig 4 in Năsăud, mode 0600, with no decryption key on Rig 4;
- updated the external Rig 2 monitor with deduplicated firing/reminder/recovery
  events, retry state, severity filtering, generic HTTPS webhook and Telegram
  channel support, and explicit `configured=false` status when no owner
  destination exists;
- added VPS host/fleet/backup/database/certificate metrics and wrote an atomic
  sanitized `latest.json` for Operations; removed fixed 4-host/20-GPU monitor
  assumptions so expansion does not create false failures.

### Database, HA and load readiness

- added a PostgreSQL 17 rehearsal converter using sanitized production
  snapshots, per-service databases/roles, `NUMERIC(24,8)` money fields,
  foreign keys/indexes/partial indexes, generated identities and transactional
  `COPY` loading;
- the final sanitized rehearsal loaded 57 tables, matched every row digest,
  preserved an active deployment/claim and reconciled balances, historical
  charges, GPU inventory, storage and pricing; production remains on SQLite;
- documented the required PostgreSQL cutover and independent failover design
  in [`HIGH_AVAILABILITY_ARCHITECTURE.md`](HIGH_AVAILABILITY_ARCHITECTURE.md);
- added a synthetic 70-GPU scheduler/commercial-API load harness that rejects
  overcommit, duplicate claims and overflow, while measuring SQLite write
  serialization limits.

### Expansion and supply chain

- removed hardcoded host/GPU count assumptions from monitoring and removed
  owner-rig-specific quarantine defaults from fresh installation templates;
- documented a secure dynamic host onboarding/qualification runbook for
  future RTX 3060/3090/4090/5080 hosts;
- updated build tooling: Vite 6.4.6, Playwright 1.55.1 and Go SSH cryptography
  v0.55.0; npm audit reports zero vulnerabilities, Trivy reports zero
  HIGH/CRITICAL dependency vulnerabilities and zero secrets, and Go checks
  pass. The eight DS-0002 root-user misconfigurations are assessed explicitly
  in [`IMAGE_SECURITY_ASSESSMENT.md`](IMAGE_SECURITY_ASSESSMENT.md), not
  globally suppressed.

## Production rollout

Pre-rollout state: four hosts online, 20 mining GPUs, zero active claims,
zero active instances, all three SQLite databases `integrity_check=ok`, public
site HTTP 200, and protected `zle-prod` container IDs:

- `27f3c9f251b1 zle-prod-app-1`
- `66e392389e1f zle-prod-caddy-1`
- `d9ae6154d8f2 zle-prod-postgres-1`

Before switching code, the all-service encrypted backup was written to Rig 2
and replicated to Rig 4 and passed the live restore drill. Immutable releases
then activated only Coresome-owned services:

| Component | Release / state |
|---|---|
| Control plane | `phase4-370262d-control` |
| Commercial service + UI | `phase4-370262d-commercial` |
| Public SSH ingress | `phase4-fdaad2e-public-ssh` (cryptography update) |
| External monitor | `phase4-370262d-external` |
| Scheduled backup host | `phase4-370262d-backup` |
| Host agents | `0.4.13` retained; no agent restart/update required |
| Protected `zle-prod` | unchanged container IDs, public site HTTP 200 |

The control and commercial installers stopped one Coresome unit at a time,
snapshotted SQLite, applied migrations `017` and `021` on startup, verified
health and confirmed Docker container identities were unchanged. The public
SSH binary was deployed only after confirming zero active public SSH leases.
No rig was rebooted, no NVIDIA driver/Docker daemon was restarted, and no
global prune or unrelated-service change was performed.

## Validation summary

- full Python regression: **254 tests passed** (exact command result recorded
  in the final rollout log; additive Phase 4 tests cover bounded HTTP, MFA,
  monitoring, operations and PostgreSQL conversion);
- frontend strict TypeScript/Vite builds passed; npm audit zero;
- Go: `go mod verify`, `go test` and `go vet` passed for public SSH;
- live browser: 25-page public/customer/admin regression passed with zero
  console/network/HTTP errors; Operations modal/history walkthrough passed;
- GPU-backed browser: terminal, File Manager, CUDA/PyTorch, SDXL image
  generation, downloads/ZIP, themes and mobile passed; video generation and
  Ollama prompt passed on an RTX 4090; JupyterLab kernel single-GPU CUDA and
  vLLM model-configuration browser terminal checks passed;
- public SSH: two-account acceptance and miner-preservation passed; exact
  evidence is under `docs/evidence/phase4-public-ssh*.json`;
- backup: all-service restore drill passed; Rig 4 replica checksum matched;
- PostgreSQL rehearsal: every row digest/table count matched in isolated
  no-network PostgreSQL 17; production not switched;
- 70-GPU synthetic load: passed all scheduler invariants with 400/400 public
  API responses; P95 create latency exposed SQLite serialization;
- Trivy: zero HIGH/CRITICAL dependency findings and zero secrets after the Go
  upgrade; DS-0002 documented separately.

## Final fleet state

The final state was checked after all temporary allocations were terminated:

- 4/4 host agents active; Rig 1 4, Rig 2 5, Rig 3 6 and Rig 4 5 independent
  Pearl containers running (20 total); zero managed instance containers;
- zero active GPU claims, zero active customer instances/deployments,
  zero active workspace grants/public SSH leases and all three SQLite
  databases `integrity_check=ok`;
- public site `zecelaexamene.ro` HTTP 200; protected `zle-prod` container IDs
  remain exactly `27f3c9f251b1`, `66e392389e1f` and `d9ae6154d8f2`;
- public SSH host fingerprint remains
  `SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs`;
- the final installed backup service run produced
  `control-plane-20261220T111356Z.tar.gz.gpg`, completed at
  `2026-12-20T11:13:58Z`, with `integrity=ok`, `restore_drill=ok`,
  `second_replica_verified=true`, 4 hosts and 20 GPUs;
- the four-GPU Rig 2 test preserved the fifth miner's original ID during the
  allocation and after termination, saw exactly four GPUs through the
  authorized workload, and returned to five Rig 2 miners/20 fleet GPUs.

Evidence: `docs/evidence/phase4-final-fleet.json`,
`docs/evidence/phase4-backup-status.json`,
`docs/evidence/phase4-public-ssh-mining-preservation-4gpu.json` and
`docs/evidence/phase4-external-monitor.json`.

## Unresolved blockers and owner decisions

1. Independent security review and explicit owner risk acceptance for the
   Docker-only shared-kernel/NVIDIA/rootful-daemon boundary.
2. Hardware-supported GPU reset/sanitization qualification on isolated canary
   hardware; all 20 GPUs remain unverified for sanitization-sensitive reuse.
3. Owner enrollment of TOTP MFA and secure storage of recovery codes.
4. Configured external webhook/Telegram alert destination and named on-call
   escalation; no test messages were sent to unknown recipients.
5. Production PostgreSQL cutover, connection-pool/query adapter, replication,
   leader fencing and real failover testing; current SQLite remains single
   authority.
6. Independent review of the browser gateway, public SSH ingress, registry
   ACL/key custody/HSM and supply-chain signing separation.
7. An approved authenticated high-bandwidth data path for large model/dataset
   transfers as the fleet moves toward 70 GPUs; the one-vCPU VPS must not
   become the public bulk-data bottleneck.
8. Public registration, real payments, taxes/invoices, DDoS/WAF, hardware
   qualification of new families and independent launch review remain gated.

## Deliverable index

- [`SECURITY_ARCHITECTURE.md`](SECURITY_ARCHITECTURE.md)
- [`THREAT_MODEL.md`](THREAT_MODEL.md)
- [`SECURITY_RISK_REGISTER.md`](SECURITY_RISK_REGISTER.md)
- [`TENANT_ISOLATION_MATRIX.md`](TENANT_ISOLATION_MATRIX.md)
- [`GPU_SANITIZATION_MATRIX.md`](GPU_SANITIZATION_MATRIX.md)
- [`NETWORK_SECURITY.md`](NETWORK_SECURITY.md)
- [`POSTGRESQL_MIGRATION.md`](POSTGRESQL_MIGRATION.md)
- [`HIGH_AVAILABILITY_ARCHITECTURE.md`](HIGH_AVAILABILITY_ARCHITECTURE.md)
- [`BACKUP_AND_DISASTER_RECOVERY.md`](BACKUP_AND_DISASTER_RECOVERY.md)
- [`MONITORING_AND_ALERTING.md`](MONITORING_AND_ALERTING.md)
- [`HOST_ONBOARDING.md`](HOST_ONBOARDING.md)
- [`CAPACITY_AND_LOAD_TESTING.md`](CAPACITY_AND_LOAD_TESTING.md)
- [`SECURITY_AUDIT_PACKAGE.md`](SECURITY_AUDIT_PACKAGE.md)
- [`PUBLIC_LAUNCH_CHECKLIST.md`](PUBLIC_LAUNCH_CHECKLIST.md)
