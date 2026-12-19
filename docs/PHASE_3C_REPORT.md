# Phase 3C Report — Unified Workspace, Advanced Models, Model Cache and Storage Lifecycle

## Outcome

Phase 3C is implemented and deployed on the Coresome-owned fleet. All 20
physical GPUs are healthy and commercially qualified, with no fixed mining
reserve. Unallocated and safely released GPUs return to their independent
mining units. The publicly presented same-host generic GPU counts now match
the real fleet:

| Host | Location | Hardware | Supported Ubuntu + CUDA counts |
|---|---|---|---|
| Rig 1 | Bistrița, Romania | 1 × RTX 4080, 3 × RTX 4080 SUPER | 1–4, including mixed models |
| Rig 2 | Bistrița, Romania | 5 × RTX 4090 | 1–5 |
| Rig 3 | Bistrița, Romania | 6 × RTX 5080 | 1–6 |
| Rig 4 | Năsăud, Romania | 5 × RTX 5080 | 1–5 |

The qualified fleet is 20/20 and the final production baseline is 20/20
mining with zero active instances, claims or compute ports when unused.
Location, hosts, GPU families, GPU counts and resource limits are data-driven;
the architecture does not hardcode four hosts, twenty GPUs or a six-GPU cap.

## Implemented functionality

### Unified workspace and theme

- Account-scoped light, dark and system preferences with pre-paint theme
  initialization and one-time fragment transfer across isolated origins.
- The instance page embeds a resizable/minimizable/expandable terminal dock,
  multiple xterm tabs, reconnect and fit-on-resize behavior, plus a resizable
  File Manager side panel that coexists with the terminal.
- The File Manager retains resumable concurrent uploads, progress/speed,
  cancellation/retry, direct download, streamed ZIP, move/copy/rename/delete,
  search, sorting, breadcrumbs, quota display and image/video previews.
- ComfyUI Image and Video retain a creation area and persistent Inputs,
  Outputs and All-files panel in the same encrypted `/workspace`.
- The model-first application wizard remains separate from the GPU-first bare
  compute flow; both use backend capacity and pricing.

Details: [`UNIFIED_WORKSPACE.md`](UNIFIED_WORKSPACE.md).

### Shared host-local model cache

- One owner-managed, checksum-verified, read-only cache per rig; no NAS and no
  cross-rig filesystem.
- Immutable revision manifests, exact sizes and upstream LFS SHA-256 values;
  resumable root-only staging, rate-limited background sync, integrity state,
  per-host availability, explicit eviction and in-use eviction refusal.
- The cache is excluded from customer workspace quota, and live tests found
  zero model-weight copies in `/workspace`.
- The narrow `model_cache` control token is limited to cache maintenance
  routes and cannot enroll hosts, change agents or create instances.

Details: [`MODEL_CACHE_OPERATIONS.md`](MODEL_CACHE_OPERATIONS.md) and
[`MODEL_CACHE_DESIGN.md`](MODEL_CACHE_DESIGN.md).

### Advanced model catalog

Only exact measured combinations are deployable:

| Runtime | Model | Qualified scope | Live result |
|---|---|---|---|
| ComfyUI Image | SDXL Base 1.0 | 1 GPU on RTX 4080, 4080 SUPER, 4090 and both RTX 5080 hosts | 1024 px T2I 6.82–10.19 s; I2I 2.65–3.17 s; 7.24–9.79 GiB peak |
| vLLM 0.33 | Qwen 2.5 7B Instruct BF16 | Rig 1, 2 × RTX 4080 SUPER TP2 | 53.05 s load; 46.91 tokens/s; 13,990 MiB/GPU |
| vLLM 0.33 | DeepSeek R1 Distill Qwen 7B BF16 | Rig 2, 1 × RTX 4090 | 49.05 s load; 62.88 tokens/s; 20,928 MiB peak |

