# Secure Host Onboarding Runbook

## Scope

This runbook adds a Coresome-owned Linux GPU host without hardcoding host
count, GPU count, model, location, address, CPU architecture, NUMA topology,
or storage size. It preserves one independent miner per physical GPU and
admits no GPU to commercial scheduling until qualification is measured.

Supported target families include RTX 3060, RTX 3090, RTX 4090, RTX 4080 /
4080 SUPER, and RTX 5080. A name match is not qualification; each exact host,
GPU model, count, topology, driver, CUDA/runtime and capacity scope must pass
the applicable qualification matrix.

## 1. Prepare host identity and recovery

1. Confirm physical ownership, inventory serial/UUIDs, location and separate
   network/failure domain.
2. Verify SSH, console/recovery access and Tailscale are enabled before any
   reboot. Reboot hosts one at a time and confirm Tailscale reachability
   afterward.
3. Install the approved Ubuntu/kernel/NVIDIA/Container Toolkit baseline.
   Record versions; do not silently upgrade an existing production driver.
4. Keep all GPUs bound to the host NVIDIA driver. VFIO and guest passthrough
   are not part of the baseline. Do not use unsafe `pci=realloc`, ACS
   overrides, or disable DMA protection merely to force an IOMMU layout.
5. Record CPU virtualization/IOMMU flags, IOMMU groups, PCIe ancestry, NUMA
   nodes, GPU auxiliary functions, FLR/reset capability and current link
   state with `scripts/phase4/hardware_inventory.py` or the existing
   read-only `scripts/phase2a2/assess-gpu-reset.py`.

## 2. Establish the unique host identity

The control plane issues a one-time enrollment token; the host generates a
private key and CSR locally. The private key never leaves the host.

```bash
# On the VPS, as the control-plane service user:
PYTHONPATH=/opt/coresome/current python3 -m coresome.cli \
  --config /etc/coresome/config.json enroll-token \
  --host-id <unique-host-id> --name '<operator label>' \
  --location '<location-id>' --output /root/<host>.enroll.token
```

Transfer the one-time token over the authenticated private path, install the
pinned agent with `scripts/phase1/install-agent.sh`, and remove the token
from temporary locations after enrollment. Enrollment is certificate-based
and does not expose a host administrative API. The host ID is not a public
offer identifier; public offers use opaque IDs.

## 3. Network and agent baseline

1. Install the agent service and outbound control URL over mTLS.
2. Apply the egress and host-input chains with
   `scripts/phase2a/configure-agent-egress-policy.sh` and the matching network
   policy code. Verify new container-to-host and private-network traffic is
   dropped while established replies and 80/443 Internet egress work.
3. Ensure the customer bridge is IPv4-only; do not enable IPv6 on the shared
   bridge unless an equivalent tested policy is deployed.
4. Run `scripts/phase0/install-mining-stack.sh` with the pinned miner image
   and validated per-GPU power limits. Verify exactly one independent
   `coresome-miner@<UUID>` unit/container per physical GPU.
5. Confirm agent heartbeat is ONLINE and exact GPU UUID inventory matches the
   physical operator inventory.

## 4. Capability discovery and qualification

Capture and retain, without customer data:

- CPU model/threads, memory, NUMA, storage physical/committed/uncommitted
  bytes and filesystem health;
- GPU model, UUID, bus address, driver, VRAM, clocks, power limit, PCIe
  current/max link width/gen, IOMMU group/NUMA ancestry;
- exact CDI visibility and unallocated-device denial;
- CUDA, PyTorch and supported multi-GPU/NCCL tests with exact UUIDs;
- each catalog workload's host/model/count/topology/driver/CUDA/image scope;
- reset/sanitization capability and any shared IOMMU/PCIe reset dependency.

Use `tools/phase3c_fleet_qualification.py`, `scripts/phase3c/qualify_gpu_canary.py`,
and the relevant `tools/phase3d_*_qualification.py` suites. Keep qualification
rows `pending`/inactive until the measured evidence is attached. Never let
the scheduler advertise an unqualified GPU, topology or driver range.

## 5. Model cache and monitoring

1. Create an empty host-local cache directory with explicit byte budget and
   owner-only staging permissions. Do not add a NAS or cross-host volume.
2. Sync only approved public model revisions using the cache manifest tools;
   verify every artifact checksum and mount revisions read-only.
3. Confirm cache capacity is separate from customer workspace reservation
   and infrastructure margin.
4. Install the GPU monitor timer and verify the control-plane Operations view
   receives temperature, power, VRAM, clocks, utilization quality, Xid and
   health state.
5. Add the host to external monitoring/failure-domain coverage. A host is not
   production-ready merely because its agent shows ONLINE.

## 6. Controlled admission

1. Put the host in `DRAINING` or `MAINTENANCE` in Operations while tests run.
2. Deploy one exact qualified canary, verify application/runtime/workspace/
   SSH/File Manager behavior, stop and terminate it, and verify the original
   miner container IDs/power settings are restored.
3. Run concurrent multi-customer and overlapping-request tests. No duplicate
   GPU claim, port, CPU/RAM/storage overcommit, or unrelated mining restart is
   permitted.
4. Record the host, GPU family, driver/kernel, runtime profile, image digests,
   evidence paths and remaining limitations in the qualification catalog.
5. Only an administrator may change the host to `NORMAL` scheduling after all
   gates pass. Every state change is audited.

## 7. Failure and removal

- Lost heartbeat makes the host OFFLINE; its local claims remain fenced and
  are never released solely on timeout.
- A GPU with uncertain cleanup is quarantined; requalification requires
  evidence and a reason.
- Removing a host requires draining, confirming no active instances, taking
  an encrypted backup, revoking its certificate, and preserving its local
  workspace/user data policy before any host wipe.
- Never delete unknown data or run a broad recursive delete during
  decommissioning.
