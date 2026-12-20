# Independent Security Review Package

## Purpose and boundary

This package gives an independent reviewer the architecture, controls,
evidence, known limitations and decisions needed to assess Coresome.ai. The
coding agent cannot approve its own implementation or replace an independent
security review. Unrestricted hostile multi-tenancy and real payments remain
gated.

## Review inputs

| Area | Artifact |
|---|---|
| Architecture | `SECURITY_ARCHITECTURE.md`, `ARCHITECTURE.md`, `VPS_DEPLOYMENT.md` |
| Docker-only decision | `PHASE_4_ARCHITECTURE_DECISION.md` |
| Threat model | `THREAT_MODEL.md` |
| Risk register | `SECURITY_RISK_REGISTER.md` |
| Tenant matrix | `TENANT_ISOLATION_MATRIX.md` |
| Container profile | `CONTAINER_SECURITY.md`, `coresome/workloads.py`, systemd units |
| GPU handoff | `GPU_SANITIZATION_MATRIX.md`, `docs/evidence/phase4-gpu-reset-rig*.json` |
| Network | `NETWORK_SECURITY.md`, `NETWORK_ARCHITECTURE.md`, `coresome/network_policy.py` |
| Web/API | `CUSTOMER_API.md`, `API.md`, `AUTHENTICATION.md`, `commercial/server.py` |
| Public SSH | `PUBLIC_SSH_ARCHITECTURE.md`, `PUBLIC_SSH_SECURITY.md`, `public_ssh/` |
| Browser gateway | `ACCESS_GATEWAY.md`, `BROWSER_WORKSPACE.md`, `FILE_MANAGER.md`, `gateway/` |
| Storage/cache | `STORAGE_LIFECYCLE.md`, `MODEL_CACHE_DESIGN.md`, `MODEL_CACHE_OPERATIONS.md`, `coresome/storage.py`, `coresome/model_cache.py` |
| Supply chain | `docs/ADVANCED_MODEL_CATALOG.md`, `containers/`, `scripts/phase2a2/`, package locks |
| Scheduling | `GPU_SCHEDULER.md`, `INSTANCE_LIFECYCLE.md`, `BILLING_LIFECYCLE.md`, `coresome/scheduler.py` |
| Database/HA | `POSTGRESQL_MIGRATION.md`, `HIGH_AVAILABILITY_ARCHITECTURE.md`, `docs/evidence/phase4-postgres-rehearsal.json` |
| Backup/DR | `BACKUP_AND_DISASTER_RECOVERY.md`, `BACKUP_AND_RECOVERY.md` |
| Monitoring | `MONITORING_AND_ALERTING.md`, `config/alerting.example.json` |
| Host onboarding | `HOST_ONBOARDING.md`, `PATCH_MANAGEMENT.md`, onboarding scripts |
| Load/capacity | `CAPACITY_AND_LOAD_TESTING.md`, `docs/evidence/phase4-load-test.json` |
| Browser/security evidence | `docs/evidence/phase4-browser-regression.json`, `phase4-workspace-browser.json`, `phase4-operations-browser.json`, `phase4-public-ssh*.json` |
| Launch gates | `PUBLIC_LAUNCH_CHECKLIST.md`, `INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md` |

## Privilege boundaries to inspect

1. **Host root/agent/Docker/NVIDIA driver:** privileged trust boundary;
   reviewer must evaluate container escape, device-cgroup bypass, ioctl and
   kernel-driver attack surface.
2. **Control plane:** holds scheduler authority and PKI/token configuration;
   reviewer must inspect bearer scopes, agent mTLS/replay handling, command
   allowlists and database transaction/fencing logic.
3. **Commercial service:** customer sessions, account/billing data and
   narrow control-plane token; must never receive the admin token or Docker
   socket.
4. **Gateway/public SSH:** Internet-reachable broker; must resolve only
   authoritative deployment/tool records and must not be a generic proxy.
5. **Rigs/local storage:** per-instance LUKS, workspace bridge and model cache
   boundaries; reviewer must test traversal/symlink/cross-tenant access.
6. **Backups/monitoring:** ciphertext and key custody must not co-locate with
   the primary failure domain.

