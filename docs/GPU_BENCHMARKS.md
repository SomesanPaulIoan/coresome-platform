# GPU Benchmarks

Date: 2026-12-18 UTC

These are qualification measurements, not marketing claims. Results depend on
GPU topology, clocks, power limits and concurrent work. All reference runs
used exact NVIDIA UUID allocation with unrelated mining containers preserved.

## Hardware and software

- Host driver: NVIDIA 580.178.04 on Rigs 1–3; 580.196.07 on Rig 4.
- GPU families: RTX 4080, RTX 4080 SUPER, RTX 4090 and RTX 5080.
- PyTorch qualification stack: PyTorch 2.9.1, CUDA 12.8, NCCL 2.27.5.
- Container runtime: native Docker/runc with exact native CDI device names.
- Normal GPU power limit: 320 W where configured.
- Aggregate GPU VRAM is physically distributed; it is not one pooled address
  space.

## Owner validation on two RTX 5080 GPUs

The owner ran this workload without administrative infrastructure access:

| Measurement | Result |
|---|---:|
| Allocated GPUs | 2 × RTX 5080 |
| Independent FP16 matmul GPU 0 | 110.59 TFLOPS |
| Independent FP16 matmul GPU 1 | 110.58 TFLOPS |
| Aggregate independent arithmetic | 221.17 TFLOPS |
| Model | Qwen2.5-7B-Instruct, about 15.23 GB |
| Download | about 119 s |
| Loading | BF16 distributed across both GPUs |
| Measured terminal generation | up to 30.13 tokens/s |
| PyTorch VRAM allocation | 6.22 GiB and 7.96 GiB |

The aggregate TFLOPS is the sum of separate per-GPU matrix multiplications.
The 30.13 tokens/s result is a distributed-model end-to-end measurement.
They are different workloads and must not be compared as equivalent scaling.

## Phase 1 CUDA and NCCL qualification

- Rig 2, four RTX 4090:
  - CUDA D2D: 922.07–927.78 GB/s;
  - NCCL all-reduce: 2.92 GB/s;
  - DDP training: 101,220 aggregate samples/s;
  - the quarantined fifth GPU retained its miner container and was excluded.
- Rig 3, two shared-PCIe/shared-IOMMU RTX 5080:
  - CUDA D2D: about 821–823 GB/s;
  - NCCL all-reduce: 3.84–3.85 GB/s;
  - DDP training: about 99,921–101,742 aggregate samples/s;
  - exact two-GPU CDI visibility on the shared-IOMMU pair.
- Rig 1 RTX 4080/4080 SUPER:
  - H2D about 6.1–7.8 GB/s;
  - D2H about 6.4–8.5 GB/s;
  - CUDA D2D about 610–635 GB/s.
- Rig 4 RTX 5080:
  - H2D about 6.9–10.7 GB/s;
  - D2H about 7.1–9.4 GB/s;
  - CUDA D2D about 821–823 GB/s.

Detailed per-UUID values and PCIe links are in `docs/GPU_INVENTORY.md`.

## vLLM qualification

The prior internal vLLM run used vLLM 0.33.0, PyTorch 2.14.0+cu130 and CUDA
13.0:

- one RTX 4090: generation passed;
- two RTX 4090 tensor-parallel ranks: generation passed and both devices were
  visible;
- provisioning with the cached image took about 8.5 seconds after GPU release.

Peak temperature and sustained throughput for this exact image are not stored
in the earlier report and are therefore not claimed here. RTX 5080 vLLM
qualification is pending.

## Reproducible customer benchmark

`examples/gpu_benchmark.py` measures independent per-GPU matrix multiplication
and reports dtype, size, repeats, elapsed time, TFLOPS and VRAM. Run it inside
an allocated instance:

```bash
python examples/gpu_benchmark.py --size 4096 --repeats 20 --dtype float16
```

Use the same image, driver, power limit and matrix size when comparing hosts.
Record peak temperature and power from the dashboard during the run.

## Template images and startup

- Existing cached Phase 1 image provisioning completed in roughly 8.2–9.0
  seconds after GPU release in prior tests.
- The new developer-base image has a local size reported by Docker of about
  11.8 GB in image-list terms; the uncompressed image metadata reports
  4,209,281,633 bytes of content layers. It is not yet measured as cached or
  uncached on each rig.
- The PyTorch and Jupyter Phase 2B.2 images each have a Docker image-list size
  of about 27.9 GB because they include the CUDA development toolchain and
  CUDA 12.8/PyTorch libraries. They are not yet loaded on the rigs.
- Uncached large-image pull time is not qualified and must use the approved
  private path before catalog enablement.

## Measurement limitations

- Synthetic matrix multiplication does not predict every model.
- Independent aggregate TFLOPS is not distributed scaling.
- PCIe generation affects transfers more than resident arithmetic.
- Power and thermal results vary with ambient conditions and concurrent
  workloads.
- The current native shared-kernel Docker runtime is trusted-internal and is
  not a hostile multi-tenant benchmark boundary.
