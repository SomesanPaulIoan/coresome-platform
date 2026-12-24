# Coresome Public Launch Checklist

Status: **PUBLIC WEBSITE RELEASE APPROVED AND DEPLOYED; GENERAL HOSTILE-MULTI-TENANT / COMMERCIAL LAUNCH IS NOT APPROVED**

Date reviewed: 2026-12-20 UTC

Phase 2C.1 publishes the website and approved-customer browser workspace over
trusted HTTPS at the owner's direction. It does not complete the independent
review, hardware-sanitization, production-isolation or operating-company work
required for a general hostile-multi-tenant or real-payment launch.

## Documentation and public boundary gate

- [ ] Public routes and deep links are tested on desktop and mobile in light and dark themes.
- [ ] Pricing and model tables come from authoritative public data rather than duplicated static prices.
- [ ] Search, navigation, anchors, copy controls, code tabs, previous/next links and the custom 404 behave correctly.
- [ ] Sitemap and robots metadata cover the current public inventory.
- [ ] Public source, generated content, rendered pages and production bundles are scanned for retired funding terms, internal phase labels, private addresses, secrets and customer information.
- [ ] Internal architecture, deployment and incident details remain in private repository locations and are not copied into the public portal.
- [ ] Legal, fiscal, security and performance statements match approved evidence and do not imply certification, sanitization, uptime or accounting approval.

See [DOCUMENTATION_CONTRIBUTING.md](DOCUMENTATION_CONTRIBUTING.md) and [DOCUMENTATION_STYLE_GUIDE.md](DOCUMENTATION_STYLE_GUIDE.md).

## Phase 2C / 2C.1 controls verified

- [x] Browser-only deployment is available without a personal SSH key.
- [x] A browser-only placeholder public key has no retained private half.
- [x] Web Terminal is a real PTY in the existing workload container, not a
  command API or VPS shell.
- [x] File Manager is rooted at the encrypted `/workspace` and performs no
  host-filesystem or cross-instance operations.
- [x] JupyterLab runs inside the existing workload on loopback port 8888 with
  container-side authentication.
- [x] Reusable Jupyter tokens are absent from browser URLs, responses and
  application logs.
- [x] Browser tools use a separate gateway service with no scheduler
  authority, Docker socket, host device, admin token or unrestricted network
  proxy.
- [x] Destination endpoint routing comes only from the authoritative
  deployment record; the browser supplies only a deployment/tool selector.
- [x] Each gateway SSH credential is fresh, deployment/tool-scoped,
  source-IP-restricted and time-bounded.
- [x] The workload's exact unique Ed25519 host key is verified with
  `StrictHostKeyChecking=yes`.
- [x] One-time grants are in URL fragments, consumed once and bound to the
  exact browser Origin.
- [x] Cookies are HttpOnly, Secure and SameSite=Strict; mutating file requests
  use a bound CSRF pair.
- [x] WebSocket frames, concurrent requests, uploads and terminal buffers are
  bounded.
- [x] Terminal content is not recorded.
- [x] Stop, Restart, Terminate, logout and account suspension revoke active
  browser sessions.
- [x] The hardened workload runtime, exact GPU UUID allocation, storage quota,
  pricing and mining lifecycle remain in force.
- [x] The per-GPU mining container architecture remains intact.
- [x] RTX 5080 same-NUMA restrictions remain enforced on Rigs 3 and 4.

### Public website release

- [x] Public website and approved-customer dashboard are reachable at
  `https://coresome.eu`.
- [x] Homepage, GPU marketplace, published commercial pricing, documentation,
  registration and login are publicly reachable.
- [x] No Tailscale, VPN, client software, IP allowlist or extra access gate is
  required for the public website or approved browser workspace.
- [x] Registration remains invitation-only; deployment and instance access
  require explicit administrator approval.
- [x] Web Terminal and File Manager operate through the public IPv4 origin.
- [x] JupyterLab has a genuinely separate public origin,
  `https://jupyter.coresome.eu`, rather than only a different port on
  the dashboard IP.
- [x] Dashboard and Jupyter cookies/origins were verified as isolated.
- [x] Public certificate identities are Let's Encrypt IP/hostname
  certificates, automatically managed by Caddy with short-lived renewal.
- [x] A five-minute monitor checks both certificates, Coresome health,
  `zecelaexamene.ro`, and IPv4/IPv6 Jupyter reachability.
- [x] Caddy was modified only by an additive marker block, validated, backed
  up, gracefully reloaded and checked without restarting its container.
