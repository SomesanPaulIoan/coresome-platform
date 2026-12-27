# Coresome Advanced Model Catalog

Model review updated 2026-12-27 UTC. The Phase 3D scope below preserves the original measurements alongside the newer creative profiles.

This catalog lists the advanced open-weight models currently approved for the
Coresome fleet. The authoritative deployability source is the commercial
`model_catalog` and `model_configurations` tables in migration `019`. A model
name here is not a compatibility promise for a host, GPU count, precision or
context that is not present in that table.

## Selection and integrity rules

- Exact upstream revisions, file sizes and SHA-256 values are pinned in
  `models/cache/*.json` and verified before publication to a host cache.
- Approved model files live once per host under the root-owned model cache,
  are mounted read-only, and do not consume customer SSD quota.
- Commercial licensing is recorded per model. FLUX.1 Dev and other models with
  unresolved commercial distribution terms remain disabled.
- Quantization formats are never treated as interchangeable. AWQ, FP8,
  BF16/FP16 and Ollama GGUF/Q4_K_M are enabled only where the selected runtime
  and RTX architecture actually executed them.
- Aggregate VRAM is not a unified memory pool. Each configuration records its
  host, GPU family, GPU count, precision, context, placement, CPU/RAM package,
  measured memory and measured performance.

## Large language models — vLLM

Runtime: signed `100.106.202.56:9500/phase2b2/vllm-cuda` manifest
`sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929`
(vLLM 0.33.0, PyTorch 2.14.0+cu130). The container runs the authenticated API
on loopback only, uses bounded CPU thread pools for multi-worker runs, and
mounts approved weights read-only.

| Model | Pinned revision and license | Format / artifact size | Qualified exact scopes |
|---|---|---|---|
| Qwen3 14B AWQ | `Qwen/Qwen3-14B-AWQ` `31c69efc29464b6bb0aee1398b5a7b50a99340c3`; Apache-2.0 | AWQ 4-bit weights, FP16 compute; 9,992,666,255 bytes | Rig 1: 1 × RTX 4080, 1/2/3 × RTX 4080 SUPER; Rig 2: 1/3/5 × RTX 4090; Rig 3: 2/3/4/5/6 × RTX 5080; Rig 4: 5 × RTX 5080. Single-GPU context 2,048 on 16 GiB cards and 4,096 on RTX 4090; DP context 2,048 or 4,096 as recorded by each evidence file. |
| Qwen3 32B AWQ | `Qwen/Qwen3-32B-AWQ` `0499c3ac83fdef8810b907a23894ba91e95eddd8`; Apache-2.0 | AWQ 4-bit weights, FP16 compute; 19,341,507,104 bytes | Rig 2: 2 × RTX 4090, TP2; 4,096 configured context and 3,834-token live context. |
| Qwen 2.5 72B Instruct AWQ | `Qwen/Qwen2.5-72B-Instruct-AWQ` `698703eae6604af048a3d2f509995dc302088217`; Qwen 2.5 License (redistribution notice included; separate terms above 100M MAU) | AWQ 4-bit weights, FP16 compute; 41,607,430,773 bytes | Rig 2: 4 × RTX 4090, TP4 and PP4; 4,096 configured context and 3,855-token live context. TP4 is the measured higher-throughput placement. |
| Qwen3 Coder 30B A3B Instruct FP8 | `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8` `dcaee4d4dfc5ee71ad501f01f530e5652438fde0`; Apache-2.0 | FP8 block-quantized MoE weights, BF16 compute; 31,195,125,152 bytes | Rig 2: 2 × RTX 4090, TP2; 4,096 configured context and 3,834-token live context. |
| Qwen 2.5 7B Instruct (retained) | `Qwen/Qwen2.5-7B-Instruct` `a09a35458c702b33eeacc393d103063234e8bc28`; Apache-2.0 | BF16; 15,242,788,168 bytes | Retained Phase 3C scope: Rig 1, 2 × RTX 4080 SUPER, TP2, 2,048 context. |
| DeepSeek R1 Distill Qwen 7B (retained) | `deepseek-ai/DeepSeek-R1-Distill-Qwen-7B` `916b56a44061fd5cd7d6a8fb632557ed4f724f60`; MIT | BF16; 15,238,355,532 bytes | Retained Phase 3C scope: Rig 2, 1 × RTX 4090, 2,048 context. |

Qwen3 14B AWQ on RTX 5080 uses independent data-parallel replicas. It is
never described as one model split across the six GPUs. Tensor/pipeline
parallelism remains on measured same-NUMA scopes; independent data-parallel
replicas are a separate hidden serving profile and do not use inter-GPU NCCL.

Qwen3 Coder 30B FP8 is the qualified coding-model flagship. Qwen 2.5 Coder 7B
and DeepSeek R1 Distill 7B are also available through Ollama below.

## Large language models — Ollama

