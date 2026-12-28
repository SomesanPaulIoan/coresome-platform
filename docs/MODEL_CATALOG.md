# Coresome Model Catalog

Phase 3D update: 2026-12-19 UTC.

The authoritative deployable catalog is now the commercial `model_catalog` and
`model_configurations` data created by
`commercial/migrations/019_phase3d_qualified_models.sql`. The detailed model,
license, revision and runtime review is in
[`ADVANCED_MODEL_CATALOG.md`](ADVANCED_MODEL_CATALOG.md); the measured
performance matrix is in [`MULTI_GPU_BENCHMARKS.md`](MULTI_GPU_BENCHMARKS.md).

A model is deployable only when it has accepted qualification, an
active signed template, a verified read-only cache entry on the selected host,
and a live configuration that matches the exact host, GPU family, GPU count,
precision, context, parallelism and CPU/RAM/storage package.

An active, qualified exact configuration can resolve legacy pending model
metadata. Explicitly disabled models fail the catalog and quote gates. Exact
quotes require the same verified cache entries as deployment. The model
catalog recommends the smallest available tested GPU count and presents
alternatives with their own placement mode and rate. Further hardware
measurements, including the internal five-stage Qwen pipeline run, are in the
[Phase 18 report](PHASE_18_ADVANCED_AI_MODELS_REPORT.md).

## Qualified model summary

| Category | Models |
|---|---|
| Language models (vLLM) | Qwen3 14B AWQ; Qwen3 32B AWQ; Qwen 2.5 72B Instruct AWQ (TP4/PP4); Qwen3 Coder 30B A3B Instruct FP8; retained Qwen 2.5 7B Instruct TP2 and DeepSeek R1 Distill 7B single-GPU scopes |
| Language models (Ollama) | Qwen 2.5 0.5B; Qwen3 8B; Qwen 2.5 Coder 7B; DeepSeek R1 Distill 7B; Mistral 7B, all from the read-only shared OCI store where measured |
| Image generation/editing | FLUX.2 Klein 4B FP8 (Fast/Balanced/High and image edit on RTX 5080); SDXL Base 1.0; Stable Diffusion 1.5 |
| Video generation | Wan 2.2 TI2V 5B text-to-video and image-to-video at 832×480/49 frames; retained Wan 2.1 T2V 1.3B fallback |
| Audio | Whisper Large v3 Romanian and auto-language transcription with TXT/SRT/VTT output on all four GPU families |
| Training and fine-tuning | Qwen3 0.6B LoRA and QLoRA scripts; pinned JupyterLab fine-tuning notebook with checkpoint resume and adapter inference |

## Exact-scope rules

- Aggregate VRAM is physically distributed and is never represented as a
  unified pool.
- The generic `vllm-cuda` template retains `require_same_numa=1` on Rigs 3 and
  4 for tensor/pipeline and generic multi-GPU vLLM use.
- Independent vLLM data-parallel replicas use the separate hidden
  `vllm-dp-cuda` profile only for the exact measured counts: Rig 1 2/3 ×
  4080 SUPER; Rig 2 3/5 × 4090; Rig 3 2/3/4/5/6 × 5080; Rig 4 5 × 5080.
- Distributed vLLM uses `vllm-multigpu-cuda` only for the measured Rig 2
  4 × 4090 TP4/PP4 scope.
- ComfyUI creative models use one GPU per allocation; allocating more GPUs is
  never advertised as distributed generation.
- Generic Ubuntu + CUDA retains independent same-host access to all qualified
  GPU counts and does not restrict customers to catalog models.

## Explicitly unavailable

FLUX.1 Dev, unqualified Wan 2.x 14B/A14B profiles, HunyuanVideo, unmeasured 720p Wan 2.2
and ComfyUI inpainting/outpainting/ControlNet/LoRA workflows remain unavailable
until their commercial terms, pinned runtime, model manifest, VRAM and output
checks pass. No payment or billing behavior was enabled by this catalog.
