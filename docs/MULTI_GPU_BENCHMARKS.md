# Phase 3D Multi-GPU and Model Benchmarks

Measurement date: 2026-12-19 UTC. All figures below are measured through the
real Coresome allocation path and signed images. Theoretical throughput is
not listed as measured.

## Method and cost formula

- vLLM image:
  `100.106.202.56:9500/phase2b2/vllm-cuda@sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929`,
  vLLM 0.33.0 / PyTorch 2.14.0+cu130.
- Inference ran with `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, an API key and
  a loopback-only endpoint. An unauthenticated request returned HTTP 401.
- `single token/s` is completion tokens divided by end-to-end streaming time for
  one request. `decode token/s` excludes prompt processing. `concurrent
  token/s` is aggregate generated tokens divided by the wall time of the
  qualified concurrent batch (8 requests, or the replica count where lower).
- Cost estimates use `hourly_usd * 1,000,000 / (tokens_per_second * 3600)`.
  They assume continuous utilization and exclude idle time, storage, network,
  interpretation overhead and queueing. They are estimates, not prices.
- Each multi-GPU run verified exact allocated GPU UUIDs, genuine compute on
  every nonzero replica/rank, read-only shared weights, zero workspace weight
  copies, cleanup and unrelated-miner preservation.

Independent data-parallel (DP) configurations run one complete model replica
per GPU. A single request uses one replica; concurrent requests use all
replicas. Distributed model execution uses tensor parallelism (TP) or pipeline
parallelism (PP) and is reported separately.

## RTX 4090 / Rig 2

| Model and placement | GPUs | Context tested / configured | Ready | Single token/s | Decode token/s | Concurrent token/s | Peak VRAM/GPU | Container RAM | Cost $/1M single | Evidence |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Qwen3 14B AWQ, single | 1 | 4,096 configured | 96.1 s | 93.4 | 96.2 | 319.2 | 19,706 MiB | 11.98 GiB | 1.04 | `phase3d-vllm-qwen3-14b-awq-rig2-1g.json` |
| Qwen3 14B AWQ, DP3 | 3 | 3,834 / 4,096 | 115.1 s | 94.2 | 95.9 | 671.3 | 20,048 MiB | 20.97 GiB | 3.10 | `phase3d-vllm-qwen3-14b-awq-rig2-3g-dp3.json` |
| Qwen3 14B AWQ, DP5 | 5 | 3,834 / 4,096 | 74.1 s | 27.4 | 27.8 | 200.9 | 21,274 MiB | 22.92 GiB | 17.76 | `phase3d-vllm-qwen3-14b-awq-rig2-5g-dp5.json` |
| Qwen3 32B AWQ, TP2 | 2 | 3,834 / 4,096 | 129.1 s | 71.8 | 73.3 | 364.2 | 21,402 MiB | 22.27 GiB | 2.71 | `phase3d-vllm-qwen3-32b-awq-rig2-2g-tp2.json` |
| Qwen 2.5 72B AWQ, TP4 | 4 | 3,855 / 4,096 | 123.1 s | 57.8 | 59.7 | 257.0 | 21,420 MiB | 9.69 GiB | 6.72 | `phase3d-vllm-qwen2.5-72b-awq-rig2-4g-tp4.json` |
| Qwen 2.5 72B AWQ, PP4 | 4 | 3,855 / 4,096 | 90.1 s | 22.3 | 22.6 | 168.5 | 19,726 MiB | 16.43 GiB | 17.43 | `phase3d-vllm-qwen2.5-72b-awq-rig2-4g-pp4.json` |
| Qwen3 Coder 30B A3B FP8, TP2 | 2 | 3,834 / 4,096 | 132.1 s | 188.4 | 202.2 | 389.3 | 22,334 MiB | 34.70 GiB | 1.03 | `phase3d-vllm-qwen3-coder-30b-a3b-fp8-rig2-2g-tp2.json` |

TP4 is the higher-throughput placement for the 72B model on all four RTX
4090s. DP5 used a capacity-balanced `40 vCPU / 80 GiB RAM` package because
Rig 2's currently usable memory is below the nominal 120 GiB standard package;
the scheduler refused the larger package instead of overcommitting RAM.

## RTX 5080 / Rig 3 and Rig 4

All RTX 5080 RTX/Qwen3 14B results below are independent data-parallel replicas
at `--max-model-len 2048`, not distributed model shards. Replicas use all
allocated GPUs for concurrent work; no inter-GPU tensor or pipeline
communication is claimed.

| Host and model placement | GPUs | Context tested / configured | Ready | Single token/s | Concurrent token/s | Peak VRAM/GPU | Container RAM | Cost $/1M single | Evidence |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Rig 3, Qwen3 14B AWQ, DP2 | 2 | 1,788 / 2,048 | 120.1 s | 26.5 | 52.1 | 14,074 MiB | 11.29 GiB | 5.66 | `phase3d-vllm-qwen3-14b-awq-rig3-2g-dp2.json` |
| Rig 3, Qwen3 14B AWQ, DP3 | 3 | 1,788 / 2,048 | 122.1 s | 25.4 | 76.9 | 14,076 MiB | 16.05 GiB | 8.85 | `phase3d-vllm-qwen3-14b-awq-rig3-3g-dp3.json` |
| Rig 3, Qwen3 14B AWQ, DP4 | 4 | 1,788 / 2,048 | 123.1 s | 25.9 | 51.6 | 14,076 MiB | 18.90 GiB | 11.59 | `phase3d-vllm-qwen3-14b-awq-rig3-4g-dp4.json` |
| Rig 3, Qwen3 14B AWQ, DP5 | 5 | 1,788 / 2,048 | 125.1 s | 25.4 | 121.8 | 14,076 MiB | 23.18 GiB | 14.74 | `phase3d-vllm-qwen3-14b-awq-rig3-5g-dp5.json` |
| Rig 3, Qwen3 14B AWQ, DP6 | 6 | 1,788 / 2,048 | 125.1 s | 25.3 | 148.4 | 14,076 MiB | 25.64 GiB | 17.80 | `phase3d-vllm-qwen3-14b-awq-rig3-6g-dp6.json` |
| Rig 4, Qwen3 14B AWQ, DP5 | 5 | 1,788 / 2,048 | 130.1 s | 26.8 | 68.8 | 14,086 MiB | 28.51 GiB | 14.00 | `phase3d-vllm-qwen3-14b-awq-rig4-5g-dp5.json` |

DP6 used `42 vCPU / 96 GiB RAM`, the maximum safe balanced package on Rig 3.
All six GPUs reached 100% utilization during the concurrent phase and
none of the remaining 14 physical GPUs was claimed by the allocation.

## RTX 4080 and RTX 4080 SUPER / Rig 1

| Model and placement | GPUs | Context tested / configured | Ready | Single token/s | Concurrent token/s | Peak VRAM/GPU | Container RAM | Cost $/1M single | Evidence |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Qwen3 14B AWQ, single | 1 × RTX 4080 | 1,788 / 2,048 | 85.1 s | 69.9 | 242.0 | 15,927 MiB | 6.05 GiB | 0.72 | `phase3d-vllm-qwen3-14b-awq-rig1-4080-1g.json` |
| Qwen3 14B AWQ, single | 1 × RTX 4080 SUPER | 1,788 / 2,048 | 84.1 s | 73.0 | 268.0 | 15,942 MiB | 4.36 GiB | 0.76 | `phase3d-vllm-qwen3-14b-awq-rig1-4080-super-1g.json` |
| Qwen3 14B AWQ, DP2 | 2 × RTX 4080 SUPER | 1,788 / 2,048 | 65.1 s | 26.9 | 99.6 | 14,062 MiB | 11.13 GiB | 4.13 | `phase3d-vllm-qwen3-14b-awq-rig1-2g-dp2.json` |
| Qwen3 14B AWQ, DP3 | 3 × RTX 4080 SUPER | 1,788 / 2,048 | 66.1 s | 26.7 | 100.8 | 14,062 MiB | 16.05 GiB | 6.24 | `phase3d-vllm-qwen3-14b-awq-rig1-3g-dp3.json` |

## Ollama performance

Ollama uses v0.40.24 with the shared hard-linked store and 4,096-token
configured context. Throughput is Ollama `eval_count / eval_duration` from the
long-context request; time to first token includes the measured prompt load.

| Model | Host | Model load | Prompt tokens | Token/s | Peak VRAM | Container RAM | Cost $/1M | Evidence |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Qwen 2.5 0.5B | Rig 3 RTX 5080 | 45.2 s | 3,402 | 619.0 | 772 MiB | 0.91 GiB | 0.12 | `phase3d-ollama-qwen2.5-0.5b-rig3-5080.json` |
| Qwen3 8B | Rig 1 RTX 4080 SUPER | 53.9 s | 3,389 | 112.0 | 5,640 MiB | 1.59 GiB | 0.50 | `phase3d-ollama-qwen3-8b-rig1-4080-super.json` |
| Qwen 2.5 Coder 7B | Rig 3 RTX 5080 | 47.2 s | 3,402 | 162.8 | 4,850 MiB | 0.93 GiB | 0.46 | `phase3d-ollama-qwen2.5-coder-7b-rig3-5080.json` |
| DeepSeek R1 Distill 7B | Rig 4 RTX 5080 | 47.6 s | 3,376 | 158.3 | 4,852 MiB | 0.99 GiB | 0.47 | `phase3d-ollama-deepseek-r1-7b-rig4-5080.json` |
| Mistral 7B | Rig 4 RTX 5080 | 59.3 s | 3,798 | 160.8 | 5,042 MiB | 2.15 GiB | 0.47 | `phase3d-ollama-mistral-7b-rig4-5080.json` |

## ComfyUI creative measurements

| Workflow | Hardware | Output | Duration | Peak VRAM | Evidence |
|---|---|---|---:|---:|---|
| FLUX.2 Klein 4B FP8 fast | Rig 3, 1 × RTX 5080 | 1024×1024, 4 steps | 6.52 s | 14,836 MiB | `phase3d-flux2-rig3-5080.json` |
| FLUX.2 Klein 4B FP8 balanced | Rig 3, 1 × RTX 5080 | 1344×768, 8 steps | 3.51 s | 14,836 MiB | same |
| FLUX.2 Klein 4B FP8 high | Rig 3, 1 × RTX 5080 | 768×1344, 12 steps | 4.52 s | 14,836 MiB | same |
| FLUX.2 Klein 4B image edit | Rig 3, 1 × RTX 5080 | 1024×1024, 4 steps | 5.02 s | 14,836 MiB | same |
| Wan 2.2 TI2V 5B text-to-video | Rig 2, 1 × RTX 4090 | 832×480, 49 frames, VP9/WebM | 37.07 s | 23,164 MiB | `phase3d-wan22-rig2-4090.json` |
| Wan 2.2 TI2V 5B image-to-video | Rig 2, 1 × RTX 4090 | 832×480, 49 frames, VP9/WebM | 23.05 s | 23,164 MiB | same |

Both models used the single-GPU ComfyUI workflow with read-only shared weights,
verified output SHA-256/dimensions or decoded WebM frames, GPU compute
processes and zero workspace model bytes. They are not multi-GPU distributed
models; 720p Wan 2.2 was not measured and is not advertised.

## Audio transcription

Whisper Large v3 ran with faster-whisper 1.2.1, CTranslate2 4.9.4 and PyAV
18.1.1. Romanian (`ro`) retained its language label; English auto-detection
returned `en`; every run produced timestamped TXT, SRT and VTT files with
SHA-256 verification.

| Host | GPU | Romanian time | English auto time | Peak VRAM | Evidence |
|---|---|---:|---:|---:|---|
| Rig 1 | RTX 4080 | 3.126 s | 0.422 s | 3,625 MiB | `phase3d-audio-rig1-4080.json` |
| Rig 1 | RTX 4080 SUPER | 3.183 s | 0.376 s | 3,636 MiB | `phase3d-audio-rig1-4080-super.json` |
| Rig 2 | RTX 4090 | 5.392 s | 0.325 s | 3,774 MiB | `phase3d-audio-rig2.json` |
| Rig 3 | RTX 5080 | 4.576 s | 0.403 s | 3,646 MiB | `phase3d-audio-rig3-5080.json` |
| Rig 4 | RTX 5080 | 4.548 s | 0.403 s | 3,644 MiB | `phase3d-audio-rig4-5080.json` |

## Fine-tuning measurements

| Host | GPU | Mode | Loss progression | Checkpoints / resume | Peak memory | Evidence |
|---|---|---|---:|---|---:|---|
| Rig 4 | RTX 5080 | LoRA script | 6.92 → 4.51 | checkpoint-4/8/12, resumed at step 12 | 1,582.5 MiB | `phase3d-finetune-lora-rig4-5080.json` |
| Rig 1 | RTX 4080 SUPER | QLoRA script | 7.43 → 4.91 | checkpoint-4/8/12, resumed at step 12 | 1,410.8 MiB | `phase3d-finetune-qlora-rig1-4080-super.json` |
| Rig 4 | RTX 5080 | Jupyter notebook | 6.92 → 4.56 | notebook executed both runs; resumed step 8→12 | 1,582.5 MiB | `phase3d-finetune-jupyter-rig4-5080.json` |

All runs verified finite losses, changed adapter logits, saved adapter files,
checkpoint creation and recovery, read-only base weights and zero base-model
copies in `/workspace`.

## Failures and remediation

The failed attempts are retained separately under
[`evidence/phase3d-failures/`](evidence/phase3d-failures/); they are not
successful catalog scopes.

- A four-worker vLLM run hit the container's 512-PID limit during NCCL worker
  startup (`ProcessGroupNCCL ... Resource temporarily unavailable`). Bounding
  `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS` and
  `NUMEXPR_NUM_THREADS` removed the failure; TP4 and PP4 then passed.
- Five-replica RTX 4090 DP initially failed in worker initialization. It was
  re-run with bounded CPU threads and eager execution, using the transparent
  `40 vCPU / 80 GiB RAM` package because Rig 2 could not guarantee 120 GiB.
  DP5 passed with all five GPUs between 99% and 100% utilization.
- The first Jupyter fine-tuning attempt executed the notebook but the
  qualification harness had a local variable-shadowing bug (`listdir` received
  a dictionary). Fixing the harness produced a clean passing notebook run.
- The first audio Rig 2 run used an incompatible PyAV 19 API path; pinning
  PyAV 18.1.1 fixed decoding and the Rig 2 transcription then passed.
- The first DeepSeek Ollama run returned no visible content because reasoning
  consumed the output budget. Agent `0.4.12` now preserves a 2,048-token
  output budget for DeepSeek and returns the visible summary; the final run
  passed.
- DP6's first launch raced a just-finished cleanup and received HTTP 409 before
  allocation; a clean retry passed all six GPUs.

## Production interpretation

The catalog offers exact qualified configurations, including those added after
migration `019`. GPU model, aggregate VRAM or generic CUDA results alone
cannot establish eligibility. The catalog displays independent DP replicas
explicitly. The same-NUMA rule still applies to tensor/pipeline vLLM, PyTorch
and Jupyter on Rigs 3–4. Cross-host sharding and cross-host KV cache remain
outside the qualified scopes.

## Phase 22.2 and 23.2 measurements

The Phase 22.2 production demonstration used one five-RTX 5080 allocation to
render a native T2V reference and a subsequent five-RTX 5080 allocation for
nine I2V clips. Each I2V clip used 49 native frames at 832 × 480 and 16 fps.
The delivered 27.5625-second MP4 used CPU export to 1920 × 1080 at 16 fps.
The exact generation and READY intervals are recorded separately. [Demo measurements](evidence/phase22-2/coresome-paradise-demo.json)

The Phase 23.2 managed bridge records streaming first-content timing,
qualified prompt and output limits, and decode throughput at the signed
engine. Customer network latency and commercial API availability are outside
that measurement. The production catalog shows exact quote eligibility and
capacity. [Physical inference measurements](PHASE_23_2_FINAL_INFERENCE_AND_TRAINING_CLOSURE.md#physical-managed-runtime-acceptance)
