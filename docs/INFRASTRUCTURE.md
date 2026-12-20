# Inventarul infrastructurii Coresome

Audit efectuat la 2026-12-17 UTC pe cele patru riguri Linux administrate din
rigul 2.

## Topologie și acces

| Rig | Nod / utilizator SSH | Tailscale | LAN | Interfața LAN | CPU | RAM | OS / kernel | SSD |
|---|---|---|---|---|---|---|---|---|
| 1 | `paul-ioan-somesan-rig-ai-1` | `100.121.132.6` | `192.168.1.140` | `enp5s0` | Intel i9-10980XE, 18C/36T | 125 GiB | Ubuntu 24.04, `6.8.0-155-generic` | Kingston SNV3S2000G, 2 TB |
| 2 | `paul-ioan-somesan-rig-ai-2` | `100.106.202.56` | `192.168.1.136` | `eno1` | AMD EPYC 7402P, 24C/48T | 125 GiB | Ubuntu 24.04, `6.8.0-147-generic` activ; `155` instalat și pregătit pentru următorul reboot planificat | WD_BLACK SN850X, 2 TB |
| 3 | `paul-ioan-somesan-rig-ai-3` | `100.123.210.104` | `192.168.1.115` | `eno2` | AMD EPYC 7402, 24C/48T | 125 GiB | Ubuntu 24.04, `6.8.0-155-generic` | Lexar SSD ARES PRO, 2 TB |
| 4 | `paul-ioan-somesan-rig-ai-4` | `100.80.13.40` | `192.168.1.137` | `eno2` | AMD EPYC 7402, 24C/48T | 125 GiB | Ubuntu 24.04, `6.8.0-155-generic` | Lexar SSD ARES PRO, 2 TB |

Toate hosturile au:

- SSH prin cheie și Tailscale enabled și active;
- rută DHCP și caile LAN/Tailscale funcționale;
- NVIDIA driver stabile, fără upgrade de kernel sau driver în Phase 0;
- `nvidia-persistenced` activ și NVIDIA Container Toolkit instalat;
- cheia privată `~/.ssh/pcg-rig-audit-ed25519` păstrată numai pe rigul 2;
- aliasuri SSH validate pe rigul 2: `coresome-rig1`, `coresome-rig3`,
  `coresome-rig4`.

Rigul 2 este nodul administrativ/jump host. Nu s-a distribuit cheia privată de
audit pe celelalte trei hosturi.

## Porturi rezervate pentru acces extern

Următoarele intervale sunt rezervate pentru viitorul ingress public și nu
trebuie folosite pentru servicii interne, Docker sau porturile SSH ale
instanțelor Phase 1:

| Rig | Rețea | Interval rezervat |
|---|---|---:|
| 1 | public rig 1 | `50000-50999` |
| 2 | public rig 2 | `51000-51999` |
| 3 | public rig 3 | `52000-52999` |
| 4 | rețea publică separată / IP public separat | `50000-50999` |

Rigul 4 poate refolosi intervalul `50000-50999` deoarece are altă rețea și alt
IP public. Porturile SSH ale instanțelor interne Phase 1 rămân în intervalul
privat Tailscale `22000-22999`, alocat atomic în baza de date.

## Baseline CloudGaming găsit

Nu existau domenii libvirt persistente. VM-urile Windows erau procese QEMU
efemere pornite de unitățile `pcg-v2-windows-catalog@*`.

| Rig | QEMU active înainte | Sloturi configurate | Observații |
|---|---:|---:|---|
| 1 | 4 | 4 | Patru guesturi Windows/streaming |
| 2 | 5 | 5 | Controller, PostgreSQL, servicii web și cinci guesturi |
| 3 | 4 | 5 | Al șaselea GPU nu apărea în inventarul vechi; un slot era failed |
| 4 | 5 | 5 | Cinci guesturi și monitor extern |
| **Total** | **18** | **19** | **0 domenii libvirt persistente** |

Componentele identificate și eliminate:

- unități `pcg-*`, `cloudgaming-*`, `private-cloud-gaming-*` și `vast*`;
- servicii user systemd, timere, watchdog-uri și netns `pcg-staging-*`;
- 21 containere Pearl vechi (5 pe rigul 2 și câte unul per GPU pe celelalte)
  plus containere/orchestrare Vast;
- tabele nftables `pcg_*`, regulile `DOCKER-USER` cu comentariul
  `pcg-staging` și drop-in-ul Docker Vast;
