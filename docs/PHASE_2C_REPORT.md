# Coresome.ai Phase 2C Report

Date: 2026-12-18 UTC

## Executive result

Phase 2C delivers the browser workspace for explicitly approved private-test
accounts. A customer can deploy a real GPU instance without a personal SSH
key, open a real PTY Web Terminal, transfer files through the graphical File
Manager, run Python/CUDA workloads, and open an authenticated isolated
JupyterLab session when the template supports it.

All three tools connect to the customer's existing deployment. They do not
create another GPU allocation, reservation, lifecycle state or price record.
Closing a tool tab does not stop the instance. Stop/Start and Restart preserve
encrypted `/workspace`; Terminate revokes access and destroys it.

The implementation is deployed only on the private tailnet. This is **not a
public-launch declaration**. Independent review, shared-kernel/NVIDIA trust
boundary acceptance, GPU sanitization, stronger isolation, public ingress and
data-plane protection, abuse controls, external paging and PostgreSQL/HA
remain unresolved blockers.

## Delivered scope

### Customer workspace interface

The instance details page now includes a responsive Browser Workspace card:

- Open Terminal;
- File Manager;
- Open JupyterLab only for the JupyterLab template;
- Connect via SSH only when the deployment has a personal SSH public key;
- existing Monitoring, Events, Logs and lifecycle actions.

The backend derives actions from the persisted capability snapshot and live
deployment state. Opening a tool requires an approved account, verified login
session, owned deployment and authoritative live `READY` state.

The deployment wizard offers **Browser workspace only (no personal SSH key)**.
The browser-only placeholder public key is generated with its private half
destroyed immediately; it cannot be used for normal SSH. Conventional SSH
remains available for customers who attach a personal public key.

### Web Terminal

The Web Terminal uses xterm.js with a real PTY in the existing workload
container. It provides multiple tabs, fullscreen, clipboard copy/paste,
Unicode/ANSI/true-color output, PTY dimension synchronization, connection
states and reconnect. Control characters and multiline paste are forwarded as
binary terminal data rather than parsed as commands.

The shell starts in `/workspace`. The existing hardened runtime and disabled
SSH forwarding remain unchanged. The gateway uses a fresh ephemeral ED25519
key for each deployment/tool connection and verifies the deployment's exact
host key. It never uses a host administrative key or universal private key.

Terminal input/output is not recorded. Audit records contain only connection
and authorization metadata.

### File Manager

The File Manager operates only within the encrypted per-instance `/workspace`.
It provides navigation, breadcrumbs, directory creation, upload/download,
drag-and-drop, rename, move, copy, guarded delete, multi-selection, sorting,
bounded search, storage consumption and per-transfer progress/cancellation.

Filesystem operations use an fd-relative container bridge rooted at
`/workspace`, with `O_NOFOLLOW`, traversal denial, traversal/use race
protection, symlink denial, bounded recursion/search and a rejected
`.coresome-transfers` internal path. HTML, SVG and other active content is
delivered only as sandboxed attachment bytes and is not rendered in the
dashboard origin.

Uploads are streamed in chunks of at most 8 MiB, resumable by confirmed
offset, SHA-256 verified and atomically renamed. Temporary and completed files
consume the same encrypted-filesystem quota. The VPS does not mount customer
workspaces, keep a permanent staging area or buffer whole files in memory.

### JupyterLab

JupyterLab runs inside the customer's existing workload on loopback port 8888
with authentication enabled. The runtime supervisor generates a per-deployment
secret and base URL, and a custom identity provider accepts only a header
inserted by the fixed container-side bridge after gateway authorization.

The reusable Jupyter credential never reaches browser JavaScript, a URL,
response or application log. Jupyter uses a separate TLS origin/port and
path-scoped cookies from the dashboard. Kernel and terminal WebSockets,
streaming HTTP and long-running execution are proxied with bounded concurrency
and exact Origin checks.

The template contains the qualified Python/PyTorch/CUDA/scientific library
stack and five example notebooks:

- `cuda-check.ipynb`;
- `pytorch-training.ipynb`;
- `model-download.ipynb`;
- `llm-inference.ipynb`;
- `multi-gpu-nccl.ipynb`.

## Shared access architecture

```text
customer browser
  |
  | private Tailscale + trusted TLS
  v
coresome-gateway
  |- account/deployment/tool/lifecycle authorization
  |- one-time grant -> scoped HttpOnly/SameSite=Strict cookies
  |- ephemeral per-connection workload SSH key
  `- exact workload host-key verification
          |
          v
existing hardened workload container
  |- real PTY shell
  |- rooted /workspace bridge
  `- authenticated loopback JupyterLab
```

