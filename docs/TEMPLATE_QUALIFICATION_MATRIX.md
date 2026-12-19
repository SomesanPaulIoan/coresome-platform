# Template Qualification Matrix

Date: 2026-12-19 UTC

## Acceptance rule

A template is selectable only when one active `internal-qualified` record
matches all of:

- physical host;
- exact NVIDIA GPU model;
- requested GPU count;
- shared-PCIe and shared-IOMMU topology allowances;
- same-NUMA requirement when recorded;
- host online state and current guaranteed package capacity;
- NVIDIA driver range;
- CUDA and template version;
- signed registry manifest digest;
- host-local resolved Docker image ID;
- CPU, RAM and local encrypted SSD package.

The catalog, compatibility endpoint, quote service, deploy transaction,
scheduler and host agent call the same rule evaluator. Unknown or unmeasured
combinations fail closed.

## Signed image identities

| Template | Registry manifest digest | Rig 1–2 containerd `.Id` | Rig 3–4 overlay2 `.Id` |
|---|---|---|---|
| Ubuntu + CUDA | `sha256:460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66` | same manifest ID | `sha256:5f6fe5c90d9aee0e3b79607565fd458544c2f9c0f2cdc4a8d35852e00e07e46d` |
| PyTorch + CUDA | `sha256:7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70` | same manifest ID | `sha256:b881ee271be481c1d9bee8d59c320c1ff636471722673262f700e609a6e063ea` |
| JupyterLab | `sha256:5c672f53c5b5a4acdd575f0d4ec640cd7c9203e53f1df4fafc19d65a61b1488d` | same manifest ID | `sha256:d291a76bea0c769612cc56d684d7cd989789d94b9e3785d17d6b37e9fa4e9b53` |
| vLLM | `sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929` | same manifest ID | `sha256:5f47e78b6daea564906b18c2dbc4a362cd0d438d15f72b2cf6f78f7c0370a8b7` |
| ComfyUI — Image Generation | `sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc` | same manifest ID | `sha256:aa6380398b3d52b67e7f1ae2c4e15bef4679c2e1235236f37edcb7e34a856750` |
| ComfyUI — Video Generation | `sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc` | same manifest ID | `sha256:aa6380398b3d52b67e7f1ae2c4e15bef4679c2e1235236f37edcb7e34a856750` |
| Ollama | `sha256:2146e395126c088b8be21a8522828ec3c21a31cd737b7bc4e5d38e27ef55b8fc` | same manifest ID | `sha256:d8f4e6908cdc7ca692a6dff1417d87d88a343e133a3097cdcca7660558b6f547` |
| Audio Transcription | `sha256:9bc5682b35b165d8e5dd534e18d839c24ce620619946cf13f273e7b181158816` | same manifest ID | `sha256:8712d9d0caa88e8f35c218baf4cc2c570214c582939c49d0d4cc4c2781ff6041` |
| PyTorch — Fine-Tuning | `sha256:644e03ca22761a95bfa6ec818e11fbd59c14a60b433c54775629605c11cffed3` | same manifest ID | `sha256:8c661d298d3f8a93635f5cc99b2cd2f6f48d90f2b818eea02040a587865c5a00` |
| JupyterLab — Fine-Tuning | `sha256:676ebd83f0a9f2effa2c58d2e7446dd39b1620de3ccee5733122180277b3a0fa` | same manifest ID | `sha256:fed858e3ed3a04298cddbb782031163c0c7fc95970f2a12c78d566b5a28d6e4d` |

All are signed with the Coresome local verification key and have verified SPDX
SBOM attestations.

## Current measured scopes

All rows below are active `internal-qualified` scopes. The driver qualification
bound is `>=580.178.04 <581.0.0`; Rigs 1–3 run `580.178.04`, Rig 4 runs
`580.196.07`.

