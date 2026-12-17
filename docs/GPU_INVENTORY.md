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

