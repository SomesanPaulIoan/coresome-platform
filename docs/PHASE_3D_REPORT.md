# Phase 3D Report — Advanced AI Models, Multi-GPU Qualification and Public SSH

Date: 2026-12-19 UTC

## Outcome

Phase 3D is implemented, qualified and deployed on the Coresome-owned
infrastructure. The fleet remains four production hosts with 20 healthy GPUs;
unallocated GPUs continue running their independent Pearl mining containers.
Generic Ubuntu + CUDA, per-GPU pricing, encrypted local storage, storage-only
Stop, File Manager without a GPU, the shared host-local model cache and the
unified workspace remain available.

Two outcomes were delivered together:

1. a substantially broader commercial AI catalog with measured single-GPU,
tensor-parallel, pipeline-parallel and independent data-parallel execution,
creative image/video workflows, transcription and fine-tuning; and
2. conventional public SSH, SCP and SFTP over the public Internet at
`31.97.46.227:2222`, without Tailscale or a VPN, for approved accounts and
own authorized READY instances.

Public SSH is an explicitly scoped workload ingress. It does not close the
platform's shared-kernel/NVIDIA TCB, GPU sanitization or independent hostile
multi-tenant security gates.

## Fleet and preserved invariants

| Host | Location | Hardware | State |
|---|---|---|---|
| Rig 1 | Bistrița, Romania | 1 × RTX 4080, 3 × RTX 4080 SUPER | 4/4 GPUs healthy and commercially qualified |
| Rig 2 | Bistrița, Romania | 5 × RTX 4090 | 5/5 GPUs healthy and commercially qualified |
| Rig 3 | Bistrița, Romania | 6 × RTX 5080 | 6/6 GPUs healthy and commercially qualified |
| Rig 4 | Năsăud, Romania | 5 × RTX 5080 | 5/5 GPUs healthy and commercially qualified |

Reference GPU prices are unchanged: RTX 4080 $0.18/h, RTX 4080 SUPER $0.20/h,
RTX 4090 $0.35/h and RTX 5080 $0.27/h. No real payment processing was added.
The scheduler still reserves exact GPU UUIDs, CPU, RAM, storage and compute
ports in one transaction, stops only the selected per-GPU miners, records GPU
identity and mining intent, and restarts each released GPU's miner
independently.

## Advanced model catalog

Migration `019_phase3d_qualified_models.sql` is now the authoritative source
for model configurations. It contains 31 exact measured configurations across
13 newly configured model rows; together with retained legacy rows the public
catalog exposes 20 deployable models. A configuration matches the exact host,
GPU family, GPU count, precision, context, runtime, image identity, shared
cache and CPU/RAM/storage package. The commercial API exposes only active
exact matches.

Details are in [`ADVANCED_MODEL_CATALOG.md`](ADVANCED_MODEL_CATALOG.md),
[`MODEL_CATALOG.md`](MODEL_CATALOG.md) and
[`MULTI_GPU_BENCHMARKS.md`](MULTI_GPU_BENCHMARKS.md).

### Large language models

- **Qwen3 14B AWQ** is qualified on 1 × RTX 4080, 1/2/3 × RTX 4080 SUPER,
  1/3/5 × RTX 4090, 2/3/4/5/6 × RTX 5080 and 5 × RTX 5080 on Rig 4. Its
  single-GPU 2,048-context runs on 16 GiB cards measured 69.9–73.0 token/s;
  RTX 4090 measured 93.4 token/s at 4,096 configured context. DP5 on five
  RTX 4090s used a transparent `40 vCPU / 80 GiB RAM` package and measured
  200.9 aggregate token/s with every GPU at 99–100% utilization. DP6 on Rig 3
  used `42 vCPU / 96 GiB RAM` and measured 148.4 aggregate token/s with all
  six GPUs at 100% utilization.
- **Qwen3 32B AWQ** passed on Rig 2 with 2 × RTX 4090 TP2: 71.8 token/s,
  364.2 concurrent token/s, 3,834-token live context and 21,402 MiB peak per
  GPU.
- **Qwen 2.5 72B Instruct AWQ** passed on Rig 2 with 4 × RTX 4090 in both
  placements: TP4 measured 57.8 token/s (257.0 concurrent) and PP4 measured
  22.3 token/s (168.5 concurrent), with 3,855-token live context. TP4 is the
  measured higher-throughput placement.