| Template | Host | GPU family | Count | CUDA/template | Topology / max evidence |
|---|---|---|---:|---|---|
| Ubuntu + CUDA | Rig 1 | mixed RTX 4080 / 4080 SUPER | 1–4 | 12.8.1 / phase2b2 | Every same-host count passed, including exact mixed pricing |
| Ubuntu + CUDA | Rig 2 | RTX 4090 | 1–5 | 12.8.1 / phase2b2 | Every count through all five GPUs passed |
| Ubuntu + CUDA | Rig 3 | RTX 5080 | 1–6 | 12.8.1 / phase2b2 | Every count through all six GPUs passed |
| Ubuntu + CUDA | Rig 4 | RTX 5080 | 1–5 | 12.8.1 / phase2b2 | Single, dual and five-GPU packages |
| PyTorch + CUDA | Rig 1 | RTX 4080 | 1 | 12.8 / phase2b2 | Full library, CUDA arithmetic and workspace venv |
| PyTorch + CUDA | Rig 1 | RTX 4080 SUPER | 1–3 | 12.8 / phase2b2 | Single, dual and three-GPU NCCL packages |
| PyTorch + CUDA | Rig 2 | RTX 4090 | 1–4 | 12.8 / phase2b2 | Single, dual and four-GPU NCCL packages |
| PyTorch + CUDA | Rig 3 | RTX 5080 | 1–3 | 12.8 / phase2b2 | Same-NUMA required; dual and three-GPU NUMA 2 passed; shared-IOMMU pair passed |
| PyTorch + CUDA | Rig 4 | RTX 5080 | 1–2 | 12.8 / phase2b2 | Same-NUMA required; NUMA 2 pair passed |
| JupyterLab | Rig 1 | RTX 4080 | 1 | 12.8 / phase2b2 | Notebook, library imports and pip check passed |
| JupyterLab | Rig 1 | RTX 4080 SUPER | 1–3 | 12.8 / phase2b2 | Notebook plus multi-GPU NCCL passed |
| JupyterLab | Rig 2 | RTX 4090 | 1–4 | 12.8 / phase2b2 | Notebook plus multi-GPU NCCL passed |
| JupyterLab | Rig 3 | RTX 5080 | 1–3 | 12.8 / phase2b2 | Same-NUMA required; NUMA 2 scopes passed |
| JupyterLab | Rig 4 | RTX 5080 | 1–2 | 12.8 / phase2b2 | Same-NUMA required; NUMA 2 scopes passed |
| vLLM | Rig 1 | RTX 4080 | 1 | 13.0 / phase2b2 | Qwen inference and authenticated loopback server |
| vLLM | Rig 1 | RTX 4080 SUPER | 1–2 | 13.0 / phase2b2 | Single and TP2/NCCL Qwen inference |
| vLLM | Rig 2 | RTX 4090 | 1–2 | 13.0 / phase2b2 | Single and TP2/NCCL Qwen inference |
| vLLM | Rig 3 | RTX 5080 | 1–2 | 13.0 / phase2b2 | Same-NUMA required; single and TP2/NCCL passed |
| vLLM | Rig 4 | RTX 5080 | 1–2 | 13.0 / phase2b2 | Same-NUMA required; single and TP2/NCCL passed |
| ComfyUI Image | Rig 1 | RTX 4080 / 4080 SUPER | 1 | 12.8 / phase3c | SD 1.5 and shared-cache SDXL 1024 px T2I/I2I passed |
| ComfyUI Image | Rig 2 | RTX 4090 | 1 | 12.8 / phase3c | SD 1.5 plus shared-cache SDXL 1024 px passed |
| ComfyUI Image | Rig 3 | RTX 5080 | 1 | 12.8 / phase3c | Shared-cache SDXL 1024 px passed |
| ComfyUI Image | Rig 4 | RTX 5080 | 1 | 12.8 / phase3c | Shared-cache SDXL 1024 px passed |
| ComfyUI Video | Rig 1 | RTX 4080 / 4080 SUPER | 1 | 12.8 / phase3c | Existing qualified scope on the renewed signed image |
| ComfyUI Video | Rig 2 | RTX 4090 | 1 | 12.8 / phase3c | Wan 2.1 1.3B WebM smoke passed on new image |
| ComfyUI Video | Rig 3 | RTX 5080 | 1 | 12.8 / phase3c | Existing qualified scope on the renewed signed image |
| ComfyUI Video | Rig 4 | RTX 5080 | 1 | 12.8 / phase3c | Existing qualified scope on the renewed signed image |
| Ollama | Rig 1 | RTX 4080 | 1 | 12.8.1 / phase3b | Qwen 2.5 0.5B, 100% GPU inference passed |
| Ollama | Rig 1 | RTX 4080 SUPER | 1 | 12.8.1 / phase3b | Qwen 2.5 0.5B, 100% GPU inference passed |
| Ollama | Rig 2 | RTX 4090 | 1 | 12.8.1 / phase3b | Qwen 2.5 0.5B, 100% GPU inference passed |
| Ollama | Rig 3 | RTX 5080 | 1 | 12.8.1 / phase3b | Qwen 2.5 0.5B, 100% GPU inference passed |
| Ollama | Rig 4 | RTX 5080 | 1 | 12.8.1 / phase3b | Qwen 2.5 0.5B, 100% GPU inference passed |

## Topology safety finding

Rig 3 and Rig 4 contain multi-NUMA RTX 5080 systems. Live testing found:

- Rig 3 cross-NUMA pair (`GPU-15f5...` + `GPU-2804...`) caused rank 0 to
  segfault inside the NVIDIA driver during NCCL `all_reduce`; kernel logs show
  NVRM allocation failure and `libcuda.so.580.178.04`.
- The same failure reproduced with the legacy PyTorch `2.9.1` image, so it is
  a host/topology/driver constraint rather than a regression from PyTorch
  `2.10.0`.
- Rig 3 same-NUMA 2- and 3-GPU sets passed NCCL at 3.87–4.41 GB/s.
- Rig 3's shared-IOMMU pair on NUMA 2 passed at 3.83 GB/s.
- Rig 4's same-NUMA pair passed at 3.88 GB/s; its forced five-GPU cross-NUMA
  set failed.
