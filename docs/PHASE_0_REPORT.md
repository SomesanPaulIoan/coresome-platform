# Coresome.ai — Raport Phase 0

Data raportului: 2026-12-17 UTC.

## Rezultat executiv

Phase 0 este finalizată operațional:

- 4/4 riguri online, accesibile prin SSH și Tailscale;
- 20 GPU-uri fizice detectate, funcționale, native sub Linux și accesibile în
  Docker;
- 0 VM-uri CloudGaming active și 0 unități/servicii CloudGaming active;
- 20/20 GPU-uri rulează Pearl în containere independente;
- toate cele 20 au shares acceptate confirmate;
- backupurile criptate și cheia lor sunt verificate;
- 5,524 TB de spațiu au fost recuperați pe SSD-urile hosturilor.

Nu s-a reinstalat niciun sistem de operare, nu s-au formatat discuri, nu s-au
făcut upgrade-uri de driver/kernel și nu s-a pierdut accesul SSH/Tailscale.

## GPU: inventar și funcționalitate

Inventarul vechi avea 19 GPU-uri deoarece omitea cea de-a șasea RTX 5080 de pe
rigul 3, la `0000:43:00.0`. Inventarul PCI curent confirmă 20 de plăci:
4 + 5 + 6 + 5.

| Rig | Detectate | Funcționale | Miner active | GPU active | UUID-uri individuale |
|---|---:|---:|---:|---:|---:|
| 1 | 4 | 4 | 4 | 4 | 4 |
| 2 | 5 | 5 | 5 | 5 | 5 |
| 3 | 6 | 6 | 6 | 6 | 6 |
| 4 | 5 | 5 | 5 | 5 | 5 |
| **Total** | **20** | **20** | **20** | **20** | **20** |

Detaliile PCI, UUID-urilor și alerta istorică de pe rigul 2 sunt în
`docs/GPU_INVENTORY.md`.

## Rezultate per rig

Snapshotul de mining de mai jos a fost colectat după toate testele individuale,
de grup, de recuperare automată și după rebootul canary.

### Rig 1

- Hardware: Intel i9-10980XE, 125 GiB RAM, SSD Kingston 2 TB.
- GPU funcționale/miner: 4/4.
- Hashrate individual și total:
  - `17`: 210,00 T/s;
  - `65`: 217,84 T/s;
  - `b3`: 222,54 T/s;
  - `b4`: 219,55 T/s;
  - **total: 869,93 T/s** (baseline median: 869,57 T/s).
- Putere GPU măsurată: 319,11 / 318,26 / 319,66 / 319,08 W;
  **total 1.276,11 W**.
- Temperaturi: 70–79 °C.
- Shares cumulative: 27 accepted, 0 rejected.
- VRAM în mining: aproximativ 533 MiB per placă; după oprire: 1 MiB.
- Storage: 509,8 GiB liber înainte, 1.720,0 GiB după; recuperat
  1.210,3 GiB (1,299 TB).
- VM-uri: 4 guesturi QEMU active eliminate, 0 domenii libvirt.
- Componente eliminate: 13 unități system PCG/Vast, 2 unități user,
  4 containere Pearl vechi, profil LUKS, guesturi/snapshot-uri Windows, cache
  Steam, imagini/scripturi/servicii CloudGaming și runtime Vast.
- Reboot: hostul a revenit prin LAN, apoi Tailscale; 3 GPU-uri enabled au
  pornit automat, GPU-ul disabled a rămas oprit și a fost reactivat manual.

### Rig 2

- Hardware: AMD EPYC 7402P, 125 GiB RAM, SSD WD SN850X 2 TB.
- GPU funcționale/miner: 5/5.
- Hashrate individual și total:
  - `01`: 293,30 T/s;
  - `81`: 302,03 T/s;
  - `82`: 281,00 T/s;
  - `c1`: 305,60 T/s;
  - `c2`: 311,46 T/s;
  - **total: 1.493,39 T/s** (baseline median: 1.493,55 T/s).
- Putere GPU măsurată: 309,55 / 319,36 / 278,30 / 320,30 / 320,09 W;
  **total 1.547,60 W**.