## API inventory to test

- Public: `/healthz`, `/api/v1/public/{status,offers,pricing,apps,models,templates,configuration,pricing/quote}`.
- Auth/account: `/api/v1/auth/{login,register,forgot-password,reset-password,verify-email,session,logout}`, account preferences, SSH keys, security events, support.
- Customer lifecycle: `/api/v1/instances`, instance detail/metrics/logs, deploy/stop/start/restart/terminate, workspace grants/revocation, billing and usage.
- Internal gateway authorization: `/internal/v1/workspace/authorize`, `/internal/v1/public-ssh/authorize` (service-token protected).
- Control-plane agent: enrollment, heartbeat, ping, command claim/result, certificate rotation, typed command actions.
- Control-plane admin/commercial routes: overview, instances, operator-state fencing, pricing/policy, support, usage, model-cache maintenance; no arbitrary shell route.
- Public SSH: SSH session/exec/SFTP only; no forwarding or destination route from the client.

The complete route behavior and expected status codes are in `docs/API.md`
and `docs/CUSTOMER_API.md`; reviewer tests should assert authorization at the
resource lookup, not only at the UI.

## Required reviewer tests

- two-account IDOR tests across every instance/file/log/metric/support/
  workspace endpoint, including stopped storage-only access;
- malicious container tests for host filesystem, Docker socket, PID/IPC,
  capabilities, seccomp/AppArmor/no-new-privileges, device nodes, mount,
  ptrace, raw sockets, unallocated GPU access and GPU ioctl behavior;
- exact CDI UUID visibility for single, 2-, 3-, 4-, 5- and 6-GPU allocations,
  including shared PCIe/IOMMU topology where supported;
- network denial for loopback, RFC1918, Tailscale/CGNAT, metadata, multicast,
  host services, other tenants, unsupported ports, IPv6 and egress rate limits;
- SSH route, key, lease, account suspension, stop/restart/terminate,
  gateway-restart and agent-disconnect revocation tests;
- browser/API CSRF, cookie, origin, CSP, XSS, traversal, symlink, upload,
  archive, WebSocket and SSRF tests;
- model-cache tamper/read-only tests and workspace quota evidence;
- Docker/rootful/NVIDIA escape risk assessment and explicit residual-risk
  decision; a reviewer may conclude Docker-only is unacceptable for a tier.

## Evidence highlights and limits

- Python regression: 254 tests passed (Phase 4 full suite).
- Public SSH: Go tests/vet passed; live two-account and mining preservation
  evidence exists.
- Browser: 25-page live regression, workspace/GPU-backed regression, and
  Operations-control walkthrough passed with zero browser/network errors.
- Backup: all-service encrypted backup, isolated live restore drill and Rig 4
  ciphertext replica passed; exact hosts/GPUs are recorded in evidence JSON.
- PostgreSQL: sanitized production-compatible rehearsal passed every table
  digest and row count in an isolated no-network PostgreSQL 17 instance; this
  is a rehearsal, not a production cutover.
- Load: 70-GPU synthetic load passed allocation invariants; SQLite write
  serialization remains a scale limitation.

These are internal evidence. They do not constitute independent approval,
hardware sanitization, or a complete public security certification.

## Explicit decisions the reviewer must not assume

1. Docker-only runtime is the owner's decision; reviewer may identify
   residual risks that cannot be mitigated within it and require a different
   owner decision before public launch.
2. No GPU sanitization claim is made without measured isolated-canary evidence.
3. No PostgreSQL production claim is made; current authority remains SQLite.
4. No HA claim is made; one VPS/controller and one scheduler authority remain.
5. No real payments or public onboarding are enabled.
6. Internal tests/penetration attempts do not replace independent review.

## Reviewer exit criteria

An independent reviewer should return a written finding set with severity,
reproduction, affected trust boundary, remediation and retest evidence. Public
launch requires closure or explicit owner risk acceptance for every High/Critical
finding, including shared-kernel/NVIDIA and sanitization limitations, plus
production HA/backup/alerting readiness. The owner must record the decision;
the coding agent cannot self-approve.
