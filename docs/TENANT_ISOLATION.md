# Tenant Isolation

## Security domain

Coresome provides exclusive GPU allocation and account isolation inside a shared physical-host boundary. It does not provide a dedicated physical host or a hardware-isolated virtual machine.

Each customer instance receives:

- exact assigned NVIDIA GPU UUIDs through native CDI;
- a hardened native container profile v3;
- bounded CPU, RAM, swap, PIDs, tmpfs and log space;
- a read-only root and platform runtime paths;
- a per-instance encrypted local workspace with a hard quota;
- a dedicated bridge and host firewall/rate policy;
- a unique SSH host key and scoped browser-access grants.

It receives no Docker socket, host filesystem, host-management credential, mining credential, private administrative route or other customer's storage.

## Shared boundary

The host Linux kernel, rootful Docker daemon and NVIDIA driver are shared. A kernel, runtime or driver vulnerability can cross container boundaries. The controls reduce reachable surface and prevent normal-operation cross-account access; they do not turn native containers into virtual machines.

The scheduler and database enforce exact GPU claims. Host agents enforce runtime, image, device, network, storage and mining invariants before readiness and on restart.

## Network and filesystem isolation

Containers use a dedicated IPv4-only bridge with inter-container communication disabled. Host policy blocks loopback, private networks, metadata, host services and sibling destinations. Customer web egress is bounded and rate-limited.

File operations are rooted at encrypted `/workspace` with fd-relative/no-follow handling. Jupyter uses a separate browser origin and container-private bridge credential. The browser cannot select a destination.

## Lifecycle independence

Reserving one GPU runtime-masks and stops only its independent miner unit and container. Sibling GPUs retain their miner container IDs and power limits. Stop/Start, Restart and Terminate affect only the selected instance and its claims. On termination, only released UUIDs return to mining.

## Measured controls

Live evidence covers:

- exact one-UUID CDI exposure for all 20 customer instances;
- CUDA/PyTorch execution inside the allocated containers;
- runtime profile, capabilities, seccomp, AppArmor, no-new-privileges, read-only root, mounts and limits;
- CPU/RAM isolation and quota;
- File Manager, SCP and SFTP persistence;
- cross-account not-found and denied responses;
- same-host peer preservation during lifecycle;
- exact billing and mining restoration.

## Residual risks

- shared host kernel, rootful daemon and NVIDIA driver;
- no verified hardware GPU memory sanitization;
- no independent security review or certification;
- host/disk failure can lose a local workspace;
- public Internet ingress and abuse controls require scale work;
- one service host and PostgreSQL deployment remain a shared failure domain.

These are accepted only within the documented current scope. Workloads requiring VM separation or hardware-verified erase are not offered.

See [TENANT_ISOLATION_MATRIX.md](TENANT_ISOLATION_MATRIX.md), [CONTAINER_SECURITY.md](CONTAINER_SECURITY.md), [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md) and [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md).
