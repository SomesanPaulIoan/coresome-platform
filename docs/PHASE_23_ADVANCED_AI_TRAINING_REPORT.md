# Advanced AI and Training Studio engineering report

## Delivered in the workspace

The candidate Training Studio uses the existing workspace gateway and the exact signed single-RTX 5080 PyTorch fine-tuning scope. It validates local JSON, JSONL and CSV instruction or chat data, identifies duplicates and invalid records, shows a preview, and creates a deterministic validation split. The bounded single-job runner stores state, checkpoints and downloadable adapter artifacts inside the existing encrypted workspace. The browser can request a checkpoint and stop, then resume the same run and compare base and adapter output. Dataset uploads and generated text stay inside the instance.

The Ollama Playground supports multi-turn text, system instructions, temperature, top-p, bounded output and seed, streaming, stop, regenerate and safe copy. The client presents actual engine token counts and timing when returned. Browser access uses the deployment-scoped gateway and CSRF controls. The managed physical streaming path has not passed readiness. The public instance-key API and vLLM browser adapter remain open work.

## Physical training measurements

| Run | Hardware and resources | Training evidence |
| --- | --- | --- |
| Dataset CLI LoRA | 1 × RTX 5080 on Rig 4, 8 vCPU, 16 GiB RAM, 228 GiB included workspace | 24 original records, 19 training and 5 validation. Interrupted at step 3, resumed to 12, 56.32 training tokens/s on resume, peak 2,150.1 MiB. Final validation loss 1.443. |
| Guided candidate LoRA | 1 × RTX 5080 on Rig 4, pinned Coresome PyTorch fine-tuning image | 32 original records, 26 training and 6 validation. API validation, idempotent submission, checkpoint at step 3, resume to step 20 and adapter download passed. Resumed run measured 61.37 tokens/s and 2,337.3 MiB peak, with validation loss 0.540. |
| Dataset CLI QLoRA | 1 × RTX 4080 SUPER on Rig 1, 7 vCPU, 16 GiB RAM | NF4 weights and FP16 execution. Interrupted at step 3, resumed to 12, 46.86 training tokens/s on resume, peak 1,797.6 MiB and validation loss 1.710. |

