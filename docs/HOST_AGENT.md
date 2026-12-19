# Coresome Host Agent

## Phase 2A protocol and egress

The Phase 3C production agent is version `0.3.9`. The Phase 2A protocol
introduced a unique nonce and UTC timestamp on every authenticated POST so the
controller can reject stale or repeated requests.
`scripts/phase2a/rotate-agent-certificate.py` rotates the client
key/certificate with rollback and a quarterly systemd timer.

Before provisioning or local reconciliation, the agent verifies
`CORESOME-EGRESS` and `CORESOME-HOST-INPUT`. These chains are scoped to the
customer bridge and are not a replacement for the host firewall. Full policy
and adversarial evidence are in `NETWORK_ARCHITECTURE.md` and
`TENANT_ISOLATION.md`.

## Installation model

The same agent package is installed at `/opt/coresome/releases/<version>` and
activated through `/opt/coresome/current`. `coresome-agent.service` runs the
entrypoint with `/etc/coresome-agent/config.json`.

The following remain local to each host and are never committed:

- agent client certificate and private key;
- private CA certificate used to verify the control plane;
- instance SSH public keys and generated host keys;
- local allocation/key references;
- mining wallet/pool configuration;
- customer volume key files.

## Communication

The agent only initiates outbound HTTPS connections to the control plane:

- `POST /api/v1/agent/heartbeat` every heartbeat interval;
- `POST /api/v1/agent/commands/claim` as a bounded long poll;
- `POST /api/v1/agent/commands/<id>/result`;
- controlled release download during an approved update.

Client authentication is an X.509 certificate whose fingerprint was registered
during enrollment. Host identity is derived from the certificate, not from a
request-body host ID.

## Inventory

Each heartbeat reports:

- hostname, agent version, CPU model/thread count, total and currently
  available RAM, and one-minute CPU load;
- total and available disk bytes;
- physical storage, Docker images/containers/volumes/build cache and backing
  file usage;
- customer reserved, materialized, actual, and unused-reserved bytes;
- remaining uncommitted commercial storage;
- local allocation claims and their owned GPU UUIDs, so the control plane can
  detect unknowns or mismatches;
- Tailscale IPv4 address;
- each NVIDIA GPU's UUID, model, PCI address, driver, VRAM, temperature,
  power draw/limit, performance state, clocks, utilization diagnostics, PCIe
  generation/width, mining counters, and health;
- PCIe ancestry, root/root port, IOMMU group, NUMA node, CPU affinity, and
  derived physical-slot group;
- recent NVIDIA Xid and row-remapping health.

Capacity is internally represented in bytes. Physical free space is never
treated as the same quantity as uncommitted allocatable storage.

## Customer workload manager

For a provisioned instance the agent:

- verifies all requested UUIDs are local and claimed by the matching fence;
- stops only those UUIDs through `coresome-gpu-miner stop`;
- runtime-masks those systemd units so explicit mining start attempts fail
  while the GPU is claimed;
- verifies their mining containers/processes and VRAM are released;
- prepares a LUKS2/ext4 workspace with a hard capacity;
- creates a read-only runtime bind containing the SSH host key, authorized
  keys, profile-v3 entrypoint, checksum-pinned audit compatibility shim,
  forced session wrapper, and environment;
- starts one Docker container with an explicit NVIDIA UUID list, CPU, RAM,
  PID limits, read-only root, bounded tmpfs, and the instance workspace;
- verifies the container sees exactly the allocated NVIDIA UUIDs;
- verifies signed registry manifests and signed SPDX attestations with
  configurable long timeouts, then revalidates the accepted qualification
  against the actual GPU model, driver range, per-host local image ID,
  allocated count and same-NUMA/shared-topology constraints;
- sets `USE_HUB_KERNELS=NO` for customer containers so Transformers model
  loading uses the PyTorch implementations in the reviewed image;
- injects the template-specific application kind and ComfyUI image/video
  profile, copies the fixed `application_bridge.py` into the read-only runtime
  mount, and starts the app process plus its loopback-only application API;
- waits for application-level upstream health before returning `READY`, while
  retaining the same GPU, storage and port fence rules;
- returns the deployment host key's SHA-256 fingerprint for customer
  verification;
- appends a temporary ED25519 probe key, authenticates with `ssh -tt`, executes
  a bounded marker command through the real session path, and restores the
  exact customer `authorized_keys` bytes;
- rejects provisioning or start if profile-v3 runtime files drift or if the
  authenticated PTY session fails.

The Docker socket, host root filesystem, mining configuration, private agent
key, and other customer volumes are never mounted into an instance.

Public GPU utilization is cross-checked against compute-process count, VRAM,
power and performance state. An idle-inconsistent driver reading is preserved
as a diagnostic and returned to the customer as unavailable rather than as a
fabricated zero or false 100 percent.

The customer container still receives only the eight Phase 2A.1 capabilities
and no `CAP_AUDIT_WRITE`. The audit shim is trusted runtime code selected by
the container entrypoint; the forced session wrapper removes `LD_PRELOAD` and
the other reserved loader variables before customer processes run. Forwarding
is disabled in the generated `sshd_config`.

## Mining independence

Preparation snapshots all unrelated running containers and their power limits.
After stopping target miners, provisioning, stopping, starting, and cleaning,
the agent verifies that every unrelated container ID and power limit is
unchanged. A mismatch raises an error instead of silently accepting collateral
impact.

The target miner is restarted independently per UUID after cleanup. The miner
image and validated Phase 0 configuration are not replaced by the agent.

## Local reconciliation

The agent persists:

- claimed GPU UUIDs and the owning allocation;
- desired state (`PROVISIONING`, `RUNNING`, `STOPPED`, `TERMINATED`);
- provision specification, storage attachment, SSH port, and container name;
- processed command results.

At startup it disables miners for claimed UUIDs first, then repairs/reopens
claimed storage, starts or stops customer containers as indicated, and verifies
the authenticated SSH session, not only the TCP listener. During a
control-plane outage it still performs local running-container reconciliation,
but never starts mining on a claimed GPU or removes an allocation.

A pre-v3 running container requires an explicit start/restart to rewrite the
runtime files and reload `sshd` in place. The reconciliation path does not
recreate the container or release its GPU, CPU, RAM, storage, or port.

The heartbeat loop also reasserts the stop and runtime mask. A manually
started mining process cannot remain active on a claimed GPU. Cleanup unmaskes
only released units, then starts only those whose pre-allocation mining intent
was enabled.

## Health and update control

The agent caps server-provided intervals to safe bounds and reports its
version. Updates require a version, SHA-256 digest, and matching downloadable
archive. Archive paths, links, and devices are validated before extraction;
Python files are compiled before the current symlink changes. The restart is
scheduled outside the running command so the result can be reported first.