- **Qwen3 Coder 30B A3B Instruct FP8** passed on 2 × RTX 4090 TP2: 188.4
  token/s, 202.2 decode token/s, 389.3 concurrent token/s, 3,834-token tested
  context and 22,334 MiB peak per GPU.
- **Ollama** now exposes five verified shared-cache models: Qwen 2.5 0.5B,
  Qwen3 8B, Qwen 2.5 Coder 7B, DeepSeek R1 Distill 7B and Mistral 7B. Each
  uses the root-owned read-only hard-linked store and verified `manifests-v2`
  links. DeepSeek R1 uses a 2,048-token reasoning output budget; its final Rig
  4 run completed with visible content and measured 158.3 token/s.

No model is advertised from a name, aggregate VRAM figure or generic CUDA
qualification alone. Failed attempts remain under
[`evidence/phase3d-failures/`](evidence/phase3d-failures/) and were not turned
into catalog rows.

### Image and video

- **FLUX.2 Klein 4B FP8** is qualified on Rig 3, 1 × RTX 5080: Fast
  1024×1024 in 6.52 s, Balanced 1344×768 in 3.51 s, High 768×1344 in 4.52 s
  and image edit in 5.02 s, with 14,836 MiB peak and zero workspace model
  bytes.
- **Wan 2.2 TI2V 5B** is qualified on Rig 2, 1 × RTX 4090: 832×480, 49-frame
  text-to-video in 37.07 s and image-to-video in 23.05 s, with decoded
  VP9/WebM output, 23,164 MiB peak and zero workspace model bytes.
- Existing SDXL Base 1.0, Stable Diffusion 1.5 and Wan 2.1 1.3B workflows
  remain available with their prior exact evidence.
- FLUX.1 Dev, Wan 2.x 14B/A14B, LTX-Video successors, HunyuanVideo, 720p Wan
  2.2 and ComfyUI inpainting/outpainting/ControlNet/LoRA workflows are not
  enabled because they lack a closed commercial/runtime/manifest/VRAM and
  output qualification.

### Audio transcription

Whisper Large v3 is qualified on every marketed GPU family (Rig 1 4080 and
4080 SUPER, Rig 2 4090, Rig 3 and Rig 4 5080). The guided workspace supports
drag-and-drop audio, Romanian or automatic language detection, timestamped
segments, TXT/SRT/VTT downloads and SHA-256 verification. The final image pins
faster-whisper 1.2.1, CTranslate2 4.9.4 and PyAV 18.1.1; the original stale
PyAV failure is retained as a non-deployable failure record.

### Training and fine-tuning

Two profiles are exposed under **Training & Fine-Tuning**:

- **PyTorch — Fine-Tuning**, built on the signed Phase 3D PyTorch overlay with
  PEFT 0.22.0, TRL 1.20.0, Transformers 5.27.1, Datasets 5.2.0,
  Accelerate 1.16.0 and bitsandbytes 0.51.0;
- **JupyterLab — Fine-Tuning**, built on the signed Phase 3D JupyterLab
  overlay with the pinned `finetune_lora.ipynb` notebook.

Qwen3 0.6B LoRA, QLoRA and the Jupyter notebook were exercised with real
CUDA training. Loss progressed from 6.92 → 4.51 (LoRA), 7.43 → 4.91 (QLoRA) and
6.92 → 4.56 (notebook); checkpoint-8 was resumed to step 12, adapter logits
changed, adapter files were saved, base weights stayed read-only and no base
model copy appeared in `/workspace`.

## Shared model cache

All approved artifacts are pinned in `models/cache/*.json` with exact upstream
revisions, file sizes and SHA-256 checksums. The cache includes Hugging Face
repositories and content-addressed Ollama OCI stores. Model cache data remains
owner-managed, host-local, read-only and excluded from customer SSD quota.

- 17 manifests passed upstream manifest verification:
  [`evidence/phase3d-cache-manifest-verification.json`](evidence/phase3d-cache-manifest-verification.json).
- Ollama tag-to-digest and license-blob verification:
  [`evidence/phase3d-ollama-cache-manifest-verification.json`](evidence/phase3d-ollama-cache-manifest-verification.json).
