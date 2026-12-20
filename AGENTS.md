# Coresome Platform Engineering Rules

## Scope and non-negotiables

- Treat all four GPU rigs as production infrastructure. Preserve SSH, Tailscale,
  console recovery, host networking, NVIDIA drivers, and working PCIe/BIOS
  tuning unless a change is explicitly required by the task.
- Never publish secrets in Git, logs, reports, screenshots, or commit history.
  This includes private SSH keys, database credentials, wallet private keys,
  passwords, API tokens, Tailscale node state, and decrypted backups.
- Do not expose Docker, PostgreSQL, mining, or administrative APIs on an
  unauthenticated interface.
- Never persist a CDI specification that maps UUIDs to `/dev/nvidiaN` across a
  reboot. Generate `/var/run/cdi/nvidia.yaml` before Docker starts on every
  boot and verify requested UUIDs against the UUIDs visible inside containers.
- Never delete unknown data. Before deleting a path, establish its owner and
  purpose, back up anything required, and use an exact path rather than a broad
  recursive target.
- Reboot rigs one at a time. Before a reboot, verify SSH and Tailscale are
  enabled and confirm the host can be reached again over Tailscale.

## GPU and container architecture

- Identify each GPU by its stable NVIDIA UUID. PCI bus addresses are aliases,
  not durable identifiers.
- Every GPU must be bound to the host NVIDIA driver. VFIO and guest passthrough
  are not part of the Coresome baseline.
- Run at most one Pearl miner process per GPU and keep that GPU in an isolated
  container. Do not pass `all` GPUs to a shared miner container.
- Preserve the Phase 0 architecture permanently: exactly one independent mining
  container per physical GPU. Never consolidate multiple GPUs into one mining
  container or replace the validated mining units with an orchestrator-owned
  mining implementation.
- A customer request for N GPUs must atomically reserve exactly N qualified GPU
  UUIDs, disable automatic mining restart only for those UUIDs, and stop only
  their individual mining containers. A customer compute instance may receive
  those N GPU UUIDs in one container, but it must never receive any other GPU.
- Reserve GPU UUIDs, CPU, RAM, storage, and one SSH port in one authoritative
  database transaction. GPU claims, allocation ports, and active instance
  resources must be protected by unique constraints as well as scheduler
  checks. Never rely on UI availability.
- A RESERVED allocation may expire before provisioning only when the agent has
  never claimed its preparation command. Once agent interaction is possible,
  keep the resource fenced and require an acknowledged, idempotent cleanup;
  never release uncertain resources merely because a timeout or heartbeat
  expires.
- Reserve CPU, RAM, and storage proportionally to the requested GPU count.
  Account for existing reservations, actual host pressure, infrastructure
  margins, and capacity needed by remaining qualified GPUs.
- Normal instance provisioning and termination must never restart the Docker
  daemon, NVIDIA driver, unrelated containers, or the physical host. Every
  unallocated GPU must retain its mining container ID, miner process, mining
  session, and power setting without interruption.
- After instance termination, clean only that instance and restart mining
  independently on each released GPU UUID.
- Runtime-mask each claimed GPU's `coresome-miner@<UUID>` unit and verify that
  no mining container exists. An explicit mining start attempt must fail while
  the GPU remains reserved or rented. Unmask only when reconciling release.
- Persist mining enable/disable intent per GPU. A manually stopped or reserved
  GPU must remain stopped after reboot until an operator explicitly enables it.
- Pin validated miner images by digest or immutable tag. Do not silently upgrade
  drivers, kernels, CUDA, NVIDIA Container Toolkit, or the miner during routine
  maintenance.
- Keep the validated per-GPU power limits and inspect temperature, power, PCIe
  link state, VRAM, hashrate, and accepted shares before and after changes.
- Native Linux Docker workloads must not be disqualified from commercial
  qualification solely because GPUs share an IOMMU group or a bifurcated
  physical PCIe slot. Record NUMA, PCIe ancestry, negotiated link state, and
  IOMMU group as scheduler/security topology; preserve IOMMU grouping for any
  future VM-based isolation decision.
- Automated and live validation must explicitly prove that a four-GPU
  allocation on Rig 2 leaves its fifth mining container uninterrupted and that
  concurrent independent customers can run on the same physical host while all
  remaining unallocated GPU containers keep their original IDs.

## Local storage architecture