- [x] Public `admin`, commercial internal and Caddy administrative paths are
  denied; only TCP 8443 and 9445 were added.
- [x] Existing private Tailscale infrastructure routes were preserved for
  rollback and administration.
- [x] Real payments, public registration and hostile public workloads remain
  disabled.

Evidence is recorded in
[`PHASE_2C_1_REPORT.md`](PHASE_2C_1_REPORT.md),
[`PHASE_2C_REPORT.md`](PHASE_2C_REPORT.md) and the sanitized summaries under
`docs/evidence/`.

## Unresolved public-launch blockers

### Isolation and hardware trust boundary

- [ ] Independent security review of the shared Linux kernel, NVIDIA driver
  and rootful Docker trust boundary is complete.
- [ ] The owner has accepted the residual risk for each public workload
  sensitivity tier, or a stronger runtime has replaced native Docker.
- [ ] A supported per-GPU reset and hardware sanitization procedure is
  qualified on an isolated canary without affecting mining or adjacent IOMMU
  peers.
- [ ] The owner-selected Docker-only runtime has an independent review and
  measured evidence for exact GPU UUID, capability, namespace, filesystem and
  management-network denial; no VM migration is assumed under the Phase 4
  decision.
- [ ] Shared-IOMMU and PCIe reset dependencies are represented in placement
  and sanitization policy.

Current status: native Docker remains trusted-internal only. The owner chose
Docker as the exclusive runtime; independent risk acceptance remains required.
nvproxy/gVisor is not approved. Memory-marker scans are not sanitization
evidence.

### Browser ingress and data plane

- [ ] An independent reviewer has examined the Phase 2C gateway, bridge
  helpers, cookie/origin model, WebSocket forwarding, file descriptor
  operations and Jupyter identity integration.
- [ ] Public ingress uses a reviewed WAF/rate-limit/DDoS and abuse-response
  layer outside the single control-plane VPS.
- [ ] Bulk customer transfers bypass the one-vCPU control-plane VPS or have
  measured capacity and isolation sufficient for the advertised service.
- [ ] Public service quotas, connection budgets, bandwidth accounting and
  denial-of-service recovery have been load-tested.
- [ ] Customer application endpoints, if added, use the same per-instance
  authorization and cannot select an arbitrary upstream destination.

Current status: the owner-authorized public website/workspace is active on the
VPS. The VPS is still in the customer file-transfer data path and is not
approved as the public commercial bulk-data bottleneck. Independent gateway
review and public WAF/DDoS capacity remain open.

### Supply chain and registry

- [ ] Registry publish and pull identities are separated with least privilege.
- [ ] Signing-key rotation, storage in HSM/KMS and break-glass recovery are
  qualified.
- [ ] Registry network ACLs and continuous digest rescanning are approved.
- [ ] Agent and image release signing, staged rollout, revocation and rollback
  are independently reviewed.
- [ ] All publicly advertised templates use immutable signed digests, signed
  SBOM attestations and approved vulnerability policy.

Current status: the private registry has authenticated access and immutable
signed digests, but shared operational identity and signing-key/HSM separation
remain open.

### Network, abuse and egress

- [ ] Customer Internet egress has a production proxy/policy suitable for
  public abuse prevention.
- [ ] Automated abuse signals have an owner, review workflow and enforcement
  procedure that does not release customer resources silently.
- [ ] Aggregate bandwidth fairness is enforced outside individual containers.
- [ ] Public ingress and outbound traffic are monitored centrally for scanning,
  proxy abuse, malware and coordinated saturation.

Current status: TCP/UDP 80/443 egress, private-network denial and per-instance
rate limits are present, but they are not a complete public abuse-prevention
product.

### Monitoring, paging and recovery

- [ ] Central production monitoring covers control plane, gateway, agents,
  GPU Xid/row-remap/PCIe/temperature/power, NVMe/SMART, disk pressure and
  security-policy drift.
- [x] Rig 2 runs outside the VPS failure domain and checks controller mTLS,
  public Coresome HTML/API, public SSH protocol/host key, zecelaexamene.ro,
  backup age/checksum and TLS validity every minute.
- [x] Coresome-branded email alert engine, 35 alert categories, deduplication,
  grouping, minimum duration, reminders, bounded retries, recovery messages,
  maintenance suppression, local QR-code MFA enrollment and private
  administration controls are implemented and mock-SMTP tested.
- [x] Five official `coresome.eu` mailboxes use separate Purelymail
  credentials in protected files; all five SMTP logins and both IMAP logins
  are verified. MX, SPF, DKIM, DMARC and Autoconfig records are published and
  independently resolved.