- Temperaturi: 62–74 °C.
- Shares cumulative: 28 accepted, 1 rejected.
- VRAM în mining: aproximativ 772 MiB per placă; după oprire: 1 MiB.
- Storage: 360,9 GiB liber înainte, 1.688,5 GiB după; recuperat
  1.327,6 GiB (1.425 TB).
- VM-uri: 5 guesturi QEMU active eliminate, 0 domenii libvirt.
- Componente eliminate: unitățile controllerului și web, 21 unități user,
  PostgreSQL-ul/tunelurile CloudGaming după dump-ul criptat, 6 containere
  Pearl vechi (inclusiv agregat), 5 VM-uri Windows, biblioteca Steam,
  snapshot-uri/imagini și clonele/worktree-urile locale CloudGaming.
- Avertismente: GPU `81` are contorul istoric `Remapped Rows` = 2; GPU `c2`
  avea 1 rejected lângă 8 accepted la snapshot.

### Rig 3

- Hardware: AMD EPYC 7402, 125 GiB RAM, SSD Lexar 2 TB.
- GPU funcționale/miner: 6/6.
- Hashrate individual și total:
  - `01`: 226,65 T/s;
  - `41`: 226,63 T/s;
  - `42`: 234,00 T/s;
  - `43`: 229,87 T/s;
  - `81`: 224,66 T/s;
  - `c1`: 223,18 T/s;
  - **total: 1.364,99 T/s** (baseline median: 1.367,90 T/s).
- Putere GPU măsurată: 293,96 / 294,69 / 320,11 / 315,58 / 294,42 / 293,24 W;
  **total 1.812,00 W**.
- Temperaturi: 69–80 °C.
- Shares cumulative: 46 accepted, 0 rejected.
- VRAM în mining: aproximativ 565 MiB per placă; după oprire: 2 MiB.
- Storage: 356,8 GiB liber înainte, 1.732,5 GiB după; recuperat
  1.375,7 GiB (1.477 TB).
- VM-uri: 4 guesturi QEMU active eliminate; existau 5 sloturi configurate,
  unul failed.
- Componente eliminate: 11 unități system PCG, 6 containere Pearl vechi,
  catalogul Windows/Steam/GTA/CS2, snapshot-uri, profile și scripturi
  CloudGaming. Datele și serviciile Pearl Monitor/Finance au fost păstrate.

### Rig 4

- Hardware: AMD EPYC 7402, 125 GiB RAM, SSD Lexar 2 TB.
- GPU funcționale/miner: 5/5.
- Hashrate individual și total:
  - `01`: 230,32 T/s;
  - `41`: 239,00 T/s;
  - `42`: 230,80 T/s;
  - `81`: 237,47 T/s;
  - `c1`: 231,51 T/s;
  - **total: 1.169,10 T/s** (baseline median: 1.171,03 T/s).
- Putere GPU măsurată: 319,93 / 319,99 / 320,00 / 320,00 / 320,00 W;
  **total 1.599,92 W**.
- Temperaturi: 67–74 °C.
- Shares cumulative: 33 accepted, 0 rejected.
- VRAM în mining: aproximativ 565 MiB per placă; după oprire: 1 MiB.
- Storage: 529,0 GiB liber înainte, 1.760,0 GiB după; recuperat
  1.231,0 GiB (1.322 TB).
- VM-uri: 5 guesturi QEMU active eliminate, 0 domenii libvirt.
- Componente eliminate: 13 unități system PCG/Vast, monitorul extern,
  5 containere Pearl vechi, imaginea busybox, 5 VM-uri Windows, biblioteca
  Steam, snapshot-uri, bundle-uri VFIO și runtime Vast.

## Total flotă

| Indicator | Valoare |
|---|---:|
| GPU instalate / funcționale / mining | 20 / 20 / 20 |
| Hashrate curent | 4.897,41 T/s (4,897 P/s) |
| Baseline median din backupuri | 4.902,05 T/s |
| Variație față de baseline | −0,095% |
| Putere GPU măsurată | 6.235,63 W |
| Temperaturi | 62–80 °C |
| Shares cumulative la snapshot | 134 accepted, 1 rejected |
| VM-uri active eliminate | 18 QEMU |
| Sloturi CloudGaming configurate eliminate | 19 |
| Containere vechi eliminate | 21 |
| Spațiu recuperat | 5,524 TB |