- Phase 1 compute instances use only local NVMe/SSD storage on the same host as
  their GPUs. Do not depend on centralized NAS, cross-host volumes, or future
  object storage for instance lifecycle correctness.
- Use bytes as the authoritative internal storage unit. Reserve GPU count, CPU,
  RAM, and storage together in one database transaction; never overcommit
  physical capacity.
- Apply a configurable fair-share policy proportionally to requested GPU count.
  A single-GPU request must not consume storage, CPU, or RAM needed to preserve
  allocatable capacity for the remaining qualified GPUs.
- Enforce storage at the storage-backend/filesystem level per instance. The
  writable container root is read-only; writable customer storage must have a
  hard quota and be removed on permanent termination, while a temporary
  container restart must preserve its files.
- Generate local LUKS2 keys as 64 ASCII hexadecimal bytes and pass an explicit
  64-byte key-file length to both format and open. Do not rely on cryptsetup's
  implicit binary key-file handling.
- Format instance LUKS2 volumes with the explicit PBKDF2 KDF. The default
  Argon2id path intermittently produced an unusable header when formatting
  multi-GiB preallocated images on Rig 1; PBKDF2 passed repeated large-volume
  trials and remains a supported LUKS2 KDF.
- Keep host system files, Docker infrastructure, mining containers, and other
  customers isolated from disk exhaustion. Report physical capacity, actual
  availability, infrastructure/Docker usage, reservations, actual customer
  consumption, unused reservations, and uncommitted commercial capacity.
- Keep local encrypted storage behind a small storage-backend interface so
  future network or object storage can be added without rewriting GPU
  scheduling and instance lifecycle state.

## Change management

- Put reusable automation in `scripts/` and non-secret configuration templates
  in version-controlled files. Keep real credentials and secrets outside Git.
- Make one focused, validated change at a time. Commit atomically only after
  verification succeeds, then push to `origin`.
- Record operational evidence and remaining risks in `docs/`. Report measured
  values; do not infer successful state from a unit merely being enabled.
- Prefer reversible changes. If a step risks SSH loss, unrecoverable data, or
  essential configuration, stop that step, document it, and continue with safe
  work.

## Phase 2A production control-plane invariants

- The Hostinger VPS hosts the production site `zecelaexamene.ro`. Its Docker
  project `zle-prod`, database, files, environment, Caddy configuration,
  certificates, volumes, and service units are outside Coresome's blast
  radius. Never restart, reconfigure, prune, upgrade, or delete them while
  working on Coresome.
- Never run global Docker prune, restart the VPS Docker daemon, replace global
  firewall tables, modify unrelated DNS/TLS, or reboot/upgrade the VPS without
  a separately reviewed maintenance plan.
- Exactly one authority may run the scheduler. Cut over by stopping the old
  controller, taking a consistent SQLite snapshot after the stop, starting the
  new controller, and then moving agents sequentially. Two controllers must
  never accept scheduling writes for the same fleet.
- Phase 2A keeps SQLite WAL as the single-authority database because the VPS
  has one vCPU and one active controller. PostgreSQL migration is mandatory
  before commercial billing or a second concurrent controller is introduced.
  Preserve claims, ports, fences, idempotency, and transaction atomicity
  during that migration.
- The VPS Tailscale daemon runs in userspace mode. Services bound to
  `127.0.0.1` can be reached by tailnet peers on the same TCP port. Bind
  Coresome listeners to `127.0.0.2` and expose only the mTLS agent port through
  Tailscale Serve (`100.119.169.43:9443` to `127.0.0.2:29443`). Never expose
  the admin API or database to tailnet peers.
- Do not configure Coresome DNS, public TLS, or a public listener until the
  `coresome.eu` domain, DNS records, and deployment plan are verified. Render URLs, ports,
  and future domains from environment variables; changing those values must
  not require an architectural rewrite.
- Every authenticated agent POST carries a fresh 128-bit nonce and UTC
  timestamp. Enforce the time window and single-use nonce in SQLite. Preserve
  an old certificate only for the bounded rotation overlap, and revoke both
  current and overlap credentials on compromise.
- Maintain the independent `CORESOME-EGRESS` forward chain and
  `CORESOME-HOST-INPUT` host chain. Customer containers may use Internet DNS,
  HTTP, and HTTPS, but must not reach loopback, RFC1918, Tailscale/CGNAT,
  link-local metadata, multicast, host services, or another instance.
  Established responses are allowed; new container-to-host traffic is
  dropped.
