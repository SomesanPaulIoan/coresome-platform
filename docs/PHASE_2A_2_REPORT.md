# Coresome.ai Phase 2A.2 Report

Date: 2026-12-17 UTC

## Executive result

Phase 2A.2 strengthened the hardened native-Docker candidate, the supply chain,
egress control, backup recovery, independent monitoring, and security
governance.

Delivered:

- read-only per-GPU reset assessment across all 20 GPUs;
- exact CDI/device-cgroup/security profile plus nftables per-instance rate
  limits;
- Docker DNS isolation, 80/443-only Internet egress, measured upload/download
  limiting, and durable central abuse signals;
- an authenticated TLS private registry bound only to Rig 2 Tailscale;
- pinned Cosign, Syft, and Trivy tooling; signed digest publication; SPDX SBOM
  attestation; HIGH/CRITICAL vulnerability gate;
- agent-side signature + SBOM verification for the future signed-image mode;
- RSA-4096 encrypted backup-key escrow on Rig 1 and Rig 3;
- independent Rig 2 monitoring of the VPS, production site, and backup;
- documented patch policy, threat model, commercial tiers, and independent
  audit checklist;
- 51 automated tests passing.

No public product was enabled. The public multi-tenant security blocker
remains active. No live GPU reset was executed because no explicitly isolated
canary exists and all GPUs currently have active services.

## Per-GPU reset and sanitization qualification

`scripts/phase2a2/assess-gpu-reset.py` performed read-only checks only. It
reported PCIe FLR capability, Linux `reset_method`, same-slot functions,
IOMMU group membership, driver, and active compute applications.

NVIDIA's `nvidia-smi` documents:

- default `--gpu-reset` as Function Level Reset (FLR);
- `--gpu-reset=bus` as a bus reset;
- reset is not guaranteed in every hardware/BIOS case.

All 20 Coresome GPUs advertise PCIe `FLReset+`; however, advertised FLR
support does not prove that a particular card/BIOS/topology can reset safely
without disturbing adjacent devices.

| Rig | GPUs | Linux reset methods | Shared topology / live result |
| --- | ---: | --- | --- |
| Rig 1 | 4 | `flr bus` on all | All FLR advertised; all active with mining |
| Rig 2 | 5 | `flr` on all | All FLR advertised; all active with mining |
| Rig 3 | 6 | `flr bus` on all | GPUs 42/43 share IOMMU group 32; all active |
| Rig 4 | 5 | `flr` on all | All FLR advertised; all active with mining |

Each GPU PCI function also has a sibling audio function on the same slot.
Bus reset can affect more than one function or an upstream bridge and is not
an acceptable default for a single tenant lifecycle. Individual FLR is a
candidate only on isolated qualification hardware.

No `nvidia-smi --gpu-reset`, `-r bus`, sysfs reset, or driver unload was
executed. Running such a test on the current production rigs would violate the
requirement that reset experiments occur only on an explicitly isolated
canary after dependency mapping.

The earlier 4 GiB VRAM marker test returned zero matches in a later
uninitialized allocation. That result remains useful observational evidence
but is not promoted to hardware-sanitization assurance. NVIDIA requires a
supported and verified reset/sanitization flow before device reassignment.
Coresome must prohibit sanitization-sensitive workloads until the isolated
canary passes:

1. stop/verify absence of all target GPU processes;
2. record adjacent GPU UUIDs, mining container IDs, PCIe/IOMMU dependencies;
3. perform target FLR only;
4. verify target CUDA UUID and fresh allocation;
5. verify adjacent GPU health, processes, hashrate, and container IDs;
6. repeat for representative RTX 4080 SUPER, RTX 4090, and RTX 5080;
7. validate failure recovery if reset fails;
8. obtain independent interpretation of NVIDIA sanitization requirements.

## Tenant egress, rate limit, and abuse audit

Egress policy now permits new public traffic only on TCP/UDP 80 and 443.
Containers must use Docker's embedded resolver; direct DNS to `8.8.8.8:53` is
rejected. Live measurements:

- `getent hosts example.com`: succeeded through Docker DNS;
- direct UDP `8.8.8.8:53`: timed out;
- Internet HTTPS: succeeded.

Each running allocation receives a dedicated nftables table:

```text
inet coresome_rate_<sha256-prefix>
```

The default policy is:

- upload: 250 Mbps;
- download: 1000 Mbps;
- upload rule: source container IPv4 byte token bucket;
- download rule: destination container IPv4 byte token bucket excluding the
  customer bridge.

The table is created after container start, verified through reconciliation,
and removed on stop/termination.

A canary used temporary 16 Mbps upload / 32 Mbps download limits:

| Test | Measured result |
| --- | --- |
| Cloudflare 50 MB download | 5.880 MB/s average including configured burst |
| Cloudflare 20 MB upload | 2.197 MB/s average including configured burst |
| termination cleanup | 0 remaining `coresome_rate_*` tables |
| mining restoration | all 5 Rig 2 Pearl containers returned |

Production limits were restored to 250/1000 Mbps after validation.

The agent now records cumulative network RX/TX and block read/write counters
with each instance metric. The central control plane computes rates using
consecutive observations and creates a durable warning event named
`abuse_signal` when configurable CPU, RAM, upload, download, or block-write
thresholds are exceeded.

Live canary with temporary `0.1 Mbps` thresholds produced:

```json
{
  "kind": "abuse_signal",
  "severity": "warning",
  "signals": [
    {"kind": "download", "threshold_mbps": 0.1, "value_mbps": 4.953}
  ]
}
```

Production thresholds were restored to 200 Mbps upload and 800 Mbps download.
Events have a configurable cooldown. The signal is audit/detection only; it
does not release ownership or stop a workload automatically.

Residual: per-container limits do not guarantee fair aggregate bandwidth
under coordinated multi-tenant saturation. Public operation still needs an
external egress proxy, connection/request limits, malware/destination policy,
and an abuse-response runbook.

## Authenticated private registry

The private registry runs on Rig 2 and binds only:

```text
100.106.202.56:9500
```

The LAN address is not bound. TLS is mandatory and unauthenticated `/v2/`
returns HTTP 401. The registry container:

- uses `registry:3@sha256:d0fc43ca…`;
- has read-only root, all capabilities dropped, seccomp, AppArmor,
  no-new-privileges, 0.25 CPU, and 128 MiB RAM;
- uses a dedicated non-customer Docker network;
- has tag deletion disabled;
- stores credentials, TLS key, HTTP secret, and signing keys root-only.

The registry CA is installed under Docker's `certs.d` directory for the
Tailscale endpoint.

### Pinned tools

Checksum-verified release artifacts were installed under
`/opt/coresome-security-tools`:

| Tool | Version |
| --- | --- |
| Cosign | `v3.1.6` |
| Syft | `v1.58.0` |
| Trivy | `v0.77.0` |

Trivy uses the official GHCR vulnerability DB repository because the default
mirror stalled in this network.

### Publication and agent verification

The publication script performs in this order:

1. resolve the local source image to SHA-256 image ID;
2. reject an already-used immutable publication tag;
3. scan locally with Trivy and block HIGH/CRITICAL findings;
4. generate SPDX JSON with Syft;
5. push to the authenticated private registry;
6. extract the registry manifest digest from the push output;
7. Cosign-sign that digest with the root-only private key;
8. Cosign-attest the SPDX SBOM;
9. verify signature and attestation with the public key.

Results:

- `registry:3` was **blocked** by policy with two HIGH findings and no
  CRITICAL; no push occurred;
- `hello-world` passed scan with zero package vulnerabilities and was
  published as:

```text
100.106.202.56:9500/phase2a2/hello-world-v3@sha256:d1a8d0a4eeb63aff09f5f34d4d80505e0ba81905f36158cc3970d8e07179e59e
```

- signature verified with local public key;
- signed SPDX SBOM attestation verified;
- agent `_verify_signed_image` enforced immutable digest, verifying both
  signature and SBOM and returning:

```json
{"required": true, "sbom_verified": true, "signature_verified": true}
```

`image_signature_required` and `image_sbom_required` remain disabled by
default for existing internal images. They can be enabled for the commercial
catalog without changing image lifecycle code.

Residual:

- htpasswd currently provides authentication but not distinct read vs publish
  authorization;
- signing key is file-based, not an HSM;
- transparency services are intentionally absent, so local-key verification is
  relied upon;
