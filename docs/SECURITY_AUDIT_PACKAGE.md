# Independent Security Review Package

See the [current security and acceptance handoff](PHASE_24_2_ACCEPTANCE_HANDOFF.md) for isolated browser remediation, external review scope and the remaining two-account checks. Earlier release observations below are retained for comparison.

## Purpose and boundary

This package gives an independent reviewer the architecture, controls,
evidence, known limitations and decisions needed to assess Coresome. The
coding agent cannot approve its own implementation or replace an independent
security review. Approved-account commerce is active under the global checkout policy. Unrestricted
hostile multi-tenancy, public registration and sanitization-sensitive workloads
remain gated.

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
| Monitoring/alerting | `MONITORING_AND_ALERTING.md`, `EMAIL_ALERTING.md`, `EXTERNAL_MONITORING.md`, `scripts/phase2a2/external-monitor.py`, `coresome/alerting.py` |
| Host onboarding | `HOST_ONBOARDING.md`, `PATCH_MANAGEMENT.md`, onboarding scripts |
| Load/capacity | `CAPACITY_AND_LOAD_TESTING.md`, `docs/evidence/phase4-load-test.json` |
| Browser/security evidence | `docs/evidence/phase4-browser-regression.json`, `phase4-workspace-browser.json`, `phase4-operations-browser.json`, `phase4_1-security-alerts-browser.json`, `phase4-public-ssh*.json` |
| Launch gates | `PUBLIC_LAUNCH_CHECKLIST.md`, `INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md` |
| Current payments | `PAYMENT_ARCHITECTURE.md`, `REVOLUT_INTEGRATION.md`, `BNR_EXCHANGE_RATE_POLICY.md`, `FINANCIAL_LEDGER.md`, `PHASE_13_UNRESTRICTED_GLOBAL_CHECKOUT.md` |
| Phase 5 fiscal/legal | `BILLING_AND_INVOICING.md`, `TAX_AND_EFACTURA_REVIEW.md`, `COMPANY_IDENTITY_VERIFICATION.md`, `web/src/LegalPages.tsx` |
| Phase 5 PostgreSQL | `POSTGRESQL_PRODUCTION_CUTOVER.md`, `commercial/migrations/postgres/`, `docs/evidence/phase5/postgresql-*.json` |
| Phase 5 GPU handoff | `GPU_SANITIZATION_MATRIX.md`, `scripts/phase5/gpu_sanitization_preflight.py`, `docs/evidence/phase5/gpu-sanitization-preflight-rig*.json` |
| Phase 5 domain/email | `DOMAIN_AND_EMAIL_SETUP.md`, `scripts/phase5/configure-coresome-domain.sh`, `commercial/transactional_email.py` |
| Phase 5.2 commercial hardening | `PHASE_5_2_REPORT.md`, `FISCAL_POLICY_REVIEW.md`, `REVOLUT_PRODUCTION_RUNBOOK.md`, `SMARTBILL_PRODUCTION_RUNBOOK.md`, `OWNER_ACTIONS.md`, `COMMERCIAL_LAUNCH_GATES.json` |
| Phase 5.3 security qualification | `PHASE_5_3_REPORT.md`, `SECURITY_ARCHITECTURE.md`, `GPU_SANITIZATION_EVIDENCE.md`, `INCIDENT_RESPONSE_RUNBOOK.md`, `docs/evidence/phase5_3/`, `screenshots/phase5_2/` |
| Phase 5 final activation and image remediation | `PHASE_5_FINAL_COMPLETION_REPORT.md`, `IMAGE_SECURITY_ASSESSMENT.md`, `RIG1_FULL_IDLE_SANITIZATION_PLAN.md`, `RIG1_RESET_CAUSE_DIAGNOSTICS.md`, `RIG1_STAGE1_RUNTIME_UNLOAD_REPORT.md`, `docs/evidence/phase5_final/` |

## Current review baseline — 2026-12-25

Use the Phase 14 evidence with the architecture package:

- deployed control plane `phase14-control-21f68d5-20261224`, commercial service
  `phase14-loadfix-1ab63aa-20261225`, gateway
  `phase5-83c3024-20261220` with the live `10`-second commercial timeout,
  public SSH `phase4-fdaad2e-public-ssh`, and agent `0.4.14`;
- PostgreSQL remains the single-authoritative production database;
- four hosts and 20 GPUs are accounted for, with independent per-UUID miners
  preserved at 320 W, with zero claims and zero Xid;