- Never enable nvproxy/gVisor for customer GPUs based on functional CUDA
  tests alone. The Phase 2A RTX 4080 SUPER canary exposed all four host GPUs
  despite an exact `--gpus device=<UUID>` request. Exact UUID isolation,
  CUDA/PyTorch, NCCL, vLLM, shared-PCIe workloads, and mining transitions must
  all pass before this runtime can be selected. Until then it is a public
  launch blocker and native Docker remains trusted-internal-only.
- Backup encryption keys and decrypted artifacts never enter Git or the VPS.
  The offsite backup host must keep an encrypted current snapshot, verify
  SQLite integrity, and live-start the restored controller before reporting
  success. A failed backup must never overwrite the last known-good snapshot.
- Preserve these future external SSH/ingress ranges:
  - Rig 1: `50000-50999`;
  - Rig 2: `51000-51999`;
  - Rig 3: `52000-52999`;
  - Rig 4: `50000-50999` on its separate public network/IP.
  Phase 2A keeps customer ingress unadvertised; do not confuse these reserved
  external ranges with the internal Phase 1 allocation port counter.

## Phase 2A.1 native-container security invariants

- Customer GPU injection uses explicit native CDI device names:
  `--device nvidia.com/gpu=<UUID>`. Do not reintroduce `--gpus=all`, a shared
  GPU selector, or a wrapper runtime for customer containers.
- Resolve every requested image to its local `sha256:` image ID after cache or
  pull validation, and run that ID. Keep `--pull=never`. A tag may select a
  preloaded image, but a mutable tag must not be the runtime identity.
- Maintain `CONTAINER_SECURITY_PROFILE = "v3"` and reject drift in runtime,
  image ID, privileges, read-only root, namespaces, capabilities, seccomp,
  AppArmor, no-new-privileges, mounts, CPU/RAM/swap/PIDs, OOM priority, tmpfs,
  network, pinned SSH audit shim, forced session wrapper, and forwarding
  denials before an instance is declared ready or started.
