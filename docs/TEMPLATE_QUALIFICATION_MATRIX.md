# Template Qualification Matrix

Date: 2026-12-18 UTC

## Rules

A template is selectable only when one active record matches all of:

- physical host;
- exact NVIDIA GPU model;
- requested GPU count;
- allowed shared-PCIe and shared-IOMMU topology;
- host online state;
- NVIDIA driver range;
- CUDA and template version;
- immutable image digest when recorded;
- current scheduler capacity for CPU, RAM and local storage.

The catalog, configuration endpoint, pricing quote, deploy transaction,
scheduler and host agent consume the same accepted qualification contract.
Unknown combinations fail closed. A compatibility result learned on another
host or GPU count cannot enable a template.

## Current measured internal scopes

These are the persisted Phase 1/2B evidence records used by the deployed
private testing catalog. All are `internal-qualified`, not public commercial
qualifications.

| Template | Host | GPU family | Count | Driver range | CUDA/template | Evidence |
|---|---|---|---:|---|---|---|
| Ubuntu + CUDA | Rig 1 | RTX 4080 | 1–2 | >=550.54.15 <581 | 12.4.1 / phase1 | CUDA probe and two-GPU container |
| Ubuntu + CUDA | Rig 1 | RTX 4080 SUPER | 1–2 | >=550.54.15 <581 | 12.4.1 / phase1 | CUDA probe and two-GPU container |
| Ubuntu + CUDA | Rig 2 | RTX 4090 | 1–2 | >=550.54.15 <581 | 12.4.1 / phase1 | CUDA probe and two-GPU container |
| Ubuntu + CUDA | Rig 3 | RTX 5080 | 1–2 | >=550.54.15 <581 | 12.4.1 / phase1 | CUDA probe and two-GPU container |
| Ubuntu + CUDA | Rig 4 | RTX 5080 | 1–2 | >=550.54.15 <581 | 12.4.1 / phase1 | CUDA probe and two-GPU container |
| PyTorch + CUDA | Rig 2 | RTX 4090 | 1–4 | >=580.178.04 <581 | 12.8 / phase1 | Single/four-GPU CUDA, NCCL, DDP, miner preservation |
| PyTorch + CUDA | Rig 3 | RTX 5080 | 1–2 | >=580.178.04 <581 | 12.8 / phase1 | Single/two-GPU CUDA, NCCL, DDP, miner preservation |
| JupyterLab | Rig 2 | RTX 4090 | 1 | >=580.178.04 <581 | 12.8 / phase1 | Startup and PyTorch CUDA; browser ingress disabled |
| vLLM | Rig 2 | RTX 4090 | 1–2 | >=580.178.04 <581 | 13.0 / phase1 | Single and two-GPU generation |

## Important unsupported combinations

- PyTorch + CUDA is not enabled on Rig 4 RTX 5080, even though RTX 5080
  passed on Rig 3. This exact cross-host mismatch caused the Phase 2B.2
  customer report.
- PyTorch + CUDA is not enabled on Rig 1 RTX 4080/4080 SUPER.
- PyTorch + CUDA above two RTX 5080 GPUs on Rig 3 is not enabled because
  only a two-GPU live scope was measured.
- JupyterLab above one GPU and vLLM above two RTX 4090 GPUs are not enabled.
- vLLM on RTX 5080 is not enabled.
- ComfyUI and the other experimental entries have no deployable image.

## Image identity caveat

Most existing Phase 1 template rows use a pinned local tag, not a registry
manifest digest, because the private commercial publication process is still
a launch gate. The vLLM row records its measured local image ID. Every launch
still resolves the tag to a local `sha256:` image ID and pins that ID for the
container lifetime, but an unrecorded tag can change on a future image load.
Therefore:

- only `internal-qualified` testing is allowed;
- the new Phase 2B.2 developer images remain disabled until loaded and
  qualified on each rig;
- production qualification must record an immutable digest and SBOM/signature
  verification.

## Required Phase 2B.2 live expansion

The following still require controlled live allocations when rig access and
the new immutable images are available:

1. Ubuntu and PyTorch Phase 2B.2 images on RTX 4080, RTX 4080 SUPER, RTX 4090
   and RTX 5080.
2. Single-GPU and maximum same-host package counts for every host.
3. Shared-PCIe and shared-IOMMU pairs with NCCL and mining-preservation checks.
4. The full tool/library/venv checks under the production security profile.
5. Data-plane teardown, return to 20/20 mining and unchanged unrelated miner
   IDs.

No matrix cell is promoted from this document alone.
