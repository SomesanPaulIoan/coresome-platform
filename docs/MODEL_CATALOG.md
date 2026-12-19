# Phase 3C AI Model Catalog

The commercial `model_catalog` table is the authoritative metadata source for
model-first recommendations. It records family, version, workload, license,
artifact bytes, precision, required and recommended VRAM, supported GPU
families, GPU counts, runtime compatibility, tested context or generation
limits, benchmarks, cache ID and qualification state.

Only rows with `qualification_state = 'qualified'` and a live compatible
configuration are deployable. Pending and disabled rows stay visible to
administrators with an explicit blocker and are never selectable by the
deployment wizard.

## Qualified at Phase 3C release

| Application | Model | Precision | Qualified scope | Cache | Measured result |
|---|---|---|---|---|---|
| ComfyUI Image | Stable Diffusion XL Base 1.0 | FP16 | 1 GPU on RTX 4080, 4080 SUPER, 4090 and both RTX 5080 hosts | `sdxl-base-1.0`, read-only | 1024 px T2I 6.82–10.19 s; I2I 2.65–3.17 s; 7.24–9.79 GiB peak |
| ComfyUI Image | Stable Diffusion 1.5 | FP16 | 1 GPU; new Phase 3C image revalidated on RTX 4090 | Customer download | 256 px T2I 7.06 s, 512 px I2I/upscale about 1.1 s |
| ComfyUI Video | Wan 2.1 T2V 1.3B | FP16 + FP8 text encoder | 1 GPU; new Phase 3C image revalidated on RTX 4090 | Customer download | 9-frame bounded WebM in 11.25 s; 10.22 GiB peak |
| Ollama | Qwen 2.5 0.5B | Ollama quantized | 1 GPU across all marketed families | Ollama-managed | Phase 3B chat and GPU process evidence |
| vLLM | Qwen 2.5 0.5B Instruct | BF16 | 1 or 2 GPUs under the measured template scopes | Customer workspace | Phase 2B.2 authenticated generation and TP2 |
| vLLM | Qwen 2.5 7B Instruct | BF16 | 2 × RTX 4080 SUPER on Rig 1, TP2 | `qwen2.5-7b-instruct`, read-only | 53.05 s load, 46.91 tokens/s, 13.99 GiB per GPU |
| vLLM | DeepSeek R1 Distill Qwen 7B | BF16 | 1 × RTX 4090 on Rig 2 | `deepseek-r1-distill-qwen-7b`, read-only | 49.05 s load, 62.88 tokens/s, 20.93 GiB peak |

The shared-cache vLLM checks also verified offline resolution, read-only
weights, an authenticated API with unauthenticated `401`, genuine GPU compute
processes, zero model-weight copies in `/workspace`, termination, and mining
restoration. Detailed evidence is linked from
[`MODEL_QUALIFICATION_MATRIX.md`](MODEL_QUALIFICATION_MATRIX.md).

## Qualification candidates and disabled entries

| Family | Models and intended use | Current state |
|---|---|---|
| FLUX | FLUX.1 schnell FP8, high-quality text-to-image | 24 GB single-GPU candidate; gated upstream requires an approved cache manifest and native workflow qualification |
| Wan | Wan 2.2 TI2V 5B, text/image-to-video | 24 GB single-GPU candidate; artifact pin, VRAM and workflow qualification pending |
| Qwen Coder | Qwen 2.5 Coder 7B Instruct | Pinned shared manifest; vLLM serving qualification pending |
| Qwen larger | 14B, 32B and 72B Instruct | No tested vLLM topology with sufficient activation and KV-cache headroom yet |
| Mistral | Mistral Small 3.2 24B | Pending artifact pin and multi-GPU vLLM qualification |

Qwen 2.5 72B BF16 remains disabled: the current five-4090 host has 120 GiB
aggregate device memory, below the practical BF16 serving requirement, and a
quantized variant has not passed qualification.

## Selection rules

- Device memory is physically distributed. Aggregate VRAM is never presented
  as one unified pool.
- Cross-NUMA RTX 5080 execution remains prohibited for PyTorch, JupyterLab and
  vLLM. Generic Ubuntu + CUDA remains independent per GPU.
- vLLM tensor parallelism is enabled only for exact combinations measured in
  Phase 3C; the existing two-GPU ceiling remains in force.
- A cached model is offered only when the exact immutable revision is verified
  on the selected host.
- Required base weights are prepared before customer compute. Loading weights
  into VRAM, initialization and kernel compilation remain separate truthful
  readiness states.
