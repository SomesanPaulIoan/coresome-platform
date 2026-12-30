# Rig 2 SSD cleanup · 30 December 2026

Rig 2 gained **167,236,628,480 available bytes** (167.24 GB or 155.75 GiB).
The operator authorized permanent deletion of the discontinued Cloud Gaming
backup. All deletions were confined to Rig 2.

## SSD measurements

| Root filesystem, UTC | Used bytes | Available bytes | df usage |
| --- | ---: | ---: | ---: |
| 14:05:11 before deletion | 728,082,591,744 | 1,156,095,254,528 | 39% |
| 14:13:08 after deletion | 560,845,963,264 | 1,323,331,883,008 | 30% |

The filesystem size was 1,965,172,678,656 bytes. The two samples had no
active Rig 2 allocation. The exact gain is the net change on a live filesystem,
including concurrent writes. The percentages follow `df`, which excludes
reserved blocks from available space. Docker's loop-backed XFS filesystem
uses the same SSD. Its internal free space cannot be added to the root gain.

## Deletions

- **Cloud Gaming** — Removed all 28 files in the three subdirectories of
  `/var/backups/pcg-retired-linux` and the directories themselves. The
  operation freed 35,202,363,392 bytes. The path was absent on recheck.
  `271590` contained overlays 00–02 and `3240220` contained overlays 00–19
  (`overlay-NN.qcow2` and one `restore.json` in each directory).
  `network.DLMNEuQF.iGyutaqO` contained `entries.txt`,
  `filesystem-without-gta-depots.tar.gz` and `SHA256SUMS`.
- **BuildKit** — Cleared 379 unused records from the idle default builder.
  Both Buildx and Docker reported 0 B left. The builder reported 183.8 GB
  including shared content. Root usage fell by 104,692,379,648 bytes
  during this step. No global Docker prune ran.
- **Images** — Removed 12 specific local image IDs without forcing removal
  or pruning parents. The inventory of distinct local IDs went from 67 to
  55. Root usage fell by 19,020,460,032 bytes during this step.
- **Volumes** — Removed 11 detached anonymous PostgreSQL volumes after
  checking owners, mounts, container references and contents. They occupied
  647,933,952 bytes inside Docker's filesystem.
- **Temporary files** — Removed 20 verified targets occupying 8,401,297,408
  bytes. These included scanner caches, Go and SDK dependencies, test
  browser and media dependencies, generated video fixtures and previous
  homepage previews. Ownership, mounts, process and configuration references
  and file metadata were checked before removal.

These measurements cover different storage layers and intervals. Only the
root filesystem comparison measures total space recovered.

### Removed image inventory

| Local ID prefix | Image or build origin |
| --- | --- |
| `9ff641ee3fd3` | `nvidia/cuda:12.8.1-devel-ubi9` |
| `9ead9ef8e480` | `coresome/scan-ubuntu24-build:latest` |
| `453146947e13` | `coresome/scan-fedora-build:latest` |
| `1b746dd4dee3` | `coresome/scan-debian12-build:latest` |
| `70c9b261e883` | `coresome-local-test:browser-phase242` |
| `1b736110f3ae` | `coresome-local-test:browser-phase241` |
| `60143f5e7cc0` | `coresome-local-test:pg17-phase241` |
| `45721e27b64d` | `node:22-trixie-slim` |
| `ce1ed9976292` | `superseded narration build intermediate` |
| `6cd51caf887b` | `coresource/creator-narration:phase22-2-candidate` |
| `cb7f8bf5e5f6` | `superseded narration build intermediate` |
| `697bdefe38e1` | `superseded narration build intermediate` |

### Removed volume ID prefixes

- Phase 5 PostgreSQL test clusters — `225fe4cc12`, `561f9be2f6`, `b68c8d7db5`, `baafa5f2a3`, `bd67d49d8f`, `c750a5084e`, `ce094f11b7`, `d0a080cd2e`.
- Empty PostgreSQL initializations with only default databases — `4f04d8412f`, `75cc03559c`, `f48f4892ae`.

### Removed temporary paths

