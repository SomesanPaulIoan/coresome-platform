# Inventar GPU

Cele 20 de plăci instalate sunt vizibile nativ în Linux și folosesc driverul
NVIDIA. Identitatea durabilă este UUID-ul NVIDIA; adresa PCI este păstrată ca
alias operațional.

## Rezultatul inventarului

| Rig | Plăci detectate | Funcționale | Miner active | Modele | VRAM nominală | Limită aplicată |
|---|---:|---:|---:|---|---:|---:|
| 1 | 4 | 4 | 4 | 1 × RTX 4080, 3 × RTX 4080 SUPER | 64 GB | 320 W |
| 2 | 5 | 5 | 5 | 5 × RTX 4090 | 120 GB | 320 W |
| 3 | 6 | 6 | 6 | 6 × RTX 5080 | 96 GB | 320 W |
| 4 | 5 | 5 | 5 | 5 × RTX 5080 | 80 GB | 320 W |
| **Total** | **20** | **20** | **20** |  | **360 GB** |  |

Inventarul operațional vechi lista 19 GPU-uri. Diferența este reală și
explicată: rigul 3 are o a șasea RTX 5080 la `0000:43:00.0`, UUID
`GPU-8473b220-75da-33f4-79f5-a1c442d95226`, care nu era inclusă în vechiul
inventar de cinci plăci. Scanarea PCI curentă confirmă toate cele 20 de GPU-uri
fizice.

## Identificatori și legături PCIe

Driverul este NVIDIA 580.178.04 pe rigurile 1–3 și 580.196.07 pe rigul 4.

### Rig 1

| Alias | PCI BDF | Model | UUID | VRAM totală | PCIe Gen cap/curent | Lățime cap/curent |
|---|---|---|---|---:|---|---|
| 17 | `0000:17:00.0` | RTX 4080 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | 16.376 MiB | 3 / 3 | x16 / x16 |
| 65 | `0000:65:00.0` | RTX 4080 SUPER | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | 16.376 MiB | 3 / 3 | x16 / x16 |
| b3 | `0000:b3:00.0` | RTX 4080 SUPER | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | 16.376 MiB | 3 / 3 | x16 / x8 |
| b4 | `0000:b4:00.0` | RTX 4080 SUPER | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | 16.376 MiB | 3 / 3 | x16 / x8 |

### Rig 2

| Alias | PCI BDF | Model | UUID | VRAM totală | PCIe Gen cap/curent | Lățime cap/curent |
|---|---|---|---|---:|---|---|
| 01 | `0000:01:00.0` | RTX 4090 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | 24.564 MiB | 4 / 4 | x16 / x8 |
| 81 | `0000:81:00.0` | RTX 4090 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | 24.564 MiB | 4 / 4 | x16 / x16 |
| 82 | `0000:82:00.0` | RTX 4090 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | 24.564 MiB | 3 / 3 | x16 / x16 |
| c1 | `0000:c1:00.0` | RTX 4090 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | 24.564 MiB | 4 / 4 | x16 / x16 |
| c2 | `0000:c2:00.0` | RTX 4090 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | 24.564 MiB | 4 / 4 | x16 / x16 |

GPU `81` raportează în secțiunea `Remapped Rows` un contor istoric
`Uncorrectable Error = 2`, cu `Pending = No`, fără `Remapping Failure` și fără
Xid în kernel. Placa minează normal și acceptă shares. Acest contor trebuie
monitorizat; orice creștere, remapare pending sau Xid justifică retragerea
plăcii din pool.

### Rig 3

| Alias | PCI BDF | Model | UUID | VRAM totală | PCIe Gen cap/curent | Lățime cap/curent |
|---|---|---|---|---:|---|---|
| 01 | `0000:01:00.0` | RTX 5080 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | 16.303 MiB | 3 / 3 | x16 / x16 |
| 41 | `0000:41:00.0` | RTX 5080 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | 16.303 MiB | 3 / 3 | x16 / x16 |
| 42 | `0000:42:00.0` | RTX 5080 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | 16.303 MiB | 3 / 3 | x16 / x8 |
| 43 | `0000:43:00.0` | RTX 5080 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | 16.303 MiB | 3 / 3 | x16 / x8 |
| 81 | `0000:81:00.0` | RTX 5080 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | 16.303 MiB | 3 / 3 | x16 / x8 |
| c1 | `0000:c1:00.0` | RTX 5080 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | 16.303 MiB | 3 / 3 | x16 / x8 |

### Rig 4

| Alias | PCI BDF | Model | UUID | VRAM totală | PCIe Gen cap/curent | Lățime cap/curent |
|---|---|---|---|---:|---|---|
| 01 | `0000:01:00.0` | RTX 5080 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | 16.303 MiB | 3 / 3 | x16 / x16 |
| 41 | `0000:41:00.0` | RTX 5080 | `GPU-56ecb253-e236-149b-015c-315783c66531` | 16.303 MiB | 3 / 3 | x16 / x16 |
| 42 | `0000:42:00.0` | RTX 5080 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | 16.303 MiB | 2 / 2 | x16 / x16 |
| 81 | `0000:81:00.0` | RTX 5080 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | 16.303 MiB | 3 / 3 | x16 / x8 |
| c1 | `0000:c1:00.0` | RTX 5080 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | 16.303 MiB | 3 / 3 | x16 / x16 |