Both use **Qwen3 0.6B**, Apache-2.0, revision `c1899de289a04d12100db370d81485cdf75e47ca`, a 128-token sequence limit, microbatch 1, gradient accumulation 2 and FP16 execution. The guided canary downloaded a 20,236,472-byte adapter. The CLI canary separately reloaded its adapter in a fresh inference process and measured a maximum logit difference of 5.140. These original test datasets are deliberately small. The samples establish pipeline behavior, finite loss and different outputs. They do not establish broadly improved model quality. [Model card](https://huggingface.co/Qwen/Qwen3-0.6B) · [CLI evidence](evidence/phase23/training-blackwell-lora.json) · [Guided canary](evidence/phase23/guided-training-blackwell.json)

The existing marketplace rate for the RTX 5080 training configuration was **$0.27/h** in the baseline catalog. The new browser workflow creates no separate per-run charge. The instance remains the unit of allocation and billing.

The guided canary passed again with restricted tensor deserialization enabled. The Ada canary exercised the same restricted checkpoint path for QLoRA. These results validate model runtime behavior. The guided commercial entry still needs replacement-image acceptance and authenticated production browser validation. [Restricted checkpoint LoRA run](evidence/phase23/guided-training-restricted-checkpoints.json) · [Ada QLoRA run](evidence/phase23/training-ada-qlora.json)

## Inference and image remediation

The signed Ollama replacement retained 0.40.24. Early managed requests timed out at an 85-second test deadline while the runtime was still handling the cold request. Native generation and subsequent warmed Chat completed. Removing the separate warm-up request and testing a single cold Chat stream with a 130-second bound produced complete responses on RTX 4080 SUPER and RTX 5080. Both used the same Qwen 2.5 0.5B digest with a 1,024-token context, and the sampled model occupied 440,915,721 GPU-resident bytes.

The remediated fine-tuning image was published to the private registry and verified against its immutable signature and SPDX attestation. Its Blackwell guided canary ran Qwen3 0.6B LoRA at 62.50 tokens/s with 2,337.3 MiB peak GPU memory. The run resumed from checkpoint 3, finished at step 20 and exported a 20,236,472-byte adapter. The Ada RTX 4080 SUPER QLoRA canary resumed from checkpoint 3 and completed at step 12, measuring 46.48 tokens/s and 1,797.6 MiB peak GPU memory. A new process reloaded the Ada adapter and checked that it changed the base model's logits. Both canaries released their claims and verified the other miners. [Signed image](evidence/phase23/training-candidate-supply-chain/publication.json) · [Blackwell guided canary](evidence/phase23/guided-training-blackwell-replacement.json) · [Ada QLoRA canary](evidence/phase23/training-ada-replacement.json)

| Cold managed test | First visible text | Complete response | Output tokens |
| --- | ---: | ---: | ---: |
| 1 × RTX 4080 SUPER | 86.673 s | 95.780 s | 16 |
| 1 × RTX 5080 | 107.830 s | 116.596 s | 10 |

These are cold-request measurements for the exact small model. The long startup remains a customer experience limitation. The existing production image is retained while broader image compatibility and authenticated workspace checks remain open. [Ada physical stream](evidence/phase23/ollama-replacement-ada-cold-direct-chat.json) · [Blackwell physical stream](evidence/phase23/ollama-replacement-blackwell-cold-direct-chat.json) · [Earlier worker trace](evidence/phase23/ollama-replacement-ada-stream-warm.json)

The production catalog still lists the four-RTX 4090 Qwen 2.5 72B AWQ tensor and pipeline profiles at **$1.40/h**. The historical four-GPU pipeline retest reached **22.30 output tokens/s**. In the older matched test, the four-stage pipeline reached 20.99 tokens/s and the internal five-stage pipeline reached 18.83 tokens/s. The four-GPU tensor benchmark in the catalog comes from a different historical run. The model has 64 attention heads, which cannot be split evenly across five or six tensor-parallel ranks. The five-stage pipeline remains an internal alternative. [Production catalog snapshot](evidence/phase23/live-inference-training-catalog.json) · [Measured pipeline comparison](PHASE_20_1_FINAL_AI_COMMERCIAL_ENABLEMENT_REPORT.md) · [Qwen architecture](https://huggingface.co/Qwen/Qwen2.5-72B-Instruct-AWQ) · [vLLM parallelism](https://docs.vllm.ai/en/latest/serving/parallelism_scaling/)

The current scheduler inventory shows at most three RTX 5080s in one NUMA node on Rig 3 and two on Rig 4. Four-, five- and six-card distributed profiles would cross NUMA nodes on those hosts. Earlier cross-NUMA NCCL tests failed and the existing scope restrictions still apply. The live Qwen3 14B AWQ five- and six-card RTX 5080 offers run independent replicas. They do not establish that one large checkpoint runs across those allocations. No new large-model inference or training count was admitted. [Fleet topology](evidence/phase22/fleet-topology.json) · [Qualified model matrix](ADVANCED_MODEL_CATALOG.md)

The existing PyTorch fine-tuning image has actionable Go standard-library findings in its Git LFS build and Python packaging advisories. A local replacement rebuilt successfully with the previously reviewed patched Git LFS donor, updated headers and redundant distro packaging removed. `pip check` passed and the training libraries imported. The replacement image scan reported 351 HIGH and 18 CRITICAL advisory matches, all mapped to `linux-libc-dev` and none marked fixable by the scanner. The checked-in policy inspected the package in the final image and found 1,043 headers or documentation entries with zero publication blockers. The SPDX 2.3 inventory contains 585 packages and its language-package scan found zero HIGH or CRITICAL advisories. The separate image scan provided Ubuntu OS coverage. Registry signature and exact physical qualification remain release gates. [Candidate build](../scripts/phase23/build-training-remediation.sh) · [Scan and SBOM evidence](evidence/phase23/training-candidate-supply-chain.json) · [Policy results](evidence/phase23/training-candidate-supply-chain/) · [Legacy inventory](evidence/phase20-2/legacy-image-findings.json)

## Candidate admission decisions

| Candidate | Upstream license or status | Decision |
| --- | --- | --- |
| Qwen3.5 9B | Apache-2.0 | Candidate for single-device quantized vision/language testing after pinned runtime and model-asset review. [Checkpoint](https://huggingface.co/Qwen/Qwen3.5-9B) |
| Qwen3 Embedding and Reranker 4B | Apache-2.0 | Candidate for distinct retrieval applications. Each requires GPU timing, token and concurrency limits, and an exact model capability contract. [Embedding](https://huggingface.co/Qwen/Qwen3-Embedding-4B) · [Reranker](https://huggingface.co/Qwen/Qwen3-Reranker-4B) |
| Larger general and coding models | Edition-specific | Retain previously measured Qwen, DeepSeek and Mistral scopes. New 7B/8B, 14B, 32B and 70B-class training, and 100B–120B inference require new measurements. [Existing exact model matrix](ADVANCED_MODEL_CATALOG.md) |

Per-configuration prices, image scans, validation and production state are in [production acceptance](PHASE_22_23_PRODUCTION_ACCEPTANCE.md).

## Cross-architecture follow-up

The two exact replacement profiles are now available through managed instance deployment with the terminal fine-tuning workflow. QLoRA on one RTX 4080 SUPER is $0.20/hour with 7 vCPU and 16 GiB RAM. LoRA on one RTX 5080 is $0.27/hour with 8 vCPU and 16 GiB RAM. The commercial deployment verified signed quotes for both profiles and preserved existing runs and payment records. Guided Training Studio is still a separately qualified candidate. [Commercial activation](evidence/phase23/cross-architecture/training-profiles-production.json)

Qwen3 14B AWQ streamed on two same-NUMA RTX 5080s at 23.46 output tokens/s and handled eight concurrent requests at 174.51 tokens/s. Qwen3 32B AWQ streamed on two same-NUMA RTX 4080 SUPERs at 14.58 output tokens/s and 109.10 tokens/s across eight concurrent requests. Both TP2 runs used FP16 computation, pinned read-only weights, GPU-resident parameters and authenticated loopback requests. The exact vLLM image had four blocking application findings in the current Trivy scan. The database identified one critical and two high-severity `orjson` advisories with no fixed version listed, plus a high-severity `transformers` advisory with a fixed version. The TP2 profiles remain internal until a signed, remediated image passes the same physical checks. Existing runtime selection was preserved. [14B physical scope](evidence/phase23/cross-architecture/qwen3-14b-awq-2x5080-tp2.json) · [32B physical scope](evidence/phase23/cross-architecture/qwen3-32b-awq-2x4080super-tp2.json) · [Exact image scan](evidence/phase23/cross-architecture/vllm-current-image-scan.json)

Two same-NUMA RTX 5080s exercised BF16 LoRA with DDP, saved an adapter and optimizer at step 4, then resumed independently to step 8. The four resumed steps processed 185.13 tokens/s across the two ranks with 1,644 MiB allocated per rank. This was a small 16-record acceptance fixture using replicated base models. [DDP checkpoint and rank metrics](evidence/phase23/cross-architecture/qwen3-0.6b-2x5080-ddp.json)

Qwen3 Embedding 8B, Qwen3 Reranker 4B and Mistral Small 3.2 24B have publisher model cards declaring Apache-2.0. These variants still require immutable distribution and dependency review, a compatible runtime, and measured endpoint, memory and context checks before an Apps listing. [Embedding model card](https://huggingface.co/Qwen/Qwen3-Embedding-8B) · [Reranker model card](https://huggingface.co/Qwen/Qwen3-Reranker-4B) · [Mistral model card](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506)
