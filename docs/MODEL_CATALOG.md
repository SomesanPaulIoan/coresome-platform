# Phase 3C AI Model Catalog

The commercial `model_catalog` table is the authoritative metadata source for
model-first recommendations. It records family, version, workload, license,
artifact bytes, precision, required and recommended VRAM, supported GPU
families, supported GPU counts, runtime compatibility, context or generation
limits, measured benchmarks, cache ID and qualification state.

Only rows with `qualification_state = 'qualified'` and a live compatible
configuration are deployable. Pending and disabled rows stay visible to
administrators and may be shown to customers with an explicit blocker; they
are never selectable by the deployment wizard.

## Qualified at Phase 3C release

| Application | Model | Precision | Qualified scope | Cache |
|---|---|---|---|---|
| ComfyUI Image | Stable Diffusion 1.5 | FP16 | All four marketed GPU families, 1 GPU | Customer workspace |
| ComfyUI Video | Wan 2.1 T2V 1.3B | FP16 + FP8 text encoder | All four marketed GPU families, 1 GPU | Customer workspace |
| Ollama | Qwen 2.5 0.5B | Ollama quantized | All four marketed GPU families, 1 GPU | Ollama-managed |
| vLLM | Qwen 2.5 0.5B Instruct | BF16 | All four marketed GPU families, 1 or 2 same-host GPUs | Customer workspace / model profile |

These rows preserve the evidence already measured in Phase 2B.2 and Phase 3B.
No new advanced model is marked qualified merely because its manifest or
catalog row exists.

## Qualification candidates

| Family | Models and intended use | Current state |
|---|---|---|
| Stable Diffusion XL | SDXL Base 1.0, image generation and image-to-image | Pinned 6.94 GB artifact and manifest; live VRAM/output qualification pending |
| FLUX | FLUX.1 schnell FP8, high-quality text-to-image | 24 GB single-GPU workflow candidate; official upstream is gated and no shared-cache manifest is published |
| Wan | Wan 2.2 TI2V 5B, text/image-to-video | 24 GB single-GPU candidate; native workflow and VRAM pending |
| Qwen Coder | Qwen 2.5 Coder 7B instruct | Pinned shared manifest; vLLM single/TP2 and Ollama qualification pending |
| Qwen general | Qwen 2.5 7B and 14B instruct | 7B BF16 was measured in PyTorch on 2×RTX 5080; vLLM serving remains pending |
| DeepSeek R1 Distill | DeepSeek R1 Distill Qwen 7B | Pinned shared manifest; vLLM serving and reasoning quality checks pending |
| Larger language models | Qwen 2.5 32B, 72B; Mistral Small 3.2 24B | Metadata only where fleet aggregate VRAM, quantization and exact topology remain unmeasured |

Qwen 2.5 72B BF16 is disabled for the current fleet: five RTX 4090 GPUs
provide 120 GiB aggregate, below the practical BF16 requirement, and
quantized vLLM serving is not qualified.

## Selection rules

- GPU memory is always physically distributed; aggregate VRAM is never
  presented as a single unified pool.
- Cross-NUMA RTX 5080 execution remains prohibited for PyTorch, JupyterLab and
  vLLM.
- vLLM tensor parallelism remains limited to the measured maximum of two GPUs
  until a new exact topology qualification passes.
- A cached model is offered only when that exact revision is verified on the
  candidate host.
- Required base weights are prepared before customer deployment. Optional
  customer-initiated custom downloads in a running session remain billable
  and visibly disclosed.