- directoarele mari `/var/lib/pcg-*`, `/var/lib/cloudgaming*`,
  `/opt/cloudgaming*`, temporarele `/tmp/pcg-*`, `/var/tmp/pcg-*`;
- `/var/lib/pcg-windows-catalog`: golden QCOW2, sesiuni, rollback-uri,
  biblioteci Steam/GTA/CS2, profilul LUKS și snapshot-uri;
- clonele, worktree-urile, cache-urile și scripturile CloudGaming din home;
- datele de runtime Vast, după crearea unui backup criptat separat.

Au fost păstrate intenționat datele care nu aparțin CloudGaming: repository-ul
Coresome, backupurile Pearl, cheile/configurațiile Pearl, directoarele
neidentificate și rețele Docker neclasificate. Pe rigul 3, serviciile
`pearl-monitor`/`pearl-finance` și datele lor financiare nu au fost șterse.

## Storage

Spațiul liber pe filesystem-ul root, măsurat înainte de curățare și după
`fstrim /var/lib/docker`:

| Rig | Liber înainte | Liber după | Recuperat |
|---|---:|---:|---:|
| 1 | 509,8 GiB | 1.720,0 GiB | 1.210,3 GiB (1,299 TB) |
| 2 | 360,9 GiB | 1.688,5 GiB | 1.327,6 GiB (1,425 TB) |
| 3 | 356,8 GiB | 1.732,5 GiB | 1.375,7 GiB (1,477 TB) |
| 4 | 529,0 GiB | 1.760,0 GiB | 1.231,0 GiB (1,322 TB) |
| **Total** |  |  | **5,524 TB** |

Volumul Docker `/var/lib/docker` este un fișier loop XFS sparse. După
curățare au rămas numai imaginea Pearl validată și datele minime Docker;
`docker system df` nu mai raportează volume, containere sau build cache
recuperabile.

## Servicii Coresome active

- `docker.service`: Engine local, fără TCP API expus;
- `coresome-gpu-power-limit.service`: aplică limita validată de 320 W;
- `coresome-miner@<GPU-UUID>.service`: câte un unit și un container per GPU;
- `coresome-gpu-monitor.timer` și `.service`: telemetrie la 15 secunde;
- `nvidia-cdi-refresh.path`: actualizare CDI la schimbări NVIDIA;
- `tailscaled.service`, `ssh.service`/`ssh.socket`;
- `nvidia-persistenced.service`.

Optimizările PCIe care funcționează sunt păstrate:

- rigul 2: `pcie-gpu2-gen3.service`;
- rigul 4: `rig4-gpu42-pcie-gen2.service`, pentru legătura Gen2 intentionată
  a plăcii `0000:42:00.0`.

## Docker și NVIDIA Container Toolkit

| Rig | Docker | Toolkit | Runtime `nvidia` | CDI |
|---|---:|---:|---|---|
| 1 | 29.6.1 | 1.19.1 | runtime NVIDIA valid | `/var/run/cdi`, regenerat înainte de Docker; 4/4 mapări verificate |
| 2 | 29.6.0 | 1.19.1 | runtime NVIDIA valid | `/var/run/cdi`, regenerat înainte de Docker; 5/5 mapări verificate |
| 3 | 28.5.2 | 1.17.8 | runtime NVIDIA valid | `/var/run/cdi`, regenerat înainte de Docker; 6/6 mapări verificate |
| 4 | 28.5.2 | 1.20.1 | runtime NVIDIA valid | `/var/run/cdi`, regenerat înainte de Docker; 5/5 mapări verificate |

Runtime-ul Vast a fost eliminat din configurația Docker. Docker ascultă numai
pe socketul Unix local; `daemon.json` nu setează `hosts` TCP.

Un fișier CDI persistat în `/etc/cdi/nvidia.yaml` conține noduri
`/dev/nvidiaN`, iar numerotarea acestora se poate schimba între rebooturi.
Toate rigurile folosesc acum unitatea persistentă
`nvidia-cdi-refresh.service`, ordonată `Before=docker.service`, care
regenerează `/var/run/cdi/nvidia.yaml` la boot după stabilizarea driverului.
Fișierele statice vechi au fost păstrate în
`/var/backups/coresome/cdi/`.

## Stare Phase 1 după validare

La finalul validărilor și după `docker builder prune` + `fstrim`, spațiul liber
fizic era:

| Rig | Liber după Phase 0 | Liber după Phase 1 | Observații |
|---|---:|---:|---|
| 1 | 1.720,0 GiB | 1.715,9 GiB | imagini CUDA și pachete kernel controlate |
| 2 | 1.688,5 GiB | 1.673,0 GiB | imagini CUDA/PyTorch/Jupyter și kernel 155 instalat |
| 3 | 1.732,5 GiB | 1.712,0 GiB | imagine PyTorch/CUDA |
| 4 | 1.760,0 GiB | 1.757,0 GiB | imagine CUDA |

Nu existau instanțe active, mapping-uri LUKS `coresome-*`, directoare de
instanță, containere de client, unități CloudGaming sau cache Docker
reclaimabil la snapshotul final.

## Securitate și backupuri

- `/etc/coresome/mining.env` este `root:root`, mod `0600` și conține wallet-ul
  public validat; nu este versionat.
- Backupurile criptate sunt în `~/coresome-backups/phase0-20261217` pe rigul 2
  și pe fiecare host sursă. Arhivele sunt `0600`, AES-256, iar cheia este
  păstrată numai pe rigul 2.
- Backupul include: configurații rețea/SSH/NVIDIA/Docker/systemd, chei SSH și
  stare Tailscale, comenzi Docker pentru containerele vechi, logurile Pearl,
  dump PostgreSQL, configurații Pearl, bundle Git CloudGaming și backup Vast.
- Sumele SHA-256 ale celor patru arhive host au fost verificate după copierea
  pe rigul 2.

## Phase 2A: host VPS și control plane

Control plane-ul autoritativ rulează acum pe VPS-ul Hostinger existent, la
Tailscale `100.119.169.43`. Numele istoric al nodului Tailscale este păstrat;
nu este necesară redenumirea pentru rutare. VPS-ul are un vCPU EPYC, 3,8 GiB
RAM, un filesystem root de 48 GiB și aproximativ 30 GiB liberi înainte de
deployment.

VPS-ul găzduiește producție `zecelaexamene.ro` în proiectul Docker independent
`zle-prod`. La auditul Phase 2A:

- `zle-prod-app-1`: aplicația;
- `zle-prod-postgres-1`: serviciul PostgreSQL privat;
- `zle-prod-caddy-1`: reverse proxy/TLS public;
- volume dedicate pentru upload-uri, Caddy și PostgreSQL;
- Caddy rutează `zecelaexamene.ro` și `www.zecelaexamene.ro` către aplicație.

Directoarele, relay-urile Caddy, containerele STUN/TURN și configurațiile
legacy CloudGaming au fost identificate separat. Nu au fost șterse în Phase
2A deoarece prioritatea este protecția producției și dovada proprietății
înainte de eliminare.

### Serviciile Coresome pe VPS

| Serviciu | Binding | Rol / limită |
| --- | --- | --- |
| `coresome-control-plane.service` | `127.0.0.2:29443`, `127.0.0.2:29444` | 45% CPU, 768 MiB hard; autoritatea SQLite |
| Tailscale Serve | `100.119.169.43:9443` → `127.0.0.2:29443` | numai tailnet, păstrează mTLS |
| `coresome-monitor.timer` | API-uri locale | la 60 s; 10% CPU, 128 MiB |
| `coresome-control-plane-backup.timer` | Rig 2 → snapshot DB VPS | zilnic 03:17 UTC + restore drill |

Niciun listener Coresome nu este deschis pe adresa publică a VPS-ului.
Domeniul `coresome.eu` a fost achiziționat; înregistrările DNS și certificatul
public rămân de configurat înainte de mutarea traficului.

### Porturi rezervate pentru ingress-ul viitor

| Rig | Porturi externe rezervate | Notă de rețea |
| --- | --- | --- |
| Rig 1 | `50000-50999` | ingress pe rețeaua rezidențială comună |
| Rig 2 | `51000-51999` | ingress pe rețeaua rezidențială comună |
| Rig 3 | `52000-52999` | ingress pe rețeaua rezidențială comună |
| Rig 4 | `50000-50999` | IP/rețea publică separată |

Aceste intervale sunt rezervate și nu sunt active în Phase 2A. Contorul
intern Phase 1 rămâne `22000-22999` și este separat de porturile publice
viitoare.

Detaliile curente sunt în `VPS_DEPLOYMENT.md`, `NETWORK_ARCHITECTURE.md`,
`BACKUP_AND_RECOVERY.md` și `PHASE_2A_REPORT.md`. Măsurătorile hardware
Phase 0/1 de mai sus rămân baseline-ul rigurilor.