- Rig 1 and Rig 2 multi-GPU NCCL passed at their maximum feasible package
  counts.

The qualification record therefore keeps `require_same_numa=1` for PyTorch,
Jupyter and the generic `vllm-cuda` and distributed `vllm-multigpu-cuda`
profiles on Rigs 3 and 4. Independent data-parallel replicas use the separate,
hidden `vllm-dp-cuda` profile only for exact counts that were measured without
inter-GPU NCCL. The commercial catalog evaluator, deploy-time scheduler and
host agent enforce the exact template rule. It cannot be overridden by a
client request.

## Explicitly unsupported or unqualified combinations

- Generic Ubuntu + CUDA exposes every measured same-host count through the
  real physical maximum, but does not promise distributed NCCL.
- PyTorch and Jupyter are disabled above three GPUs on Rig 3 and above two
  GPUs on Rig 4 because no measured same-NUMA set exists.
- Generic vLLM on Rigs 3–4 remains limited to same-NUMA sets. The measured
  `vllm-dp-cuda` counts are explicit independent replicas and never distribute
  one model across GPUs.
- AWQ and FP8 vLLM serving are enabled only on the exact host/GPU/count rows
  in migration `019`; other quantizations are not inferred.
- Rig 2 GPU `81` (`GPU-4d894d9b-859c-f833-0513-6f42e8c491be`) passed the
  Phase 3C sustained canary and is commercially qualified; its historical
  Remapped Rows counter remains a monitored diagnostic.
- Rig 1 has one RTX 4080 and three RTX 4080 SUPER GPUs; requests beyond the
  hardware or guaranteed package count are rejected.
- Jupyter has no direct browser ingress and no unauthenticated listener. For
  approved private accounts it is reachable only through the authenticated,
  isolated Coresome Jupyter gateway; public exposure remains disabled.
- Open WebUI and the additional candidate applications remain disabled until
  their ingress, image, model and hardware qualification blockers are closed.
- The retired legacy `comfyui` placeholder remains inactive; only the signed
  `comfyui-image` and `comfyui-video` profiles are catalog entries.
- Legacy Phase 1 catalog rows are inactive. Their images remain cached only
  for rollback.

## Qualification evidence

The 2026-12-18 acceptance run executed 48 controlled allocations through the
real control API: 14 Ubuntu cases, 13 final PyTorch cases, 12 JupyterLab cases
and 9 vLLM cases. Each checked exact allocated GPU count, driver/model match,
preinstalled tools/libraries, required computation, cleanup and unaffected
mining-container identities/power limits.

Additional live evidence:

- a clean Qwen2.5-7B-Instruct BF16 dual-GPU inference run on Rig 4;
- interrupted-download recovery using Qwen2.5-0.5B-Instruct;
- a commercial-dashboard Site D two-GPU journey with the new PyTorch image,
  workspace persistence, exact pricing, SCP/SFTP, Qwen inference and
  termination.

Phase 3B adds 15 one-GPU qualification runs through the staging commercial
catalog and production scheduler: ComfyUI Image, ComfyUI Video and Ollama on
RTX 4080, RTX 4080 SUPER, RTX 4090 and both RTX 5080 hosts. Each run verified
the exact host scope, model manifest, GPU device visibility, CUDA process
evidence, telemetry, output or inference, termination and miner recovery.
Creative file-transfer tests additionally covered drag-and-drop, chunked
speed/progress, forced interruption and resume, cancellation/retry, ZIP
streaming, File Manager integration, and image/video previews. See
[`PHASE_3B_REPORT.md`](PHASE_3B_REPORT.md).

Phase 3C adds 36 fleet CUDA/count cases, the Rig 2 RTX 4090 remediation canary,
five SDXL scopes, Qwen 7B TP2, DeepSeek R1, SD1.5/Wan image smokes, the
four-host commercial lifecycle matrix, two-account storage isolation and the
real browser acceptance. See [`PHASE_3C_REPORT.md`](PHASE_3C_REPORT.md) and
[`FLEET_QUALIFICATION_MATRIX.md`](FLEET_QUALIFICATION_MATRIX.md).

Phase 3D adds exact model configurations in migration `019` for FLUX.2 Klein
4B, Wan 2.2 TI2V 5B, Whisper Large v3, five Ollama models, Qwen3 14B/32B AWQ,
Qwen 2.5 72B AWQ, Qwen3 Coder 30B FP8, PyTorch LoRA/QLoRA and the JupyterLab
fine-tuning notebook. Multi-GPU evidence includes DP2/DP3/DP5 on RTX 4090,
TP2/TP4/PP4 on RTX 4090, DP2/DP3 on RTX 4080 SUPER, and DP2/DP3/DP4/DP5/DP6 on
RTX 5080. All 20 GPUs remained independently eligible for generic rental. See
[`PHASE_3D_REPORT.md`](PHASE_3D_REPORT.md) and
[`MULTI_GPU_BENCHMARKS.md`](MULTI_GPU_BENCHMARKS.md).