| Exact path | Allocated bytes |
| --- | ---: |
| `/tmp/phase14-trivy-cache` | 1,996,709,888 |
| `/tmp/p24/trivy` | 2,001,489,920 |
| `/tmp/coresome-phase251-1000/advisories` | 1,998,643,200 |
| `/tmp/coresome-phase20-lfs-rebuild.EJgIix/build-cache` | 160,522,240 |
| `/tmp/coresome-phase20-lfs-rebuild.EJgIix/module-cache` | 170,078,208 |
| `/tmp/coresome-phase20-lfs-rebuild.EJgIix/go` | 296,235,008 |
| `/tmp/coresome-phase20-lfs-rebuild.EJgIix/go.tgz` | 70,774,784 |
| `/tmp/coresome-phase6-go.AlLaPa` | 313,307,136 |
| `/tmp/coresome-phase22-playwright.6MwPe8zK` | 285,167,616 |
| `/tmp/coresome-phase22-media-deps.KVHCzYEB` | 112,349,184 |
| `/tmp/coresome-phase23-2-sdks.boOC2bEb/python` | 45,461,504 |
| `/tmp/coresome-phase23-2-sdks.boOC2bEb/javascript/node_modules` | 12,505,088 |
| `/tmp/coresome-ambient-hour.XTvSa4/ambient-hour.mp4` | 837,197,824 |
| `/tmp/coresome-ambient-hour.XTvSa4/native.mkv` | 27,897,856 |
| `/tmp/coresome-ambient-hour.XTvSa4/source.mp4` | 6,979,584 |
| `/tmp/coresome-early-access.L8w8YF` | 21,807,104 |
| `/tmp/coresome-early-access.L8w8YF.tsbuildinfo` | 28,672 |
| `/tmp/coresome-early-access-release.KBljKqRP` | 417,792 |
| `/tmp/coresome-home-anchors.6C1X8D3Y` | 21,807,104 |
| `/tmp/coresome-nav-release.Dq1WVXWz` | 21,917,696 |

## Preserved data

The before and after inventories matched by path, inode, size and
modification time for all 125 model-cache files, 1,790 private registry
files and both Coresome backup trees (380 and 22 files). All 15 model
and voice assets checked in the superseded narration build had matching
hashes in the retained image. No customer workspace was targeted.
The last reported backup passed integrity and restore checks and had a
verified second replica.

The signed catalog, active images, mining images, Phase 1 rollback images,
database restore and current acceptance images were retained. Docker still
reported 14.13 GB of potentially reclaimable images, including content
referenced by a pinned CUDA image. One detached PostgreSQL volume
(`7a2784b59f…`, 52.34 MB reported by Docker) contained an additional
database without verified test ownership. It was left intact, along with
unidentified temporary data and active worktrees.

## Operational checks

At 14:13 UTC all 20 GPUs were mining. At 14:16 and 14:18 UTC the scheduler
showed four online rigs, 20 mining GPUs, zero active instances and zero
GPU claims. All 20 GPUs reported positive hashrates and higher accepted
share counts than at the initial check. Two post-cleanup runs of
`scripts/phase26_3/fleet.py` matched miner identities and power limits.

| Rig | Mining GPUs | Temperature °C | Draw W | VRAM used MiB | Hashrate TH/s per GPU | PCIe generation × lanes |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 4 | 69–75 | 249.22–318.61 | 533–542 | 197.62–221.93 | 3x16, 3x16, 3x8, 3x8 |
| 2 | 5 | 63–73 | 244.97–319.74 | 772 | 249.18–311.31 | 3x16, 4x16, 4x16, 4x16, 4x8 |
| 3 | 6 | 69–78 | 251.99–320.26 | 565 | 214–230.39 | 3x16, 3x16, 3x8, 3x8, 3x8, 3x8 |
| 4 | 5 | 64–73 | 250–319.97 | 565 | 211–239 | 2x16, 3x16, 3x16, 3x16, 3x8 |

One GPU was already rented when monitoring began. Across cleanup and
verification, four GPUs transitioned between mining and compute.
Each matched an independently scheduled single-GPU deployment that reached
READY and then TERMINATED. All other 16 retained their miner container
IDs and processes. The Rig 2 thermal controller temporarily adjusted one
miner's cap to 240 W and returned it to 260 W. All 20 power limits matched
the original sample at the 14:16 check. The cleanup issued no workload,
miner, service, network or GPU configuration changes.

- All four rigs retained their active Docker, containerd, SSH, Tailscale,
  thermal and agent service processes. The Rig 2 control-plane process
  also remained unchanged. Backup, GPU, external monitoring, certificate
  rotation and thermal guard timers were active. The registry retained
  its original start time with zero restarts and required authentication.
- VPS control-plane, commercial, gateway and SSH service processes stayed
  active. All six ingress sockets were active. Socket-activated relay
  workers cycled successfully. PostgreSQL was healthy and its container
  and all three protected site containers retained their IDs.
- Workspace, Jupyter and internal gateway health checks returned HTTP 200.
  Coresome home, public status, public pricing and both protected sites
  returned 200. Unauthenticated admin and internal probes returned 401
  and 404 respectively. Two initial Rig 2 DNS lookups timed out. The
  endpoints passed on retry and independently from the VPS.