Runtime: signed Ollama `0.40.24` image with a root-owned, read-only
hard-linked store at `/run/coresome/ollama-models`. Each distribution is
pinned by its content-addressed `registry.ollama.ai` manifest digest; the
model store uses immutable blobs and verified `manifests-v2` links.

| Distribution | Manifest revision | Bytes | License | Qualified live scope |
|---|---|---:|---|---|
| `qwen2.5:0.5b` | `sha256:a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67` | 397,823,196 | Apache-2.0 | Rig 3 RTX 5080 shared-cache qualification; 619.0 token/s and 772 MiB peak at 3,402 prompt tokens. Existing Phase 3B host-family scopes remain recorded separately. |
| `qwen3:8b` | `sha256:500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41` | 5,225,390,045 | Apache-2.0 | Rig 1 RTX 4080 SUPER; 112.0 token/s, 5,640 MiB peak, 3,389-token prompt. |
| `qwen2.5-coder:7b` | `sha256:dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364` | 4,683,089,440 | Apache-2.0 | Rig 3 RTX 5080; 162.8 token/s, shared read-only store. |
| `deepseek-r1:7b` | `sha256:755ced02ce7befdb13b7ca74e1e4d08cddba4986afdb63a480f2c93d3140383f` | 4,683,077,317 | MIT | Rig 4 RTX 5080; 158.3 token/s, 4,852 MiB peak, 3,376-token prompt. Reasoning output budget is 2,048 tokens. |
| `mistral:7b` | `sha256:6577803aa9a036369e481d648a2baebb381ebc6e897f2bb9a766a2aa7bfbc1cf` | 4,372,826,261 | Apache-2.0 | Rig 4 RTX 5080; 160.8 token/s, 5,042 MiB peak, 3,798-token prompt. |

Ollama model weights are never copied into `/workspace`; each qualification
checks hardlink identity, the v2 manifest symlink, read-only access and zero
workspace model bytes.

## Image generation and editing

Runtime: signed ComfyUI image
`sha256:396d1cb7b9704a86fde1bd1f256fd528d59806be5c156f8c5f79713ef4b1c9dc`.

| Model | Pinned artifacts / license | Format | Qualified exact scope and result |
|---|---|---|---|
| FLUX.2 Klein 4B FP8 | Base `black-forest-labs/FLUX.2-klein-4b-fp8` `5b4408e59397a4a37ccb46afe426d8ed86379441`; text encoder/VAE `Comfy-Org/Flux-2-Klein-4B` `5b3abca5c0dc1ecd4eaf3340868d09063fc1c965`; 12,451,817,860 bytes total; Apache-2.0 | FP8 diffusion and text encoder plus VAE; single-GPU component offload | Rig 3, 1 × RTX 5080. Fast 1024×1024: 6.52 s; Balanced 1344×768: 3.51 s; High 768×1344: 4.52 s; instruction image edit 1024×1024: 5.02 s; 14,836 MiB peak; output dimensions, SHA-256 and decoding verified; zero workspace model bytes. |
| Stable Diffusion XL Base 1.0 | `stabilityai/stable-diffusion-xl-base-1.0` `462165984030d82259a11f4367a4eed129e94a7b`; OpenRAIL++-1.0 | FP16 | Existing Phase 3C qualification across RTX 4080, 4080 SUPER, 4090 and both RTX 5080 hosts; 1024 px T2I/I2I with read-only shared cache. |
| Stable Diffusion 1.5 | Pinned ComfyUI checkpoint; CreativeML OpenRAIL-M | FP16 | Existing qualified T2I, I2I and 2× upscale workflow. |

FLUX.1 Dev remains disabled because its commercial distribution terms were not
closed. Inpainting, outpainting, ControlNet and LoRA-compatible ComfyUI
workflows are not advertised until a pinned node/workflow, manifest and VRAM
qualification are recorded. The existing SDXL image-to-image and SD1.5 2×
upscale paths remain available.

## Video generation

| Model | Pinned artifacts / license | Format | Qualified exact scope and result |
|---|---|---|---|
| Wan 2.2 TI2V 5B | `Comfy-Org/Wan_2.2_ComfyUI_Repackaged` `5df3a4a3ed0628002308022198249dbbbd045d09`; 18,144,966,705 bytes total; Apache-2.0 | FP16 diffusion, FP8 text encoder, VAE | Rig 2, 1 × RTX 4090. Text-to-video: 832×480, 49 frames, 37.07 s; image-to-video: 832×480, 49 frames, 23.05 s; VP9/WebM decoded; 23,164 MiB peak; zero workspace model bytes. |
| Wan 2.1 T2V 1.3B | Existing pinned ComfyUI repackaged artifacts; Apache-2.0 | FP16 + FP8 text encoder | Retained bounded 480p fallback workflow on the signed ComfyUI image. |

