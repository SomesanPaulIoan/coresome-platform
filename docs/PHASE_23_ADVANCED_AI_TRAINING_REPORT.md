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

The signed Ollama replacement retained 0.40.24. On a physical RTX 4080 SUPER, native loopback `/api/generate` produced eight output tokens in 19.851 seconds on one attempt. A subsequent native `/api/chat` request with the same model generated three tokens in 0.011 seconds with a warm runner. The model was fully resident at the sampled 440,915,721 bytes. The managed cold request timed out after 85 seconds on both the replacement Ada run and the existing RTX 5080 image. In two Ada traces, the managed worker was still waiting for HTTP headers on its initial native model warm-up request at 45 seconds. Native Chat with the same short context and sampling settings succeeded later. The reason for the missing upstream headers remains unresolved. Keep the existing production image selected.

[Ada replacement comparison](evidence/phase23/ollama-replacement-ada-default-sampling.json) · [Managed worker trace](evidence/phase23/ollama-replacement-ada-stream-warm.json) · [Blackwell production-image comparison](evidence/phase23/playground-rtx5080.json) · [Prior signed-image scan and runtime result](PHASE_21_2_PREMIUM_CREATIVE_AI_REPORT.md#ubuntu-image-remediation)

Historical Qwen 2.5 72B AWQ throughput remains **22.30 output tokens/s** on four RTX 4090s. Keep existing tensor, pipeline, independent replica and same-NUMA restrictions. This sprint has not established new commercial LLM counts or new large-model training scopes. [Phase 20.1 inference evidence](PHASE_20_1_FINAL_AI_COMMERCIAL_ENABLEMENT_REPORT.md)

The existing PyTorch fine-tuning image has actionable Go standard-library findings in its Git LFS build and Python packaging advisories. A local replacement rebuilt successfully with the previously reviewed patched Git LFS donor, updated headers and redundant distro packaging removed. `pip check` passed and the training libraries imported. The replacement image scan reported 351 HIGH and 18 CRITICAL advisory matches, all mapped to `linux-libc-dev` and none marked fixable by the scanner. Its SPDX 2.3 inventory contains 585 packages. The SPDX language-package scan found zero HIGH or CRITICAL advisories, with Ubuntu OS coverage supplied by the separate image scan. Final package-content assessment, registry signature and exact physical qualification remain release gates. [Candidate build](../scripts/phase23/build-training-remediation.sh) · [Scan and SBOM evidence](evidence/phase23/training-candidate-supply-chain.json) · [Legacy inventory](evidence/phase20-2/legacy-image-findings.json)

## Candidate admission decisions

| Candidate | Upstream license or status | Decision |
| --- | --- | --- |
| Qwen3.5 9B | Apache-2.0 | Candidate for single-device quantized vision/language testing after pinned runtime and model-asset review. [Checkpoint](https://huggingface.co/Qwen/Qwen3.5-9B) |
| Qwen3 Embedding and Reranker 4B | Apache-2.0 | Candidate for distinct retrieval applications. Each requires GPU timing, token and concurrency limits, and an exact model capability contract. [Embedding](https://huggingface.co/Qwen/Qwen3-Embedding-4B) · [Reranker](https://huggingface.co/Qwen/Qwen3-Reranker-4B) |
| Larger general and coding models | Edition-specific | Retain previously measured Qwen, DeepSeek and Mistral scopes. New 7B/8B, 14B, 32B and 70B-class training, and 100B–120B inference require new measurements. [Existing exact model matrix](ADVANCED_MODEL_CATALOG.md) |

Per-configuration prices, image scans, validation and production state are in [production acceptance](PHASE_22_23_PRODUCTION_ACCEPTANCE.md).
