# Coresome Model Qualification Matrix

Date: 2026-12-19 UTC. Only rows backed by passing files under
`docs/evidence/phase3d-*.json` are included. Failed attempts are preserved
under `docs/evidence/phase3d-failures/` and are not deployable scopes.

## Large language models — vLLM

Runtime `phase2b2/vllm-cuda` `sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929`.
All rows used authenticated loopback serving, `HF_HUB_OFFLINE=1`, read-only
shared weights, zero workspace model copies, exact CDI GPU UUIDs, cleanup and
miner preservation.

| Model | Rig / GPU | Count and placement | Tested context | Single token/s | Concurrent token/s | Peak VRAM/GPU | Evidence |
|---|---|---|---:|---:|---:|---:|---|
| Qwen3 14B AWQ | Rig 1, 4080 | 1, single | 1,788 / 2,048 | 69.9 | 242.0 | 15,927 MiB | `phase3d-vllm-qwen3-14b-awq-rig1-4080-1g.json` |
| Qwen3 14B AWQ | Rig 1, 4080 SUPER | 1, single | 1,788 / 2,048 | 73.0 | 268.0 | 15,942 MiB | `phase3d-vllm-qwen3-14b-awq-rig1-4080-super-1g.json` |
| Qwen3 14B AWQ | Rig 1, 4080 SUPER | 2, DP2 | 1,788 / 2,048 | 26.9 | 99.6 | 14,062 MiB | `phase3d-vllm-qwen3-14b-awq-rig1-2g-dp2.json` |
| Qwen3 14B AWQ | Rig 1, 4080 SUPER | 3, DP3 | 1,788 / 2,048 | 26.7 | 100.8 | 14,062 MiB | `phase3d-vllm-qwen3-14b-awq-rig1-3g-dp3.json` |
| Qwen3 14B AWQ | Rig 2, 4090 | 1, single | 4,096 configured | 93.4 | 319.2 | 19,706 MiB | `phase3d-vllm-qwen3-14b-awq-rig2-1g.json` |
| Qwen3 14B AWQ | Rig 2, 4090 | 3, DP3 | 3,834 / 4,096 | 94.2 | 671.3 | 20,048 MiB | `phase3d-vllm-qwen3-14b-awq-rig2-3g-dp3.json` |
| Qwen3 14B AWQ | Rig 2, 4090 | 5, DP5 | 3,834 / 4,096 | 27.4 | 200.9 | 21,274 MiB | `phase3d-vllm-qwen3-14b-awq-rig2-5g-dp5.json` |
| Qwen3 14B AWQ | Rig 3, 5080 | 2, DP2 | 1,788 / 2,048 | 26.5 | 52.1 | 14,074 MiB | `phase3d-vllm-qwen3-14b-awq-rig3-2g-dp2.json` |
| Qwen3 14B AWQ | Rig 3, 5080 | 3, DP3 | 1,788 / 2,048 | 25.4 | 76.9 | 14,076 MiB | `phase3d-vllm-qwen3-14b-awq-rig3-3g-dp3.json` |
| Qwen3 14B AWQ | Rig 3, 5080 | 4, DP4 | 1,788 / 2,048 | 25.9 | 51.6 | 14,076 MiB | `phase3d-vllm-qwen3-14b-awq-rig3-4g-dp4.json` |
| Qwen3 14B AWQ | Rig 3, 5080 | 5, DP5 | 1,788 / 2,048 | 25.4 | 121.8 | 14,076 MiB | `phase3d-vllm-qwen3-14b-awq-rig3-5g-dp5.json` |
| Qwen3 14B AWQ | Rig 3, 5080 | 6, DP6 | 1,788 / 2,048 | 25.3 | 148.4 | 14,076 MiB | `phase3d-vllm-qwen3-14b-awq-rig3-6g-dp6.json` |
| Qwen3 14B AWQ | Rig 4, 5080 | 5, DP5 | 1,788 / 2,048 | 26.8 | 68.8 | 14,086 MiB | `phase3d-vllm-qwen3-14b-awq-rig4-5g-dp5.json` |
| Qwen3 32B AWQ | Rig 2, 4090 | 2, TP2 | 3,834 / 4,096 | 71.8 | 364.2 | 21,402 MiB | `phase3d-vllm-qwen3-32b-awq-rig2-2g-tp2.json` |
| Qwen 2.5 72B AWQ | Rig 2, 4090 | 4, TP4 | 3,855 / 4,096 | 57.8 | 257.0 | 21,420 MiB | `phase3d-vllm-qwen2.5-72b-awq-rig2-4g-tp4.json` |
| Qwen 2.5 72B AWQ | Rig 2, 4090 | 4, PP4 | 3,855 / 4,096 | 22.3 | 168.5 | 19,726 MiB | `phase3d-vllm-qwen2.5-72b-awq-rig2-4g-pp4.json` |
| Qwen3 Coder 30B A3B FP8 | Rig 2, 4090 | 2, TP2 | 3,834 / 4,096 | 188.4 | 389.3 | 22,334 MiB | `phase3d-vllm-qwen3-coder-30b-a3b-fp8-rig2-2g-tp2.json` |

