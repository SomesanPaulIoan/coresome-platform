# Coresome Security Architecture — Phase 5.3

## Scope and assurance statement

Coresome uses owner-operated NVIDIA hosts and native Docker containers. The
owner explicitly selected Docker as the commercial runtime; this architecture
does not claim that native Docker is a proven hostile multi-tenant boundary.
The host kernel, rootful Docker daemon, NVIDIA driver and container runtime form
a shared trusted computing base. That residual risk is tracked in
[`SECURITY_RISK_REGISTER.md`](SECURITY_RISK_REGISTER.md) and requires independent
review and owner acceptance before a commercial hostile-multi-tenant tier.

## Topology

```text
Internet
  |
  +-- HTTPS 443 --> Caddy on the VPS
  |                    +--> coresome.eu --> 127.0.0.3:29480 commercial API/UI
  |                    +--> jupyter.coresome.eu --> authenticated Jupyter origin
  |
  +-- SSH 2222 ----> coresome-public-ssh (dedicated unprivileged service)
  |                         | Unix socket
  |                         v
  |                   gateway broker --> commercial authorization
  |                                         |
  |                                         v
  |                                   control-plane mTLS

Tailscale peer 100.119.169.43
  +-- Serve :9443 --> 127.0.0.2:29443 mTLS agent API
  +-- private admin --> 127.0.0.2:29444 control-plane admin API

Four GPU rigs / 20 GPUs
  +-- outbound mTLS heartbeat/command poll to control plane
  +-- coresome-agent --> typed host operations
                        +-- per-instance native Docker container, exact CDI UUID
                        +-- per-UUID independent miner container/unit
                        +-- LUKS2 per-instance workspace

Production PostgreSQL 17 container on the VPS
  +-- loopback-only 127.0.0.3:55432, dedicated bridge/volume
  +-- separate databases/roles for control, commercial and gateway
```

The VPS also hosts the unrelated `zle-prod` Compose project for
`zecelaexamene.ro`. Those containers, volumes, networks, Caddy routes,
certificates, database and service units are outside Coresome's blast radius.
Coresome does not restart the shared VPS Docker daemon, Tailscale daemon or
global firewall tables.

## Trust boundaries and least privilege

| Boundary | Components | Authentication / authorization | Main controls |
|---|---|---|---|
| Public browser | Caddy, static UI, public commercial API | Invitation-only accounts; scrypt passwords; HttpOnly `SameSite=Strict` session; CSRF cookie/header; admin TOTP | Strict origin allowlist, CSP, bounded requests/concurrency, rate limits, no public admin route |
| Public SSH | `coresome-public-ssh` on 2222 | Account key, exact deployment route, broker-issued short lease | Ed25519 host key, no password/KBI/forwarding, IPv4/IPv6 `/64` limits, revocation |
| Commercial service | `coresome-commercial.service` on loopback | Customer session or narrow commercial control-plane token | Separate systemd user/sandbox, PostgreSQL commercial DB, no Docker socket/host devices/admin token |
| Gateway | Browser workspace and public SSH broker | One-time code/cookie or SSH key plus commercial authorization | Separate service/DB, no destination authority from browser/SSH client, fixed tool adapters |
| Control plane | `coresome-control-plane.service` | Agent mTLS, nonce/timestamp, distinct admin/commercial/gateway/model-cache bearers | One scheduler authority, typed commands, audited fencing, least-privilege service scopes |
| Financial administration | Private commercial admin UI/API | Administrator role, enrolled TOTP, CSRF, exact confirmation and reason | Separate ledger/order/invoice views, MFA fail-closed, audited CSV/export/action |
| Provider callbacks | Revolut webhook endpoint | Raw-body HMAC, request timestamp, unique event fingerprint | Five-minute window, duplicate suppression, authoritative provider lookup before credit |
| Host agent | `coresome-agent.service` on each rig | Per-host mTLS certificate and replay headers | Command allowlist, exact UUID claims/fences, CDI/image/runtime drift verification |
| Customer workload | Native Docker/runc container | Keys/grants resolved through account/deployment authorization | Eight-capability allowlist, seccomp, AppArmor, no-new-privileges, read-only root, namespaces, resource/I/O limits, anonymous LUKS workspace |
| Storage | Per-instance LUKS2 image and quota filesystem | Root-managed key/unlock, owner-scoped file bridge | Local NVMe/SSD only, PBKDF2 explicit 64-byte key file, hard quota, retained on stop, destroyed on terminate |
| Private registry | Tailscale/loopback TLS registry | Registry credentials outside Git; digest/signature/SBOM policy | Deletion disabled, no public listener, local image ID verified per host |
| Mining | One unit/container per physical GPU UUID | Host systemd/root | Exact UUID, 320 W limits, runtime mask while reserved, unrelated container IDs preserved |

