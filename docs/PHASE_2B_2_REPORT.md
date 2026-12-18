# Coresome.ai Phase 2B.2 Report

Date: 2026-12-18 UTC

## Executive status

Phase 2B.2 implemented and deployed the customer-experience, template
qualification, developer-environment, SSH identity, telemetry and pricing
corrections. The live customer journey passed three times using isolated
test accounts and a separate Rig 3 RTX 5080 deployment.

Implementation commits:

- `9d9eb1a` — public model-cache manifest validation;
- `335bd88` — exact template qualification, developer images, SSH identity,
  telemetry normalization and lifecycle UX;
- `464fbcb` — reject inconsistent idle GPU utilization;
- `20ab40b` — correct the idle-telemetry diagnostic wording;
- `a92e41a` — package customer examples in the AI runtime image;
- `637afe5` — quiet release health polling;
- `095285f` — add the repeatable live customer-journey browser test.

The deployed VPS runtime is release `phase2b2-335bd88` for the control plane
and commercial service. All four agents are on `0.2.10`, including the live
telemetry correction.

This is not a declaration of public-launch readiness. The existing
shared-kernel/rootful-Docker, GPU sanitization, independent security review,
PostgreSQL/HA, payments, supply-chain and public-ingress blockers remain.

## Template availability root cause and fix

The owner selected two RTX 5080 GPUs on Site D (Rig 4) and could select
PyTorch + CUDA before Step 3 rejected it. The frontend inferred compatibility
from `qualified_models`: RTX 5080 looked compatible because Rig 3 was
qualified, even though the selected offer was on Rig 4.

The replacement rule is exact-scope and versioned per:

- physical host;
- exact GPU model and count;
- shared-PCIe/shared-IOMMU topology;
- NVIDIA driver range;
- CUDA and template version;
- image identity;
- current online state and guaranteed CPU/RAM/SSD capacity.

The catalog, configuration endpoint, quote service, deploy transaction,
scheduler and host agent use the same accepted qualification contract. The
catalog no longer returns a model-global compatibility claim. Disabled
entries show a concrete reason. A template/qualification change between quote
and submission returns a conflict rather than deploying the stale choice.

Live deployed result:

- Site D, two RTX 5080: PyTorch is disabled with
  “This template has not been qualified on this exact host, GPU family, and
  GPU count.”
- Site C, one or two RTX 5080: PyTorch is enabled from the measured Rig 3
  scope.

The conservative matrix remains in
`docs/TEMPLATE_QUALIFICATION_MATRIX.md`. Unknown combinations fail closed.

## Developer images

New reproducible definitions are provided for Ubuntu + CUDA, PyTorch + CUDA
and JupyterLab. They add the requested Python aliases, `pip`, `venv`,
`ensurepip`, compilers, CMake/Ninja, Git/LFS, networking tools, AI libraries,
Jupyter examples and workspace-backed caches without making `/root` or `/etc`
writable.

Locally built and inspected images:

| Image | Image ID | Docker image-list size |
|---|---|---:|
| Ubuntu + CUDA base | `sha256:d86bb2ccc1b044b7c478ae0e45778765c07c6489f472fdd7099464933073b8ca` | 11.8 GB |
| PyTorch + CUDA | `sha256:6469be93a64eebb75006d15ae8d8a4932c7f4c41761bba6d68e2e1388f09963b` | 27.9 GB |
| JupyterLab | `sha256:d35c35414181f0d7d3d5e616c57354aeecce87fd8febb42b44eb67aeb84d63f9` | 27.9 GB |

The PyTorch image passed a read-only, network-disabled runtime check. All
requested libraries imported; TorchVision/TorchAudio/PyTorch versions matched;
a `/workspace/ai-env` using `--system-site-packages` inherited the CUDA/Python
libraries; and `python -m pip check` found no broken requirements.

The images are built locally but are not loaded onto the rigs. Direct rig SSH
credentials are not available from this workspace, and the approved private
registry publication flow is not part of the deployed internal image path.
Therefore the live catalog continues to use the existing Phase 1 image tags;
these new image IDs are not claimed as live GPU-qualified yet. The live old
image emitted the expected `No module named 'numpy'` warning, confirming the
remaining rollout gap.

## SSH identity

Each deployment already had a distinct runtime host-key path. Phase 2B.2 now:

- computes and returns its OpenSSH SHA-256 fingerprint;
- stores only the public fingerprint in control-plane state;
- displays it to the owning customer with host-key verification guidance;
- preserves it across Stop/Start and Restart;
- overwrites/unlinks the private host key during permanent cleanup before
  deleting the exact deployment directory;
- never presents the value as live until the agent confirms it.

The live browser test independently ran `ssh-keyscan`, computed the OpenSSH
fingerprint and matched it to the dashboard. Strict host-key checking passed.
The key remained unchanged across Stop/Start and Restart.

The host-certificate CA design is documented in `docs/SSH_ACCESS.md`; it is
not enabled.

## Telemetry findings

The host driver reported idle allocated GPUs at:

- utilization: 100%;
- VRAM used: 2 MiB;
- power: 62–63 W;
- allocated-GPU compute processes: 0.

The agent now preserves the raw driver reading and records process count,
performance state, clocks, memory utilization, VRAM and power. When high
reported utilization contradicts zero compute processes, very low VRAM and low
power, the response marks utilization `unreliable` and `utilization_percent:
null`. It does not rewrite the value to zero.

Final live measurements:

