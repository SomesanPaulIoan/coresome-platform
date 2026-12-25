# Independent Security Audit Checklist

## Scope and evidence

- [ ] Confirm repository commit, deployed VPS release, agent release, and image
      digests match the audited materials.
- [ ] Obtain read-only access to controller inventory, audit events, backup
      integrity records, registry policy, and monitoring.
- [ ] Confirm no public Coresome service or domain is enabled.
- [ ] Confirm `zecelaexamene.ro` dependency inventory and zero-regression
      boundary.
- [ ] Authorize exact adversarial test hosts, GPU UUIDs, time window, and
      recovery owner. Do not test reset on shared production mining hardware.

## Control plane and authentication

- [ ] Verify one active scheduler, Rig 2 controller stopped, and database
      claims/ports unique under concurrent transactions.
- [ ] Review SQLite backup consistency, WAL/locking, corruption handling, and
      PostgreSQL pre-billing plan.
- [ ] Test mTLS cert mapping, one-time enrollment, nonce replay, timestamp skew,
      rotation overlap, revocation, and stale fence rejection.
- [ ] Verify agent/admin binds `127.0.0.2`, Tailscale Serve mapping only 9443,
      and public/LAN ports closed.
- [ ] Attempt unauthenticated admin, direct tailnet admin, replay, certificate
      confusion, and stale-agent command attacks.
- [ ] Separately verify the commercial `https://coresome.eu/admin` and
      `/api/v1/admin/*` surface requires immutable administrator identity,
      stored role, MFA, fresh step-up for writes, CSRF, exact origin and rate
      limits, and cannot reach the private infrastructure admin listener.
- [ ] Review usage metering for failed provisioning, interruption, clock
      changes, and concurrent termination.

## Host and runtime

- [ ] Verify Docker daemon listens only on Unix socket; no unauthenticated TCP.
- [ ] Verify rootful/rootless version, kernel, NVIDIA driver, toolkit, cgroup
      v2, and patch exceptions.
- [ ] Inspect runc OCI config, namespaces, mounts, masks/read-only paths,
      capabilities, seccomp, AppArmor, no-new-privileges, and device cgroup.
- [ ] Attempt container escape primitives with only approved non-destructive
      tests: mount, mknod, raw socket, ptrace, namespace join, host device open,
      Docker socket, host files, and kernel keyring.
- [ ] Verify the v2 drift checker rejects privileged, writable-root, extra-cap,
      host-namespace, missing-security-option, wrong-image, and extra-mount
      containers.
- [ ] Verify no unrelated mining container ID/process/power limit changes.

## GPU and CDI

- [ ] Generate/refresh CDI and verify every UUID maps to the correct current
      `/dev/nvidiaN` across reboot.
- [ ] Test one exact GPU on RTX 4080 SUPER, RTX 4090, and RTX 5080.
- [ ] Test two/four GPU CDI and confirm no unrequested UUID, node, or ioctl
      access.
- [ ] Verify device-cgroup denial by constructing an unallocated/generic device
      in a test-only `CAP_MKNOD` canary.
- [ ] Test shared-PCIe/shared-IOMMU groups for CUDA, NCCL, training, inference,
      vLLM, and adjacent-mining impact.
- [ ] Confirm nvproxy remains disabled and reproduces issue #13621 only on an
      isolated test host.

## Storage and sanitization

- [ ] Verify LUKS2 PBKDF2, explicit 64-byte key handling, ext4 hard capacity,
      no host overcommit, read-only root, and bounded tmpfs.
- [ ] Exhaust quota from tenant root and verify ENOSPC/host delta.
- [ ] Kill/recreate container and preserve `/workspace` on temporary restart;
      permanent termination must remove mapper, key, backing file, and data.
- [ ] Verify another tenant cannot read the volume or key.
- [ ] Review supported GPU reset capability on isolated hardware for each GPU
      family and reset dependency/IOMMU behavior.
- [ ] Require a documented hardware sanitization result before approving
      sensitive sequential reuse; memory-marker scans alone are insufficient.

## Network and abuse

- [ ] Verify deny to Tailscale/CGNAT, RFC1918, loopback, link-local metadata,
      multicast, host services, VPS, other rigs, and other containers.
- [ ] Verify Internet DNS through Docker resolver, TCP/UDP 80/443, direct DNS
      denial, and other ports blocked.
- [ ] Measure upload/download rate limits and deletion of per-instance nft
      tables on stop/termination.
- [ ] Exercise abuse-signal events and cooldown without false release of
      ownership.
- [ ] Review public ingress design: separate SSH gateway, direct data path,
      no shared VPS bottleneck, authentication/rate/audit.

## Supply chain and registry

- [ ] Verify private registry binds only Tailscale, has TLS verification, and
      returns 401 without auth.
- [ ] Verify reader/publisher identities and deletion/tag mutation controls.
- [ ] Verify immutable digest references, `--pull=never`, local image ID pin,
      Cosign signature verification, and signed SPDX SBOM verification.
- [ ] Review critical/high vulnerability scan policy and unresolved findings.
- [ ] Review Cosign private-key storage, rotation, revocation, recovery, HSM
      plan, and agent public-key rollout.
- [ ] Confirm official tool downloads and checksums are pinned.

## Backups and recovery

- [ ] Verify encrypted backup is off the VPS, not world-readable, checksummed,
      and restore-tested.
- [ ] Recover the backup key independently on Rig 1 and Rig 3 escrow hosts.
- [ ] Test full VPS replacement controller without starting Rig 2 authority.
- [ ] Verify controller outage preserves local claims/workloads and never
      restarts mining on claimed GPUs.
- [ ] Confirm a second off-site backup copy and key-escrow rotation/revocation.

## Monitoring and incident response

- [ ] Verify VPS monitor and independent Rig 2 monitor detect controller,
      production site, GPU/agent, DB, disk, and backup failures.
- [ ] Disable the VPS monitor in a test and verify the external monitor still
      emits an alert.
- [ ] Verify authenticated HTTPS webhook delivery, secret storage, retry/spool,
      and on-call ownership.
- [ ] Verify audit-event integrity, time synchronization, log retention, and
      forensic export.
- [ ] Review breach isolation, mining preservation, credential rotation, and
      regulatory/tenant notification procedures.

## Production-tier approval

- [ ] **Coresome Compute:** independent review signs off native-Docker trust
      model and owner records explicit sensitivity/risk limits.
- [ ] **Coresome Secure:** dedicated VM canary passes VFIO/mediated GPU reset,
      CUDA/PyTorch/NCCL/vLLM, encryption, network, and attestation tests.
- [ ] Every Phase 2A.2 launch blocker has evidence, owner, and approval.
- [ ] Before a general commercial/public onboarding launch, every public
      ingress, DNS/TLS path, gateway, Caddy additive change and customer
      workload boundary introduced by Phase 2C.1 has independent review.