- the production runtime is still `private-internal-testing` with public
  customer infrastructure access disabled;
- two dormant `coresome.test` administrators without MFA were found and
  suspended during the internal review; one approved administrator with MFA
  remains;
- the public site, documentation, webhook and HTTP authorization boundary
  checks passed, and no private production secret value was found in deployed
  public bundles or Coresome service journals;
- the authenticated owner session completed a 1,834.2-second, 20-instance
  concurrent run with exact CDI isolation, an 8/8 barrier-synchronized public
  SSH burst, CUDA/PyTorch execution, File Manager, SCP/SFTP, terminal,
  JupyterLab and an active cross-account negative-authorization probe;
- a targeted follow-up completed Stop/Start, Restart, file persistence,
  same-host tenant independence, termination, final billing reconciliation and
  a 10-minute mining restoration observation;
- the final encrypted backup passed PostgreSQL restore, controller live-start
  and Rig 4 ciphertext verification after all acceptance data changes.

Current reviewer inputs:

- [`PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md`](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md)
- [`PHASE_15_CLOSED_BETA_READINESS.md`](PHASE_15_CLOSED_BETA_READINESS.md)
- [`security-validation.json`](evidence/phase14/security-validation.json)
- [`production-state.json`](evidence/phase14/production-state.json)

The reviewer must still assess the shared-kernel/rootful-Docker/NVIDIA trust
boundary, public SSH/DDoS exposure, browser gateway and data path,
unsanitized-GPU limits, single-VPS failure domain, image supply chain and
monitoring failure domains. Completed functional acceptance does not settle
those architectural risks. This internal package is not an independent
approval.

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
- Phase 5 customer financial: `/api/v1/billing/{summary,options,profiles,quote,payments,invoices}`, invoice PDF, payment reconciliation, hosted Revolut return; all account/billing queries are owner-scoped.
- Phase 5 webhook: `POST /api/v1/payments/revolut/webhook` bypasses browser session/origin/CSRF only after raw-body HMAC signature and timestamp verification; it is not an unauthenticated value-grant endpoint.
- Commercial financial administration: `/api/v1/admin/financial/{overview,export,orders/*/refund,accounts/*/adjust,invoices/*/retry,invoices/*/resolve}`; immutable administrator identity, role and MFA are required, sensitive mutations require fresh MFA and are audited. Ambiguous invoice resolution verifies the existing CORE number, exact total and PDF.
- Administrator security: `/api/v1/admin/notifications` (GET/PUT),
  `/api/v1/admin/notifications/test` (POST), `/api/v1/admin/mfa` (GET),
  `/api/v1/admin/mfa/begin` (POST), `/api/v1/admin/mfa/confirm` (POST) and
  `/api/v1/admin/mfa/step-up` (POST); public HTTPS origin, administrator role,
  MFA proof, fresh MFA for writes, CSRF, origin and rate limits are enforced
  server-side.
- Internal gateway authorization: `/internal/v1/workspace/authorize`, `/internal/v1/public-ssh/authorize` (service-token protected).
- Control-plane agent: enrollment, heartbeat, ping, mTLS external-monitor
  sync/report, command claim/result, certificate rotation, typed command
  actions.
- Control-plane notification mirror: `/api/v1/notification-settings` and
  `/api/v1/notification-status` (admin/commercial scope), test enqueue
  `/api/v1/notification-tests` (admin/commercial scope); SMTP secrets never
  traverse these endpoints.
- Control-plane commercial observation stream:
  `POST /api/v1/commercial/observations` (narrow commercial token only). It
  accepts bounded sanitized billing/email/security/database health
  observations and makes them available to the configured external monitor.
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
- public browser-admin login/MFA, immutable administrator identity and role,
  fresh step-up, CSRF, logout/expiry, customer and unauthenticated denial,
  write rate limits and absence of a private-infrastructure proxy;
- model-cache tamper/read-only tests and workspace quota evidence;
- Docker/rootful/NVIDIA escape risk assessment and explicit residual-risk
  decision; a reviewer may conclude Docker-only is unacceptable for a tier.
- payment tests for signed quote tamper, amount/profile/currency substitution,
  quote replay, parallel provider creation, pending expiration,
  forged/replayed webhook, simultaneous callbacks, duplicate event, conflict
  between order ID and merchant reference, refund identity/cumulative bounds,
  chargeback and double-credit prevention;
