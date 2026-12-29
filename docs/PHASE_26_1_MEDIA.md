# Phase 26.1 media register and capture brief

## Cleared public library

The [checksummed inventory](evidence/phase26-1/media.json) lists the published derivatives. The [preparation script](../scripts/phase26_1/media.sh) requires matching source digests. Render in an empty output worktree with the previously published inputs in place. The command refuses to overwrite a file. [Social artwork](../scripts/phase26_1/social.cjs) uses local type and approved frames. No external soundtrack or footage was fetched.

| Public work | What the viewer sees | Evidence or limitation |
| --- | --- | --- |
| Light over the Ridge | Mountain flight on four RTX 4090s | [Job and READY ledger](evidence/phase25-4/mountain-provenance.json) and [handoff review](PHASE_25_4_CREATOR_STUDIO_REPORT.md) |
| First Light | Silent coastline flyover, 102 frames at 16 fps | [Published take](evidence/phase24-2/preview.json), frames 17 to 118, 6.375 s |
| Blue Hour | Qwen-Image-2512 FP8 bottle study, four RTX 5080s | Published 1024 × 1024 image benchmark |
| Alpine observatory | FLUX.2 Klein 4B FP8, one RTX 5080 | Published 1024 × 1024 architectural study |
| Under the arch | Wan 2.2 T2V-A14B FP8 lantern, four RTX 4090s | Published managed-video benchmark |
| The sound of the ridge | Extract of the original score and wind mix | 18.25 s AAC, 296,421 bytes. Music and effects are part of Studio. |

The mountain film has one opening T2V-A14B FP8 generation and **five** conditioned I2V-A14B FP8 continuations. All six went through an 832 × 480 model canvas, cropped to 832 × 468 at 16 fps. The edited master has 438 frames at 24 fps and 1920 × 1080 upscaled delivery. The website preview is 1280 × 720. ACE-Step 1.5 Turbo composed the score, with separately synthesized mountain wind. Measured video generation took 1,428.803 s. Across two READY intervals the total was 2,554.537 s at $1.40/h, equivalent to $0.99343108 of internal qualification credit. This is a measurement of one production, with no customer payment or promised project price.

| Use | WebM bytes | MP4 bytes | Delivery |
| --- | ---: | ---: | --- |
| Atmospheric hero | 239,195 | 502,434 | 960 × 540, 16 fps, approximately 7.5 s, no audio |
| Editorial reel | 1,639,596 | 2,633,016 | 1280 × 720, 24 fps, 18.25 s edit |
| Mountain film | 1,442,377 | 2,874,318 | Original soundtrack, captions, poster widths 640, 1120 and 1920 |
| First Light | 506,711 | 1,092,789 | 832 × 468, silent |
| Studio editing workflow | 1,012,483 | 1,778,426 | Previously approved production browser recording |

The reel intercuts the mountain film, coastline and lantern motion with the observatory, product and tram stills. It uses cuts, crops, scaling, frame-rate conversion and fades. The score is from the mountain film. None of the stills is presented as a native motion generation. The original source frames remain available separately. The public media catalog accepts only reviewed identifiers. Withdrawing a gallery entry removes its text, detail route and sitemap record. Already public benchmark assets remain public. A rights takedown also requires removal of those files and any derivatives and a cache purge.

## Photography brief for the founder

Arrange five frames for **each** of Compute Nodes 01 through 04. Capture only with physical authorization and without disturbing cooling, power, cabling or running jobs. A wide contextual view of the installation can be shared across the four sets. Keep original files in restricted storage.

| Required view per node | Composition | Delivery crop |
| --- | --- | --- |
| Full system | Three-quarter front at GPU height, standing 30–45° off axis. Leave 12% safety on each side. | Landscape 3:2 |
| Installed boards | Perpendicular view along the board stack. Keep the end cards in focus. | Landscape 3:2 |
| Airflow | Side view including intake and exhaust without opening a running enclosure | Landscape 16:9 |
| Accelerator detail | Close view of fins, fan or cooler texture, with no identifying stickers | Square and 4:5 |
| Context | A wider eye-level view with the installation away from doors, windows and network racks | Landscape 16:9 |

Use diffuse side light, consistent neutral white balance near 5000 K, controlled reflections and a second soft fill. Prefer a tripod, 35–50 mm equivalent for the full system, 70–100 mm for details and f/5.6–8 where practical. Disable flash and location tagging. Check LED flicker and focus at full scale. Supply at least 4000 × 3000 pixels, sRGB, with uncropped masters retained privately.

An independent reviewer must check both the full image and the final crop at 200%. Exclude or permanently redact faces, reflections of people, displays, tickets, serials, barcodes, QR codes, MAC and IP addresses, UUIDs, hostnames, rack labels, network paths and location clues. Flatten redactions, strip EXIF, GPS, thumbnails and camera identifiers, then inspect the final encoded file. Keep a rights and review receipt. Only the approved 900 × 600 WebP files belong in `web/src/home/equipment/node-01.webp` through `node-04.webp`. Aim for under 120 KB each. [NodeArt](../web/src/home/Infrastructure.tsx) discovers the exact filename on build and keeps the count illustration for missing images. Review the four cards again on mobile and desktop in both themes. No equipment imagery was synthesized.

## Optional next reel session

This plan is **unfunded and unexecuted**. Obtain separate budget and publication approval before running any job. Use the existing Essential Wan 2.2 TI2V 5B profile on one RTX 4090 for each of the following original shots. Request 49 frames, 24 fps, 832 × 480, about 2.04 seconds per take, with the qualified preset. The [published benchmark](../web/src/docs/content/benchmark-methodology.md) measured 37.07 s on one text-to-video example. Budget five READY minutes per setup including review and editing, roughly $0.0292 per shot at $0.35/h, or $0.117 for four. Actual duration, storage, retries and signed price can change this. Reuse the cleared score only with campaign rights confirmed.

| Missing motion | Proposed prompt |
| --- | --- |
| Product | Slow macro slide along an unbranded cobalt glass bottle, dawn reflections drift across brushed aluminum, still camera height, no lettering. |
| Architecture | Glide through a timber observatory toward rain on the windows, mist drifts across the alpine valley, consistent geometry, one smooth take. |
| Urban | A red tram passes through blue hour rain, its reflection stretching across wet pavement, static low angle, no people, logos or legible signage. |
| Futuristic | A small ceramic rover moves through suspended dust under a glass canopy on a pale volcanic plain, controlled dolly, one continuous shot. |

For a developer reel, first approve a clean internal account and a publication list covering a Jupyter CUDA cell, GPU-only terminal query, streaming Playground response, API call, Training Studio checkpoint and instance metrics. Avoid all credentials, actual customer files, identifying terminal prompts, payment details, logs, network information and machine identifiers. Record only the application content and redact at the source. Never replay a private QA recording in public by default. Retain the native resolution, export treatment, approved settings, code provenance and a signed-off cost extract with each accepted item.
