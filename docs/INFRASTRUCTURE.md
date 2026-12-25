# Coresome Infrastructure

This document provides a sanitized operational overview of the production fleet. Exact host addresses, credentials, access commands, disk serial numbers and GPU UUIDs are operational inventory outside public documentation.

## Fleet

| Resource | Current baseline |
| --- | --- |
| Compute hosts | Four self-managed Ubuntu Linux GPU hosts |
| Physical GPUs | 20 NVIDIA GPUs: RTX 4080, RTX 4080 SUPER, RTX 4090 and RTX 5080 |
| Qualified capacity | 20 commercially qualified GPUs; 17 can receive the full standard package simultaneously |
| Storage | Local NVMe/SSD per host; no shared NAS dependency |
| Control plane | Separate scheduler, commercial, gateway, database and public SSH services on a service host |
| Networking | Public HTTPS and SSH edge plus private authenticated host-agent transport |
| Backups | Encrypted platform backup, verified restore and second ciphertext replica |

The standard package is configurable up to 8 vCPU, system RAM equal to nominal VRAM and 20 GiB encrypted SSD per GPU. Some hosts use a documented capacity-balanced package for full-host allocations so remaining GPUs retain the required safe package.

## Host state model

Each GPU is tracked from inventory through qualification, idle, reserved, ready, released, quarantined or offline state. A claim identifies the owning allocation and fence. PCI bus address, NUMA and PCIe/IOMMU topology are recorded as context; NVIDIA UUID remains the durable resource identity.

A healthy idle GPU runs one independent mining container. Customer allocation masks and stops only the selected GPU's unit. Release restores only released UUIDs. GPU power limits, temperature, power draw, VRAM, PCIe link, utilization, accepted shares and Xid events are measured during lifecycle qualification.

## Runtime platform

Hosts run:

- Ubuntu Linux and the validated NVIDIA driver;
- NVIDIA Container Toolkit and boot-time CDI generation;
- Docker Engine with a local Unix socket only;
- one systemd unit per GPU miner and power control;
- Coresome GPU monitor and host agent;
- local KVM/console recovery and private SSH/network administration.

Kernel, NVIDIA, Docker and toolkit versions are controlled assets. They are not upgraded automatically with customer deployments.

## Storage and capacity

GPU hosts use local NVMe/SSD for Docker images, infrastructure and per-instance encrypted workspaces. Actual capacity accounting separates:

- physical free bytes;
- infrastructure and Docker use;
- reserved storage;
- actual customer use;
- unused reservations;
- uncommitted capacity.

The scheduler admits storage only from the byte-based uncommitted balance and preserves infrastructure margins. A workspace volume is capped by its ext4 filesystem and removed on permanent termination.

## Service host

The shared service host runs Coresome under isolated users, releases, systemd units, databases, logs, backups and credentials. It also runs unrelated production services that are outside Coresome's change scope.

Normal Coresome operations preserve those services and do not:

- restart the shared Docker or networking daemon;
- prune global containers;
- replace global firewall tables;
- restart or reconfigure the shared reverse proxy;
- rewrite unrelated TLS, DNS or production data;
- reboot or upgrade the host as part of documentation or customer lifecycle work.

## Network model

The public edge exposes only reviewed website/API and customer SSH routes. Administrative and agent communication remains private and authenticated. Outbound host-agent connections avoid a public listening management interface on each GPU host.

Customer containers use isolated bridges and firewall policy. Allowed Internet traffic is limited to the reviewed web path; loopback, private networks, metadata, multicast, host services and sibling instances are denied. Per-instance limits are removed with the instance.

## Backup and recovery

Platform backups include the control, commercial and gateway databases and required configuration. They are encrypted, checksum-verified, restored into an isolated database environment and checked through a restored controller. Ciphertext is copied to a second location without the decryption key.

Customer workspaces are not included. A local GPU-host disk failure can destroy an instance workspace and is a disclosed product limitation. Service-plane recovery is not high availability.

## Monitoring

Monitoring covers hosts, agents, GPUs, allocation/mining state, PostgreSQL, backups, payment and email workers, public endpoints and protected infrastructure. An external monitor runs outside the primary service failure domain and sends email alerts. Independent paging is not configured.

## Current bottlenecks

- One service host and one PostgreSQL deployment.
- Interactive browser and SSH file transfer shares the service host.
- No independent pager or secondary on-call coverage.
- Local customer workspaces have no automatic recovery across hosts.
- Additional GPUs and hosts require measured qualification before customer availability.

See [ARCHITECTURE.md](ARCHITECTURE.md), [HIGH_AVAILABILITY_ARCHITECTURE.md](HIGH_AVAILABILITY_ARCHITECTURE.md), [DATA_GATEWAY_ARCHITECTURE.md](DATA_GATEWAY_ARCHITECTURE.md) and [PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md).
