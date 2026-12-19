# Phase 3C Fleet Qualification Matrix

All 20 physical GPUs passed individual exact-UUID Ubuntu + CUDA qualification on the signed Phase 2B.2 image. Every host was then exercised at every same-host count from 1 through its physical maximum. The Rig 2 RTX 4090 with historical Remapped Rows was additionally tested for ten minutes with a sustained PyTorch kernel workload and two 18 GiB VRAM round trips.

## Commercial capacity by host

| Host | Location | Physical GPUs | Models | Qualified | Mining when unused | Supported counts |
|---|---|---:|---|---:|---:|---|
| Rig 1 (`rig1`) | Bistrița, Romania | 4 | 1 × RTX 4080, 3 × RTX 4080 SUPER | 4/4 | 4/4 | 1–4 |
| Rig 2 (`rig2`) | Bistrița, Romania | 5 | 5 × RTX 4090 | 5/5 | 5/5 | 1–5 |
| Rig 3 (`rig3`) | Bistrița, Romania | 6 | 6 × RTX 5080 | 6/6 | 6/6 | 1–6 |
| Rig 4 (`rig4`) | Năsăud, Romania | 5 | 5 × RTX 5080 | 5/5 | 5/5 | 1–5 |

## Per-GPU inventory and live qualification

| Host / location | GPU | Stable UUID | PCIe bus | NUMA | IOMMU | PCIe parent | Driver | Health / diagnostic | Individual CUDA result | Commercial |
|---|---|---|---|---:|---:|---|---|---|---|---|
| rig1 — Bistrița, Romania | RTX 4080 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | `0000:17:00.0` | 0 | 7 | `0000:16:00.0` | 580.178.04 | ok | Passed — 612.4 GB/s D2D copy | Qualified |
| rig1 — Bistrița, Romania | RTX 4080 SUPER | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | `0000:65:00.0` | 0 | 5 | `0000:64:00.0` | 580.178.04 | ok | Passed — 635.4 GB/s D2D copy | Qualified |
| rig1 — Bistrița, Romania | RTX 4080 SUPER | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | `0000:b3:00.0` | 0 | 2 | `0000:b2:00.0` | 580.178.04 | ok | Passed — 634.2 GB/s D2D copy | Qualified |
| rig1 — Bistrița, Romania | RTX 4080 SUPER | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | `0000:b4:00.0` | 0 | 3 | `0000:b2:02.0` | 580.178.04 | ok | Passed — 633.3 GB/s D2D copy | Qualified |
| rig2 — Bistrița, Romania | RTX 4090 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | `0000:01:00.0` | -1 | 49 | `0000:00:01.1` | 580.178.04 | ok | Passed — 927.8 GB/s D2D copy | Qualified |
| rig2 — Bistrița, Romania | RTX 4090 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | `0000:81:00.0` | -1 | 13 | `0000:80:01.1` | 580.178.04 | warning: historical Remapped Rows uncorrectable counter=2; 10-minute sustained canary passed, counters unchanged | Passed — 919.6 GB/s D2D copy | Qualified |
| rig2 — Bistrița, Romania | RTX 4090 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | `0000:82:00.0` | -1 | 15 | `0000:80:03.1` | 580.178.04 | ok | Passed — 928.4 GB/s D2D copy | Qualified |
| rig2 — Bistrița, Romania | RTX 4090 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | `0000:c1:00.0` | -1 | 0 | `0000:c0:01.1` | 580.178.04 | ok | Passed — 908.3 GB/s D2D copy | Qualified |
| rig2 — Bistrița, Romania | RTX 4090 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | `0000:c2:00.0` | -1 | 2 | `0000:c0:03.1` | 580.178.04 | ok | Passed — 928.3 GB/s D2D copy | Qualified |
| rig3 — Bistrița, Romania | RTX 5080 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | `0000:01:00.0` | 3 | 47 | `0000:00:01.1` | 580.178.04 | ok | Passed — 823.6 GB/s D2D copy | Qualified |
| rig3 — Bistrița, Romania | RTX 5080 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | `0000:41:00.0` | 2 | 30 | `0000:40:01.1` | 580.178.04 | ok | Passed — 822.0 GB/s D2D copy | Qualified |
| rig3 — Bistrița, Romania | RTX 5080 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | `0000:42:00.0` | 2 | 32 | `0000:40:03.1` | 580.178.04 | ok | Passed — 822.1 GB/s D2D copy | Qualified |
| rig3 — Bistrița, Romania | RTX 5080 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | `0000:43:00.0` | 2 | 32 | `0000:40:03.2` | 580.178.04 | ok | Passed — 823.3 GB/s D2D copy | Qualified |
| rig3 — Bistrița, Romania | RTX 5080 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | `0000:81:00.0` | 1 | 15 | `0000:80:03.1` | 580.178.04 | ok | Passed — 821.0 GB/s D2D copy | Qualified |
| rig3 — Bistrița, Romania | RTX 5080 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | `0000:c1:00.0` | 0 | 0 | `0000:c0:01.1` | 580.178.04 | ok | Passed — 822.4 GB/s D2D copy | Qualified |
| rig4 — Năsăud, Romania | RTX 5080 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | `0000:01:00.0` | 3 | 47 | `0000:00:01.1` | 580.196.07 | ok | Passed — 820.6 GB/s D2D copy | Qualified |
| rig4 — Năsăud, Romania | RTX 5080 | `GPU-56ecb253-e236-149b-015c-315783c66531` | `0000:41:00.0` | 2 | 30 | `0000:40:01.1` | 580.196.07 | ok | Passed — 820.9 GB/s D2D copy | Qualified |
| rig4 — Năsăud, Romania | RTX 5080 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | `0000:42:00.0` | 2 | 32 | `0000:40:03.1` | 580.196.07 | ok | Passed — 819.5 GB/s D2D copy | Qualified |
| rig4 — Năsăud, Romania | RTX 5080 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | `0000:81:00.0` | 1 | 15 | `0000:80:03.1` | 580.196.07 | ok | Passed — 822.4 GB/s D2D copy | Qualified |
| rig4 — Năsăud, Romania | RTX 5080 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | `0000:c1:00.0` | 0 | 0 | `0000:c0:01.1` | 580.196.07 | ok | Passed — 822.8 GB/s D2D copy | Qualified |

## Same-host count qualification

| Host | Counts exercised | CUDA devices checked per case | Result |
|---|---|---|---|
| Rig 1 | 1, 2, 3, 4 (mixed RTX 4080 / 4080 SUPER from 2 upward) | 1–4 | Passed |
| Rig 2 | 1, 2, 3, 4, 5 | 1–5 | Passed |
| Rig 3 | 1, 2, 3, 4, 5, 6 | 1–6 | Passed |
| Rig 4 | 1, 2, 3, 4, 5 | 1–5 | Passed |

Each count case verified that the container saw exactly the requested CUDA device set, performed device-to-device, host-to-device and device-to-host copies, left unrelated miner container IDs and all GPU power limits unchanged, terminated through the fenced control API, and restored mining.

The detailed per-case measurements are in [`evidence/phase3c-fleet-qualification.json`](evidence/phase3c-fleet-qualification.json). The hardware snapshot is in [`evidence/phase3c-fleet-inventory.json`](evidence/phase3c-fleet-inventory.json).

The subsequent commercial lifecycle run exercised the full public allocation
for all four hosts (mixed 4, 5 × 4090, 6 × 5080 and 5 × 5080), including Stop,
storage-only file access, restart, exact billing and return to the commercial
pool. Evidence: [`evidence/phase3c-commercial-fleet.json`](evidence/phase3c-commercial-fleet.json).