The host agent, Docker, NVIDIA runtime/driver, LUKS mapper and systemd are
privileged. The commercial service, control plane, gateway, public SSH broker
and monitors use separate users, sandboxing and minimal writable state.

## Financial security controls

- Paid USD service credits and promotional grants use separate append-only
  ledgers. Retired historical funding rows are immutable and outside the
  commercial application role's accessible schema; they cannot fund workloads.
- The real ledger is append-only with unique idempotency keys and exact 1e-8
  USD integer units. SQLite and PostgreSQL triggers reject update/delete.
- PostgreSQL serializes financial writer transactions with a database-scoped
  advisory transaction lock; SQLite uses `BEGIN IMMEDIATE`. Purchase/usage,
  adjustment, refund, chargeback and correction paths are idempotent.
- Payment quotes are immutable, HMAC-signed, bound to account/profile/amount/
  tax/FX/expiry and can produce at most one local order. The order snapshots
  billing/legal acceptance and freezes BNR publication/rate data.
- A database creation claim prevents duplicate provider order creation across
  workers. Provider lookup verifies order type, ID, amount, currency and
  merchant reference before credit.
- Browser returns never grant credit. Only authoritative provider state or a
  signature-verified callback followed by provider lookup can complete an
  order.
- Refund totals are cumulative and bounded; refund provider objects must match
  type, original order, amount and currency. A debit is appended only after
  confirmed completion. Signed refund-order webhooks reconcile the provider
  `related_order_id` directly and are deduplicated. Chargeback and
  won-dispute reversal are unique.
- SmartBill records are uniquely associated with payment orders, store an
  immutable customer/tax snapshot and use exact decimal JSON. Ambiguous
  provider outcomes stop for MFA-administrator reconciliation; no blind retry.
- Invoice email attachments are retrieved from the authorized provider PDF and
  delivered through the durable outbox. Customer downloads are owner-scoped.
- Financial administration requires TOTP enrollment. Sensitive writes require
  exact confirmation, a reason and append-only audit; no client supplies a
  trusted price, amount, owner or account balance.
- Financial administrators can inspect durable webhook outcomes, retry state,
  duplicate counts and payment lifecycle audit through the private MFA-gated
  interface without exposing signing secrets or raw callbacks.

## Session, MFA and browser controls

- Passwords use scrypt with a unique salt; only token hashes are stored for
  sessions, invitations, resets and verification.
- Session cookies are HttpOnly and SameSite=Strict; authenticated mutations
  require a bound CSRF cookie/header and exact Origin validation.
- Administrator TOTP is RFC 6238 SHA-1/6 digits/30 seconds with a 160-bit
  random secret, one-step tolerance, last-step replay prevention and ten hashed
  one-time recovery codes. Enrollment is two-phase and confirmation revokes
  prior sessions.
- The owner account is not automatically enrolled. Financial administration
  remains fail-closed until the owner completes enrollment.
- The browser gateway accepts no arbitrary destination, container, command,
  path or upstream URL; it resolves only the authoritative deployment and fixed
  tool adapter. Jupyter stays on loopback in the container and has a distinct
  origin.

## Network and storage controls

Customer containers use an IPv4-only bridge. Outbound policy permits TCP/UDP
80/443 through Docker DNS and blocks loopback, RFC1918, CGNAT/Tailscale,
link-local/metadata, multicast, reserved ranges and new container-to-host
traffic. Per-allocation nftables tables enforce rate limits and are removed on
acknowledged release.

Workspaces are local LUKS2/ext4 images with explicit PBKDF2, a 64-byte
ASCII-hex key file and hard filesystem quota. Stop releases GPU/compute billing
and retains encrypted files at the full SSD rate; permanent termination unmaps
and removes only the owned encrypted backing file. Destruction is
cryptographic erasure of the LUKS key/backing volume, not proof of physical SSD
media sanitization.

The model cache is local read-only, manifest/checksum verified, public and
immutable. Customer data and credentials cannot enter it.

## GPU isolation and handoff

- Every customer container receives only explicit
  `--device nvidia.com/gpu=<UUID>` and runs from the resolved local image ID
  with `--pull=never`.
- Drift checks compare runtime, image ID, privileges, read-only root,
  capabilities, seccomp, AppArmor, no-new-privileges, mounts, CPU/RAM/swap/PIDs,
  OOM priority, tmpfs, network, SSH shim/session wrapper and nftables rules.
- A GPU is runtime-masked from mining only for the exact claimed UUID. An
  unrelated miner's container ID must remain unchanged.
- The scheduler's sanitization gate keeps `qualified_unsanitized` GPUs out of
  sanitization-sensitive workloads. All 20 production GPUs remain in that
  class. A reset/inaccessible-memory scan is not hardware sanitization proof.