- commercial financial-admin authorization/MFA/fresh-step-up/CSRF/audit and CSV export tests;
- PostgreSQL transaction/concurrency, fail-closed migration and append-only
  financial-ledger trigger tests;
- public commercial `/admin` and `/api/v1/admin/*` authentication/MFA/fresh-step-up enforcement, `/internal*` and Jupyter/legacy-origin admin denial, exact Origin/CSP/cookie isolation,
  and preservation of `zecelaexamene.ro` and the existing IP origin.

## Evidence highlights and limits

- Python regression on 2026-12-25 executed **464 tests: 454 passed, 10 optional
  PostgreSQL skips, 0 failed**. A separate disposable loopback PostgreSQL 17 run
  passed **10/10** tests and was removed after the run. This includes
  SMTP loopback delivery, admin CSRF/role-isolation, signed quotes, provider
  concurrency, exact SmartBill JSON, invoice ambiguity, email attachment,
  billing owner isolation, launch-gate enforcement and commercial observation
  sanitization.
- Public SSH: the previously executed Go 1.25.0 qualification passed 7/7 broker
  tests, `go mod verify` and `go vet ./...`; the current host has no Go toolchain
  and no Go source changed. Phase 14 then added the live 8/8 simultaneous
  session burst, exact UUID checks on all 20 instances and successful SCP/SFTP.
- Browser: the authenticated owner session revalidated the production customer
  and administration APIs during Phase 14; retained 25-page workspace/GPU,
  mobile/light/dark evidence from Phase 4 and 5 remains valid because no UI code
  changed for the final fixes. The earlier live regression, Security & Alerts
  light/dark/mobile walkthrough and Operations-control walkthrough passed with
  zero browser/network errors.
- Backup: the final 2026-12-25 encrypted archive
  `control-plane-20261225T162143Z.tar.gz.gpg` passed PostgreSQL restore,
  isolated controller health, ledger reconciliation and Rig 4 ciphertext
  verification. SHA-256:
  `f7dd8f9c315b41156cd12a757d7bd3a45f05f7c96a6e0278deed1e151881b38b`.
- Load: the production-VPS PostgreSQL 70-GPU run reached 70 unique claims,
  zero duplicate/overcommitted GPU claims and zero unexpected errors. The live
  post-cutover fleet suite then exercised all 20 physical GPUs sequentially.
- PostgreSQL: all three production databases were imported with matching row
  digests, keys and indexes, activated sequentially and verified live. The
  service is bounded at 384 MiB RAM and 0.25 vCPU on the shared VPS; this is a
  production cutover without HA, not a failover claim.
- Phase 5 mock-provider tests remain unit evidence. They are superseded as an
  activation statement by the Phase 11 and Phase 13 production deployments:
  approved-account checkout, signed Revolut webhooks, BNR quotes, SmartBill
  `CORE` invoices, original PDF retrieval and billing email are operational.
  Phase 14 reconciled the live orders, invoices, collections and ledger without
  initiating another payment.
- Phase 5.2 browser evidence covers the real wallet UI, add-credit modal,
  Romanian RON and international USD review, unchecked legal controls, invoice
  history, refund/dispute history, active/retained charges, history filters,
  searchable Romanian county list, private financial admin, mobile layout,
  two-state light/dark themes and zero browser/CSP/network errors. Twelve
  screenshots are under `screenshots/phase5_2/` and contain synthetic data only.
- Phase 5.3 GPU canary work stopped only one target miner at a time, ran
  8 GiB synthetic CUDA allocations and uninitialized scans, and restored all
  miners with sibling container IDs and 320 W limits preserved. NVIDIA default
  FLR refused the primary GPU, the persistenced-held GPU, and a non-primary GPU
  with sibling mining clients still active. No reset, bus reset, driver unload
  or host reboot occurred. All 20 GPUs remain `qualified_unsanitized`.
- Final Postgres benchmark: 70 unique GPU claims, 30 expected no-capacity
  responses, zero duplicate/over-claimed GPUs, plus 100 concurrent ledger
  events with zero balance-chain mismatches and zero unexpected errors.
- Image security: repository Trivy found 0 HIGH/CRITICAL and 0 secrets. All nine
  customer images were rebuilt, scanned, content-assessed, SBOM-attested,
  signed, distributed and requalified in 57/57 real cases. Each scan has 638
  unfixed `linux-libc-dev` header-only records with 0 blocked findings and 0
  secrets; the package contains only 1,043 header/documentation files and no
  executable, ELF, kernel image, kernel module or symlink. The residual
  assessment is documented in `IMAGE_SECURITY_ASSESSMENT.md` and
  `docs/evidence/phase5_final/`. The pinned Pearl miner image was not modified
  and still has 6 HIGH package records and 0 secrets.

