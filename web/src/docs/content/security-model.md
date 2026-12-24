# Security model and isolation boundaries

Coresome runs customer workloads in native Linux Docker containers on GPU hosts that are operated by Coresome. The design limits device, filesystem, network and resource access, but it does not turn the host into a hardware-isolated virtual machine. This page explains the real boundary so your workload design can account for it.

## Account and application boundary

Public browsing is separate from authenticated customer access. Sessions use HttpOnly, SameSite=Strict cookies, authenticated mutations require CSRF protection, and every API request checks account ownership and role on the server. Cross-account instance, file, log, metric, invoice and support resources return not-found rather than confirming that an object exists.

Browser workspace tools use one-time grants and short-lived, deployment-scoped credentials. JupyterLab runs on loopback in the customer container and is reached through an isolated authenticated gateway on a separate origin. Its service secret is not placed in browser JavaScript or a shareable URL. A notebook therefore cannot read the dashboard's cookies or reach another customer's instance by changing an ID.

## Container and device isolation

Each workload gets an explicit set of GPU devices selected by stable NVIDIA UUID. The runtime uses native CDI device names instead of a broad “all GPUs” selector, and the scheduler reserves those devices and the associated CPU, RAM, storage and port atomically.

The container profile includes:

- a read-only root filesystem and `/etc`, with durable writes confined to encrypted `/workspace`;
- an explicit least-privilege capability set;
- Docker's built-in seccomp profile and `docker-default` AppArmor profile;
- `no-new-privileges`;
- CPU, memory, swap, PID and storage limits;
- no access to the host Docker socket, host filesystem or host management credentials;
- no host-network mode and no direct access to private infrastructure networks.

The container still runs under a rootful Docker daemon on a shared Linux kernel. A kernel or NVIDIA driver vulnerability that crosses the device boundary can affect the host. Container root is not host root, but the host kernel and NVIDIA driver remain part of the trusted computing base. Coresome does not describe this runtime as equivalent to a KVM or hardware-isolated VM.

## GPU visibility and memory

An exact allocation prevents a container from seeing another customer's GPU device. It does not automatically erase residual GPU memory from a previous workload. Coresome does not currently claim verified hardware-level sanitization or safe individual GPU reset as a product feature.

Workloads that require verified hardware erasure, hostile multi-tenant GPU execution or a formal separation between two mutually untrusted GPU tenants remain outside the supported security claim. Treat GPUs as shared-host infrastructure: run only workloads you trust enough for that boundary, keep secrets in workload memory only when necessary, and do not use an untrusted workload to process data whose exposure to a compromised host would be unacceptable.

:::warning Preserve the platform boundary
Do not attempt to access host devices, management services, another instance's network or a GPU that was not allocated to your container. Those actions are outside the supported environment and can affect other customers.
:::end

Two allocated GPUs do not create one unified VRAM pool or a hardware memory barrier. Multi-GPU software must be designed for device-distributed memory and must respect the qualified topology rules, including same-NUMA placement where applicable.

## Storage and network

The per-instance encrypted local workspace is mounted at `/workspace` and enforced against the selected quota. File Manager and filesystem helpers reject traversal and symlink escapes from the workspace root. The workspace key is not passed to the customer container as a reusable management credential and is removed when the instance is terminated.

Container egress is restricted to ordinary Internet web traffic needed by workloads and package/model downloads. Outbound traffic cannot reach host loopback, private networks, link-local metadata endpoints, host services or another customer instance; loopback inside the same container remains available for that workload's own services. Inbound access exists only through the reviewed public SSH path, authenticated browser tools and qualified application routes. There is no public Docker, PostgreSQL, scheduler or host-agent interface.

## Related controls

Coresome uses rate limits, bounded requests, audit events and short-lived grants to reduce abuse. Administrative access requires an authenticated role and TOTP MFA; payment-provider secrets remain server-side and are not included in browser bundles. Security controls are reviewed through automated tests, internal checks and operational review. Internal testing is not described as an independent audit or a security certification.

Coresome does not currently claim SOC 2, ISO 27001 or another independent certification. The [shared responsibility model](/docs/shared-responsibility) explains what remains your responsibility. If you identify a weakness, follow [Responsible vulnerability disclosure](/docs/responsible-disclosure).