The gateway is a separate sandboxed service with its own user, immutable
release directory, SQLite database, TLS certificate, and loopback listeners.
It has no scheduler ownership, Docker socket, host device, administrative
token or arbitrary destination API. Its two Tailscale Serve mappings are
private-only:

```text
tailnet :9444 -> 127.0.0.7:29481  Terminal / File Manager TLS
tailnet :9445 -> 127.0.0.8:29482  isolated JupyterLab TLS
127.0.0.11:29483                    service API, loopback only
```

The existing `:8443` commercial and `:9443` mTLS agent mappings were
preserved. No Funnel or public listener was enabled.

One-time launch codes are carried in URL fragments, removed before exchange
and stored only as hashes. Replay, expiry and wrong-origin/wrong-tool use are
denied. The gateway polls authorization fail-closed and closes terminals,
files, Jupyter HTTP and WebSockets on Stop, Restart, Terminate, logout or
account suspension.

Detailed contracts are in:

- [`BROWSER_WORKSPACE.md`](BROWSER_WORKSPACE.md);
- [`WEB_TERMINAL.md`](WEB_TERMINAL.md);
- [`FILE_MANAGER.md`](FILE_MANAGER.md);
- [`JUPYTER_ACCESS.md`](JUPYTER_ACCESS.md);
- [`ACCESS_GATEWAY.md`](ACCESS_GATEWAY.md).

## Commits and deployed state

Principal Phase 2C commits:

- `794bb68` — secure browser workspace gateway;
- `e1164a0` — browser-only workspace customer experience;
- `9e93bf7` — isolate gateway service calls on loopback;
- `9465988` — self-contained workspace launch bootstrap;
- `7c42cc3` — reserve the File Manager internal transfer directory and release
  agent `0.2.21`;
- `a1a1263` — repeatable Phase 2C transfer, security, suspension and NCCL
  acceptance harnesses.

The documentation/evidence commit is the commit containing this report.

Deployed state after the final agent rollout:

| Component | Deployed release/version |
|---|---|
| VPS control plane | `phase2c-e1164a0` |
| VPS commercial service | `phase2c-9e93bf7` |
| VPS access gateway | `phase2c-9465988` |
| Rig 1 agent | `0.2.21` |
| Rig 2 agent | `0.2.21` |
| Rig 3 agent | `0.2.21` |
| Rig 4 agent | `0.2.21` |

Agent `0.2.21` archive SHA-256:
`b22eafe9bee9eb074606c6e46a94dc45589f4d53783e436300d3d59c19c6820a`.

## Live browser acceptance evidence

The final end-to-end run used two separate approved browser-only test accounts
and real Rig 2 RTX 4090 deployments. Neither account had a personal SSH key.
The run started at `2026-12-18T18:52:12.303Z` and finished at
`2026-12-18T18:58:39.403Z`.

Verified in the real browser:

- direct deployment from the wizard with the browser-only key option;
- real PTY terminal, `nvidia-smi`, PyTorch CUDA and genuine GPU matrix
  multiplication;
- upload of a Python script, execution through the terminal, and download of
  its output;
- small-file SHA-256 equality;
- 24 MiB upload interrupted in a middle chunk and resumed with matching
  SHA-256;
- a separate uninterrupted 64 MiB upload/download checksum benchmark;
- upload cancellation and partial-file cleanup;
- File Manager folder navigation, copy, rename, delete and search surface;
- server-side denial of `..` traversal, the reserved transfer directory and a
  symlink aimed at `/etc/passwd`;
- quota failure on a 21 GiB allocation in a 20 GiB workspace with no
  meaningful space residue;
- Stop disconnects an active terminal; Start and Restart preserve workspace;
- logout revokes an active terminal;
- Jupyter opens without a token in its URL or a browser Authorization token;
- CUDA execution through a Jupyter kernel WebSocket and a working Jupyter
  terminal WebSocket;
- all five example notebooks present;
- unauthenticated Jupyter access denied and workspace state persisted across
  Restart;
- concurrent independent customers, cross-account 404 behavior, invalid-Origin
  rejection and single-use grant replay rejection;
- permanent termination of both test deployments.

A separate suspension probe suspended an approved account while a real
terminal WebSocket was connected. The gateway disconnected the session without
waiting for the browser to close it. The result is recorded in the Phase 2C
evidence package.

Sanitized captures from the real browser are included under
[`screenshots/phase2c-live`](../screenshots/phase2c-live):

- `web-terminal.png`;
- `file-manager-uploaded.png`;
- `jupyterlab.png`;
- `workspace-actions-pytorch.png`;
- `workspace-actions-jupyter.png`.

Machine-readable sanitized results are in:

