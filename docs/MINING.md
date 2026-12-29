# Mining Pearl per GPU

## Arhitectură

Fiecare GPU sănătos rulează într-un container separat, identificat prin UUID:

- imagine validată: `pearlfortune/pearl-miner:v2.3.7`, păstrată local;
- pool/proxy validat: `global.pearlfortune.org:443`;
- un singur GPU per container prin `--runtime=nvidia --gpus device=<UUID>`;
- un singur proces miner per container;
- fără container comun care să primească toate GPU-urile;
- containerul se numește `coresome-pearl-<primele 8 caractere UUID>`;
- sistemul de fișiere al containerului este efemer (`--rm`), deci oprirea
  eliberează VRAM-ul și starea procesului.

Worker-ii validați sunt păstrați din configurația anterioară:

| Rig | Worker |
|---|---|
| 1 | `rig4080` |
| 2 | `rig4090` |
| 3 | `rig5080-3` |
| 4 | `rig5080-4` |

Wallet-ul public și worker-ul sunt în `/etc/coresome/mining.env`, `0600
root:root`. Fișierul nu este versionat. Template-ul fără valoare reală este
`config/mining.env.example`.

## Control independent

Configurația per host este `/etc/coresome/mining-gpus.tsv`, copiată din
`config/rigN/mining-gpus.tsv`. Coloanele sunt:

```text
gpu_uuid|group|alias|power_w
```

Unitățile systemd sunt independente:

```text
coresome-miner@<GPU-UUID>.service
```

Enable/disable reprezintă intenția persistentă:

- `enabled` + active: minerul pornește automat la boot și este repornit la
  eroare;
- `disabled` + inactive: GPU-ul rezervat nu mai pornește la boot;
- `Restart=always` și `RestartSec=10` refac containerul la ieșire anormală;
- `SuccessExitStatus=0 137 143` face ca oprirea controlată Docker să se
  încheie curat, fără a transforma unitatea în `failed`.

Comenzi operaționale:

```bash
sudo coresome-gpu-miner list
sudo coresome-gpu-miner status
sudo coresome-gpu-miner status <GPU-UUID>

sudo coresome-gpu-miner stop <GPU-UUID>
sudo coresome-gpu-miner start <GPU-UUID>

sudo coresome-gpu-miner stop-group pearl
sudo coresome-gpu-miner start-group pearl
sudo coresome-gpu-miner stop-group <UUID-1>,<UUID-2>
sudo coresome-gpu-miner start-group <UUID-1>,<UUID-2>

sudo coresome-gpu-miner stop-group all
sudo coresome-gpu-miner start-group all
```

`stop` și `stop-group` fac disable, nu doar stop temporar. Un GPU oprit pentru
un client nu revine la mining după reboot. Aplicația viitoare de alocare poate
folosi direct aceste comenzi și nu trebuie să editeze unitățile systemd.

## Putere și stabilitate

`coresome-gpu-power-limit.service`:

1. așteaptă până la 60 de secunde ca toate UUID-urile configurate să apară;
2. activează persistent mode pentru fiecare GPU;
3. aplică limita per UUID din `mining-gpus.tsv`, ținând cont de orice limită
   termică mai mică atunci când controlerul este activ;
4. verifică valoarea aplicată înainte de a raporta succes.

Pe Rig 4, placa identificată prin amprenta UUID `2f87dc3562e0` are un plafon
de 250 W pentru mining și AI. Inspecția fizică rămâne obligatorie. Nu măriți
automat plafonul la repornire sau după inspecție. Consultați
[procedura de revenire în exploatare](internal/THERMAL_RECOVERY.md).

Driverul și kernelul nu sunt modificate automat. Imaginea nu este repull-uită
automat; dacă lipsește, serviciile refuză pornirea în loc să schimbe versiunea.

## Monitorizare

`coresome-gpu-monitor.timer` rulează la 15 secunde și scrie:

- `/run/coresome/gpu-status.json`, mod `0644`, snapshot live;
- `/var/lib/coresome/gpu-monitor/state.json`, mod `0600`, contoare cumulative,
  cursor journal și hash-rate;
- `/etc/coresome/mining-gpus.tsv` rămâne sursa identității și grupurilor.

Monitorul:

- citește direct journalul fiecărei unități, deci accepted shares există și
  după recrearea containerului;
- deduplică share-urile și păstrează totalurile cumulative;
- raportează hashrate live `0H/s` când unitatea este oprită;
- asociază temperatura, puterea, VRAM și legătura PCIe cu UUID-ul stabil.

## Verificări Phase 0

- 20/20 acces individual în Docker cu UUID;
- 4/4 acces simultan la două GPU-uri într-un container;
- 20/20 miner active și enabled;
- 20/20 au confirmat `event=submit.ack ... accepted=true`;
- oprire/repornire individuală testată pe toate rigurile:
  - containerul țintă dispare;
  - VRAM revine la 1–2 MiB;
  - containerele celorlalte plăci păstrează aceleași ID-uri;
  - hashrate-ul revine după pornire;
- oprire/repornire de grup testată cu două UUID-uri pe rigul 2, cu 3 GPU-uri
  neafectate;
- recuperare automată testată prin terminarea forțată a unui container:
  systemd a creat un container nou și hashrate-ul a revenit;
- reboot canary pe rigul 1:
  - 3 unități enabled au pornit singure;
  - GPU-ul disabled simulat ca rezervare a rămas oprit;
  - unitatea a revenit la mining numai după `start`.