Rigul 4 păstrează intenționat Gen2 pe placa `42`; serviciul hardware existent
`rig4-gpu42-pcie-gen2.service` este enabled. Lățimile x8 observate nu au produs
regresie de hashrate față de baseline și corespund riserelor/configurației
fizice existente.

## Verificări efectuate

- toate cele 20 de UUID-uri sunt vizibile nativ în `nvidia-smi`;
- fiecare UUID a fost expus separat unui container Docker;
- accesul simultan la două GPU-uri în același container a fost validat pe
  fiecare rig;
- toate plăcile au fost trecute în persistent mode și limitate efectiv la 320 W;
- toate cele 20 de plăci au avut cel puțin un share Pearl acceptat;
- VRAM-ul a revenit la 1–2 MiB după oprirea containerului de test;
- kernelul NU raportează Xid, GPU fallen off bus sau erori uncorrectable sub
  sarcină.

## Phase 1 hardware qualification

Qualification was run on 2026-12-17 UTC through the real control-plane and
host-agent lifecycle. Each measurement used one exact NVIDIA UUID in a
throwaway container, a 5 GiB encrypted workspace, and the synchronized CUDA
driver-API probe.

Notes:

- `H2D` and `D2H` are PCIe copy bandwidth in GB/s.
- `D2D` is the CUDA device-to-device copy-API bandwidth in GB/s; it is a
  portable GPU memory-copy metric, not a STREAM/HBM roofline benchmark.
- "Active link" is the negotiated generation/width observed while the probe or
  inference workload was using the GPU.
- Every accepted row preserved all other mining container IDs and power
  limits. The one-GPU probe did not interrupt adjacent miners.

### Per-GPU results

| Rig | Alias | UUID | Active PCIe | H2D GB/s | D2H GB/s | D2D GB/s |
|---|---|---|---|---:|---:|---:|
| 1 | 17 | `GPU-c4883078-f9cb-def5-46a3-559bfc229111` | Gen3 x16 | 7.77 | 8.50 | 610.46 |
| 1 | 65 | `GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd` | Gen3 x16 | 7.79 | 8.54 | 634.75 |
| 1 | b3 | `GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae` | Gen3 x8 | 6.13 | 6.41 | 634.22 |
| 1 | b4 | `GPU-efdf3787-4161-781d-77eb-2a325347a6bd` | Gen3 x8 | 6.13 | 6.43 | 634.38 |
| 2 | 01 | `GPU-1ec8e934-9f53-ad06-d20c-20b151963b46` | Gen4 x8 | 12.72 | 10.43 | 928.26 |
| 2 | 81 | `GPU-4d894d9b-859c-f833-0513-6f42e8c491be` | Gen4 x16 | 15.04 | 10.45 | 919.63 |
| 2 | 82 | `GPU-26bda789-6e57-3c63-21b5-e09b564a35ca` | Gen3 x16 | 12.74 | 10.50 | 927.37 |
| 2 | c1 | `GPU-06177836-e3bb-94f3-4a27-93c4de292fe6` | Gen4 x16 | 15.39 | 10.34 | 928.19 |
| 2 | c2 | `GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311` | Gen4 x16 | 14.88 | 10.55 | 928.17 |
| 3 | 01 | `GPU-15f5fa6c-2058-17c3-89f8-dc2075380927` | Gen3 x16 | 10.59 | 9.15 | 823.14 |
| 3 | 41 | `GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d` | Gen3 x16 | 10.62 | 9.24 | 823.66 |
| 3 | 42 | `GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` | Gen3 x8 | 7.04 | 7.13 | 822.89 |
| 3 | 43 | `GPU-8473b220-75da-33f4-79f5-a1c442d95226` | Gen3 x8 | 7.04 | 7.13 | 822.86 |
| 3 | 81 | `GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03` | Gen3 x8 | 6.89 | 7.13 | 823.35 |
| 3 | c1 | `GPU-8939991c-0fdf-e964-83bb-0350e4382890` | Gen3 x8 | 6.90 | 7.13 | 820.67 |
| 4 | 42 | `GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a` | Gen2 x16 | 6.99 | 7.24 | 821.36 |
| 4 | 41 | `GPU-56ecb253-e236-149b-015c-315783c66531` | Gen3 x16 | 10.66 | 9.37 | 823.08 |
| 4 | c1 | `GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7` | Gen3 x16 | 10.59 | 9.18 | 822.78 |
| 4 | 01 | `GPU-771d085f-6921-12e9-2f44-df31e78fdec8` | Gen3 x16 | 10.71 | 9.21 | 822.51 |
| 4 | 81 | `GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c` | Gen3 x8 | 6.89 | 7.13 | 822.02 |