Consumul raportat este cel al GPU-urilor din `nvidia-smi`; nu există măsurători
la priză pentru consumul total al hosturilor.

## Validări funcționale

- SSH/Tailscale active pe 4/4 riguri și aliasuri SSH validate pe rigul 2.
- 0 QEMU, 0 domenii libvirt, 0 containere CloudGaming și 0 unități CloudGaming
  active.
- 0 tabele nftables `pcg_*`, 0 reguli iptables `pcg-staging`, 0 netns
  `pcg-staging-*`.
- 20/20 probe Docker individuale după UUID.
- 4/4 probe Docker simultane cu două GPU-uri.
- 20/20 GPU-uri cu cel puțin un share acceptat.
- Oprire/repornire individuală testată pe fiecare rig, fără schimbarea ID-urilor
  containerelor celorlalte plăci și cu eliberarea VRAM-ului.
- Oprire/repornire de grup testată pe un subset de două GPU-uri; restul de trei
  au rămas neîntrerupte.
- Recuperare automată după terminarea forțată a unui container.
- Persistență la reboot și rezervare GPU validate pe rigul 1.
- `fstrim` executat pe volumele Docker; sumele backupurilor verificate.

## Backupuri și secrete

Arhivele finale criptate au fost verificate prin decriptare și SHA-256:

| Host | Dimensiune arhivă |
|---|---:|
| rig 1 | 277.318 B |
| rig 2 | 202.334.576 B |
| rig 3 | 534.527.998 B |
| rig 4 | 300.572 B |

Există și un backup criptat separat pentru datele Vast de pe rigul 2:
74.390.248 B.

Cheia de decriptare și cheia privată SSH de audit rămân exclusiv pe rigul 2,
în directoare/moduri cu acces restrâns. Wallet-ul nu apare în Git.

## Probleme și limite rămase

1. Rigul 2, GPU `81`: contor istoric `Remapped Rows/Uncorrectable Error = 2`.
   Nu există remapare pending, failure sau Xid; performanța și shares sunt
   normale. Rămâne sub monitorizare și trebuie retras dacă valoarea crește sau
   apare un Xid.
2. Rigul 2, GPU `c2`: un singur share rejected la snapshot, față de 8 accepted.
   Nu a fost o eroare repetitivă; monitorizarea continuă.
3. Unele plăci rulează PCIe x8, iar placa `42` de pe rigul 4 rulează Gen2 prin
   configurația hardware intentionată. Hashrate-ul este în marjă de 0,2% față
   de baseline.
4. Consumul este măsurat per GPU, nu per priză.
5. Rebootul cu persistență și rezervare a fost testat efectiv pe rigul 1;
   rigurile 2–4 au rămas online continuu, cu aceeași configurație systemd și
   probe individuale validate.

## Commituri publicate

Commiturile Phase 0 publicate pe `main` înainte de commitul acestui raport:

| Commit | Descriere |
|---|---|
| `0d3f652` | reguli permanente, README și baseline backup |
| `f4328a5` | extindere backup criptat |
| `10c2c04` | retragere sigură CloudGaming |
| `08e2bf3` | curățare idempotentă a reziduurilor |
| `07fc605` | control plane per-GPU Pearl |
| `6f6f9f3` | excludere bytecode Python |
| `e077be4` | persistent mode înainte de power limit |
| `978444a` | status GPU read-only pentru operatori |
| `fa55c34` | grupuri cu liste explicite de UUID-uri |
| `49dbd3c` | shutdown controlat considerat ieșire curată |
| `21a2aed` | hashrate live zero pentru miner oprit |
| `0fc7a15` | aliasuri SSH pentru flota de riguri |

Commitul care adaugă documentația și acest raport este ultimul de pe `main` la
momentul predării.