- only a small qualification image has been published end-to-end;
- production Coresome images require vulnerability remediation, publication,
  and fleet reader credentials before signature-only mode is enabled.

## Backup key escrow

The backup encryption key remains root-only on Rig 2. Two independent
RSA-4096 recovery keypairs were generated locally on Rig 1 and Rig 3.

The active backup key was encrypted separately with OAEP/SHA-256 to each
public key. Ciphertext and private recovery key on each host are mode `0600
root:root`:

```text
/etc/coresome-backup/escrow/recovery-private.pem
/etc/coresome-backup/escrow/vps-backup-key.enc
```

Both escrow hosts independently decrypted the ciphertext and matched the
original key hash. Private recovery keys never left their escrow rig and no
key material was printed.

Residual: backup archives themselves remain only on Rig 2. The escrow protects
key recovery, not archive availability. A second encrypted backup copy is
still required.

## Independent monitoring and external alerting

`coresome-external-monitor.timer` runs every minute on Rig 2 with a service
outside the VPS.

The first live check reported:

- mTLS controller ping: healthy (~96 ms);
- `zecelaexamene.ro`: HTTP 200 (~566 ms in that sample);
- encrypted backup: checksum valid and recent.

On failure, the monitor:

- appends an immutable JSON alert to `/var/lib/coresome-alerts/alerts.jsonl`;
- applies per-check 300-second cooldown;
- optionally POSTs an authenticated HTTPS webhook from root-only
  `/etc/coresome-alerting/webhook.json`;
- returns nonzero so systemd records a failed unit.

No external provider URL/token was supplied, so the webhook is implemented
but intentionally not configured. The local external spool and timer are
active.

## Patch management and commercial tiers

Patch ownership, severity timelines, change classes, canary requirements,
rollback, exceptions, and emergency handling are documented in
[`PATCH_MANAGEMENT.md`](PATCH_MANAGEMENT.md).

No kernel, NVIDIA, Docker, or toolkit upgrade was performed in Phase 2A.2.
Rig 2 remains on the prepared pending `6.8.0-155-generic` controller reboot.

Two product tiers are documented without enabling public access:

- **Coresome Compute:** hardened native Docker for approved customers and
  workloads that accept the shared host-kernel/NVIDIA boundary.
- **Coresome Secure:** VM/microVM hardware isolation with VFIO/mediated GPUs,
  isolated networking, encrypted disks, and hardware-aware reset/sanitization.

Secure cannot use consumer GeForce vGPU assumptions. A separate hardware
canary is required before any passthrough implementation.

## Documentation and governance

Created:

- [`THREAT_MODEL.md`](THREAT_MODEL.md);
- [`INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md`](INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md);
- [`PATCH_MANAGEMENT.md`](PATCH_MANAGEMENT.md).

Updated:

- `AGENTS.md`;
- `SECURITY.md`;
- `README.md`;
- runtime, architecture, and infrastructure documentation.

## Final live state

- 4/4 rigs online on agent `0.2.5`;
- 20/20 GPUs mining, 19 commercially qualified;
- Rig 2 GPU 81 remains excluded;
- 0 active instances, customer containers, or LUKS mappings;
- unrelated Pearl container IDs preserved through lifecycle/security tests;
- private registry active only on Rig 2 Tailscale;
- external monitor timer active;
- backup/key escrow and registry files root-only;
- `zecelaexamene.ro` HTTP 200 with its three containers untouched;
- 51 automated tests pass.

## Remaining launch blockers

1. Independent security review and explicit owner approval for any
   shared-kernel native Docker commercial tier.
2. Live isolated-canary FLR/sanitization qualification; no trust in memory
   scans alone.
3. Production VM/Kata/QEMU Secure tier and dedicated hardware canary.
4. Fine-grained registry reader/publisher ACL, HSM/key rotation, signed
   production catalog, and continuous rescanning.
5. Public egress proxy, global tenant bandwidth fairness, and automated
   abuse containment.
6. Second off-site backup copy and escrow-key rotation.
7. Configured external alert destination, on-call owner, and incident
   exercises.
8. PostgreSQL migration and controller HA before billing/production scale.
9. Controlled Rig 2 kernel reboot and recurring patch-window execution.
10. Public ingress architecture remains unenabled and unapproved.