- [`evidence/phase2c-live-summary.json`](evidence/phase2c-live-summary.json);
- [`evidence/phase2c-suspend-result.json`](evidence/phase2c-suspend-result.json).

## Measured transfer performance

These are end-to-end browser measurements over the approved private
Tailscale path and TLS gateway. They include browser/UI, HTTP chunk, gateway
and workload SSH overhead; they are not memory-copy or Ethernet benchmarks.

| Test | Direction | Bytes | Wall time | Effective rate | Integrity |
|---|---|---:|---:|---:|---|
| 24 MiB with injected failure/resume | Upload | 25,165,824 | 6,803 ms | 3.53 MiB/s | SHA-256 matched |
| Same completed file | Download | 25,165,824 | 4,511 ms | 5.32 MiB/s | SHA-256 matched |
| 64 MiB uninterrupted | Upload | 67,108,864 | 9,385 ms | 6.82 MiB/s | SHA-256 matched |
| Same file | Download | 67,108,864 | 4,880 ms | 13.11 MiB/s | SHA-256 matched |

Quota evidence:

- encrypted `ext4` available before the 21 GiB failed allocation:
  `20,831,477,760` bytes;
- available after cleanup: `20,831,473,664` bytes;
- kernel result: `ENOSPC`, command exit code `1`;
- remaining difference: four KiB filesystem bookkeeping, not partial file
  data.

The private gateway streams rather than staging on the VPS, but it remains a
bulk-data bottleneck on the one-vCPU VPS. A separated authenticated data
gateway or per-rig ingress is required for public scale.

## RTX 5080 NUMA/NCCL investigation

No BIOS, IOMMU, system-wide security setting, driver or production host was
changed. No cross-NUMA deployment was created, and no GPU reset was attempted.

### Topology

Rigs 3 and 4 use an AMD EPYC 7402 with four NUMA nodes and 48 logical CPUs.
NUMA 2 contains CPUs `12-17,36-41`. The RTX 5080 GPUs in the qualified
same-NUMA set use PCIe host-bridge (`PHB`) relationships.

On Rig 3, GPUs at `42:00.0` and `43:00.0` share IOMMU group 32. On Rig 4 the
IOMMU groups differ. Native Docker workloads remain permitted on shared-IOMMU
topology, while the group stays recorded for future VM isolation.

`nvidia-smi topo -p2p r` reported `CNS` (chipset not supported) for all RTX
5080 pairs. `torch.cuda.can_device_access_peer` returned `false` for every
tested pair. CUDA peer access is therefore unavailable on this hardware.

### Controlled transport measurements

The probe allocated only catalog-qualified same-NUMA JupyterLab instances. It
used a 64 MiB buffer, 30 warm all-reduces and NCCL `2.25.1` from the qualified
PyTorch `2.10.0+cu128` image.

Rig 4, two RTX 5080 GPUs in NUMA 2:

| Variant | Transport selected | All-reduce GiB/s |
|---|---|---:|
| Default | SHM/Ring | 3.58 |
| `NCCL_P2P_DISABLE=1` | SHM/Ring | 3.57 |
| `NCCL_SHM_DISABLE=1` | NET/Socket | 1.39 |
| Ring + Simple | SHM/Ring | 3.57 |
| Tree + Simple | SHM/Tree | 3.60 |
| P2P disabled + Ring | SHM/Ring | 3.57 |
| NUMA-2 CPU affinity | SHM/Ring | 3.57 |
| NUMA-2 affinity + P2P disabled | SHM/Ring | 3.59 |

Rig 3, three RTX 5080 GPUs in NUMA 2 (including the shared-IOMMU pair):

| Variant | Transport selected | All-reduce GiB/s |
|---|---|---:|
| Default | SHM/Ring | 3.04 |
| `NCCL_P2P_DISABLE=1` | SHM/Ring | 3.02 |
| `NCCL_SHM_DISABLE=1` | NET/Socket | 0.83 |
| Ring + Simple | SHM/Ring | 3.03 |
| Tree + Simple | SHM/Tree | 2.40 |
| P2P disabled + Ring | SHM/Ring | 3.04 |
| NUMA-2 CPU affinity | SHM/Ring | 2.99 |
| NUMA-2 affinity + P2P disabled | SHM/Ring | 3.04 |

All 16 variants exited successfully. The measurements show:

- RTX 5080 P2P is not available, so disabling it is not a useful workaround;
- NCCL uses shared memory for the qualified local collectives;
- disabling shared memory forces loopback TCP and reduces throughput by about
  61% for two GPUs and 73% for three GPUs;
- CPU affinity to NUMA 2 does not provide a material improvement on these
  hosts;
- Tree is not consistently faster and loses substantial throughput on the
  three-GPU Rig 3 set.