TP4 is the measured higher-throughput 72B placement. DP rows use independent
model replicas; all listed GPUs were exercised for concurrent throughput. The
5×4090 DP5 and 6×5080 DP6 packages used capacity-balanced CPU/RAM allocations
(`40 vCPU / 80 GiB RAM` and `42 vCPU / 96 GiB RAM`).

## Large language models — Ollama

| Model | Host/GPU | Context tested | Load | Single token/s | Peak VRAM | Evidence |
|---|---|---:|---:|---:|---:|---|
| Qwen 2.5 0.5B | Rig 3, 5080 | 3,402 | 45.2 s | 619.0 | 772 MiB | `phase3d-ollama-qwen2.5-0.5b-rig3-5080.json` |
| Qwen3 8B | Rig 1, 4080 SUPER | 3,389 | 53.9 s | 112.0 | 5,640 MiB | `phase3d-ollama-qwen3-8b-rig1-4080-super.json` |
| Qwen 2.5 Coder 7B | Rig 3, 5080 | 3,402 | 47.2 s | 162.8 | 4,850 MiB | `phase3d-ollama-qwen2.5-coder-7b-rig3-5080.json` |
| DeepSeek R1 Distill 7B | Rig 4, 5080 | 3,376 | 47.6 s | 158.3 | 4,852 MiB | `phase3d-ollama-deepseek-r1-7b-rig4-5080.json` |
| Mistral 7B | Rig 4, 5080 | 3,798 | 59.3 s | 160.8 | 5,042 MiB | `phase3d-ollama-mistral-7b-rig4-5080.json` |

Every Ollama row verified the merged `/run/coresome/ollama-models` hardlinked
store, v2 manifest symlink, read-only model blob, zero workspace model files,
and 4,096-token configured context.

## Image, video and audio

| Workload | Model | Host/GPU | Qualified result | Evidence |
|---|---|---|---|---|
| ComfyUI image | FLUX.2 Klein 4B FP8 | Rig 3, 1 × 5080 | Fast/Balanced/High presets and image edit; 14,836 MiB peak; zero workspace model bytes | `phase3d-flux2-rig3-5080.json` |
| ComfyUI video | Wan 2.2 TI2V 5B | Rig 2, 1 × 4090 | T2V 37.07 s and I2V 23.05 s; 832×480, 49 frames, VP9/WebM; 23,164 MiB peak | `phase3d-wan22-rig2-4090.json` |
| Audio | Whisper Large v3 | Rig 1 4080/4080S, Rig 2 4090, Rig 3/4 5080 | Romanian and auto-English detection; TXT/SRT/VTT checksums; 3.6–3.8 GiB peak | five `phase3d-audio-*.json` files |

## Training and fine-tuning

| Mode | Host/GPU | Loss progression | Checkpoint evidence | Evidence |
|---|---|---|---|---|
| LoRA script | Rig 4, 5080 | 6.92 → 4.51 | checkpoint-4/8/12; resume to step 12; adapter inference changed logits | `phase3d-finetune-lora-rig4-5080.json` |
| QLoRA script | Rig 1, 4080 SUPER | 7.43 → 4.91 | checkpoint-4/8/12; resume to step 12; adapter inference changed logits | `phase3d-finetune-qlora-rig1-4080-super.json` |
| Jupyter notebook | Rig 4, 5080 | 6.92 → 4.56 | notebook executed both runs and resumed from step 8 to step 12 | `phase3d-finetune-jupyter-rig4-5080.json` |

## Topology and unsupported scopes

- Generic Ubuntu + CUDA retains every same-host count and mixed Rig 1
  allocation; it is independent per-GPU and does not imply distributed AI.
- Tensor/pipeline vLLM on the multi-NUMA RTX 5080 hosts remains limited to
  measured same-NUMA scopes. Independent data-parallel replicas are a distinct
  profile and do not claim inter-GPU NCCL or a unified VRAM pool.
- No cross-NUMA NCCL, cross-host distribution, NAS dependency or shared KV
  cache is enabled.
- FLUX.1 Dev, larger Wan/LTX/Hunyuan models, unmeasured 720p Wan, ComfyUI
  inpainting/outpainting/ControlNet workflows and unsupported quantizations are
  not advertised.
- Passing functional qualification does not close the shared-kernel/NVIDIA
  TCB, GPU sanitization/reset, independent security review, PostgreSQL/HA or
  real-payment launch gates.
