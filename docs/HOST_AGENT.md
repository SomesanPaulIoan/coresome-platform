# Coresome Host Agent

## Role

One Coresome agent runs on each self-managed GPU host. It is the local execution and verification plane for inventory, containers, encrypted storage, networking, mining transitions, telemetry and reconciliation.

The agent has no fleet-wide scheduling authority. It performs only typed commands associated with its enrolled host and reports observed state to the scheduler.

## Communication

The agent initiates outbound mutual-TLS requests. It does not require a public inbound management listener.

Every request includes a fresh nonce and bounded UTC timestamp. The scheduler binds the certificate to one host and rejects replayed or stale requests. Rotation uses a bounded overlap; compromise revokes current and overlap credentials.

Commands include an idempotency key and allocation fence. Results are persisted before acknowledgement and can be replayed safely.

## Inventory and identity

The agent reports:

- host identity, agent version, CPU, memory, kernel and pressure;
- local storage, Docker volume and infrastructure use;
- GPU UUID, model, driver, temperature, power, VRAM, clocks and utilization quality;
- PCIe path, link generation/width, NUMA and IOMMU context;
- Xid and GPU health diagnostics;
- per-GPU miner unit and container state;
- local allocation claims, ports and storage mappings.

NVIDIA UUID is the durable identity. PCI addresses and device indices are aliases.

## Container and storage operations

For a reserved allocation, the agent:

1. validates the host, fence, exact GPUs, counts, image identity and storage reservation;
2. masks and stops only the selected GPU mining units and verifies their containers are absent;
3. prepares or attaches the per-instance LUKS2 workspace;
4. creates the dedicated network policy;
5. starts the immutable image with explicit CDI devices and runtime profile v3;
6. inspects the container and CUDA-visible devices;
7. verifies the authenticated customer session path;
8. reports READY only when all checks pass.

Stop, Restart and Terminate recheck profile and ownership rather than trusting prior state. Termination removes only the selected container, network policy, storage mapping/key and claims.

## Network policy

The agent verifies the instance bridge is dedicated and IPv4-only. It maintains the host-wide deny/allow rules and creates a per-instance nftables table for rate enforcement.

Cleanup removes only the named instance table. Normal lifecycle never flushes unrelated rules or replaces global firewall tables.

## Mining independence

One Pearl container runs per unallocated GPU. The agent:

- runtime-masks the selected per-GPU unit before customer use;
- verifies no mining container exists for a claimed UUID;
- snapshots sibling container IDs and validated power limits;
- restores only released UUIDs after confirmed cleanup;
- fails the operation when an unrelated miner identity changes.

This model is preserved by the automated 20-instance, lifecycle and mining-restoration acceptance.

## Local reconciliation

If the scheduler is unavailable, the agent retains local claim and fence evidence. It does not independently allocate capacity or restart mining on a GPU that may still belong to an instance.

On heartbeat, unknown local claims quarantine matching UUIDs. The scheduler issues idempotent cleanup and waits for acknowledgement. Database restore or controller restart cannot cause automatic double allocation.

## Health, updates and telemetry

The agent reports heartbeat age and bounded health history. Missing heartbeats mark a host offline; missing GPUs quarantine rather than advertise capacity.

Software, kernel, driver, Docker and Container Toolkit changes use locked releases and approved maintenance. Deployment does not silently upgrade them. The agent can receive only typed update or maintenance commands; there is no arbitrary shell endpoint.

## Current limits

- A host-root or agent-certificate compromise affects that host until revoked and isolated.
- GPU telemetry is diagnostic and may be marked unreliable when independent readings conflict.
- Local claims protect ownership, not customer files after storage-hardware failure.
- The agent does not perform GPU reset, bus reset, driver unload or sanitization experiments on production mining hosts.

See [GPU_SCHEDULER.md](GPU_SCHEDULER.md), [CONTAINER_SECURITY.md](CONTAINER_SECURITY.md), [NETWORK_SECURITY.md](NETWORK_SECURITY.md) and [INSTANCE_LIFECYCLE.md](INSTANCE_LIFECYCLE.md).
