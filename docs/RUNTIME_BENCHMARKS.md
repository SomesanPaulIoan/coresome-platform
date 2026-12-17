# Runtime and Workload Benchmarks

## Native Docker internal runtime

Native Docker remains the trusted-internal runtime. Phase 1 measured the
Rig 1/2/3/4 GPU baseline and qualification matrix; Phase 2A revalidated that
the migrated control plane preserves it.

A provisioned native container on Rig 2 with one RTX 4090 produced:

| Measurement | Result |
| --- | --- |
| CUDA driver probe | passed |
| Visible GPU UUIDs | exactly one, matching allocation |
| D2D copy | `927.54 GB/s` |
| H2D copy | `12.72 GB/s` |
| D2H copy | `10.53 GB/s` |

The four-GPU PyTorch instance saw exactly the four qualified UUIDs and
executed a 1024-square matmul on every device. Rig 2 GPU 81 remained outside
the instance and kept mining in its original container.

## Provisioning and lifecycle latency

All tested images were cached. Values are from completed agent commands:

| Operation | 1 GPU | 4 GPUs |
| --- | ---: | ---: |
| Mining stop total | 16.87 s | 20.74 s |
| LUKS/ext4 workspace | 7.21 s | 7.93 s |
| Container create | 0.41 s | 0.46 s |
| GPU verification | 0.11 s | 0.16 s |
| Provision total after preparation | 8.17 s | 9.00 s |
| Mining recovery during cleanup | 15.72 s | 16.06 s |
| Termination total | 16.39 s | 17.15 s |

An uncached image latency was not measured in Phase 2A. The current images
are 2-15 GiB and pulling them would add large, avoidable transfer load during
the migration. This remains a Phase 1 benchmark item and must be tested before
a public registry is enabled.

The first single-GPU attempt exposed two bugs and failed safely with zero
billable GPU seconds: an egress rule blocked established SSH replies, and the
30-second heartbeat timeout was too short during storage provisioning. The
established-reply exception and a 120-second heartbeat timeout fixed both.
The repeated single-GPU attempt passed.

## gVisor/nvproxy canary

gVisor `release-20261214.0` was verified against the official SHA-512 tarball.
Its driver list includes NVIDIA `580.178.04` and `580.196.07`. The runtime was
installed under `/opt/coresome-gvisor`, added as a secondary Docker runtime,
and loaded with `systemctl reload docker`. `runc` remained the default and
Docker was not restarted.

### RTX 4090

The non-GPU runsc smoke test passed. A one-GPU `--runtime=runsc` container ran
PyTorch 2.9.1+cu128 and a 2048-square CUDA matmul. This demonstrates functional
CUDA compatibility only.

### RTX 4080 SUPER isolation failure

The next container requested one exact RTX 4080 SUPER UUID. The CUDA probe
inside the sandbox reported:

```text
NVIDIA_VISIBLE_DEVICES: void
CUDA device count: 4
all Rig 1 GPU names visible
```

The gVisor container therefore saw GPUs that had not been allocated,
including cards still mining. Device-memory numbers collected during that run
are not qualified as isolated benchmarks. The test was stopped, the runtime
registration was rolled back without restarting Docker, and mining remained
active.

No RTX 5080 runsc test was started after this failure because the same runtime
could expose concurrently mining GPUs.

## Compatibility conclusion

Official gVisor support names T4, A100/A10G, L4, and H100. RTX 4090 is only
described as likely compatible (Ada family), while RTX 4080 SUPER and RTX
5080 are not official production targets. Driver-version support is necessary
but not sufficient.

Until exact UUID isolation and a full CUDA/PyTorch/NCCL/vLLM/shared-PCIe test
matrix pass on a dedicated non-mining test host, nvproxy:

- is not selected by the workload manager;
- is not commercially qualified;
- must not be exposed to public customers;
- is an explicit production-security launch blocker.

The current native Docker egress and filesystem isolation tests, mining
recovery, and concurrency behavior do not change that blocker.

## Phase 2A.1 hardened native CDI measurements

The production candidate now uses native CDI instead of the NVIDIA wrapper
and fixes the local image SHA-256 before container creation.

Measured under the hardened read-only profile:

| Workload | Measurement |
| --- | --- |
| RTX 4080 SUPER single-GPU device authorization | exact one CUDA UUID |
| RTX 4090 single-GPU authorization | exact one CUDA UUID |
| RTX 5080 shared-IOMMU pair | exact two CUDA UUIDs |
| NCCL all-reduce, two shared-IOMMU RTX 5080 | 3.85025 GB/s per rank |
| PyTorch distributed training, same pair | 99,920.92 samples/s |
| vLLM 0.33.0 single GPU | generation passed |
| vLLM tensor-parallel 2 on RTX 4090 | two devices, generation passed |
| cached standard image provisioning | 8.18-8.22 s total agent provision |
| cached vLLM image provisioning | 8.48 s total agent provision |
| native container creation | 0.40-0.50 s |
| 0.5 CPU limit stress | 49.76% observed |
| 2 GiB memory limit | `memory.current == memory.max` |
| 5.179 GB encrypted workspace exhaustion | `ENOSPC`; 16 KiB host delta |

The read-only profile initially rejected vLLM because FlashInfer and Triton
wrote under `/root` and Triton required executable compiled-object storage.
The fix keeps the base image read-only, directs durable caches to `/workspace`,
and adds explicitly bounded 512 MiB `.cache`/`.triton` and 64 MiB `.config`
tmpfs mounts. `/tmp` remains non-executable.

Rootless CDI selected one exact GPU but reported `rootlesskit (unconfined)`
and lacked I/O controls, so it is not adopted. gVisor's exact-UUID failure and
the issue #13621 relationship are documented in
[`CONTAINER_SECURITY.md`](CONTAINER_SECURITY.md).