- Native customer containers keep only:
  `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `KILL`, `SETGID`, `SETUID`,
  `SYS_CHROOT`, and `NET_BIND_SERVICE`. Never grant `CAP_SYS_ADMIN`,
  `CAP_MKNOD`, `CAP_SYS_PTRACE`, `CAP_NET_ADMIN`, `CAP_NET_RAW`, or another
  host-control capability outside an explicitly isolated security audit.
- Explicitly select Docker's built-in seccomp profile and `docker-default`
  AppArmor profile with `no-new-privileges`. Do not replace them with
  `unconfined` or a weaker ad-hoc profile. In-container root is not host root,
  but rootful Docker still shares the host kernel and NVIDIA driver TCB.
- Keep `/root`, base image, `/run/coresome`, and `/etc` read-only. Framework
  fallback caches may use only bounded tmpfs mounts; durable/model caches go
  in encrypted `/workspace`. Exec permission on a cache tmpfs is permitted
  only because Triton must map compiled objects and `/workspace` already
  permits customer code execution.
- Rootless Docker is not the accepted fleet baseline. It passed exact CDI GPU
  selection in the isolated test but exposed `rootlesskit (unconfined)` and
  lacked block-I/O controls. Any future rootless customer daemon must be
  separate from mining and demonstrate equivalent LSM, device, I/O, network,
  update, and recovery controls.
- gVisor/nvproxy failure matches the over-exposure behavior in gVisor issue
  #13621: CDI scoping with `NVIDIA_VISIBLE_DEVICES=void` was ignored and all
  host GPUs became visible. Never enable nvproxy for a customer workload
  unless actual CUDA, device-node, ioctl, and unallocated-device denial tests
  prove exact isolation on the pinned runtime and NVIDIA driver.
- An empirical uninitialized-allocation scan is not GPU sanitization. NVIDIA
  requires a supported reset/sanitization procedure before reassignment.
  Never reset a GPU while an adjacent device in a shared PCIe/IOMMU group is
  mining. Until reset is safely qualified, prohibit workloads requiring
  verified hardware erase and state the limitation in product policy.
- Native Docker hardening does not remove the public multi-tenant launch
  blocker. Any commercial tier that accepts the shared-kernel/NVIDIA/rootful
  daemon trust boundary requires a documented risk assessment, independent
  security review, and explicit owner approval.
- Do not automatically upgrade kernels, Docker, NVIDIA drivers, or the
  Container Toolkit. Monitor security advisories, qualify on a canary rig,
  preserve CDI UUID behavior, and use a reviewed mining maintenance window.

## Phase 2A.2 final security qualification rules

- Never run `nvidia-smi --gpu-reset`, a bus reset, sysfs PCI reset, or NVIDIA
  driver unload on a production mining rig. Reset experiments belong only on
  explicitly isolated canary hardware after mapping PCIe functions, IOMMU
  groups, upstream ports, and adjacent processes.
- PCIe `FLReset+` or Linux `reset_method=flr` is capability evidence, not a
  safety guarantee. Shared IOMMU groups and bus-reset dependencies remain
  security-domain constraints. Do not claim safe individual reset without
  measured canary results.
- Never treat a memory-marker recovery scan as hardware sanitization.
  Sanitization-sensitive workloads stay prohibited until NVIDIA-supported
  reset/sanitization is implemented and independently evaluated.
- The private registry may bind only Tailscale or loopback and must require
  TLS plus authentication. Deletion remains disabled. Public registry
  exposure is forbidden.
- Presign and scan images before publication. HIGH/CRITICAL findings block
  publication. Sign the registry manifest digest, not a mutable tag, and
  attest the SPDX SBOM. Never place Cosign private keys, Docker credentials,
  registry passwords, or TLS private keys in Git.
- Keep `--pull=never`, resolve the local image to SHA-256, and use
  `image_signature_required` with signed digest + SBOM verification for the
  commercial image catalog. Signature mode must not be enabled globally until
  all approved images are published, scanned, and signed.
- Keep customer Internet egress at TCP/UDP 80/443 only through Docker DNS.
  Direct public DNS is blocked. Per-instance nftables tables are mandatory
  for network rate enforcement and must be removed after stop/termination.
- Abuse detection creates audited warning events but never releases GPU,
  storage, CPU, RAM, or port ownership. Threshold changes require measured
  tests and restoration of production values.
- Backup-key escrow private keys stay on their separate escrow rigs. Never
  copy them back to Rig 2 or Git. Key escrow does not replace the requirement
  for a second off-site encrypted copy of backup data.
- External alerting must run outside the VPS. Webhook URLs/tokens remain
  root-only. A missing external destination must never be represented as
  completed paging/on-call alerting.
- Patch management follows `docs/PATCH_MANAGEMENT.md`. Never use an
  unattended production kernel/driver upgrade or weaken container security to
  make an image compatible.
- Do not enable Coresome Compute or Coresome Secure publicly. Independent
  review, owner risk acceptance, sanitization evidence, supply-chain ACLs,
  egress abuse controls, and hardware-canary VM qualification remain gates.

## Phase 2B commercial application invariants

- The commercial application is a separate service and SQLite database under
  its own `coresome-commercial` user, systemd sandbox, directories, token, and
  loopback listener. It must never use the administrative bearer token or
  expose the control-plane admin API to a browser.
- The control-plane commercial token is deliberately narrower than the admin
  token. It may read the scheduler overview and manage compute lifecycle
  endpoints, but must never enroll hosts, change agent configuration, request
  agent updates, revoke certificates, or expose enrollment APIs.
- Customer identity, roles, approvals, sessions, SSH public keys, simulated
  credit, pricing snapshots, and application audit events belong to the
  commercial database. Infrastructure ownership and usage remain authoritative
  in the existing control-plane database. Do not create a second scheduler.
- Customer requests never supply trusted prices, owner IDs, host IDs, GPU
  UUIDs, resource availability, or account status. The backend derives all of
  them from authenticated identity, the pricing database, and a fresh
  scheduler snapshot before the scheduler transaction revalidates them.
- Every customer instance, metric, log, action, and billing record must be
  authorized against the authenticated account. Cross-account resources return
  not-found rather than revealing that they exist.
- Public registration and unrestricted onboarding remain disabled. An
  invitation may create only a `PENDING` account; real infrastructure access
  requires explicit approval and a verified email/operator identity.
- Keep session cookies HttpOnly, SameSite=Strict, and transport-protected.
  Mutating authenticated requests require the bound CSRF cookie/header pair.
  Store only hashes of session, invitation, reset, and verification tokens.
- The commercial listener must bind an explicit loopback address and be
  published only through the existing private Tailscale node. Never expose
  Coresome web, agent, admin, registry, Docker, database, or mining listeners
  on a public interface before launch approval.
- Do not describe simulated balances, top-ups, usage charges, or transactions
  as real money. Production payments, invoices, taxes, and reconciliation
  remain Phase 2C and require PostgreSQL migration before commercial billing.
- Do not enable a template merely because a UI toggle exists. Deployment
  catalog entries require measured infrastructure/image compatibility. The
  current `internal-qualified` templates are trusted-internal only and do not
  satisfy the commercial registry digest/signature/SBOM/vulnerability gate.
- Normal customer deployment, restart, or termination must continue to stop
  and restore only the selected GPU UUIDs. Verify unrelated mining container
  IDs and GPU power settings remain unchanged.
- After live validation, terminate every test allocation and verify zero active
  instances, zero GPU claims, 20/20 mining, and unchanged unrelated mining
  container IDs before reporting completion.

## Phase 2B.1 SSH and pricing invariants

- Never mark a customer instance `READY` from a successful TCP connection
  alone. The host agent must authenticate with a temporary probe key, allocate
  a PTY, execute a bounded marker command through the real session path, and
  restore the exact customer `authorized_keys` before the scheduler opens
  billable usage.
- Ubuntu OpenSSH is compiled with Linux audit support. With `CAP_AUDIT_WRITE`
  removed, `audit_session_open()` is fatal even though key authentication and
  PTY allocation succeeded. Do not broadly add `CAP_AUDIT_WRITE` or other host
  capabilities to customer containers.
- SSH runtime profile `v3` uses a checksum-pinned compatibility shim that makes
  only `audit_open()` return `EPROTONOSUPPORT`, which OpenSSH treats as a
  kernel without audit support. The original eight-capability allowlist,
  seccomp, AppArmor, no-new-privileges, namespaces, mounts, and resource limits
  remain unchanged.
- Reserve customer loader variables (`LD_PRELOAD`, `LD_LIBRARY_PATH`,
  `LD_AUDIT`) and `CORESOME_SSH_*`. The trusted entrypoint selects the pinned
  shim; the forced session wrapper removes it before executing customer
  commands, shells, or SFTP.
- Customer SSH forwarding is intentionally disabled. Keep
  `DisableForwarding=yes` and the explicit TCP, stream-local, agent, X11, and
  tunnel denials. Do not enable forwarding without a reviewed tenant network
  policy.
- A pre-v3 running container cannot acquire the new runtime automatically.
  Its runtime files may be upgraded only through an explicit start/restart that
  preserves the container, encrypted workspace, exact GPU claims, CPU/RAM/
  storage, and SSH port. Never terminate the instance to apply the SSH fix.
- Every rented GPU includes the configurable standard package of up to 8 vCPU,
  RAM equal to nominal GPU VRAM, and 20 GiB local encrypted SSD by default.
  Phase 3C full-host capacity may use a transparent capacity-balanced CPU/RAM
  package between the configured safe minimum (2 vCPU and 8 GiB RAM per GPU)
  and the standard package. GPU-first customers may choose CPU and RAM within
  the authoritative host range; model-first deployments use recommended
  values. CPU and RAM remain included in the GPU price.
- Do not add independent CPU/RAM pricing or let the browser bypass the
  scheduler. Quote, deploy and start must validate the exact resources in the
  commercial backend and authoritative scheduler transaction.
- Additional local SSD is billed per GiB per documented 720-hour (30-day)
  month and stays reserved/billable across stop/start until termination.
  Phase 3C `storage_only` Stop releases GPU, CPU, RAM and compute ports after
  confirmed shutdown, stops GPU rental, and bills the entire reserved SSD at
  the storage-only rate. Grandfathered engine-v3 snapshots retain their old
  stop terms. Provisioning before `READY` is not charged.
- Host qualification must reserve enough CPU, RAM, local SSD and infrastructure
  margin for every commercially advertised GPU to receive the configured safe
  minimum package. Keep standard-package and capacity-balanced counts
  separate so all physically supported GPUs can be offered without
  overcommitting memory or silently reducing an existing resource guarantee.
- Pricing quotes, deployment snapshots, instance detail, and simulated billing
  must use one authoritative backend pricing engine. Do not duplicate pricing
  formulas in frontend components. A pricing or standard-policy version change
  between quote and deploy must return the updated quote and require explicit
  confirmation.
- Store a versioned immutable pricing and standard-package snapshot on every
  new rental. Pricing-policy changes apply only to new quotes and deployments;
  existing rentals retain their original snapshot and stop/start terms.

## Phase 2B.2 customer experience and template invariants

- Template compatibility is exact-scope: physical host, GPU family, GPU
  count, topology, driver range, CUDA/template version, image identity and
  current CPU/RAM/storage capacity. Never project a GPU-model match from one
  host onto another host as deployability. The catalog, quote, deploy
  transaction, scheduler and host agent must enforce the same accepted
  qualification contract.
- Store the accepted template version, image digest when available, and
  qualification snapshot on every new deployment. If the template or
  qualification changes between quote and submission, return a conflict and
  require the customer to review the current selection.
- Display unavailable templates with an actionable reason or omit them. Never
  let the wizard select an entry that the authoritative quote/configuration
  endpoint will reject. Revalidate offer and GPU-count changes and do not
  reuse stale catalog, constraint or quote responses.
- Developer images must provide working `python`, `python3`, `pip` and `pip3`,
  a functional `python3 -m venv`, and the pinned developer toolchain. Support
  optional environments with `--system-site-packages` under `/workspace` so
  customers do not duplicate preinstalled CUDA/PyTorch libraries.
- Keep durable customer files and caches under quota-controlled
  `/workspace`. Keep `/root`, `/etc`, base-image files and the container root
  read-only. Do not add capabilities or writable host mounts to make package
  installation work.
- Optional acceleration packages such as bitsandbytes, FlashAttention, xFormers,
  DeepSpeed and custom Triton extensions require separate measured
  architecture-specific qualification. Do not include them in the main
  template or claim support from import-only tests.
- Jupyter and model-serving applications must bind to a private/loopback
  interface with authentication unless an explicitly reviewed customer ingress
  exists. Browser ingress remains disabled under the current SSH forwarding
  policy.
- Generate one ED25519 SSH host key per deployment, retain it across
  stop/start/restart, never share it between deployments, expose its SHA-256
  fingerprint only to the owning account, and destroy it during permanent
  termination. Never recommend disabling host-key checking or blindly
  rewriting known hosts.
- Do not present host-driver `utilization.gpu` as live load when independent
  evidence is internally inconsistent. Preserve the raw reading as a
  diagnostic, mark the customer value unavailable/unreliable, and never
  replace it with a fabricated zero. Normalize container CPU percentage to the
  deployment's vCPU entitlement and show limits and sample timestamps.
- Cache model data only through the reviewed shared-cache design: public
  explicitly redistributable models, immutable revisions, exact manifests,
  read-only mounts, explicit disk budgets and no credentials/private customer
  models. A cache may never consume storage reserved for customer packages.
- Never use a blanket `--ignore-unfixed`, path exclusion, or global severity
  suppression for image publication. A remaining HIGH/CRITICAL advisory may
  be classified not affected only through the checked-in image assessment
  policy, which requires the package to be a known header-only development
  package and proves from the final image that it contains no ELF/executable,
  kernel image, kernel module, symlink, or file outside include/documentation
  paths. Every fixable finding and every finding in any other package remains
  a publication blocker, and the raw scan plus assessment stay alongside the
  signed image artifacts.
- Keep the signed registry manifest digest separate from each host's resolved
  Docker `.Id`: containerd reports the manifest/index digest while classic
  overlay2 reports the config digest. Qualification rules record the expected
  local ID per host; scheduler and agent must verify both identities.
- Keep `require_same_numa=1` for PyTorch, JupyterLab and vLLM on Rigs 3 and 4.
  Cross-NUMA RTX 5080 NCCL failed in NVIDIA RM/libcuda on both the Phase 2B.2
  and legacy Phase 1 images. Never remove this rule or widen the advertised
  count without a new measured hardware/driver qualification.
- Do not allow Transformers to fetch unreviewed hub kernel packages at runtime.
  Customer containers set `USE_HUB_KERNELS=NO`, and customer environment
  variables cannot override it.
- The commercial catalog must reference immutable signed registry digests for
  Ubuntu + CUDA, PyTorch + CUDA, JupyterLab and vLLM. Keep Phase 1 images
  cached for rollback, but do not reactivate their catalog qualification rows.

## Phase 2C browser workspace invariants

- Browser workspace tools are available only to explicitly approved accounts
  through the private tailnet. Do not add public DNS, Funnel, a public gateway
  listener, public registration, real payments or direct Jupyter ingress until
  the public-launch blockers are independently reviewed and explicitly closed.
- Run the browser access gateway as a separate sandboxed service/release with
  its own user, database and narrow service credentials. It must never receive
  the administrative token, Docker socket, host filesystem, host devices,
  mining credentials or unrestricted access to scheduler/control-plane APIs.
- Never accept a destination IP, hostname, port, container ID, remote command
  or arbitrary upstream URL from a browser as routing authority. Resolve only
  the authoritative deployment record and an allowlisted tool or future
  application capability.
- Keep one-time connect codes in URL fragments and consume them exactly once.
  Use HttpOnly Secure SameSite=Strict deployment/tool-scoped cookies, exact
  Origin checks, CSRF validation for mutations and bounded WebSocket/HTTP
  quotas. A reusable credential must not appear in a URL or access log.
- Every gateway SSH credential must be freshly generated, deployment/tool and
  source-IP constrained, and expires quickly. Never use a universal private
  key or a host administrative key. Verify the deployment's unique SSH host
  key with StrictHostKeyChecking=yes before every connection type.
- Keep the existing hardened OpenSSH profile and DisableForwarding policy.
  Files and Jupyter use fixed server-owned forced commands; terminal sessions
  may allocate a PTY only through the normal workload login. Do not turn the
  gateway into a generic SSH proxy or remote-command API.
- Do not record terminal input/output, pasted content, Jupyter traffic or
  customer file data. Audit connection/authorization metadata without secrets.
- Keep File Manager rooted at the encrypted per-instance `/workspace`. Use
  fd-relative, no-follow operations; reject traversal, symlinks and the
  reserved `.coresome-transfers` path; never mount customer workspaces on the
  VPS or stage unrestricted customer files on it. Temporary and completed
  files must consume the same quota and must be destroyed on termination.
- Stream large transfers with bounded memory and bounded chunks. Do not buffer
  whole files in VPS memory. Do not make the one-vCPU control-plane VPS the
  permanent public bulk-data bottleneck: public scale requires a reviewed
  separated data gateway or authenticated per-rig ingress that preserves
  short-lived authorization.
- Run Jupyter only inside the workload container on loopback with
  authentication enabled. The per-instance Jupyter secret stays inside the
  container and is injected only by the fixed bridge; it must never be exposed
  to browser JavaScript, URLs, logs or screenshots. Block token query values
  and unsafe cookies/redirects.
- Isolate Jupyter from the dashboard with a distinct origin/port and
  path-scoped cookies. Customer notebooks may not access Coresome account
  cookies, administration endpoints or another customer's Jupyter session.
- Opening, closing or reconnecting a browser tool must never create another
  GPU reservation, storage claim or price record. The tool connects to the
  existing READY deployment and closing a tab must not stop or rebill it.
  Dashboard polling must not steal terminal focus, reset File Manager state or
  interrupt an active transfer.
- Revoke browser sessions and ephemeral SSH keys on logout, account
  suspension, Stop, Restart, Terminate, non-READY transition, session expiry
  and service failure. Authorization polling must fail closed even when the
  gateway's push revocation path is unavailable.
- Preserve `require_same_numa=1` for PyTorch, JupyterLab and vLLM on Rigs 3 and
  4. The Phase 2C measurements confirmed RTX 5080 CUDA peer access is
  unavailable (`CNS`) and same-NUMA NCCL uses shared memory; they did not
  qualify cross-NUMA execution. Never widen four- or five-GPU RTX 5080
  allocations without a separate approved measured qualification.
- Browser functionality, internal automated tests or a successful penetration
  attempt do not complete an independent security review. Do not remove the
  shared-kernel/NVIDIA TCB, GPU sanitization, stronger-isolation, registry ACL,
  public-ingress, egress/abuse, external-paging, PostgreSQL/HA or real-payment
  launch blockers without separate evidence and explicit owner approval.

## Phase 2C.1 public website release invariants

- The owner authorized the public website and approved-customer browser
  workspace at `https://31.97.46.227:8443`. Do not reintroduce a public IP
  allowlist, client VPN, client Tailscale requirement or additional access
  gate for those public surfaces.
