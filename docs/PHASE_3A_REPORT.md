# Coresome.ai Phase 3A Report

Date: 2026-12-19 UTC

## Result

Phase 3A preserves the OpenAI-created visual identity while replacing the
marketing-style customer dashboard with an application workspace. The release
adds an Overview page, clearer Instances and billing views, geographic GPU
Cloud locations, corrected timestamp handling, paginated security activity,
and a real customer/administrator support ticket system.

Coresome remains an owned GPU cloud. The release does not add third-party host
onboarding, provider commissions, payouts, NAS, shared persistent storage, real
payments, public registration, or public application ingress.

## Deployed release

| Component | Release |
| --- | --- |
| Commercial service and Python API | `phase3a-1270727` |
| Commercial and gateway browser assets | `ui-phase3a-5ed72a7` |
| Commercial database backup before first rollout | `/var/backups/coresome-commercial/phase3a-5ed72a7-before.db` |
| Commercial database backup before catalog fix | `/var/backups/coresome-commercial/phase3a-1270727-before.db` |
| Configuration backup | `/var/backups/coresome-commercial/config-before-phase3a-5ed72a7.json` |

The release installer stopped only `coresome-commercial.service`, created a
consistent SQLite backup, installed an immutable release, applied migrations
8 and 9, and verified the health endpoint. Static release switching did not
restart the service. Docker container identities were identical before and
after rollout. The three `zle-prod` container IDs remained
`27f3c9f251b1`, `66e392389e1f`, and `d9ae6154d8f2`, and
`zecelaexamene.ro` returned HTTP 200.

## Customer experience

- The homepage keeps the original hero, illustration, typography, palette, and
  logo treatment. Its lower sections now cover live availability, the rental
  workflow, qualified environments, a real browser workspace screenshot, live
  infrastructure metrics, FAQs, and final actions.
- Authenticated routes use a compact application header, collapsible sidebar,
  account menu, theme selector, documentation link, and support notifications.
  Marketing navigation and the marketing footer are absent.
- Overview reports running instances, active/reserved GPUs, balance, current
  hourly rate, estimated remaining runtime, recent instances, recent activity,
  and operational notices using backend data.
- Instances expose the full resource package, environment, runtime, rate,
  accumulated cost, and direct workspace and monitoring actions.
- Billing distinguishes simulated credit, running GPU rental, stopped
  reservations, additional SSD, and transactions. Rates agree with the stored
  authoritative quote snapshot.
- SSH guidance states that browser-only deployments require no personal key.
- Security activity fixes the 1970 timestamps, handles legacy seconds and
  milliseconds, and provides plain-language labels, filters, and pagination.

See [CUSTOMER_EXPERIENCE.md](CUSTOMER_EXPERIENCE.md) and
[DESIGN_SYSTEM.md](DESIGN_SYSTEM.md).

## Support system

Tickets, replies, unread indicators, statuses, assignment, ownership checks,
rate limits, filtering, and audit events are stored in the commercial SQLite
database. Customers can associate only deployments they own. Administrators
operate through a private authenticated administration view; public edge
requests to `/api/v1/admin*` remain 404.

The live acceptance ticket completed the full lifecycle: creation with an owned
instance, administrator reply, customer unread notification, customer reply,
resolution, and customer closure. Cross-account reads and replies returned 404.
See [SUPPORT_SYSTEM.md](SUPPORT_SYSTEM.md).

## Physical infrastructure locations

Migration `009_infrastructure_locations.sql` separates physical locations from
host identities:

| Location | Hosts | Installed GPUs | Hardware-qualified | Available at verification |
| --- | ---: | ---: | ---: | ---: |
| Bistrița, Romania | 3 online / 3 | 15 | 14 | 12 |
| Năsăud, Romania | 1 online / 1 | 5 | 5 | 5 |