- [x] Purelymail domain signing is active. All five identities delivered
  controlled messages; external SPF and DKIM checks passed and aligned DMARC
  evaluation passes under `p=reject`.
- [ ] A second external monitoring failure domain is added so loss of Rig 2
  is independently detected; Rig 2 remains a single external watcher.
- [ ] A named on-call owner, escalation policy and coverage schedule are
  recorded for production incidents.
- [x] A second off-Rig-2 encrypted copy exists on Rig 4 and matches the Rig 2
  checksum without holding the decryption key; restore drills pass.
- [x] The SQLite scheduler and commercial databases have been migrated to the
  bounded PostgreSQL 17 service with transaction constraints preserved. This
  is a single-VPS deployment, not an HA design.
- [x] Administrator TOTP MFA, hashed one-time recovery codes, replay
  protection, audited break-glass reset, local QR-code enrollment and
  one-time recovery-code display are implemented in the private
  Security & Alerts interface and tested.
- [ ] The owner completes MFA enrollment and stores recovery codes securely;
  the coding agent does not enroll MFA on the owner's behalf.
- [x] Audited host drain/maintenance and GPU quarantine/requalification
  controls exist with exact-ID confirmation and no interruption of running
  workloads.
- [x] A 70-GPU synthetic scheduler/API load run passed allocation invariants;
  SQLite write latency remains a scale limitation.
- [ ] Public recovery objectives, capacity headroom and incident runbooks are
  approved.

Current status: all-service encrypted snapshots, isolated restore drill, key
escrow, Rig 4 ciphertext replica, external Rig 2 checks and deduplicated
recovery alert routing are implemented. No external paging destination/on-call
owner is configured, and the service remains PostgreSQL/HA single-authority.

### Commercial and legal

- [ ] Real payments, invoices, taxes, refunds and accounting reconciliation
  are implemented and independently reviewed.
- [ ] Public registration, email delivery, identity verification and abuse
  controls are approved.
- [ ] Terms, privacy, data-retention and deletion policies reflect public
  operation and have legal review.
- [ ] Browser-tool transfers, logs and support access fit the approved
  retention/DPA policy.

Current status: registration remains invitation-gated and approval-gated;
balances, top-ups and usage charges are simulated; no real payment is enabled.

## GPU topology gate

The controlled Phase 2C investigation measured:

- AMD EPYC 7402, four NUMA nodes; Rigs 3 and 4 expose NUMA 2 on CPUs
  `12-17,36-41`;
- the RTX 5080 GPUs selected for same-NUMA work are `PHB` and report
  `peer_access=false` and `topo -p2p=CNS`;
- NCCL used shared memory on the qualified same-NUMA tests;
- forcing `NCCL_SHM_DISABLE=1` fell back to loopback `NET/Socket` with much
  lower all-reduce throughput;
- CPU affinity to NUMA 2 did not materially change same-NUMA performance.

The prior cross-NUMA RTX 5080 NCCL failure was not reproduced, because
Phase 2C did not allocate cross-NUMA workloads. `require_same_numa=1` remains
mandatory for PyTorch, JupyterLab and vLLM on Rigs 3 and 4. Four- and
five-GPU RTX 5080 allocations remain disabled until a separate approved
hardware/driver qualification proves them.

## Deployment and release gate

- [x] Every production change targets an immutable release directory.
- [x] Pre-deployment snapshots exist for affected SQLite databases.
- [x] The previous release and rollback commands are recorded.
- [x] Health, fleet, mining, reservation and unrelated-container checks pass
  before and after deployment.
- [x] `zecelaexamene.ro` remains HTTP 200 and `zle-prod` container identities
  remain unchanged.
- [x] Full backend tests, strict TypeScript build and production frontend build
  pass.
- [x] Live browser checks use separate approved accounts and terminate every
  test deployment.
- [x] Final state is 4/4 hosts online, 20/20 GPUs mining, zero active
  instances and zero GPU claims.

## Approval record

| Decision | Owner | Date | Scope / conditions |
|---|---|---|---|
| Public Coresome website + approved browser workspace | **authorized and deployed** | 2026-12-18 | Public HTTPS; invitation-only/approved accounts; no real payments or hostile workloads |
| Public Coresome Compute hostile-multi-tenant / commercial launch | **not approved** | — | All unresolved blockers above required |
| Public Coresome Secure launch | **not approved** | — | Requires stronger isolation and sanitization qualification |