- Controlled Rig 1 canary attempts proved exact UUID exposure and 8 GiB
  synthetic allocation scanning, but NVIDIA default FLR was blocked by the
  primary-GPU rule, a persistenced client, or active sibling GPU clients on the
  same host driver. The later owner-approved full-rig-idle Rig 1 attempt stopped
  all four miners, the host agent, monitor and persistenced and verified a
  continuous holder-free state for 30.34 seconds; NVIDIA driver `580.178.04`
  still refused the exact-UUID reset as `In use by another client`. Read-only
  diagnostics attributed the non-primary B3 refusal to loaded `nvidia_drm` and
  `nvidia_modeset`; the owner-approved Stage 1 canary unloaded only those
  modules, preserved `nvidia`/`nvidia_uvm`, and the exact B3 reset succeeded.
  Modules, CDI, services and four miners were restored, the fleet returned to
  20/20 mining, and Rigs 2–4 were untouched. The primary `0000:65:00.0` GPU
  remains a separate boot-VGA reset dependency; persistent headless boot is
  untested and all 20 GPUs remain `qualified_unsanitized`.
- PCIe FLR/bus capability, IOMMU group and NUMA are recorded as topology, not
  as reset or sanitization guarantees. Rig 3 group 32 is a shared reset domain;
  Rig 2 has a GPU with historical uncorrectable remapped rows.

## Monitoring, backups and recovery

The commercial background worker computes sanitized observations for webhook
failures, reconciliation/ledger discrepancies, duplicate events, invoice
failures, SMTP/IMAP/queue health, administrator MFA failures, denied access,
email backlog and PostgreSQL connection pressure. It submits them through the
narrow commercial token to the controller. Rig 2's external monitor combines
them with outside-VPS checks and delivers email through
`alerts@coresome.eu` to `paul.somesan02@gmail.com`.

The external monitor checks controller ping/sync, public website/API, public
SSH host key, `zecelaexamene.ro`, backup ciphertext/age/checksum and TLS
expiration. Fleet observations cover host/agent/GPU health, Xid, quarantine,
temperature, unexpected mining state, orphan claims and failed lifecycle.

PostgreSQL is backed up by `pg_dump`, encrypted on Rig 2, restored into a
disposable PostgreSQL cluster with live controller startup verification and
replicated as ciphertext to Rig 4. A failed backup cannot overwrite the last
known-good snapshot. The deployment is a single VPS/PostgreSQL failure domain;
no HA or automatic failover is claimed.

## Evidence map

- Container/runtime: `coresome/workloads.py`, `docs/CONTAINER_SECURITY.md`, `tests/test_phase1_core.py`.
- Network: `coresome/network_policy.py`, `docs/NETWORK_SECURITY.md`.
- Public SSH: `public_ssh/`, `gateway/public_ssh.py`, `docs/PUBLIC_SSH_SECURITY.md`.
- Workspace/Jupyter/storage: `gateway/`, `coresome/storage.py`, `docs/BROWSER_WORKSPACE.md`, `docs/STORAGE_LIFECYCLE.md`.
- Financial: `commercial/{billing,revolut,invoicing,financial_ledger,bnr}.py`, `docs/FINANCIAL_LEDGER.md`, `docs/PAYMENT_ARCHITECTURE.md`.
- Monitoring: `coresome/alerting.py`, `coresome/alerting_store.py`, `scripts/phase2a2/external-monitor.py`, `docs/INCIDENT_RESPONSE_RUNBOOK.md`.
- PostgreSQL/backup: `docs/POSTGRESQL_MIGRATION.md`, `docs/BACKUP_AND_DISASTER_RECOVERY.md`, `docs/evidence/phase5_3/production-database-preflight.json`.
- GPU evidence: `docs/GPU_SANITIZATION_MATRIX.md`, `docs/GPU_SANITIZATION_EVIDENCE.md`, `docs/evidence/phase5_3/gpu-*.json`, `docs/evidence/phase5_3/rig1-full-idle-summary.json`.
- Browser/security evidence: `docs/evidence/phase5_2/billing-browser.json`, `screenshots/phase5_2/`, Phase 4/5.1 evidence.

## Unresolved gates

- Independent external security review and owner acceptance of native Docker/
  NVIDIA shared-kernel risk.
- Customer images are rebuilt, signed, SBOM-attested and requalified (9 images,
  57/57 real workload cases). The 638 raw HIGH/CRITICAL records per image are
  the content-verified unfixed header-only `linux-libc-dev` assessment; the
  catalog is on signed `phase5s` digests. Independent review still covers the
  supply-chain and image-update process.
- Stronger per-GPU sanitization evidence after the Rig 1 full-idle driver
  refusal; all current devices remain `qualified_unsanitized`.
- Owner MFA enrollment and recovery-code custody.
- Dedicated Revolut production credentials and webhook are installed and
  live-verified for non-financial transport. Controlled real payment, approved
  fiscal policy and SmartBill live invoicing remain closed until owner/accountant
  approval.
- Sanitization-sensitive workloads, public registration and unrestricted
  hostile public multi-tenancy remain disabled.
