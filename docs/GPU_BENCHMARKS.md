# Coresome GPU Benchmarks and Qualification Measurements

Date: 2026-12-18 UTC

These are controlled qualification measurements, not marketing claims. All
allocations used exact NVIDIA UUID injection, the production read-only
container profile and unrelated mining-container/power-limit verification.

## Platform

- Host driver: NVIDIA `580.178.04` on Rigs 1–3; `580.196.07` on Rig 4.
- GPU families: RTX 4080, RTX 4080 SUPER, RTX 4090 and RTX 5080.
- PyTorch image: `2.10.0+cu128`, TorchVision `0.25.0+cu128`,
  TorchAudio `2.10.0+cu128`, NCCL `2.27.5`, Triton `3.6.0`.
- vLLM image: vLLM `0.33.0`, PyTorch `2.14.0+cu130`, CUDA `13.0`,
  NCCL `2.30.7`, Transformers `5.20.2`.
- Runtime: native Docker/runc with explicit CDI device names, read-only root,
  no added host capabilities and exact GPU UUID authorization.
- Normal GPU power limit: 320 W where configured.
- GPU VRAM remains physically distributed; aggregate VRAM does not imply one
  pooled address space.

## PyTorch arithmetic and NCCL

FP16/BF16 figures are independent 4096×4096 matrix multiplications on each
allocated GPU. The aggregate is the sum of independent per-GPU arithmetic and
must not be read as distributed-model scaling.

| Host / configuration | GPUs | FP16 per GPU (TFLOPS) | BF16 per GPU (TFLOPS) | NCCL all-reduce |
|---|---:|---|---|---|
| Rig 1 RTX 4080 | 1 | 94.9 | 94.8 | single GPU |
| Rig 1 RTX 4080 SUPER | 3 | 93.5–94.9 | 93.4–94.9 | 4.64 GB/s (world 3) |
| Rig 1 RTX 4080 SUPER | 2 | 94.6–94.9 | 94.5–94.9 | 3.96 GB/s |
| Rig 2 RTX 4090 | 4 | 158.2–164.2 | 145.9–154.0 | 2.91 GB/s (world 4) |
| Rig 3 RTX 5080 | 1 | 113.4 | 103.6 | single GPU |
| Rig 3 RTX 5080 same-NUMA pair | 2 | 112.9–113.5 | 103.1–104.7 | 3.87 GB/s |
| Rig 3 RTX 5080 shared-IOMMU pair | 2 | 112.0–114.0 | 102.5–104.5 | 3.83 GB/s |
| Rig 3 RTX 5080 same-NUMA | 3 | 111.6–114.6 | 102.2–105.3 | 4.41 GB/s |
| Rig 4 RTX 5080 | 1 | 115.5 | 105.8 | single GPU |
| Rig 4 RTX 5080 same-NUMA pair | 2 | 113.8–119.1 | 104.2–108.9 | 3.88 GB/s |

Rig 2’s quarantined fifth GPU remained in mining throughout the four-GPU
test. All unrelated mining containers retained their exact container IDs and
320 W power limits.

## CUDA memory copies

Representative CUDA driver API measurements from the Ubuntu image:

| Host / GPU | H2D GB/s | D2H GB/s | D2D GB/s |
|---|---:|---:|---:|
| Rig 1 RTX 4080 | 7.8 | 8.6 | 609.5 |
| Rig 1 RTX 4080 SUPER | 6.1 | 6.4 | 633.5 |
| Rig 2 RTX 4090 | 15.1 | 10.1 | 927.0 |
| Rig 3 RTX 5080 | 10.6 | 9.4 | 821.8 |
| Rig 4 RTX 5080 | 7.0 | 7.3 | 822.2 |

Five-GPU CUDA probes passed on both Rig 3 and Rig 4; per-device D2D ranged
from about 819–823 GB/s for the RTX 5080 systems.

## Qwen2.5-7B-Instruct on two RTX 5080 GPUs

Measured on Rig 4 with 2 × RTX 5080 on NUMA 2 in the signed PyTorch
`2.10.0+cu128` image, using a fresh encrypted workspace:

| Measurement | Result |
|---|---:|
| Hugging Face revision | `a09a35458c702b33eeacc393d103063234e8bc28` |
| Downloaded model size | 15,242,807,270 bytes (14.20 GiB) |
| Clean download | 122.28 s at 118.88 MiB/s |
| Model dtype | BF16, distributed across both GPUs |
| PyTorch VRAM allocation | 7,271.94 MiB and 7,271.95 MiB |
| Generated tokens | 45 |
| Generation time | 2.305 s |
| Time to first token | 0.690 s |
| End-to-end generation | 19.52 tokens/s |

The browser customer journey used the same public model through the commercial
dashboard and generated 24 tokens at 15.26 tokens/s. The shorter run includes
a larger first-token/tokenizer overhead share, which explains the lower
sample rate.

