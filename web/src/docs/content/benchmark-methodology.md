# Benchmark methodology

Browse measured workloads in [Coresome Compute Benchmarks](/docs/compute-benchmarks).

Coresome reports benchmark results from controlled qualification runs so customers can understand what was actually measured. A benchmark is evidence about one tested configuration; it is not an uptime promise, a capacity guarantee or a comparison against an unmeasured competitor.

## How a measured result is qualified

Every public performance figure should identify the GPU model and count, system configuration, runtime and image version, model revision, quantization or precision, context length, batch or concurrency setting, input and output dimensions, and measurement date where those values affect the result. A useful result also describes how time was measured: server-ready time, time to first token, end-to-end streaming time or decode speed are not interchangeable.

Coresome qualification runs use the real allocation path: exact GPU UUID assignment, the production read-only container profile, the same CDN/NVIDIA stack exposed to customers and cleanup of all temporary reservations. Unrelated mining containers and power settings are checked before and after. Results that expose an isolation or qualification problem are retained as failures and do not become product guarantees.

## Measured examples

The following results come from qualification evidence recorded on **2026-12-18 and 2026-12-19 UTC**. They are included to show the measurement format and the kind of workload that was covered.

| Workload | Tested configuration | Setting | Measured result |
| --- | --- | --- | --- |
| vLLM inference | 2 × RTX 4090, Qwen3 Coder 30B A3B Instruct FP8, TP2 | 3,834-token live context of 4,096 configured; 8-request concurrency | 188.4 single-request token/s; 389.3 aggregate concurrent token/s |
| vLLM inference | 4 × RTX 4090, Qwen 2.5 72B Instruct AWQ, TP4 | 3,855-token live context of 4,096 configured; 8-request concurrency | 57.8 single-request token/s; 257.0 aggregate concurrent token/s |
| Image generation | 1 GPU on each tested scope, SDXL Base 1.0 FP16 | 1024 × 1024 text-to-image and 1024 × 1024 image-to-image | Text-to-image 6.82–10.19 s; image-to-image 2.65–3.17 s; peak 7.24–9.79 GiB |
| Video generation | 1 × RTX 4090, Wan 2.2 TI2V 5B | 832 × 480, 49 frames, VP9/WebM | Text-to-video 37.07 s; image-to-video 23.05 s; peak 23,164 MiB |
| Adapter training | 1 × RTX 5080, Qwen3 0.6B LoRA | Qualified smoke script; checkpoint at step 8, resumed to step 12 | Finite loss, checkpoint resume and changed adapter logits verified; 1,582.5 MiB peak |
| Memory-efficient training | 1 × RTX 4080 SUPER, Qwen3 0.6B QLoRA | Qualified 4-bit NF4 smoke script | Finite loss, checkpoint resume and changed adapter logits verified; 1,410.8 MiB peak |

The numbers are rounded from the stored evidence. A different driver, image, model revision, quantization, context length, request shape or concurrent load can change them. The full evidence set also records availability of unrelated mining containers, exact GPU UUIDs, cleanup and workspace isolation.

## Actual measurement, estimates and hardware specifications

Three kinds of numbers appear in documentation and dashboards:

- **Measured:** observed during a dated qualification run with the recorded settings.
- **Projected or estimate:** calculated from a rate, such as hourly cost × hours or tokens per second converted to a continuous-use cost. Estimates assume a stated workload and are not observed results.
- **Hardware or model specification:** a nominal property such as VRAM capacity or a model's parameter count. It is not a performance measurement.

When a warm result differs from a cold result, both are reported separately. Server startup, first-request model loading and kernel compilation can dominate short tests. When concurrency changes a result, the number of requests and wall-clock window are described. Aggregate throughput across replicas is not used to claim that one request received all the GPUs.

## What Coresome does not claim

Coresome does not publish unmeasured competitor comparisons, universal throughput promises, guaranteed latency or a hidden multiplier for a larger GPU. Benchmarks are not service-level commitments. The model catalog and deployment quote remain the authority for which runtime and GPU configuration is available to you.

If you need a performance decision for your own workload, run a small representative test on the intended configuration, record the exact image/model versions and settings, and compare like-for-like measurements. Stop the instance when testing is complete to avoid paying for idle reservation time.