The owner-approved Rig 1 full-rig-idle qualification initially returned
`In use by another client` despite 30.34 seconds without GPU holders. Read-only
diagnostics identified the loaded `nvidia_drm`/`nvidia_modeset` modules as the
B3 cause, distinct from the primary boot-VGA GPU at `0000:65:00.0`. The
owner-approved Stage 1 runtime-unload canary then unloaded only those two
display modules while retaining `nvidia` and `nvidia_uvm`; the exact B3 reset
returned code `0` and `GPU 00000000:B3:00.0 was successfully reset.` The exact
CDI 8 GiB writer and fresh-UID scan passed; a three-round test-harness OOM from
retained tensor views was fixed without repeating the reset. Modules, CDI,
services and four miners were restored; the fleet returned to 20/20 mining at
320 W with zero Xid, and Rigs 2–4 container IDs remained unchanged. The primary
GPU was not reset, persistent headless boot is not yet tested, and all 20 GPUs
remain `qualified_unsanitized`. Evidence:
`docs/evidence/phase5_3/rig1-stage1-summary.json` and
`docs/evidence/phase5_3/rig1-stage1-after-fleet.json`.

These are internal evidence. They do not constitute independent approval,
hardware sanitization, or a complete public security certification.

## Explicit decisions the reviewer must not assume

1. Docker-only runtime is the owner's decision; reviewer may identify
   residual risks that cannot be mitigated within it and require a different
   owner decision before public launch.
2. No GPU sanitization claim is made without measured isolated-canary evidence.
3. PostgreSQL is the deployed production authority in the bounded
   `coresome-postgres` container. It shares the existing VPS failure domain
   with Coresome and `zecelaexamene.ro`; this is isolation and recovery, not HA.
4. No HA claim is made; one VPS, one PostgreSQL instance and one scheduler
   authority remain. Independent replication and failover require a separate
   owner infrastructure decision.
5. Purelymail identities, protected credentials, templates, outbox, IMAP,
   contact/support workflows and operational alert delivery are deployed and
   live-verified. All five senders delivered controlled messages; received
   SPF/DKIM passed and aligned DMARC passes under `p=reject`.
6. Checkout and invoicing are active for approved accounts under the global
   policy. Public registration, unrestricted customer activation and
   sanitization-sensitive workloads remain disabled.
7. Internal tests/penetration attempts do not replace independent review.
8. The production PostgreSQL import, live fleet regression, 70-GPU benchmark,
   encrypted backup/restore drill and rollback dry run completed. The database
   container is capped at 384 MiB RAM and 0.25 vCPU on the shared 1-vCPU VPS;
   Hostinger KVM 2 is the measured fallback upgrade if resource pressure grows.
9. `coresome.eu` is live with trusted HTTPS, isolated Jupyter routing, public
   SSH and verified Purelymail DNS/authentication. Payment, fiscal, MFA and
   HA activation remain owner-controlled gates.
10. All 20 GPUs remain `qualified_unsanitized`; the scheduler gate and evidence
    contract fail closed rather than implying hardware sanitization.
11. Signed quotes, provider creation claims, refund verification, exact
    SmartBill JSON and ambiguity reconciliation were initially validated with
    synthetic providers. Phase 11/13 production activation subsequently
    verified the configured checkout and invoice path. These controls do not
    prove tax registration or e-Factura submission for every jurisdiction.
12. The current readiness authority is `PHASE_15_CLOSED_BETA_READINESS.md`
    with `COMMERCIAL_LAUNCH_CHECKLIST.md`. `COMMERCIAL_LAUNCH_GATES.json` and
    `check_launch_gates.py` are historical Phase 5 release artifacts and must not
    override the current global checkout configuration.

## Reviewer exit criteria

An independent reviewer should return a written finding set with severity,
reproduction, affected trust boundary, remediation and retest evidence. Public
launch requires closure or explicit owner risk acceptance for every High/Critical
finding, including shared-kernel/NVIDIA and sanitization limitations, plus
backup/alerting readiness and, separately before any HA claim, tested
replication/failover. The owner must record the decision;
the coding agent cannot self-approve.
