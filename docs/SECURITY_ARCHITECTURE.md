# Coresome Security Architecture

This document is the current internal reference for the production security boundary. Customer-facing explanations are published at [Security model and isolation boundaries](https://coresome.eu/docs/security-model). The latest measured baseline is the [production acceptance](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md) and [readiness record](PHASE_15_CLOSED_BETA_READINESS.md).

## Assurance position

Coresome operates native Linux containers on self-managed GPU hosts. The owner selected native Docker as the commercial runtime after alternative runtime tests failed to preserve exact GPU isolation. The host kernel, rootful Docker daemon, NVIDIA driver and available GPU firmware remain in the shared trusted computing base.

Internal functional validation, security regression tests, vulnerability scanning and independent assurance are separate evidence classes. The first three have substantial recorded evidence. An independent security review and certification do not exist, and none is implied by the acceptance results.

## Current topology

~~~mermaid
flowchart TB
    internet["Internet"] --> edge["Public HTTPS edge"]
    internet --> ssh["Public SSH ingress"]
    edge --> commercial["Commercial service"]
    edge --> gateway["Workspace gateway"]
    ssh --> gateway
    commercial --> scheduler["Authoritative scheduler"]
    gateway --> scheduler
    commercial --> pg[("PostgreSQL 17")]
    scheduler --> agents["Outbound agent mTLS"]
    agents --> host["Four self-managed GPU hosts"]
    host --> containers["Customer containers"]
    host --> miners["Per-GPU mining containers"]
    host --> storage["Encrypted local storage"]
    backup["Off-host encrypted backup"] --> second["Second ciphertext replica"]
    monitor["External monitor"] --> edge
    monitor --> ssh
    monitor --> scheduler
~~~

The public edge, commercial application, gateway, scheduler, host agents, PostgreSQL and GPU hosts are separate processes or systems. The shared service host contains unrelated production software under separate ownership. Coresome operations therefore use isolated users, releases, credentials and database roles and do not restart or reconfigure unrelated projects.

## Trust boundaries and least privilege

| Boundary | Authentication and authorization | Primary controls | Residual concern |
| --- | --- | --- | --- |
| Browser to public API | Invitation-activated account, verified email, session, CSRF and exact origin | HttpOnly SameSite=Strict cookies, scrypt password hashes, rate limits, CSP and server-side ownership checks | Browser compromise or stolen authenticated session |
| Administrator to commercial service | Immutable administrator identity, role plus TOTP MFA | Public HTTPS application origin, HttpOnly/Secure session and MFA proof, fresh challenge for sensitive writes, CSRF, rate limiting, confirmation and audit | Compromised authenticated administrator or root-host compromise |
| Commercial to scheduler | Narrow commercial token | Catalog and compute lifecycle only; no enrollment, PKI, agent-update or admin authority | Token compromise requires rotation and audit |
| Scheduler to host agent | Per-host mTLS certificate, nonce and timestamp | Outbound only, persisted replay state, bounded rotation and revocation, command fence and idempotency | Compromised host credential affects that host |
| Host root to customer container | Explicit CDI UUIDs and runtime profile | Capabilities, seccomp, AppArmor, no-new-privileges, read-only root, namespaces, cgroup limits and drift checks | Shared kernel, rootful daemon and NVIDIA driver |
| Customer container to network | Dedicated bridge and host firewall policy | HTTP/HTTPS allow path, private/metadata/host/peer denial, rate limits and audit | Internet abuse and DDoS |
| Gateway to workload | One-time grant and short-lived credential | Deployment/tool scope, fixed routing, separate Jupyter origin, revocation and no recording | Gateway or browser vulnerability |
| Service to data/provider | Separate roles and server-side secrets | Least privilege, exact financial arithmetic, signatures and reconciliation | Provider compromise or ambiguous response |

## Container and GPU controls

### Required runtime profile

The active profile is `v3`. Readiness and restart fail on drift in:

- runtime and local `sha256:` image ID;
- `--pull=never`;
- non-privileged execution;
- read-only root and read-only runtime paths;
- Linux PID, IPC, mount and network namespaces;
- the eight-capability allowlist;
- built-in seccomp;
- `docker-default` AppArmor;
- `no-new-privileges`;
- bind mounts and bounded tmpfs;
- CPU, RAM, swap, PIDs and OOM priority;
- network mode;
- image and deployment host-key files;
- the pinned SSH audit shim and forced session wrapper;
- disabled SSH forwarding channels.

Customer SSH loading variables are reserved and removed before customer commands. The audit shim changes only the unsupported audit-open result; it does not add `CAP_AUDIT_WRITE`.

### GPU allocation

Every request is converted into exact NVIDIA UUIDs on one host. The scheduler has a unique claim constraint. The agent validates the host inventory, creates native CDI entries and compares CUDA-visible UUIDs with the reservation. CDI is generated before Docker on each boot, avoiding persistent device-index mappings after reboot.

The live acceptance verified one exact UUID in each of 20 containers, CUDA/PyTorch execution and no unexpected device exposure. This protects against accidental and normal-operation cross-allocation. It does not prove a hardware-enforced enclave or memory erasure.

### Unsupported runtime choices

- Rootless Docker was measured and rejected for the fleet because exposed profiles and block-I/O controls were weaker.
- gVisor/nvproxy was rejected after a canary requested one GPU but CUDA exposed all host GPUs.
- A memory-marker recovery scan was rejected as sanitization evidence.
- Unsupported experimental reset or driver-unload procedures are prohibited on production GPU hosts.

The all-20 matrix remains `qualified_unsanitized`. Workloads requiring verified hardware erasure are prohibited.

## Infrastructure security

### Public and private separation

Only fixed, reviewed public endpoints terminate Internet traffic. The commercial administration UI and its APIs share `https://coresome.eu` with the customer application and require the server-verified administrator role, MFA and a fresh MFA proof for sensitive writes. Scheduler, infrastructure administration, database, Docker, mining and registry services remain on private authenticated paths. The public edge continues to return not-found for `/internal*`; the Jupyter and legacy IP origins do not serve Coresome administration.

Host agents initiate outbound connections to the scheduler. No public listener is required on a GPU host. The shared service host's unrelated reverse proxy was changed previously only through additive, marker-delimited routing with configuration validation, backup and graceful reload.

### Host controls

- Ubuntu Linux with controlled kernel and NVIDIA versions;
- exact NVIDIA UUID inventory;
- Docker Unix socket only, with no TCP management API;
- one independent mining container per physical GPU;
- validated 320 W GPU power limits;
- systemd resource isolation for Coresome services;
- per-instance network policy;
- no automatic kernel, driver or Container Toolkit changes.

Kernel or driver changes require an isolated canary, preservation of SSH and remote console, an ordered maintenance plan and measured recovery.

### Customer egress

Customer containers may perform the reviewed web traffic needed for package, model and API access. They cannot reach loopback, RFC1918, private overlay, link-local metadata, multicast, host services, another instance or unsupported ports. Established responses are allowed; new host-input traffic is denied. Per-instance nftables tables enforce rate limits and are removed with the workload.

A host-local or container-level egress policy is not a complete public abuse-prevention product. External DDoS protection, aggregate bandwidth fairness and broader abuse operations remain scale and assurance work.

## Application security

### Account lifecycle

- Registration requires a valid invitation and atomically redeems it while creating an approved but unverified account and any campaign promotional grant. Invalid, expired, revoked, email-mismatched or already redeemed invitations fail closed.
- Email verification is required for infrastructure access; successfully invited customers do not wait for a second administrator approval. Historical pending accounts are not automatically approved.
- Password recovery uses a generic response and hashed, expiring one-use tokens.
- Login failures are bounded and account-scoped.
- Session, invitation, verification and reset tokens are stored as hashes.

The Phase 14 review suspended two dormant test administrators without MFA. The remaining approved administrator has MFA. Public administration reuses the existing session after login MFA; a signed HttpOnly proof permits ordinary navigation and a later single step-up extends sensitive-action freshness without issuing a new session. Recovery uses hashed one-time codes and a private audited break-glass path.

### Authorization and browser controls

Every account resource is authorized on the server. Cross-account requests receive not-found or generic denial without disclosing existence. Mutations require the CSRF cookie/header pair and exact origin. Cookies are HttpOnly, SameSite=Strict and transport-protected.

Workspace tools use one-time fragment codes, deployment- and tool-scoped cookies, fixed server-side routing, bounded WebSockets and revocation on lifecycle, suspension, logout or expiry. Jupyter has a distinct origin and a container-private bridge credential. Dashboard cookies are not available to notebooks.

The Phase 14 live probe returned not-found for another account's instance and invoice, denied File Manager access, returned no owner billing rows and revoked the temporary credential.

## Payment and invoicing security

Checkout is active for approved accounts under the global policy. Its security design is independent of price or tax policy.

- The backend derives account, billing profile, tax treatment, currency, exchange-rate snapshot and amount.
- Quotes are immutable and signed; the database forbids concurrent provider order creation for one quote.
- Card data never enters Coresome; it is collected only by Revolut Hosted Checkout.
- Webhooks use the raw request body, signature and timestamp window. A unique fingerprint prevents replay.
- A verified provider lookup is the financial authority for order, currency and exact minor-unit amount.
- The paid-credit ledger is append-only with a unique idempotency key per order.
- Refunds and disputes use provider identity and cumulative-bound checks before ledger correction.
- SmartBill creates one `CORE` invoice per eligible payment. Exact Decimal JSON is used. Ambiguous responses stop for administrative reconciliation rather than creating a replacement.
- Invoice ownership is verified before PDF download or resend.
- Promotional and paid ledgers are separate, and promotional database locks enforce campaign, grant and maximum-face-value limits.

Payment collection, invoice issuance, PDF availability, email delivery and e-Factura status are separate observable states. No browser redirect can grant credit. No email or PDF is treated as proof of a tax-authority submission.

## Supply-chain security

Coresome maintains immutable catalog identity for every active template:

- pinned base images and dependencies;
- signed private-registry manifest digest;
- signed SPDX SBOM attestation;
- raw vulnerability results and policy assessment next to publication evidence;
- zero unaccepted HIGH/CRITICAL findings;
- deletion disabled on the private registry;
- digest-pinned catalog rules shared by catalog, quote, scheduler and host agent;
- verification that the signed manifest identity and host-local Docker image ID match the expected host-specific identity;
- no mutable tag at container start;
- no automatic image, driver, kernel or toolkit upgrade.

The latest readiness record identifies 12 active templates and 55 active production rules that are commercially supply-chain qualified. The named residual policy review remains part of independent assessment. Legacy images retained for rollback are inactive in the commercial catalog.

## Data and recovery controls

### Customer storage

Local encrypted volumes use LUKS2 PBKDF2 and a hard ext4 quota. Keys are generated as 64 ASCII hexadecimal bytes and passed with an explicit 64-byte key-file length. File Manager uses fd-relative and no-follow operations, rejects traversal and symlinks and streams data without staging customer files on the service host.

Stop preserves the workspace on its original host and starts the storage-only rate. Terminate removes only that volume and key. Backup systems exclude customer workspaces.

### Platform backups

All three production PostgreSQL databases and required configuration are included in one encrypted archive. Verification includes:

- checksum comparison;
- isolated restore of control, commercial and gateway databases;
- restored-controller health and ledger verification;
- matching SHA-256 on a second ciphertext replica;
- atomic retention so a failed backup does not overwrite the last known-good copy.

Decryption keys remain outside Git and outside the primary service host. The current deployment is recoverable but not highly available: the scheduler and databases share one service-host failure domain.

## Monitoring, incident response and assurance

External monitoring verifies scheduler/agent availability, public website and API, public SSH identity, backup age and checksum, TLS and unrelated protected service health. GPU monitoring records temperature, power, utilization, VRAM, Xid, PCIe and physical state. Email alert delivery is live and tested. An independent pager and secondary on-call rotation are still absent.

Incident handling stops the cause, uses the narrowest reversible containment, revokes affected grants and preserves evidence without secrets or customer file contents. A compromised host credential is revoked; uncertain allocations remain fenced until cleanup is acknowledged.

## Evidence map

| Area | Current evidence |
| --- | --- |
| Full functional acceptance | [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md), `evidence/phase14/full-fleet-acceptance.json` |
| Lifecycle, files and mining | `evidence/phase14/lifecycle-acceptance.json`, `evidence/phase14/fleet-health.json` |
| Financial reconciliation | `evidence/phase14/billing-reconciliation.json` |
| Cross-account and application checks | `evidence/phase14/cross-account-status.json`, `evidence/phase14/security-validation.json` |
| Public administration and fresh-MFA controls | `tests/test_public_admin_access.py`, `web/e2e/public-admin-access.mjs`, live owner-session acceptance |
| Backup restore | `evidence/phase14/backup-verification.json` |
| Regression and build summary | `evidence/phase14/regression-summary.json` |
| Residual readiness | [PHASE_15_CLOSED_BETA_READINESS.md](PHASE_15_CLOSED_BETA_READINESS.md) |
| Threat and risk | [THREAT_MODEL.md](THREAT_MODEL.md), [SECURITY_RISK_REGISTER.md](SECURITY_RISK_REGISTER.md) |
| Review package | [SECURITY_AUDIT_PACKAGE.md](SECURITY_AUDIT_PACKAGE.md) |

Historical evidence demonstrates the reason for existing controls but remains subordinate to the current architecture and latest acceptance.