The public API exposes only city/country labels and opaque location IDs, never
host IDs, private addresses, or network topology. GPU Cloud filters by location.
Administration includes a location-level capacity and health table. Host IDs,
GPU UUIDs, existing reservations, pricing snapshots, and scheduler topology
remain authoritative and unchanged.

## Marketplace inventory investigation

The public catalog advertises 17 GPUs from 20 installed devices:

- 19 devices are hardware-qualified.
- Rig 2 GPU 81 remains excluded by hardware qualification and continues mining
  independently.
- Two qualified GPUs are not advertised because their hosts cannot guarantee a
  standard package for every remaining advertised GPU: one on Bistrița
  RTX 4080 SUPER capacity and one on Bistrița RTX 5080 capacity.

The API and UI now show those reasons explicitly. No capacity was forced into
the catalog. The scheduler still revalidates exact inventory at deployment.

## Live acceptance

The complete live evidence is in
[phase3a-live-summary.json](evidence/phase3a-live-summary.json).

### First-time browser-only customer

- Added simulated credit through the billing UI.
- Deployed one RTX 4080 with PyTorch + CUDA and no personal SSH key.
- Verified 8 vCPU, 16 GiB RAM, 20 GiB SSD, and exactly one CUDA device.
- Ran `nvidia-smi`, PyTorch CUDA and a real matrix multiplication.
- Uploaded and downloaded a test file with matching SHA-256 integrity.
- Opened Web Terminal and confirmed `CUDA devices: 1`, PyTorch `2.10.0+cu128`.
- Verified workspace persistence across Stop/Start and Restart, then terminated.

### Two RTX 5080s, additional storage and inference

- Deployed two RTX 5080s with PyTorch + CUDA and 10 GiB additional SSD.
- Verified 16 vCPU, 32 GiB RAM, 50 GiB total SSD, and hourly rate
  `$0.54041667` from the authoritative quote.
- Confirmed two allocated GPU devices and simultaneous CUDA calculations.
- Observed live monitoring evidence on both GPU records.
- Ran pinned `Qwen/Qwen2.5-7B-Instruct` revision
  `a09a35458c702b33eeacc393d103063234e8bc28` in BF16 across both GPUs without a
  Hugging Face token. Model download took about 119 seconds. Generation produced
  16 tokens in 1.264 seconds (12.66 tokens/s), with 0.692 seconds to first token
  and 7,271.94 / 7,271.95 MiB allocated on the two GPUs.
- Verified stopped-reservation and additional-SSD charging, workspace
  persistence, and termination cleanup.

### Four-GPU RTX 4090 qualification boundary and NCCL

- Four RTX 4090s with Ubuntu + CUDA reached READY with 32 vCPU, 96 GiB RAM, and
  80 GiB SSD. The CUDA driver probe succeeded on all four devices.
- The current PyTorch template is qualified only through three GPUs. The live
  catalog correctly rejects four-GPU PyTorch with `Choose 1–3 GPUs`. No
  unqualified four-GPU PyTorch claim is made.
- Three RTX 4090s with PyTorch + CUDA passed a bounded three-rank NCCL
  all-reduce, DDP forward/backward, and process-group barrier at 24 vCPU,
  72 GiB RAM, 60 GiB SSD, and `$1.05/hour`.
- Rig 2's quarantined GPU remained excluded. Its miner container ID
  `7339f8fef70c` was identical before, during, and after the four-GPU
  allocation.

### Concurrent customers and support

- Two customers submitted concurrent deployments against Rig 2. The scheduler
  rejected the optimistic duplicate placement before commit; the rejected
  client refreshed its quote and succeeded, without overallocation.
- Both single-GPU instances ran independently. A duplicate idempotency key
  returned the original deployment. A further three-GPU request against two
  remaining GPUs was rejected.
- Instance, workspace grant, ticket, reply, and billing data remained scoped to
  the owning account; cross-account requests returned not-found.
- The customer created an owned-instance ticket, received an administrator
  reply with an unread badge, replied, and closed the resolved ticket.