- Ollama blobs are hard-linked into `/run/coresome/ollama-models`; model files
  are not copied into `/workspace`, and v2 manifest links point to immutable
  content-addressed blobs.
- Before production deployment every host had at least 1.2 TB of usable local
  disk headroom, and the model-cache budgets left capacity for customer
  packages and infrastructure.

## Model-first recommendations

The Coresome Apps catalog now surfaces the new categories without exposing
infrastructure jargon in the primary flow. The model-first wizard shows only
measured configurations, including GPU count, VRAM, CPU/RAM, location, current
availability, exact hourly price, precision, context and measured performance.
It labels recommended, lowest-cost and higher-performance configurations and
keeps the GPU-first Ubuntu + CUDA path available for customers who bring their
own software and models.

`vllm-dp-cuda` and `vllm-multigpu-cuda` are runtime-only hidden profiles. They
cannot be selected as applications; they are referenced only by exact model
configurations. This preserves `require_same_numa=1` for the generic vLLM
profile on Rigs 3 and 4 while allowing the measured independent-replica counts
to use all allocated GPUs without claiming NCCL or a unified memory pool.

## Public SSH

### Architecture

`coresome-public-ssh.service` is a dedicated unprivileged SSH-2 ingress at
`31.97.46.227:2222` with the stable host key
`SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs`. It speaks only to a
peer-UID-checked Unix broker socket; the gateway resolves an opaque
`cs-<20 hex>` route through the commercial service and a short-lived
control-plane access lease, then reaches only the selected workload through
the VPS's loopback Tailscale SOCKS5 endpoint.

Client input never chooses a destination. The public ingress has no Docker
socket, host SSH, private Tailscale management route, database credentials or
admin token. Password and keyboard-interactive authentication are disabled.
Only `session` channels and shell/exec/PTY/SFTP requests are forwarded; direct
TCP, reverse TCP, stream-local, agent, X11, global and unknown requests are
rejected. The workload `sshd` independently keeps `DisableForwarding=yes`.

### Authentication and lifecycle

- Customers register only public keys through **Account → SSH Keys**. The UI
  validates supported key formats and displays key name, SHA-256 fingerprint,
  creation date, copy and revoke controls.
- The customer private key stays on the customer device. Each backend session
  uses a fresh deployment-scoped short-lived ED25519 credential.
- The public ingress verifies the deployment's per-instance workload host key
  before opening the backend session. Both ingress and workload fingerprints
  are shown on the instance page.
- Stop, Restart, Terminate, account suspension and key revocation revoke
  grants/leases and close active sessions. A key added later works on the next
  connection without recreating the instance. Browser login remains
  independent of key revocation.
- The route is unique to one deployment and is never reused for another.
  Stale ports, IPs or delayed agent events cannot authorize a different
  customer.

### Customer workflow

The running instance page has a **Connect to this instance** section with the
actual `ssh -p 2222` command, SCP example, SFTP command, VS Code SSH config,
host-key fingerprints and copy buttons. Browser Terminal, File Manager,
JupyterLab, ComfyUI, Ollama and Audio remain available without a personal SSH
key. The public SSH commands use the real deployment route from the database,
not placeholders.

SCP, SFTP, recursive directory transfer, 64 MiB SHA-256 transfers, forwarding
denials, key revocation/restore, two-account isolation, Stop/Start, Restart,
account suspension, gateway restart and termination were tested over the
direct public IPv4 path from Rig 2. VS Code Remote SSH passed the complete
headless transport contract: strict host-key verification, remote server
bootstrap, `/workspace` editing persistence, reconnect, Python/CUDA execution
and disabled forwarding. Desktop Electron GUI automation was not performed
and is an explicit test limitation.

The original acceptance evidence is
[`evidence/phase3d-public-ssh.json`](evidence/phase3d-public-ssh.json); the
miner-preservation evidence is
[`evidence/phase3d-public-ssh-mining-preservation.json`](evidence/phase3d-public-ssh-mining-preservation.json).
After the final commercial and gateway releases were installed, the same
external two-account acceptance was run again with `--restart-gateway`; it
passed and closed with zero active grants or leases:
[`evidence/phase3d-public-ssh-postdeploy.json`](evidence/phase3d-public-ssh-postdeploy.json).

