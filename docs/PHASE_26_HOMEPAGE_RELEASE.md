# Phase 26 homepage release

29 December 2026 UTC · [Live homepage](https://coresome.eu/) · [Release receipt](evidence/phase26/release.json)

The commercial frontend switched to `homepage-11cc5b9580f3` at approximately 12:32 UTC. Its source is `11cc5b9580f318a9bb6911c69193d1b3aeb98f9b`. The previous release, `creator-training-docs-6f1ba06cf539`, remains available for rollback.

## Public experience

The signed-out baseline showed a rotating benchmark preview, the lowest deployable price and rows of current GPU availability. The redesign opens on a frame of *Light over the Ridge*, then presents installed capacity and physical nodes, Creator Studio, two playable examples, six application categories, GPU Cloud and the invitation path. The original Coresome lockup, blue accents, local fonts, theme preference, footer links and authentication routes remain in place. The home navigation adds an Infrastructure anchor. No approved equipment photos were identified. The hardware diagrams count boards and make no claim about enclosure or physical layout.

| Live browser captures | Baseline | Dark | Light |
| --- | --- | --- | --- |
| Desktop, 1440 px | [Before](evidence/phase26/before-1440.jpg) | [After](evidence/phase26/dark-1440.jpg) | [After](evidence/phase26/light-1440.jpg) |
| Mobile, 390 px | [Before](evidence/phase26/before-390.jpg) | [After](evidence/phase26/dark-390.jpg) | [After](evidence/phase26/light-390.jpg) |

The homepage does not fetch public offers. The commercial pricing endpoint supplies GPU rates. The public Studio view supplies starting prices for qualified packages, including temporarily occupied configurations. The homepage excludes unrelated standalone configurations and has no hardcoded promotional rates. An outage leads to pricing links. The signed deployment quote stays authoritative. The existing GPU Cloud, app selection and deployment pages retain their availability checks.

## Installed fleet

A read-only check on each server compared NVIDIA inventory by UUID, model and driver memory against the controller overview. CPU topology came from lscpu, installed DIMMs from SMBIOS type 17, OS memory from MemTotal and physical disks from lsblk in bytes. Filesystem capacities were checked against the scheduler's workspace filesystem report. [Audit evidence](evidence/phase26/audit.json) contains aggregate measurements only. [Location and ownership](PHASE_3C_REPORT.md) agree with the public catalog. The [public manifest](../web/src/home/infrastructure.json) discloses only Romania and reviewed hardware and workload fields.

| Node | NVIDIA GeForce boards | Nominal VRAM, each / sum | CPU | Cores / threads | Installed / OS RAM, GiB | Physical NVMe, bytes | Workspace filesystem, TB |
| --- | --- | --- | --- | --- | --- | ---: | ---: |
| 01 | 1 × RTX 4080, 3 × RTX 4080 SUPER | 16 / 64 GiB | Intel Core i9-10980XE | 18 / 36 | 128 / 125.474 | 2,000,398,934,016 | 1.965 |
| 02 | 5 × RTX 4090 | 24 / 120 GiB | AMD EPYC 7402P | 24 / 48 | 128 / 125.643 | 2,000,398,934,016 | 1.965 |
| 03 | 6 × RTX 5080 | 16 / 96 GiB | AMD EPYC 7402 | 24 / 48 | 128 / 125.745 | 2,048,408,248,320 | 2.001 |
| 04 | 5 × RTX 5080 | 16 / 80 GiB | AMD EPYC 7402 | 24 / 48 | 128 / 125.745 | 2,048,408,248,320 | 2.014 |
| **4 servers** | **20 GPUs** | **360 GiB distributed** | | **90 / 180** | **512 / 502.607** | **8,097,614,364,672** | **7.945** |

Memory uses binary GiB. Driver-visible memory was 16,376 MiB per 4080-series board, 24,564 MiB per 4090 and 16,303 MiB per 5080. Nominal memory follows the [existing conversion](../coresome/included_resources.py). Each board has its own address space. Storage uses decimal TB, summed before rounding. Each host has one physical NVMe SSD. The workspace filesystem shares capacity with infrastructure. Its total includes occupied and reserved space. Docker backing filesystems were excluded from physical disk counts.

The controller and physical devices matched 4 / 5 / 6 / 5. During the audit the commercial offers counted 4 / 4 / 6 / 5. The public status endpoint also reported 20 installed and 19 eligible. A 4090 outside the commercial pool still contributes to installed capacity. No eligibility or thermal rule changed. Node examples reflect specific [image and CUDA qualifications](PHASE_3C_REPORT.md) and [Studio runs](PHASE_25_4_CREATOR_STUDIO_REPORT.md). They do not promise every GPU combination.

After a hardware change, repeat the physical and scheduler comparison, review workload qualification, then update the manifest. The [validator](../scripts/phase26/validate_inventory.py) runs before the standard frontend build and rejects unreviewed fields, device families, per-board capacities and processors. The UI computes totals from the manifest. No private inventory is fetched by the browser.

## Media provenance and delivery

The [media preparation script](../scripts/phase26/media.sh) checks original hashes before encoding. The [asset inventory](evidence/phase26/media.json) records bytes, image dimensions, full video decodes and hashes. All 17 new assets total 8,094,211 bytes. Videos are fetched on explicit play only. Responsive WebP hero frames are 17,884 to 63,362 bytes. Below-fold images use lazy loading. No external media or production dependencies were added.

| Example | Source | MP4 bytes | WebM bytes |
| --- | --- | ---: | ---: |
| Light over the Ridge | [Revised signed export](evidence/phase25-4/mountain-provenance.json), 7,525,798 bytes | 2,874,318 | 1,442,377 |
| First Light | [Previously published silent coastline take](evidence/phase24-2/preview.json), frames 17 to 118 inclusive | 1,092,789 reused | 506,711 |
| Editing workflow | [First-cut production session](PHASE_25_4_CREATOR_STUDIO_REPORT.md), 172,482,860 bytes | 1,778,426 | 1,012,483 |

The final mountain film used four RTX 4090s, one text shot and five conditioned continuations. All five handoff hashes matched. The 832 × 480 model canvas yielded 832 × 468 media at 16 fps. The upscaled export was 1920 × 1080 at 24 fps, 438 frames over 18.25 seconds. The web preview is 1280 × 720 with the original instrumental score and synthesized wind. Measured rental-equivalent cost was $0.99343108 in internal QA credit for 2,554.537 seconds including editing and review. This is specific to the demonstration.

First Light uses the existing 102-frame, 16 fps silent take from the [four-4090 trial](evidence/phase24-2/t2v-4090-121.json). The [32.33-second edit](PHASE_25_1_ACCEPTANCE.md) remains private. The 24-second workflow excerpt uses 1744–1757 and 1760–1771 seconds of the Studio-only recording. The charge toolbar was cropped from the recording and [timeline screenshot](evidence/phase25-4/production-timeline.png). No dashboard, project archive, account media, new generation job or paid resource was required.

## Browser and accessibility acceptance

The full backend suite passed 724 tests in 296.819 seconds with isolated PostgreSQL and no skips. Both frontend bundles built successfully. Documentation validation covered 41 articles, 62 examples and 86 sitemap URLs. The date, brand, documentation browser and legal suites passed, including all 30 localized legal routes. Vite retained its existing large documentation chunk warning.

The [homepage browser suite](../web/e2e/homepage.mjs) exercised 28 [local layouts](evidence/phase26/browser-local.json) in Chrome 158, Firefox 141 and WebKit 26. The [signed-out production run](evidence/phase26/browser-public.json) verified 30 destinations, the protected deployment redirect, three videos, both themes and widths of 1920, 1440, 1280, 1024, 768, 430, 390 and 360 px. All 16 production screenshots matched the production-built local renders pixel for pixel. Review covered legibility, image cropping, heading wrapping, gutters, node rows, Studio, films, applications, cloud rates, footer and mobile controls. The final revision increased word spacing and moved the mobile mountain peak clear of the buttons.

Keyboard checks covered the skip link, mobile menu, Escape, disclosure, video controls and focus restoration. Reduced motion disabled transitions. Local tests forced MP4 fallback, changed pricing, simulated occupied Studio hardware and blocked pricing responses. All three engines played the clips. The [touch run](evidence/phase26/touch.json) checked visible GPU availability on GPU Cloud, both Studio rate labels, sign-in, invitation fragment clearing, unmuting and English captions. No invitation was redeemed. Mobile checks used emulation.

Axe 4.10.3 reported zero violations across four theme and viewport pairs and the open film dialog. It left color contrast for manual review. With text hidden while preserving geometry, the lowest sampled resting text-to-background contrast in the hero, example images, duration labels and closing section was 5.34 to 1 across the eight widths. These checks do not constitute an independent accessibility certification or a physical Safari test.

## Performance

[Lighthouse 12.8.2 measurements](evidence/phase26/performance.json) are medians of three production runs per layout and revision with headless Chrome 158, the mobile default and the desktop preset. No video was played during navigation measurement. Accessibility, best practices and SEO each scored 100 before and after.

| Metric | Mobile before | Mobile after | Desktop before | Desktop after |
| --- | ---: | ---: | ---: | ---: |
| Performance | 91 | 97 | 100 | 100 |
| Largest contentful paint | 3.315 s | 2.197 s | 0.652 s | 0.454 s |
| First contentful paint | 1.602 s | 1.966 s | 0.415 s | 0.414 s |
| Layout shift | 0.00814 | 0 | 0.01714 | 0.01479 |
| Total blocking time | 74 ms | 0 ms | 0 ms | 0 ms |
| Initial transfer | 494,146 B | 318,748 B | 494,130 B | 485,799 B |

Mobile transferred 35.5% fewer bytes. Its largest element painted 1.12 seconds sooner while first paint took 0.36 seconds longer. In a separate unthrottled web-vitals 4.2.4 run with four theme switches, INP changed from 24 to 40 ms on mobile and 48 to 64 ms on desktop. These are short lab samples. A new release has no immediate 28-day field comparison.

## Production safeguards and rollback

The [release operator](../scripts/phase26/release.py) reused the existing deployment lock, static installer, previous asset retention and service checks. The encrypted backup completed at 12:26:12 UTC with restore and replica verification. The operator checked the exact predecessor and switched only the commercial release symlink. Public JavaScript and all new media matched the build. Both protected sites responded successfully. The private internal route returned 404 and unauthenticated admin APIs returned 401. Protected container identities, financial snapshots and active work remained unchanged. There were zero claims and zero active instances. All 20 original per-GPU mining container IDs remained in place. No service restart, reset, hardware change, GPU allocation, policy grant, customer action or data migration occurred.

If rollback is required, take the commercial deployment lock, verify the current target still equals the release above, and check the predecessor's recorded entry digest. Use the existing static installer's restore_release function with that managed predecessor directory. Verify the served entry, public routes, private denials, protected services, finances and workload snapshot again. The release guard automatically restores the prior pointer on a failed post-switch verification. No rollback drill on production was performed.