### Interrupted-download recovery

A second public model, Qwen2.5-0.5B-Instruct revision
`7ae557604adf67be50417f59c2c2f167def9a775`, was interrupted after 1.018 s
with 23,013,855 bytes in the workspace cache. Re-running the pinned download
completed successfully in 10.796 s, producing 10 verified files totaling
999,604,126 bytes. HTTPS certificate verification remained enabled and no
Hugging Face token was used.

### Storage hard cap

A one-GPU allocation with the standard 20 GiB encrypted volume exposed
20,940,668,928 bytes total filesystem capacity (about 19.50 GiB after ext4
metadata) and 20,923,781,120 bytes available. A 21 GiB `fallocate` failed with
`No space left on device`, exit code 1. Termination removed the encrypted
mapping and workspace directory.

## vLLM inference

Actual Qwen2.5-0.5B-Instruct serving through the signed vLLM image used a
loopback-only API with a required API key. The harness verified HTTP 401 for
unauthenticated access, then ran one cold request followed by three warmed
requests of 48 tokens each.

| Host / GPU | Mode | Server ready | Cold first request | Warmed tokens/s | NCCL |
|---|---|---:|---:|---:|---|
| Rig 1 RTX 4080 | 1 GPU | 41.2 s | 0.90 s | 71.02 | single |
| Rig 1 RTX 4080 SUPER | 1 GPU | 41.1 s | 0.92 s | 72.42 | single |
| Rig 1 RTX 4080 SUPER | TP2 | 51.1 s | 0.90 s | 53.62 | passed |
| Rig 2 RTX 4090 | 1 GPU | 45.1 s | 1.08 s | 72.91 | single |
| Rig 2 RTX 4090 | TP2 | 56.1 s | 1.06 s | 58.11 | passed |
| Rig 3 RTX 5080 | 1 GPU | 102.2 s | 42.18 s | 70.90 | single |
| Rig 3 RTX 5080 | TP2 | 114.1 s | 41.65 s | 57.23 | passed |
| Rig 4 RTX 5080 | 1 GPU | 103.1 s | 42.19 s | 73.05 | single |
| Rig 4 RTX 5080 | TP2 | 114.1 s | 41.63 s | 56.60 | passed |

The first RTX 5080 request performs one-time backend kernel compilation;
subsequent requests are normal. This cold-start cost is reported separately
and is not used as the sustained throughput figure. GPU snapshots after
inference showed about 5.4–8.5 GiB used per GPU, 35–47 °C and 54–97 W for the
small validation model.

## Images and distribution

Docker image-list sizes and cold pull times through the private Registry:

| Image | Docker list size | Rig 1 | Rig 2 | Rig 3 | Rig 4 |
|---|---:|---:|---:|---:|---:|
| Ubuntu + CUDA | 15.8 GB | 377.4 s | source/cached | 87.0 s | 355.0 s |
| PyTorch + CUDA | 29.3 GB | 424.2 s | source/cached | 365.0 s | 366.3 s |
| JupyterLab | 29.3 GB | 26.0 s | source/cached | 19.2 s | 19.9 s |
| vLLM | 37.1 GB | 660.9 s | source/cached | 822.4 s | 832.5 s |

Jupyter pulls reused layers already present from PyTorch, which explains the
short times. The first Ubuntu pull measurements ran concurrently and therefore
show substantial bandwidth variance.

Provisioning in the controlled qualification runs took approximately
66–173 seconds with the image cached. Signed registry/signature/SBOM
verification dominates that duration and occasionally runs concurrently with
large image distribution; the agent allows up to 300 seconds per verification
step.

## Telemetry validation

The final two-GPU browser journey reported:

- idle: both allocated GPUs 0% reported utilization, 1 MiB VRAM, 0 compute
  processes and low power;
- active independent workload: 100% / 97% utilization, 448 / 713 MiB VRAM,
  320.00 / 319.77 W, 64 / 69 °C and 1 / 2 compute processes;
- CPU: two busy logical CPUs on a 16-vCPU entitlement reported 12.500625%,
  rather than raw Docker 200%;
- RAM limit: 32,768 MiB;
- encrypted SSD limit: 100 GiB for the pricing-case allocation.

Earlier sampling also observed a driver-reported 100% utilization with
2 MiB VRAM, 0 processes and 53–63 W. The agent preserves the raw value and
reports utilization as unavailable when that contradiction is present; it
never fabricates zero utilization.

## Measurement limitations

- Synthetic matmul does not predict every model or library.
- Aggregate independent TFLOPS is not distributed scaling.
- Short generation samples include a larger first-token fraction.
- RTX 5080 CUDA/NCCL behavior depends on NUMA placement; cross-NUMA sets are
  excluded by qualification.
- Temperatures, power and throughput vary with clocks and ambient conditions.
- Native shared-kernel Docker remains a trusted-internal boundary and is not a
  hostile multi-tenant security benchmark.