## Browser acceptance

The final browser run against the deployed release passed with zero CSP
violations. It captured light/dark and desktop/mobile views for the Apps
catalog, vLLM model-first configurations, Audio & Transcription, FLUX.2,
JupyterLab fine-tuning, SSH Keys and the instance Connect card. It also
performed a browser-only 1-GPU deployment, added a public key after READY,
verified the actual public SSH command and ingress fingerprint, then
terminated the instance and revoked only the temporary key.

Evidence: [`evidence/phase3d-browser-acceptance.json`](evidence/phase3d-browser-acceptance.json).
Screenshots: [`screenshots/phase3d`](../screenshots/phase3d).

## Validation and tests

- `python3 -m unittest discover -q`: **230 tests passed**.
- `npm --prefix web run build`: passed for both commercial and workspace
  bundles.
- The qualification harness executed every image, video, audio, Ollama, vLLM,
  LoRA, QLoRA and Jupyter notebook probe through the real scheduler and exact
  CDI GPU UUIDs.
- Every successful allocation verified read-only shared cache, exact GPU
  visibility, genuine CUDA or application execution, termination and miner
  preservation; active public-SSH tests also verified route revocation and
  zero leftover grants/leases after cleanup.
- All 20 GPUs were returned to their independent mining units after browser
  and deployment validation.

## Production rollout and rollback

Before the commercial and gateway rollout, a consistent encrypted control-plane
backup and live restore drill passed:

- backup: `/var/backups/coresome/vps/control-plane-20261219T225922Z.tar.gz.gpg`
  on Rig 2;
- integrity: SQLite `ok`, 4 hosts and 20 GPUs restored, zero active claims;
- commercial and gateway SQLite snapshots were taken on the VPS in
  `/var/backups/coresome-phase3d/20261219T230329Z/`, both with `integrity:
  ok` and SHA-256 recorded in the deployment log.

Deployed releases:

| Component | Release / state |
|---|---|
| Commercial service | `phase3d-07e7171-commercial` |
| Browser gateway | `phase3d-07e7171-gateway` |
| Public SSH ingress | active; existing host key and listener preserved |
| Control plane | existing release retained |
| Host agents | `0.4.13` on Rig 1, Rig 2, Rig 3 and Rig 4 |
| Public endpoint | `31.97.46.227:2222` |

The protected `zle-prod` containers kept their original identities:
`27f3c9f251b1 zle-prod-app-1`, `66e392389e1f zle-prod-caddy-1` and
`d9ae6154d8f2 zle-prod-postgres-1`. `zecelaexamene.ro` returned HTTP 200. No
rig reboot, driver/kernel change, Docker daemon restart, global prune or
unrelated workload restart was performed.

The consolidated deployment record, backup digests, fleet state, catalog
counts and final browser/SSH evidence references are in
[`evidence/phase3d-production-rollout.json`](evidence/phase3d-production-rollout.json).

## Remaining limitations and launch gates

- Native Docker, even with read-only root, seccomp, AppArmor, reduced
  capabilities, exact CDI UUIDs and encrypted workspaces, shares the host
  kernel, NVIDIA driver and rootful Docker trust boundary. Coresome remains
  trusted-internal for this phase.
- NVIDIA-supported GPU reset/sanitization is not implemented; workloads that
  require verified hardware erase remain prohibited. Shared-Kernel/NVIDIA TCB,
  independent security review, registry ACL/HSM hardening and PostgreSQL/HA
  remain separate launch gates.
- Public SSH is narrowly scoped and publicly tested, but public SSH passing is
  not a claim that hostile multi-tenancy or DDoS/edge protection is complete.
- Cross-NUMA NCCL for tensor/pipeline execution remains prohibited on Rig 3 and
  Rig 4. Independent data-parallel replicas are offered only for measured
  counts and are explicitly labelled.
- No NAS, cross-host volume, cross-host model sharding or client-controlled
  network destination was introduced.
- FLUX.1 Dev, larger Wan/LTX/Hunyuan video models, additional unmeasured
  quantizations and unreviewed model families remain disabled.
- Desktop Electron GUI automation for VS Code Remote SSH was not performed;
  the headless transport and reconnect contract passed.