The normalized result set is in
[`evidence/phase2c-nccl-results.json`](evidence/phase2c-nccl-results.json).

The prior real cross-NUMA RTX 5080 failure was not induced again. The
`require_same_numa=1` rule for PyTorch, JupyterLab and vLLM on Rigs 3 and 4
remains required. Four- and five-GPU RTX 5080 sets remain disabled.

### Configuration recommendations

Future Coresome GPU configurations should:

- place all GPUs intended for one distributed job on the same NUMA domain and
  avoid cross-root-complex placement when the workload uses collectives;
- expose topology, negotiated PCIe generation/width, NUMA and IOMMU group in
  placement evidence;
- size per-deployment CPU affinity to the GPUs' NUMA node when supported, but
  treat affinity as performance tuning rather than an isolation boundary;
- prefer server-class interconnect (NVLink/NVSwitch where applicable) for
  workloads needing true peer transport;
- retain exact GPU-count/scope qualification rather than projecting a
  multi-GPU result from one rig onto another.

## Automated validation

At final validation:

- `python3 -m unittest discover -v`: **109 tests passed**;
- `npm run build` in `web/`: strict `tsc -b` and Vite production build passed;
- new tests cover reserved transfer-path denial, browser grants, gateway
  routing, WebSocket handshake/replay/origin rules, file operations, upload
  range/checksum, Jupyter token isolation and lifecycle revocation.

The live run used separate approved accounts and terminated every allocation.
The separate suspension probe was also cleaned up.

## Deployment and rollback

Deployment used immutable release directories and separate services:

- control plane and commercial changes use
  `scripts/phase2b2/install-vps-release.sh`, which snapshots SQLite, restarts
  only the selected Coresome unit and rolls back its symlink/database if
  health or unrelated Docker container identity checks fail;
- gateway changes use `scripts/phase2c/install-vps-gateway.sh` after preserving
  the previous release and gateway database;
- bearer integration and Tailscale Serve changes use their separate reviewed
  scripts and snapshot affected Coresome services;
- agent updates use the deterministic release builder, authenticated release
  download path and staged `rollout-agent-update.py` host-by-host rollout.

Rollback of a bad gateway/code release stops only that Coresome service,
restores the recorded previous immutable release (and, when required, its
database snapshot), starts the service and rechecks TLS health, Serve mappings
and production invariants. It never restarts Docker, Tailscale, the drivers or
`zle-prod` to recover a Coresome release.

## Fleet and production integrity

Immediately before and after the final deployment/live validation:

- all four hosts were `ONLINE`;
- all 20 GPUs had individual mining containers;
- zero active customer instances and zero GPU claims remained;
- agent rollout preserved every mining container ID and 320 W power limit;
- the Rig 2 live tests restarted only miners on the selected GPU UUIDs and
  preserved the unrelated original container IDs;
- the VPS `zle-prod` container identities remained:
  - `27f3c9f251b1 zle-prod-app-1`;
  - `66e392389e1f zle-prod-caddy-1`;
  - `d9ae6154d8f2 zle-prod-postgres-1`;
- `zecelaexamene.ro` returned HTTP 200.

No VPS Docker daemon restart, global prune, host reboot, driver upgrade, GPU
reset or `zle-prod` configuration change was performed.

## Remaining limitations and public-launch blockers

The following remain open and are deliberately not satisfied by Phase 2C
browser functionality:

- independent review and explicit owner acceptance of the shared-kernel,
  rootful Docker and NVIDIA driver trust boundary;
- supported per-GPU reset/hardware sanitization qualification on an isolated
  canary;
- production VM/microVM isolation for untrusted public workloads;
- independent security review of the browser gateway, file bridge and Jupyter
  identity integration;
- a public-scale data plane that avoids making the one-vCPU control VPS the
  permanent bulk-transfer bottleneck;
- public WAF/DDoS, connection/bandwidth accounting and automated abuse response;
- production outbound proxy/policy beyond the current port/private-network
  constraints;
- separate registry publisher/reader identities, key rotation/HSM and
  break-glass recovery;
- central production monitoring and external paging with a named on-call
  owner;
- a second off-Rig-2 encrypted backup copy with tested restore;
- PostgreSQL migration and reviewed HA with equivalent scheduler constraints;
- real payments, invoices, tax, refunds and accounting reconciliation;
- public onboarding/identity verification and legal retention-policy review.

Public registration, payments, Funnel and public Coresome ingress remain
disabled. Coresome Compute and Coresome Secure remain trusted-internal/private
only until the items in
[`PUBLIC_LAUNCH_CHECKLIST.md`](PUBLIC_LAUNCH_CHECKLIST.md) are closed with
separate evidence and explicit approval.
