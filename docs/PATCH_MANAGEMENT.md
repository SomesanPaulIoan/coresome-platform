# Security Patch Management Policy

## Current approved baseline

Versions are pinned to preserve the validated mining, CDI, and GPU behavior.

| Rig | Kernel | Docker Engine | NVIDIA driver | NVIDIA Container Toolkit |
| --- | --- | --- | --- | --- |
| 1 | `6.8.0-155-generic` | `29.6.1` | `580.178.04` | `1.19.1` |
| 2 | `6.8.0-147-generic` active; `155` prepared | `29.6.0` | `580.178.04` | `1.19.1` |
| 3 | `6.8.0-155-generic` | `28.5.2` | `580.178.04` | `1.17.8` |
| 4 | `6.8.0-155-generic` | `28.5.2` | `580.196.07` | `1.20.1` |

The differences are accepted temporary baseline exceptions. Rig 2 must finish
the already-prepared `6.8.0-155-generic` controller reboot during a reviewed
maintenance window.

## Ownership and cadence

- The infrastructure owner reviews NVIDIA, Linux kernel, Docker Engine,
  containerd/runc, NVIDIA Container Toolkit, Coresome dependencies, and
  registry images weekly.
- Critical remotely exploitable CVEs affecting exposed host/container surfaces
  are assessed within 24 hours and patched within 7 days when a tested fix
  exists.
- High severity issues are scheduled within 30 days.
- Driver/kernel changes require a canary because reset, PCIe, CUDA, NCCL, CDI
  UUID mapping, and power-limit behavior can regress.
- No automatic kernel, NVIDIA driver, Docker major, or toolkit upgrade is
  allowed on mining production rigs.

## Change classes

### Agent/control-plane Python

- unit and integration tests first;
- deploy one controller at a time;
- update agents sequentially;
- verify mining container-ID hashes and controller inventory.

### Docker/containerd/runc/security profiles

- stage on one rig during a maintenance window;
- verify CDI UUID selection, device-cgroup denial, seccomp/AppArmor, Cgroup v2,
  network policy, rate tables, preload images, and drift verifier;
- keep package downgrade artifacts and previous configuration.

### NVIDIA driver/Container Toolkit

- stop only affected rig during a declared mining maintenance window;
- back up package versions, module parameters, CDI config, and power limits;
- verify driver supports the GPUs and the pinned CUDA/vLLM images;
- regenerate CDI only in `/var/run/cdi` at boot;
- verify UUID-to-device mapping before and after reboot;
- run CUDA identity, DtoD bandwidth, one- and multi-GPU PyTorch/NCCL, vLLM
  import/small generation, and mining restoration.

### Kernel

- use installed Ubuntu release kernels, never an OS release upgrade;
- verify initramfs, DKMS NVIDIA module, Tailscale, SSH, bonding/routing,
  VFIO absence, encrypted storage modules, and console recovery;
- reboot one rig at a time after confirming an independent recovery path;
- do not reboot Rig 2 from a session whose only recovery is the same host.

### vLLM/PyTorch/OS packages in images

- rebuild from pinned base digests;
- pass scan gate, SBOM generation, Cosign signature, and compatibility tests;
- publish a new digest; never mutate an approved digest.

## Canary and rollback

1. Record pre-change versions, GPU health, power/temperature/hashrate, mining
   container IDs, network/CDI state, and controller ownership.
2. Apply to one non-critical canary only. A reset/driver experiment requires
   explicitly isolated hardware; production mining rigs are not an authorized
   reset canary.
3. Run the full verification matrix and compare hashrate/thermal behavior.
4. Keep previous packages and configuration available for rollback.
5. Roll back immediately on SSH/Tailscale loss risk, GPU Xid/remap increase,
   CDI UUID mismatch, NCCL/vLLM regression, or unrelated mining change.
6. Document outcome and only then promote to remaining rigs.

## Emergency process

For an actively exploited critical vulnerability:

1. contain exposure (disable public ingress, pause affected scheduling, or
   isolate workload path) without modifying `zecelaexamene.ro`;
2. obtain and checksum an official patched artifact;
3. validate on canary or dedicated test host;
4. schedule the shortest safe maintenance window;
5. preserve evidence and rotate affected credentials/keys;
6. record an exception if the fix cannot be deployed without hardware reset.

## Exceptions

An exception must state the affected package/version, CVE impact, mitigations,
owner, review date, and maximum expiry. Exceptions never authorize weakening
seccomp/AppArmor/capability/device controls solely to make an image run.