| State | Customer utilization | Raw driver | VRAM | Power | Process count |
|---|---:|---:|---:|---:|---:|
| Idle | unavailable (`unreliable`) | 100% | 2 MiB | 62.36 W | 0 |
| Sustained FP16 CUDA matmul | 98% (`measured`) | 98% | 440 MiB | 320.11 W | 1 |

Two fully busy logical CPUs on an 8-vCPU allocation were displayed as
25.011% of entitlement, rather than the raw Docker 200%. The response includes
vCPU/RAM/SSD limits, explicit sample timestamps and stale/current state.

## Pricing

The existing single backend pricing engine was retained. The deployed quote
for the owner configuration is:

- 2 × RTX 5080: $0.5400/hour;
- 100 GiB total SSD: 40 GiB included, 60 GiB additional;
- additional SSD: $0.0025/hour and $1.80 per 720-hour equivalent month;
- authoritative total: $0.5425/hour;
- per minute: $0.0090416667;
- per 24 hours: $13.0200;
- continuous 720-hour equivalent: $390.6000.

The marketplace, wizard, final review, instance page, billing and transaction
records continue to use one backend quote/snapshot path. Stop/start retains
resources and simulated charges; provisioning before `READY` and post-
termination time are not charged.

## Live customer journey

Three isolated live deployments were run through the actual private customer
dashboard and commercial API, not administrative scheduler commands.

The repeatable browser test is `web/e2e/phase2b2-journey.mjs`. It verifies:

- the exact Site D disabled reason and Site C selection;
- login with an approved, verified isolated account;
- SSH public-key creation and selection;
- backend quote/deploy and real provisioning;
- dashboard fingerprint equals independently scanned SSH host key;
- interactive SSH, remote command, SCP and SFTP checksums;
- PyTorch and exact-one-GPU CUDA visibility;
- entitlement-relative CPU and GPU telemetry;
- workspace persistence and stable host identity across Stop/Start and Restart;
- UI-confirmed permanent termination.

Latest live browser output:

```text
Site D PyTorch: disabled, exact-host/model/count reason
Rig 3 deployment: READY
SSH fingerprint: dashboard == ssh-keyscan
CPU: 25.01125% of 8 vCPU under two busy cores
RAM limit: 16,384 MiB
SSD limit: 20 GiB
idle GPU: unreliable / unavailable (raw 100%, 2 MiB, 62.36 W, 0 processes)
active GPU: measured 98%, 440 MiB, 320.11 W, 66 C, 1 process
Stop/Start: workspace preserved, host key stable
Restart: READY, host key stable
Terminate: TERMINATED
```

Cached provisioning completed in 8.48–8.49 seconds in the three observed
provisions. Each agent reported five unaffected containers verified around
the target GPU lifecycle. The exact GPU count and unrelated-miner
preservation were also enforced by the scheduler and agent.

The current old image has no NumPy; the new image contains it but has not yet
been rolled out. NCCL, Qwen inference and model downloading were not repeated
on the new image during this pass. Existing owner measurements remain
documented separately in `docs/GPU_BENCHMARKS.md`.

## Deployment and validation

The VPS release installer snapshots the SQLite database, installs an immutable
release, starts only the selected Coresome service, verifies health and Docker
container identity, and restores the database and previous symlink on failure.
It never restarts Docker, Tailscale, `zle-prod` or another VPS service.

Before and after:

- `zecelaexamene.ro`: HTTP 200;
- VPS Docker `ps` ID hash before and after: unchanged;
- control plane: active;
- commercial service: active;
- monitor: fixed and completed with database integrity `ok`, 4/4 hosts,
  20/20 mining GPUs and production-site HTTP 200;
- hosts: 4/4 online, agent `0.2.10`;
- GPUs: 20/20 mining;
- active instances, GPU claims, allocation ports, agent local claims and
  active allocations: zero.

The owner deployment `dep-f1a1ee8e-ba42-462d-923a-30195afba22d` was already
`TERMINATED` with reason `allocation_released` before this work began. It was
not restarted, modified or recreated.

Automated validation:

- backend unit/integration suite passes, including new qualification,
  scheduler contract, SSH fingerprint, telemetry, pricing and model-cache
  tests;
- strict TypeScript build and Vite production build pass;
- base and PyTorch images passed read-only runtime checks.

## Remaining limitations and launch blockers

- New Phase 2B.2 images are not yet loaded and live-qualified on all four rigs;
  the currently deployed catalog still uses Phase 1 images.
- Exact unrelated mining-container IDs could not be inspected directly from
  this workspace because direct rig SSH is unavailable. The agents performed
  the before/after ID and power-limit checks and reported five unaffected
  containers per observed provision; independent rig inspection remains.
- The 27.9 GB PyTorch/Jupyter image size requires an explicit disk/transfer
  budget and cached-image preload before rollout.
- Shared model cache remains design/validator only; no shared cache is
  mounted and no large model was downloaded during this phase.
- Full transitive Python lockfile, signed image manifests, SBOM admission and
  vulnerability gates remain required for commercial supply-chain
  qualification.
- Jupyter browser ingress remains disabled; only its loopback configuration is
  packaged.
- vLLM remains qualified only by the prior Rig 2 RTX 4090 runs; RTX 5080
  inference, quantization and current-image revalidation remain open.
- Native Docker remains a shared-kernel trust boundary. Verified hardware
  reset/sanitization, independent security review, hostile-tenant evaluation,
  PostgreSQL/HA, real payments and public ingress all remain launch blockers.