Rig 2 GPU 81 (`GPU-4d894d9b-859c-f833-0513-6f42e8c491be`) was held out while
the historical Remapped Rows count was assessed. On 2026-12-19 UTC it passed
an isolated exact-UUID canary with two 18 GiB VRAM fill/readback passes and a
ten-minute sustained PyTorch kernel run (138.5 measured TFLOP/s), with no new
Xid, no Remapped Rows change, stable 320 W operation, exact single-GPU
visibility and mining recovery. It is commercially qualified; the historical
counter remains visible as a warning/diagnostic value. During the subsequent
fleet matrix it passed the individual one-GPU probe and all same-host counts
through the full five-GPU RTX 4090 allocation.

The final per-GPU and per-count evidence is in
[`FLEET_QUALIFICATION_MATRIX.md`](FLEET_QUALIFICATION_MATRIX.md).

### PCIe sharing and multi-GPU results

The known shared bifurcation pair on Rig 3 is GPUs 42 and 43
(`GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f` and
`GPU-8473b220-75da-33f4-79f5-a1c442d95226`). Both remain commercially
qualified.

- Individually they negotiate Gen3 x8 and reach ~7.04 GB/s H2D, ~7.13 GB/s
  D2H, and ~823 GB/s CUDA D2D copy.
- Two independent one-GPU customer containers ran inference simultaneously on
  42 and 43 with exact UUID visibility and no cross-instance access.
- The other four Rig 3 mining containers retained their exact container IDs;
  hashrate stayed in the 222.98–226.71 T/s range and service-active state
  remained uninterrupted.
- CUDA peer access is unavailable on both tested pairs (`peer_access=false`,
  driver status `217`). This is true for the shared Rig 3 pair and for the four
  tested RTX 4090s on Rig 2; native Docker workloads remain supported through
  host/SHM paths.
- A two-GPU container on Rig 3 (42 + 43), PyTorch 2.9.1 / CUDA 12.8 / NCCL
  2.27.5:
  - aggregate VRAM: 32,606 MiB, physically distributed across two GPUs;
  - NCCL all-reduce: 3.84 GB/s for two ranks;
  - DDP training: 101,742 aggregate samples/s over 20 measured bounded
    iterations.
- Simultaneous independent one-GPU inference completed on 42 and 43 under the
  final 2.9.1 image; separate exact-UUID checks measured 554,966 samples/s on
  42 and 545,095 samples/s on 43.
- A four-GPU Rig 2 container, PyTorch 2.9.1 / CUDA 12.8 / NCCL 2.27.5:
  - exact UUID set: `06177836`, `1ec8e934`, `26bda789`, `95d7455c`;
  - aggregate VRAM: 98,256 MiB, physically distributed;
  - CUDA D2D: 922.07–927.78 GB/s across the four devices;
  - single-GPU inference: 545,287 samples/s;
  - four-GPU concurrent inference: 420,168 aggregate samples/s;
  - NCCL all-reduce: 2.92 GB/s;
  - DDP training: 101,220 aggregate samples/s.
  - Quarantined GPU 81 retained the same mining container ID and start
    timestamp before, during, and after the allocation.

PyTorch 2.9.1 with CUDA 12.8 and NCCL 2.27.5 was the Phase 1 validated stack.
PyTorch 2.7.0 with NCCL 2.26.2 was rejected after deterministic NCCL
communicator stalls on RTX 5080. Phase 2B.2 retains the qualified NCCL 2.27.5
ABI with PyTorch 2.10.0 and adds exact same-NUMA placement for distributed
RTX 5080 workloads; see `docs/PHASE_2B_2_REPORT.md`.

### Host performance

Measured with `scripts/phase1/benchmark-host.sh`:

- 512 MiB direct-I/O `fio`, 1 MiB blocks, queue depth 16 on `/var/tmp`;
- 256 MiB `fio` memory workload on `/dev/shm`;
- four-thread OpenSSL 3 AES-256-GCM for 2 seconds.

| Rig | Kernel | NVMe write GB/s | NVMe read GB/s | RAM write GB/s | RAM read GB/s | CPU AES-256-GCM GB/s |
|---|---|---:|---:|---:|---:|---:|
| 1 | `6.8.0-155` | 2.43 | 2.03 | 5.37 | 5.71 | 17.02 |
| 2 | `6.8.0-147` active* | 4.36 | 3.92 | 3.73 | 4.33 | 14.45 |
| 3 | `6.8.0-155` | 2.67 | 2.59 | 3.78 | 4.88 | 14.37 |
| 4 | `6.8.0-155` | 4.13 | 4.04 | 3.78 | 4.97 | 14.34 |

\* `linux-image-6.8.0-155-generic` and the matching NVIDIA DKMS module are
installed on Rig 2 and selected by GRUB; activation requires the next planned
controller reboot.