- Public access does not change identity policy: registration remains
  invitation-only, and deploying/accessing compute still requires an explicitly
  approved, email-verified account. Real payments, public registration and
  untrusted hostile-multi-tenant workloads remain disabled.
- Keep controller, scheduler, agent, Docker, database and administration APIs
  private. The public edge must deny `/admin*`, `/api/v1/admin*` and
  `/internal*`; never publish their loopback listeners on public interfaces.
- Treat `zle-prod` and its Caddy container as protected production. A
  Coresome public-site change may add only a marker-delimited Caddy block after
  preserving the original file, validating syntax, using `caddy reload` and
  checking `zecelaexamene.ro`. Never restart/recreate Caddy, restart Docker,
  replace global firewall tables or edit existing `zecelaexamene.ro` routes.
- Keep Caddy configuration backups made from the original pre-Coresome file.
  Idempotent re-runs must not overwrite rollback evidence with an already
  modified file. Rollback must disable public relays, restore the original
  file in place, reload gracefully and re-verify `zecelaexamene.ro`.
- Public listeners must remain fixed, isolated relay sockets for only the
  authorized public ports. No relay may accept a destination from the
  browser, expose Caddy admin, or forward arbitrary management traffic.
- JupyterLab must use a genuinely separate trusted hostname/IP origin, not a
  different port on the dashboard IP. Preserve dashboard/Jupyter cookie and
  Origin isolation. The current authorized Jupyter origin is
  `https://srv1988733.hstgr.cloud:9445`; replace it only with a reviewed
  owner-controlled domain.