The signed Phase 3C ComfyUI image (`sha256:396d1cb7…1c9dc`) also passed real
SD1.5 text-to-image, image-to-image and upscale checks and bounded Wan 2.1
text-to-video with WebM, GPU-process, checksum and mining-recovery evidence.
FLUX, Wan 2.2, Qwen Coder 7B, larger Qwen, Mistral and Qwen 72B remain
non-deployable until their exact artifacts, memory, topology and output checks
pass. No untested name is advertised as supported.

Details: [`MODEL_CATALOG.md`](MODEL_CATALOG.md) and
[`MODEL_QUALIFICATION_MATRIX.md`](MODEL_QUALIFICATION_MATRIX.md).

### Adaptive resources and GPU Cloud

- Capacity-balanced CPU/RAM packages use the authoritative safe minimum of
  2 vCPU and 8 GiB RAM per GPU and grow toward the standard package (up to 8
  vCPU and nominal-VRAM-equivalent RAM) when host capacity permits.
- Migration 016 removes the legacy one-GPU 24 GiB qualification minimum from
  Ubuntu + CUDA so the last safe GPU on a partially occupied host remains
  rentable; workload-specific minimums remain unchanged.
- The scheduler validates physical capacity, actual pressure, reservations,
  selected UUIDs, storage and pricing atomically. The live fleet exposes 1–4
  mixed GPUs on Rig 1, 1–5 on Rig 2, 1–6 on Rig 3 and 1–5 on Rig 4.
- Exact running rates remain RTX 4080 $0.18, RTX 4080 SUPER $0.20, RTX 4090
  $0.35 and RTX 5080 $0.27 per GPU-hour; full-host mixed Rig 1 is $0.78/h.

### Storage-only Stop and billing

- Stop confirms application shutdown, revokes compute sessions, releases GPU
  claims, CPU/RAM and compute SSH ports, stops GPU rental, preserves the LUKS2
  workspace on its original host, and starts billing the entire reserved SSD.
- A bounded GPU-less OpenSSH container provides authenticated File Manager
  access, upload/download and streaming ZIP without a GPU claim or rental.
- Start revalidates the original host and exact qualification, reserves fresh
  compatible compute, resumes billing only at `READY`, and fails closed when
  capacity is unavailable without damaging files.
- Pricing engine v5 keeps rates unchanged and records immutable snapshots.
  Legacy v3/v4 snapshots retain their accepted terms.
- No automatic deletion policy was introduced when simulated credit reaches
  zero. A configurable grace period and recovery policy remains an
  owner-approval item rather than an undisclosed destructive behavior.

Details: [`STORAGE_LIFECYCLE.md`](STORAGE_LIFECYCLE.md) and
[`BILLING_LIFECYCLE.md`](BILLING_LIFECYCLE.md).

## Live validation

- **Fleet:** 20/20 exact-UUID CUDA checks and 36 same-host count cases passed.
  Every count through each host maximum ran with exact GPU visibility,
  D2D/H2D/D2H checks, unrelated-miner identity preservation and restoration.
- **Previously excluded RTX 4090:** passed two 18 GiB VRAM fill/readback
  rounds, a 600 s sustained PyTorch run (170,735 matmuls, 28,455 convolutions,
  138.5 TFLOP/s), 71 °C peak at about 320 W, no new Xid and no Remapped Rows
  change. The historical uncorrectable count remains 2 and is monitored.
- **Maximum commercial lifecycle:** Rig 1 4 mixed GPUs, Rig 2 5 × 4090, Rig 3
  6 × 5080 and Rig 4 5 × 5080 all passed exact rates, full reservation, Stop,
  storage-only billing, stopped upload/download, Start, billing restoration,
  termination and pool return. Evidence:
  [`evidence/phase3c-commercial-fleet.json`](evidence/phase3c-commercial-fleet.json).
- **Model cache and models:** manifest verification, five SDXL scopes, Qwen 7B
  TP2, DeepSeek R1 single-GPU, SD1.5 and Wan smokes passed with read-only
  cache, unauthenticated `401`, GPU-process, SHA-256, cleanup and mining
  evidence. Exact files are under `docs/evidence/phase3c-*.json`.
