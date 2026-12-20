# Image Security Assessment

## 2026-12-20 Phase 4 scan

The repository was scanned with Trivy 0.77.0 (`vuln,misconfig,secret`,
HIGH/CRITICAL). After updating `golang.org/x/crypto` from `v0.47.0` to the
fixed `v0.55.0`, the scan reports:

- 0 HIGH/CRITICAL dependency vulnerabilities;
- 0 detected secrets;
- 8 HIGH configuration findings `DS-0002` (`Image user should not be 'root'`)
  for the nine build Dockerfiles, affecting `audio`, `base`, `comfyui`,
  `jupyter`, `ollama`, `pytorch` (two Dockerfiles) and `vllm`.

The raw scan output remains outside Git and is summarized in
`docs/evidence/phase4-supply-chain.json`. No global ignore, unfixed-exclusion,
or severity suppression is used.

## Why the build files deliberately use root

The customer container starts a minimal in-container OpenSSH daemon and the
reviewed runtime supervisor. OpenSSH must bind port 22, authenticate the
deployment key, set UID/GID for the forced session wrapper, and initialize
the per-instance `/workspace` mount/ownership. The container therefore starts
as UID 0 **inside its own mount/PID/IPC/network namespace**, with all
capabilities dropped except the eight reviewed capabilities:

`CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `KILL`, `SETGID`, `SETUID`, `SYS_CHROOT`,
`NET_BIND_SERVICE`.

The host-level container profile additionally enforces:

- no `--privileged`, no host devices, no Docker socket, no host mounts;
- read-only root, bounded tmpfs, encrypted `/workspace` quota;
- seccomp builtin, AppArmor `docker-default`, `no-new-privileges`;
- CPU, RAM/swap, PID, OOM, log and shared-memory limits;
- exact CDI GPU UUIDs and post-create inspection.

Changing the final image to `USER 1000` without redesigning the in-container
SSH and workspace session architecture would break the approved SSH,
Jupyter, package-install and application workflows. A superficial `USER`
fix was therefore not applied. This is a known residual shared-kernel risk,
not a claim that in-container root equals host root or that Docker is a VM.

## Required follow-up

The independent security reviewer should assess whether the selected
Docker-only internal root, minimal capability set and host driver TCB are
acceptable for the approved account tier. If public hostile multi-tenancy is
approved later, either this profile must be independently accepted for that
tier or a stronger execution boundary must be separately approved; the
owner's current decision does not authorize silently reintroducing a VM
runtime.