- Public TLS must use publicly trusted certificates with automated renewal.
  IP certificates require the Let's Encrypt `shortlived` profile. Never use
  self-signed certificates or ask users to bypass browser certificate errors.
  Keep certificate expiration and production-site health monitoring active.
- Preserve the private Tailscale Serve routes for infrastructure
  administration and rollback. Tailscale remains an internal host/control
  mechanism, not a customer client requirement.
- Do not expose conventional customer SSH/SCP/SFTP publicly until a fixed,
  instance-scoped public SSH gateway is implemented and independently
  qualified. The qualified public browser shell is Web Terminal; host/rig SSH
  must never be exposed.
- Public website availability does not close independent security review,
  native-container trust-boundary acceptance, hardware sanitization, VM
  isolation, public-scale data path, DDoS/abuse controls, registry ACL/HSM,
  external paging, PostgreSQL/HA or real-payment launch blockers.

## Phase 3C full-fleet and storage lifecycle invariants

- Every healthy, qualified physical GPU participates in the commercial
  allocation pool. There is no fixed mining reserve and no internal-only
  designation without a current health or qualification reason. Unallocated
  and safely released GPUs return to their individual mining units.
- Generic Ubuntu + CUDA supports independent CUDA access for every qualified
  same-host count from one through the real physical count, including mixed
  Rig 1 RTX 4080 / RTX 4080 SUPER allocations. Distributed runtimes keep
  their separate measured contracts: do not remove `require_same_numa=1` for
  PyTorch, JupyterLab or vLLM on Rigs 3 and 4, and do not widen vLLM TP beyond
  measured evidence.
- Host, GPU model, location, GPU count and resource limits are data-driven.
  Do not add four-host, twenty-GPU or six-GPU constants. New hosts, GPUs and
  70+ GPU fleets must use the same inventory, qualification, scheduler and
  profile architecture.
- A quarantined GPU can leave quarantine only after an exact-UUID, signed
  image canary measures CUDA correctness, large VRAM readback, sustained
  stability, temperature/power, Xid events, Remapped Rows, mining isolation
  and mining recovery. Never clear quarantine merely by deleting a flag.
- Shared model-cache manifests must pin immutable revisions, redistribution
  licenses, exact sizes and authoritative artifact SHA-256 values. LFS hashes
  must be checked against the upstream repository's LFS metadata before
  publication. Cache downloads preserve partial files for verified resume,
  fail closed on checksum mismatch, publish read-only and never count against
  customer SSD quota.
- Phase 3C storage-only Stop must preserve the encrypted workspace on its
  original host, release compute only after confirmed application shutdown,
  and keep files downloadable through the bounded GPU-less storage service.
  Starting revalidates exact host capacity and qualification; it never moves
  storage to another host or creates an unexpected paid reservation.
- Never publish secrets, generated account credentials or decrypted backup
  contents in reports, evidence JSON, screenshots or Git.