- **Two-account isolation and storage:** passed a real A/B scenario with a 1-GPU
  retained workspace, concurrent 4+1 occupancy, cross-account `404`, stopped
  upload/download and CRC-verified ZIP, blocked Start at full occupancy,
  immediate Start after release, SHA-256-preserved restart, and complete
  termination. Evidence:
  [`evidence/phase3c-storage-two-account.json`](evidence/phase3c-storage-two-account.json).
- **Browser acceptance:** passed with zero CSP violations across public,
  GPU Cloud, dashboard, unified workspace, stopped-state and creative views;
  light/dark and desktop/mobile screenshots are under
  [`screenshots/phase3c`](../screenshots/phase3c). The run verified the mixed
  4-GPU 28-vCPU/64-GiB `$0.78/h` quote, real terminal output, multiple PTYs,
  resize/minimize/expand/fullscreen, simultaneous terminal + File Manager,
  Stop at 20 GiB for `$0.00083333/h`, stopped file SHA-256, SDXL 1024 px
  T2I/I2I, decoded thumbnails, drag/drop reuse, direct download, two-output
  ZIP, theme propagation and cleanup. Evidence:
  [`evidence/phase3c-browser-acceptance.json`](evidence/phase3c-browser-acceptance.json).
- **Automated regression:** 194 Python tests passed; `npm run build` passed
  for both commercial and workspace bundles; `python3 -m json.tool` validated
  the consolidated
  [`evidence/phase3c-live-summary.json`](evidence/phase3c-live-summary.json).
- **Backup recovery:** encrypted control-plane backup integrity and live
  restore drill passed with 4 hosts and 20 GPUs restored. Evidence:
  [`evidence/phase3c-backup-status.json`](evidence/phase3c-backup-status.json).

## Production deployment and fleet state

The live validation loop caught and fixed defects that would otherwise have
remained hidden behind unit tests: a stale heartbeat retaining a released GPU
claim; storage-only Stop retaining the old compute SSH port; the legacy Ubuntu
24 GiB minimum hiding the final safe GPU on a partly occupied host; strict CSP
blocking the pre-paint theme code; gateway framing denying the integrated
tool dock; a modal under the fixed terminal layer; an old panel-revocation
DELETE racing a newly opened stopped File Manager; and a transient HTTP/2
preview failure leaving a thumbnail broken. Each fix is covered by regression
or live acceptance evidence.

Current deployed release identifiers at the time of this report:

| Component | Release |
|---|---|
| Control plane | `phase3c-89e0fdd-control` |
| Commercial service | `phase3c-ba6ca12-commercial` |
| Host agents | `0.3.9` on all four rigs |
| Gateway | `phase3c-ba6ca12-gateway` |
| Public endpoint | `https://31.97.46.227:8443` |

The final production-code revision represented by those releases is
`ba6ca12`; the control-plane release contains the independent `89e0fdd`
reconciliation fix and the agents are the checksum-pinned `0.3.9` archive.

The protected `zle-prod` containers retained their original identities and
`zecelaexamene.ro` returned HTTP 200 throughout rollout. No rig reboot,
Docker daemon restart, driver/kernel upgrade, global prune or unrelated
container change was performed.

## Limitations and security blockers

- Native Docker with rootful NVIDIA injection still shares the host kernel
  and NVIDIA driver TCB. Functional isolation and 20/20 qualification do not
  close the multi-tenant trust-boundary review.
- NVIDIA-supported GPU reset/sanitization is not implemented; workloads that
  require verified hardware erase remain prohibited.
- Registry ACL/HSM hardening, independent security review, PostgreSQL/HA,
  real payments, external paging, DDoS/abuse controls and public selective
  SSH ingress remain launch gates where not already approved.
- Cross-NUMA RTX 5080 PyTorch/JupyterLab/vLLM remains prohibited. vLLM TP is
  enabled only for measured two-GPU scopes; aggregate VRAM is never treated
  as unified memory.
- No NAS or cross-host migration exists. A stopped workspace stays tied to
  its original rig and cannot Start if that host is unavailable.
- FLUX, Wan 2.2, Qwen Coder, larger Qwen, Mistral and larger Wan models are
  not deployable until complete live qualification. Real payment processing
  remains disabled.