### Billing and balance exhaustion

- A zero-balance account was blocked with a customer-facing simulated-credit
  message before any reservation was created.
- Reducing simulated credit below open usage caused the running workload to
  stop automatically. Resources remained reserved and charges continued.
- Adding simulated credit through the billing UI restored the balance, Start
  succeeded, and termination released the allocation.

### Browser workspace regression

The public Phase 2C.1 acceptance suite was rerun against the Phase 3A release
with dedicated test accounts. It passed at 09:21:47–09:28:10 UTC:

- PyTorch 2.10.0+cu128 and CUDA on two RTX 5080s;
- terminal tabs, Ctrl+C, fullscreen, and resize;
- small file round trip and 24 MiB interrupted upload resume with checksums;
  measured upload 5.277 seconds (4.55 MiB/s), download 2.276 seconds
  (10.54 MiB/s);
- Stop/Start/Restart persistence, logout revocation, and single-use grants;
- JupyterLab on its distinct origin, cookie isolation, kernel CUDA, terminal,
  and restart persistence;
- cross-account denial and complete cleanup.

## Automated verification

- `python3 -m unittest discover`: 123 tests passed after the final catalog fix.
- `npm run build`: strict TypeScript and both Vite production builds passed.
- `npm run test:datetime`: seconds, milliseconds, ISO offsets, null, invalid,
  and UTC display passed.
- `npm run test:phase3a-ui`: nine routes, three viewport widths, and both themes
  passed with zero document overflow.
- `npm run test:focus`: 25 typed characters survived 25 background polls.
- `npm run test:brand`: logo variants, theme switching, and icons passed.

Harness-only failures during the live runs (directory refresh timing, browser
download picker behavior, quote-after-reservation ordering, and ambiguous text
selection) were corrected without replaying unsafe mutations. A real backend
catalog mismatch was fixed: PyTorch no longer reports compatible when the
requested count exceeds the template's declared maximum.

## Fleet and data integrity after cleanup

- 0 GPU claims and 0 allocation ports.
- 0 active commercial deployments and 0 active workspace sessions.
- 316 control-plane allocation records are `RELEASED`.
- All three SQLite databases passed `PRAGMA integrity_check` with `ok`.
- 20/20 mining containers are running with 320 W limits.
- Twelve miner container IDs unaffected by tests were unchanged; eight test
  GPUs started fresh miners after release.
- Last measured mining GPU utilization was 96–100%; board power ranged from
  282.3–320.4 W during post-test sampling.

## Public HTTPS investigation

From Rig 2's normal ISP route (`31.97.46.227 via 192.168.1.1 dev eno1`),
OpenSSL returned `Verify return code: 0 (ok)` for the Let's Encrypt YE1 chain.
The certificate SAN is `IP Address:31.97.46.227`, valid from 2026-12-18 18:30:45
to 2026-12-25 10:30:44 UTC. `curl` reported HTTP 200 and SSL verification result
0. The public monitor timer is active and its last run succeeded.

The reported external cloud-browser common-name error was not reproducible from
this ordinary WAN connection. No shared Caddy, DNS, TLS, or `zle-prod` change
was made. The remaining uncertainty is isolated to that browser environment or
its outbound proxy/SNI behavior.

## Screenshots

The live screenshot set is under [screenshots/phase3a](../screenshots/phase3a).
It includes the homepage, dashboard overview, instances, GPU Cloud, deployment
wizard steps, billing, security, SSH keys, support list and conversation, live
instance, monitoring, Web Terminal and File Manager in light/dark mode and
representative mobile layouts.

## Remaining blockers

Phase 3A does not remove the documented shared-kernel/NVIDIA trust-boundary
blockers, hardware sanitization gap, PostgreSQL/HA requirement, second offsite
backup, external paging destination, registry ACL/HSM work, or independent
security review. Real payments, public registration, public conventional SSH,
and unrestricted commercial onboarding remain disabled.
