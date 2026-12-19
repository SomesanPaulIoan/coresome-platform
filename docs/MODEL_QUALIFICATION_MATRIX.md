# Phase 3C Model Qualification Matrix

Only measured combinations are deployable. Pending and disabled cells are not
product promises. Image and language runtimes are qualified independently from
generic Ubuntu multi-GPU access and from one another.

## Image and video workflows

| Runtime | Model | Rig 1 RTX 4080 | Rig 1 RTX 4080 SUPER | Rig 2 RTX 4090 | Rig 3 RTX 5080 | Rig 4 RTX 5080 | Cache and evidence |
|---|---|---|---|---|---|---|---|
| ComfyUI Image | Stable Diffusion XL Base 1.0 | 1 GPU, passed | 1 GPU, passed | 1 GPU, passed | 1 GPU, passed | 1 GPU, passed | Read-only `sdxl-base-1.0`; five `phase3c-sdxl-*` evidence files |
| ComfyUI Image | Stable Diffusion 1.5 | Existing contract | Existing contract | Passed on Phase 3C image | Existing contract | Existing contract | `docs/evidence/phase3c-comfyui-sd15-rig2.json` |
| ComfyUI Video | Wan 2.1 T2V 1.3B | Existing contract | Existing contract | Passed on Phase 3C image | Existing contract | Existing contract | `docs/evidence/phase3c-comfyui-wan-rig2.json` |

Every SDXL case used the signed immutable ComfyUI registry digest
`sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc`.
The local Docker ID is
`sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc`
on Rigs 1–2 and
`sha256:aa6380398b3d52b67e7f1ae2c4e15bef4679c2e1235236f37edcb7e34a856750`
on Rigs 3–4.

SDXL measurements:

| Scope | 1024×1024 T2I | 1024×1024 I2I | Peak GPU memory | Workspace model bytes |
|---|---:|---:|---:|---:|
| Rig 1 RTX 4080 | 6.82 s | 3.17 s | 7,235 MiB | 0 |
| Rig 1 RTX 4080 SUPER | 7.87 s | 2.65 s | 8,088 MiB | 0 |
| Rig 2 RTX 4090 | 10.19 s | 2.71 s | 7,864 MiB | 0 |
| Rig 3 RTX 5080 | 7.63 s | 2.71 s | 7,442 MiB | 0 |
| Rig 4 RTX 5080 | 8.12 s | 2.71 s | 9,786 MiB | 0 |

Each run verified a non-writable shared checkpoint, a GPU compute process,
PNG dimensions and SHA-256, termination, exact unrelated-miner preservation,
and mining restoration. The new ComfyUI image also passed SD1.5 T2I/I2I/upscale
and bounded Wan T2V output/cleanup checks.

## Language-model serving

| Runtime | Model | Qualified scope | Measured result | Evidence |
|---|---|---|---|---|
| vLLM 0.33.0 | Qwen 2.5 0.5B Instruct BF16 | 1–2 GPUs under existing template scopes | Phase 2B.2 authenticated generation and TP2 | Phase 2B.2 report |
| vLLM 0.33.0 | Qwen 2.5 7B Instruct BF16 | Rig 1, 2 × RTX 4080 SUPER, TP2 | 53.05 s load; 46.91 tokens/s; 13,990 MiB per GPU | `docs/evidence/phase3c-vllm-qwen7b-rig1-tp2.json` |
| vLLM 0.33.0 | DeepSeek R1 Distill Qwen 7B BF16 | Rig 2, 1 × RTX 4090 | 49.05 s load; 62.88 tokens/s; 20,928 MiB peak | `docs/evidence/phase3c-vllm-deepseek-rig2.json` |
| Ollama v0.40.24 | Qwen 2.5 0.5B | 1 GPU across all marketed families | Phase 3B chat, loopback API and GPU evidence | Phase 3B report |

Both new vLLM cases ran with `HF_HUB_OFFLINE=1`, resolved the exact shared
revision, proved weights were non-writable, found zero `.safetensors` files in
the customer workspace, rejected an unauthenticated API request with `401`,
verified a genuine GPU compute process, and restored mining after termination.

## Hardware and topology boundaries

- No multi-host allocation or distributed memory pool is advertised.
- Generic Ubuntu + CUDA independently qualifies every same-host count from one
  through the physical host maximum, including mixed Rig 1 GPUs.
- PyTorch, JupyterLab and vLLM retain `require_same_numa=1` on Rigs 3 and 4
  because cross-NUMA RTX 5080 NCCL remains unqualified.
- vLLM tensor parallelism remains limited to the measured two-GPU topology.
- Qwen 2.5 14B/32B/72B, Mistral Small 24B, Qwen Coder 7B, FLUX and Wan 2.2
  remain non-deployable until their exact artifact, VRAM, topology and output
  checks pass.
- Functional tests do not close the shared-kernel/NVIDIA TCB, GPU
  sanitization, hostile multi-tenant isolation, registry ACL/HSM, PostgreSQL
  or public ingress security blockers.
