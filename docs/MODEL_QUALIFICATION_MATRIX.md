# Phase 3C Model Qualification Matrix

This matrix separates implemented catalog/cache capability from measured
deployment qualification. A blank or pending cell is not deployable.

## Existing qualified evidence

| Runtime | Model | Rig 1 RTX 4080 / 4080 SUPER | Rig 2 RTX 4090 | Rig 3 RTX 5080 | Rig 4 RTX 5080 | Evidence |
|---|---|---|---|---|---|---|
| ComfyUI Image | Stable Diffusion 1.5 | 1 GPU each | 1 GPU | 1 GPU | 1 GPU | Phase 3B text-to-image, image-to-image, upscale, downloads, cleanup |
| ComfyUI Video | Wan 2.1 T2V 1.3B | 1 GPU each | 1 GPU | 1 GPU | 1 GPU | Phase 3B bounded WebM generation and GPU process VRAM |
| Ollama | Qwen 2.5 0.5B | 1 GPU each | 1 GPU | 1 GPU | 1 GPU | Phase 3B 100% GPU and generated responses |
| vLLM | Qwen 2.5 0.5B Instruct | 1 or 2 same-host GPUs | 1 or 2 same-host GPUs | 1 or 2 same-NUMA GPUs | 1 or 2 same-NUMA GPUs | Phase 2B.2 authenticated generation and NCCL TP2 |
| PyTorch | Qwen 2.5 7B Instruct | — | — | — | 2 same-NUMA GPUs | Phase 2B.2 BF16 inference, 19.52 tok/s measured |

The PyTorch Qwen 2.5 7B result is historical runtime evidence. Its Phase 3C
shared-cache deployment path must still pass a live canary before the catalog
row is activated.

## Phase 3C shared-cache candidates

| Runtime | Model | GPU scope candidate | Required checks before activation |
|---|---|---|---|
| ComfyUI Image | SDXL Base 1.0 | 1 × RTX 4080/4080 SUPER/4090/5080 | Shared mount, 1024 px text-to-image, image-to-image, peak VRAM, duration, output checksum, direct/ZIP download |
| vLLM | Qwen 2.5 Coder 7B | 1 × RTX 4090; 2 same-NUMA GPUs | Cache mount, unauthenticated denial, authenticated coding generation, NCCL/TP2, VRAM, throughput, cleanup |
| vLLM | DeepSeek R1 Distill Qwen 7B | 1 × RTX 4090; 2 same-NUMA GPUs | Same as above plus reasoning output and memory measurements |
| vLLM | Qwen 2.5 7B Instruct | 1 × RTX 4090; 2 same-NUMA GPUs | vLLM-specific serving/TP2 evidence; PyTorch evidence alone is insufficient |
| ComfyUI Image | FLUX.1 schnell FP8 | 1 × RTX 4090 | Native ComfyUI workflow, text encoders/VAE, shared-cache publication, VRAM, output checks, license review |
| ComfyUI Video | Wan 2.2 TI2V 5B | 1 × RTX 4090 candidate | Native workflow, 24 GB VRAM measurement, text/image-to-video output, load time |

## Hardware/topology constraints

- No multi-host allocation.
- No cross-NUMA RTX 5080 PyTorch, JupyterLab or vLLM allocation.
- vLLM TP above two GPUs is not qualified.
- Aggregate VRAM requires measured tensor/pipeline support and model-specific
  activation/KV-cache headroom.
- Shared PCIe/IOMMU grouping is recorded as topology information; native
  Docker remains trusted-internal and does not claim hardware sanitization.

The final live results and measured numbers for any newly activated row are
recorded in `PHASE_3C_REPORT.md` and `docs/evidence/phase3c-live-summary.json`.
