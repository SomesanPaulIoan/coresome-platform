# Phase 4 Architecture Decision: Docker-only commercial runtime

## Decision

On 2026-12-20 the owner selected Docker as the exclusive commercial workload
runtime for Coresome.ai. Phase 4 therefore does not implement or migrate the
platform to KVM, QEMU, Kata Containers, or another VM-backed runtime.

This decision supersedes the earlier Phase 2A proposal to make a VM or
microVM the default for unrestricted public customers. It does not close the
security gate: native Docker shares the host kernel and NVIDIA driver trust
domain and must be assessed as such.

## Why

The existing platform already runs one independently controlled container per
physical GPU and uses exact NVIDIA UUID CDI injection, native `runc`, a
read-only root, explicit seccomp and AppArmor profiles, no-new-privileges, a
small capability set, resource limits, isolated networks, and encrypted
per-instance workspaces. Migrating the supported application catalog to a VM
runtime would be a separate, high-risk programme requiring hardware, driver,
and application qualification. The owner chose to deepen the controls around
the runtime already qualified for the fleet.

## Required controls

The Docker-only implementation must continue to provide and verify:

- `--privileged=false`, no host PID/IPC/UTS/user namespace sharing, no Docker
  socket or host-filesystem mounts, and explicit `docker-default` AppArmor,
  built-in seccomp, and `no-new-privileges`;
- exact per-allocation NVIDIA CDI device names for every requested UUID, with
  post-create UUID verification and denial of unrequested GPUs;
- read-only container roots, bounded tmpfs and logs, CPU/RAM/swap/PID limits,
  encrypted LUKS2 workspace quotas, and no implicit host mounts;
- server-side validation of every deployment field and an allowlist of host
  agent operations; customer input must never select privileged Docker flags;
- IPv4 and IPv6 egress controls that deny management networks, metadata,
  host services, other instances, and unsupported protocols while preserving
  Git, package-repository, model-repository, HTTP, HTTPS, and DNS workflows;
- image digest resolution and signature/SBOM checks before a signed catalog
  image is admitted, with `--pull=never` at workload start;
- explicit GPU handoff records and conservative quarantine/recovery states
  until a supported reset or sanitization procedure is measured.

## Industry reference, not equivalence

Vast.ai's public compliance page describes workloads running in unprivileged
Docker containers with no shared filesystems, and its security FAQ describes
per-client namespaces, cgroups, network, filesystem, and process separation.
Those statements are useful reference points for the controls Coresome should
measure. They are not evidence that Coresome has identical host hardening,
hypervisor-level isolation, physical security, or independent assurance.

Sources consulted:

- [Vast.ai Compliance — Platform Security](https://vast.ai/compliance)
- [Vast.ai Security FAQ](https://docs.vast.ai/guides/reference/faq/security)
- [Docker Engine seccomp profiles](https://docs.docker.com/engine/security/seccomp/)
- [Docker Engine AppArmor profiles](https://docs.docker.com/engine/security/apparmor/)

## Residual risk

The Docker-only decision leaves these risks explicit and open until evidence
or an independent review closes them:

1. A kernel or NVIDIA driver escape can cross the container boundary and reach
   the host or other tenants.
2. Rootful Docker and the NVIDIA container runtime are privileged host
   components; limiting capabilities inside the container does not eliminate
   that host trust boundary.
3. Docker's built-in seccomp and `docker-default` AppArmor profiles are
   compatibility profiles, not a proof against every kernel attack.
4. NVIDIA GPU memory remanence and supported reset/sanitization remain
   hardware-specific qualification questions. Container destruction is not a
   sanitization guarantee.
5. A compromised host agent has host authority over its rig; the control plane
   must fence and reconcile uncertain resources rather than trust a silent
   agent.

Unrestricted external hostile multi-tenancy and real payments remain gated on
independent review, measured isolation and sanitization evidence, secure
supply-chain operations, and explicit owner risk acceptance.