Managed production profiles now include Wan 2.2 T2V-A14B FP8 on four RTX 4090s,
Wan 2.2 I2V-A14B FP8 on five RTX 5080s, and Qwen-Image-2512 FP8 on four RTX 5080s.
The Wan text-to-video worker places the two denoisers, text encoder and VAE on
four separate GPUs. The image-to-video worker splits each denoiser across two
devices and places the text encoder and VAE on the fifth. The measured native
T2V profiles include a true 1280 × 720, 49-frame output and shorter-resolution
profiles of up to 161 frames at 16 fps. [Physical acceptance](PHASE_22_CREATOR_STUDIO_PRO_REPORT.md)

## Audio transcription

Runtime: signed
`100.106.202.56:9500/phase3d/audio@sha256:9bc5682b35b165d8e5dd534e18d839c24ce620619946cf13f273e7b181158816`,
built on PyTorch CUDA 12.8 with faster-whisper 1.2.1, CTranslate2 4.9.4, PyAV
18.1.1 and ONNX Runtime 1.32.0.

Model `Systran/faster-whisper-large-v3`, revision
`edaa852ec7e145841d8ffdb056a99866b5f0a478`, MIT, 3,090,835,702 bytes, is
qualified on all marketed GPU families: Rig 1 RTX 4080 and RTX 4080 SUPER, Rig
2 RTX 4090, Rig 3 RTX 5080 and Rig 4 RTX 5080. The live checks verified
Romanian language retention, automatic English detection, timestamped
segments, TXT/SRT/VTT downloads with SHA-256, real GPU use, read-only shared
weights and 3.6–3.8 GiB peak memory.

## Training and fine-tuning

Two signed training profiles are exposed under **Training & Fine-Tuning**:

- **PyTorch — Fine-Tuning** —
  `100.106.202.56:9500/phase3d/pytorch-cuda@sha256:644e03ca22761a95bfa6ec818e11fbd59c14a60b433c54775629605c11cffed3`
  with PyTorch 2.10.0+cu128, PEFT 0.22.0, TRL 1.20.0, Transformers 5.27.1,
  Datasets 5.2.0, Accelerate 1.16.0 and bitsandbytes 0.51.0.
- **JupyterLab — Fine-Tuning** —
  `100.106.202.56:9500/phase3d/jupyterlab@sha256:676ebd83f0a9f2effa2c58d2e7446dd39b1620de3ccee5733122180277b3a0fa`
  with the same training stack and the executed pinned notebook
  `finetune_lora.ipynb`.

Qualified base: `Qwen/Qwen3-0.6B` revision
`c1899de289a04d12100db370d81485cdf75e47ca`, Apache-2.0, 1,519,193,708 bytes.

- Rig 4 RTX 5080: LoRA loss 6.92 → 4.52, checkpoint-8, resume to step 12,
  adapter inference verified, 20.2 MB adapter.
- Rig 1 RTX 4080 SUPER: QLoRA loss 7.43 → 4.98, checkpoint-8, resume to step
  12, adapter inference verified, 20.2 MB adapter.
- Rig 4 RTX 5080 JupyterLab: the pinned notebook executed both training runs,
  created checkpoint-8 and resumed to step 12; base weights stayed read-only
  and no base model copy appeared in `/workspace`.

Base weights remain in the read-only host cache. Adapters, optimizer state and
checkpoints are customer-owned encrypted workspace artifacts and are destroyed
on permanent termination.

## Disabled or deferred candidates

The following candidates still need qualification or licensing work:

- FLUX.1 Dev, FLUX.2 Dev/9B and other models with unresolved commercial terms;
- Other Wan 14B placements and clip settings, LTX-Video successors and
  HunyuanVideo variants outside the measured commercial profiles;
- ComfyUI inpainting/outpainting/ControlNet/LoRA workflows without a pinned
  runtime workflow and measured compatibility;
- Llama, Gemma, additional Qwen/Mistral/DeepSeek sizes and formats that have
  no pinned manifest and live qualification;
- vLLM tensor/pipeline execution across NUMA boundaries on Rigs 3–4;
- cross-host model sharding, cross-host KV cache and network-attached model
  sharing.

Exact evidence files are under `docs/evidence/phase3d-*.json`; the measured
performance table is in [`MULTI_GPU_BENCHMARKS.md`](MULTI_GPU_BENCHMARKS.md).


## Published models and qualified configurations

The Phase 23.2 baseline returned 31 model entries. Twenty-five had a total of 75 commercially qualified configurations. Twenty-one of those models had deployable capacity at the sampled moment. The live catalogue and Apps use the same authoritative qualification and capacity fields. [Measured snapshot](evidence/phase23-2/catalog-baseline.json) · [Count reconciliation](PHASE_23_2_FINAL_INFERENCE_AND_TRAINING_CLOSURE.md#catalog-reconciliation)

The five qualified Creator Studio video configurations include the read-only Qwen3 0.6B CPU planner in new deployment contracts. Use the model’s own native dimensions and workflow. The T2V-A14B five- and six-RTX 5080 alternatives start text-to-video Creator Studio, and the five-RTX 5080 I2V offer has the separately qualified image-conditioned continuation route. [Planner catalog release](evidence/phase22-2/storyboard-catalog-release.json)
