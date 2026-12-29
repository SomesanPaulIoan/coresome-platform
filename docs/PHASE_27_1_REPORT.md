# Creator Studio 27.1 · Founder review

29 December 2026 · Rig 2 · Baseline `2a9defb5646a28268dab46147cd97f5e570f1569`

**Release held.** The private Light over the Ridge master is ready for comparison. The replacement spatial model improved the reconstruction benchmark that stopped Phase 27. New enhancement profiles active in production **0**. No customer-facing deployment, public video replacement, marketplace claim, grant change or commercial price change was made.

Open `Review.html` in the extracted review folder. Begin with the original export and combined master, then switch to the standard UHD resize to judge the spatial change. Step through the snow, water, dark rock and shot joins. The score and ambience come from the original edit. `combined.mp4` is a private review export. It was generated from the original shots using the offline CPU renderer. Independent private GPU renders are in `hardware/`. The available editor recordings show local processing. None is a production Creator Studio capture.

## What was proven

| Area | Source implementation | Physical and visual evidence | Authenticated production and activation |
| --- | --- | --- | --- |
| Wan, continued shots, multitrack editing, ACE-Step, sound effects and ordinary export | Existing Studio kept | Existing Ridge source assets, local re-edit and H.264 export checked | Existing owner entitlement remains. Complete production generation and switching sequence was not repeated |
| Motion | RIFE 4.26, fractional sampling at layer times, cuts, trimmed endpoints, duplicate guard, visibility mask and counters | Repeated 30 and 60 fps renders, 92/99 withheld wins, severe time-lapse limitation | Independent motion profile off pending cache, runtime and editor acceptance |
| Upscale | Detail 1, 4× learned luma residual, tiled with overlapping context | Two 1080p, 1440p and 2160p passes per card group. Positive held-out results, remaining soft detail | Independent spatial profile off pending image and editor qualification |
| Restoration | Noise 1, optional before interpolation and scaling | Repeated standalone runs. Synthetic luma noise improved. Clean textures can change | Standalone noise and all combinations off. Deblur, deblocking, face restoration and stabilization unqualified |
| Combined | Motion at input size, spatial reconstruction, composition, one output encode | Repeated short 1080p60 and UHD60, full 18.25-second synchronized edit | No signed Studio delivery profile or end-to-end production acceptance |
| Media import | Chunked drag-and-drop, progress and cancellation, constant-rate video checks, playable copy and separate PCM stem | MP4, MOV and WebM, timed audio fixtures, local browser upload and download without generation | New path not deployed. Remote untrusted upload and file access checks pending |
| Clips and comparison | Non-destructive derivatives, replacement and restore, preview start, synced split, side by side, toggle, step, zoom, pan and fullscreen | Local real media and undo/redo, signed project round trip, browser refresh and narrow layouts | Pending authenticated editor, phone and cross-host checks |
| Export | Standard path preserved, separate encoding presets, fit/pad or crop, H.264, stereo AAC, source and model report | Real MP4 decoding, frame PTS, cues and mix, landscape and layout tests | New choices inactive. No arbitrary output size, hardware encoder, HEVC, AV1, HDR or unrestricted import |
| Recovery, billing and safety | Existing queue slot, bounded readers, quota checks, cancellation, safe publication and clean retry | Local interruption tests and production QA lifecycle and usage checks | Actual Stop/Start with the candidate, media authorization and repeated switch stress still open. No checkpoint resume |
| Public presentation | Reviewed existing 26.2 presentation. Preserved **Your ideas. Our infrastructure.** | Current public inventory, homepage screenshots, performance and private review derivatives | No production substitution. Existing two tiers, prices and installed-fleet positioning preserved |

See the [Studio guide](PHASE_27_1_STUDIO.md), [model and dependency review](PHASE_27_1_MODELS.md) and [visual assessment](PHASE_27_1_QUALITY.md). The [Phase 27 record](PHASE_27_HARDWARE.md) covers the earlier SPAN candidate and its separate results.

## Scope of the physical runs

The two existing internal QA customers used the ordinary signed deployment wizard, confirmed exactly one new workspace per trial and uploaded one [hash-verified experiment](evidence/phase27-1/kit.json) into the respective private allocation. The browser opened an unrecorded customer terminal there. The code used only the allocated devices and matched their names and counts. No dedicated pipeline service, user-supplied code download, shared GPU reservation, model installation on a host or API bypass was used. The production signed environment on the 4080 SUPER was ComfyUI image with FLUX.2 Klein, the single 5080 was ComfyUI video with Wan 2.1, the single 4090 was Wan 2.2 TI2V, and the two groups used Wan 2.2 T2V-A14B. These application selections obtained isolated hardware. The experiment ran no new generation.

The private probe used the bundled coefficients, pinned RIFE, six original clips, exact edit decisions and two original PCM tracks. The uploaded RIFE archive in an isolated test is distinct from a reviewed commercial model cache. The GPU measurements cover the renderer and encoder, not the entire queue, editor grant, model switch or import path. The probe loaded the three small models together and selected the relevant networks per run. Product dispatch loads only requested models. Source and measured kit differ in an explicit initialization of two loop variables before the first RIFE refinement. The first refinement supplies those fields before use in both versions.

The 30-second [duration and pulse test](evidence/phase27-1/duration.json) was offline on a 90-second upload, with a sample beginning at second 88. The full upload was correctly refused for enhancement. A 30-second edit delivered 1,800 frames and a maximum pulse error of nine 48 kHz samples. No 60-second full enhancement, sustained long-upload GPU test, arbitrary VFR, anamorphic footage or rotated-source export was qualified. Input and output media have a 128 MiB bound. The current candidate allows at most 120 seconds for import and 30 seconds for an enhancement. These are engineering limits.

## Hardware and throughput

Every row used RIFE 4.26 and Coresome Detail 1 for the original seven-clip edit. Each card also ran Noise 1 in isolation. The 4K60 timing includes the edit, original audio mix, H.264 encode and output checks. Provisioning, transfer and model warmup are separate. No row presently has a commercial maximum resolution or frame rate. Each row links to its full run record.

| GPU allocation | USD/h | Film seconds | Delivered fps | Peak GPU MiB | Process MiB | File bytes | Render USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [1 × RTX 4080 SUPER](evidence/phase27-1/1x4080super.json) | 0.20 | 356.81 | 3.069 | 961 | 2,113 | 26,144,424 | 0.019823 |
| [1 × RTX 5080](evidence/phase27-1/1x5080.json) | 0.27 | 351.90 | 3.112 | 999 | 2,375 | 26,154,898 | 0.026392 |
| [1 × RTX 4090](evidence/phase27-1/1x4090.json) | 0.35 | 362.70 | 3.019 | 1,262 | 2,067 | 26,147,701 | 0.035262 |
| [5 × RTX 5080](evidence/phase27-1/5x5080.json) | 1.35 | 102.02 | 10.734 | 1,039 | 4,725 | 26,148,003 | 0.038256 |
| [4 × RTX 4090](evidence/phase27-1/4x4090.json) | 1.40 | 106.58 | 10.274 | 1,269 | 3,750 | 26,154,442 | 0.041448 |

Peak GPU memory is the highest sampled device value in the batch, including the tile comparison. Process memory is peak RSS. The underlying reports also record Torch allocator peaks, model load durations, per-card temperatures, power and raw driver utilization. Utilization samples are diagnostic only. Render USD multiplies the film time by the applicable hourly rate. The account paid internal credit for the whole Ready interval.

| GPU allocation | Load s per lane | 5 s mark | 15 s mark | Mean CPU cores | Peak °C | Maximum tile error |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 × RTX 4080 SUPER | 0.276 | 94.08 | 283.72 | 1.35 | 47 | 1 |
| 1 × RTX 5080 | 0.233 | 92.74 | 280.23 | 1.40 | 56 | 0 |
| 1 × RTX 4090 | 0.235 | 95.82 | 288.37 | 1.37 | 57 | 1 |
| 5 × RTX 5080 | 0.237 / 0.205 / 0.214 / 0.207 / 0.207 | 26.07 | 74.60 | 4.96 | 51 | 0 |
| 4 × RTX 4090 | 0.26 / 0.205 / 0.21 / 0.214 | 26.64 | 78.49 | 4.86 | 53 | 1 |

The 5 and 15 second columns give elapsed seconds at submission of frames 300 and 900. They exclude remaining frames, encoder flush and validation. Tile error compares a tiled source frame to a whole-frame inference in eight-bit levels. CPU cores are process CPU seconds per wall second for the final film. Per-stage counters for CUDA operations measure host dispatch and synchronization where the implementation reads pixels. They are neither exclusive GPU timings nor a separate decode and encode breakdown.

### Two runs per short workload

All entries are elapsed seconds in run order. Motion used the 832 × 468 takes at 16 fps. Detail held that cadence. All clips ran for five source seconds except the two-second combined UHD check. The [machine-readable table](evidence/phase27-1/benchmarks.json) includes sizes, rates, throughput, memory, CPU and costs.

| GPU allocation | Motion 30 | Motion 60 | 1080p | 1440p | 2160p | Noise | 1080p60 | UHD60 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 × RTX 4080 SUPER | 4.66 / 4.70 | 7.33 / 7.14 | 16.01 / 16.01 | 20.78 / 20.31 | 29.53 / 29.80 | 2.22 / 2.32 | 53.13 / 53.48 | 38.54 / 37.45 |
| 1 × RTX 5080 | 5.29 / 4.96 | 8.16 / 7.68 | 16.28 / 16.32 | 19.97 / 19.78 | 29.31 / 29.02 | 2.09 / 2.16 | 52.51 / 52.39 | 37.25 / 37.36 |
| 1 × RTX 4090 | 5.34 / 5.27 | 8.17 / 8.08 | 16.90 / 16.87 | 20.94 / 20.65 | 31.62 / 30.68 | 2.58 / 2.59 | 54.09 / 54.90 | 38.97 / 38.67 |
| 5 × RTX 5080 | 2.69 / 2.22 | 3.79 / 3.60 | 4.77 / 4.52 | 6.66 / 6.75 | 12.17 / 11.98 | 1.22 / 1.37 | 13.06 / 12.79 | 11.37 / 11.63 |
| 4 × RTX 4090 | 2.56 / 2.34 | 3.89 / 3.88 | 4.93 / 4.74 | 6.96 / 6.83 | 12.51 / 12.22 | 1.53 / 1.34 | 14.23 / 14.64 | 11.95 / 11.75 |

On this edit the four-card 4090 speedup was 3.40×. The five-card 5080 speedup was 3.45×. The combined samples used identical video code, inputs and encoding settings on each rental. The surrounding signed application templates and host resources vary. Each device owns a monotonically increasing sequence of picture indices with one pending frame, the encoder consumes them in order and one continuous muxer retains audio timing. The per-device readers and final CPU encode limit scaling. This is static assignment, with no dynamic work stealing, job migration or guarantee of linear speedup.

## Public delivery and review assets

We decoded [13 published files](evidence/phase27-1/public-media.json) and inspected the existing presentation. No byte was changed in the public directory. Originals remain available for rollback. There were no replaced assets, additional public downloads or social posts.

| Original | Size and fps | File sizes in bytes | Decision |
| --- | --- | ---: | --- |
| First Light MP4 and coast WebM | 832 × 468, 16 | 1,092,789 / 506,711 | Retained. Private 1080p60 coastal study has 382 pictures in 6.367 s, 5,228,567 bytes and no sound like its source. Its final endpoint is 8.33 ms earlier due to frame rounding |
| Wan A14B managed, I2V vertical and TI2V vertical MP4 | 832 × 480 at 16, 468 × 832 at 16 and 24 | 875,513 / 257,280 / 134,780 | Native examples preserved for accurate comparisons |
| Hero MP4 / WebM | 960 × 540, 16 | 502,434 / 239,195 | Retained small files and motion behavior |
| Reel MP4 / WebM | 1280 × 720, 24 | 2,633,016 / 1,639,596 | No approved commercial successor |
| Ridge MP4 / WebM | 1280 × 720, 24 | 2,874,318 / 1,442,377 | Compare against the private 1080p60 and 720p60 encodes and posters before considering replacement. The 4K master is not a page asset |
| Workflow MP4 / WebM | 1440 × 904, 15 | 1,778,426 / 1,012,483 | Preserve actual UI text and cursor behavior. Do not synthesize UI frames |

[Production Lighthouse 12.8.2](evidence/phase27-1/home.json) medians of three trials per format are 97 mobile and 100 desktop. Accessibility, best practices and SEO each scored 100. Mobile LCP was 2,261 ms, CLS 0, transfer 295,825 bytes. Desktop LCP was 515 ms, CLS 0.00769, transfer 330,427 bytes. These are current baseline lab results. There is no post-deployment score or “after” screenshot. Mobile and tablet views are browser emulation. No physical phone qualification took place.

## Security and commercial release decision

[Two concurrent authenticated QA users](evidence/phase27-1/ownership.json) each received HTTP 200 on their own instance and 404 for the other test user's instance and metrics. The aggregate record identifies neither deployment. These checks cover read access to commercial records. They do not establish candidate media authorization. No QA credentials or shell recording are in the review package. The existing grant, signed quote, scheduler transaction, image identity, workspace quota, bridge and read-only cache rules continue to apply. No privilege, port, miner management or pricing policy changed. Imported content remains in the workspace. Model code is bundled, coefficients are verified and the RIFE loader accepts fixed storage members only. Workspace-specific authorization, duplicate job IDs, cancellation and project receipts remain enforced.

The owner is in the existing editor allowlist. The two authorized internal customer accounts have no editor or portable-project grants. The official QA grant and recovery procedures require a commercial-service restart. Releasing static browser files also requires a gateway restart. The instruction to preserve shared production services prevented those actions. The ordinary hardware wizard was used only to prove the renderer inside signed, isolated workspaces. It confers no additional editor or founder rights. This result is independent of spending authorization. No general-access change or financial action was attempted.

Before any release, coordinate a serialized idle window, verify a current encrypted backup and test restoration. Keep the prior commercial, host and gateway releases and policy snapshots for rollback. Check five exact image, driver, runtime, SBOM, cache, storage and model contracts and clear the component issues in the model report. Verify a pinned, read-only motion cache with its attribution before any RIFE promotion. Spatial and standalone noise paths can be assessed without that cache. Check the owner and existing paid-beta restrictions through the approved grant workflow. Exercise each exact profile separately under authenticated Studio, including upload denial, private downloads, mixed audio, cancellation, failure, switching, refresh, Stop/Start and permanent teardown. Remove temporary grants, reconcile charges and confirm shares, claims and thermals. Hold failed profiles individually. If a canary fails, close admission, drain and revert only the affected Coresome release and its policy. No new release backup or live rollback drill was performed during this work.


## Qualification cost

Both approved QA accounts were checked against the commercial ledger and reauthenticated after the last workspace closed. The Phase 27 internal round began with a conservative $5 cap. Previous usage was $0.59763456, leaving $4.40236544 under that cap when this work began. The combined QA credit of $13.11883722 was tracked separately. No wallet top-up, new subscription, payment or customer funds were used.

| Trial | Ready seconds | Internal credit USD | Outcome |
| --- | ---: | ---: | --- |
| 1 × 4090 | 87.058 | 0.00846401 | File panel timeout |
| 1 × 4090 | 671.380 | 0.06527305 | Initial 540 s worker timeout. Test harness deadline extended to 1,200 s |
| 4 × 4090 | 295.084 | 0.11475492 | Complete |
| 1 × 4090 | 781.077 | 0.07593808 | Complete render. Lost final browser confirmation. Reauthenticated account and closed ledger confirmed termination |
| 5 × 5080 | 279.498 | 0.10481184 | Complete |
| 1 × 4080 SUPER | 752.292 | 0.04179398 | Complete |
| 1 × 5080 | 796.457 | 0.05973426 | Complete render. Inspection hold on return to mining |

Total Ready time was 3,662.846 seconds summed across concurrent and sequential workspaces. This phase used **$0.47077014** including both failed attempts. Total across both phases is $1.06840470. **$3.93159530** remains under the round cap. The two QA accounts now hold $6.70805059 and $5.94001649, totaling $12.64806708. Neither has a billable reservation or open usage. The 4080 SUPER film alone cost $0.019823 in rental-equivalent render time. Do not equate this with the entire trial or with project generation cost.

## Safety exception and required inspection

**Incomplete mining restoration.** Rig 4, RTX 5080, stable redacted board alias `2f87dc3562e0`, bus alias `00000000:42:00.0` at observation time. The exact device was healthy and mining before its single-card trial. The trial's own two-second samples peaked at 56 °C. The verified result arrived at 17:49:12 UTC. On return to mining, the host recorded **83 °C, 4 °C margin and 319.99 W at 17:49:25 UTC**. The safety controller recorded “Critical sensor or persistent slowdown”, reduced the ceiling from the 320 W baseline to 250 W, and latched inspection. At 17:49:30 UTC it reported 72 °C and requested physical inspection. The card subsequently cooled to 33 °C while idle. The reason is a combined policy condition. The available evidence does not establish a hardware root cause.

The [host record](evidence/phase27-1/inspection.json) includes the anonymized event and the samples leading up to it. History columns are Unix time, core °C, draw W, requested W, and remaining margin °C. The [fleet check](evidence/phase27-1/guards.json) shows the controllers and guard timers active and all enforced power limits at or below their approved caps. The single isolated card remains excluded from rental and mining. Leave it isolated for an on-site cooling, fan, power-connector and airflow inspection. Only a documented operator inspection and the normal supervised return procedure can clear that hold. No thermal latch, power profile or eligibility policy was changed by the QA operator. The initial Rig 3 protective state and transient recovery periods on other boards are distinct from this incident.

The [usage and fleet comparison](evidence/phase27-1/closure.json) tracks all seven launches and the stable miner identities across samples. Rig 2's fifth miner kept its container identity throughout the measured four-4090 trial. Independent QA users ran on separate hosts in this round. Same-host concurrent customer allocation was not repeated. The [runtime sweep](evidence/phase27-1/residency.json) counted no remaining instance containers or probe processes. All four agents reported ONLINE and NORMAL. The [entitlement audit](evidence/phase27-1/entitlements.json) was unchanged. Fleet restoration is a failing gate while the inspection remains open.

| Rig | Boards | Mining | Current miners with new accepted shares | Reallocated boards back with new shares | Isolated |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 4 | 4 | 4 | 1 | 0 |
| 2 | 5 | 5 | 5 | 5 | 0 |
| 3 | 6 | 6 | 6 | 5 | 0 |
| 4 | 5 | 4 | 4 | 0 | 1 |

A fresh share means the accepted count rose after the first sample for that same miner container identity. All 19 active IDs meet that check. The initial Rig 4 status was healthy. The current safety hold is a new post-trial exception. The four-host kernel journal scan found zero matching Xid, lost-GPU or NVIDIA thermal messages since 16:29 UTC. The separate thermal governor recorded the event above. The strict 20-miner check failed and `closeout.py` deliberately returns nonzero after emitting the account and inspection report.

## Review package and reproduction

Use the download commands supplied privately with this report over the existing authorized Rig 2 Tailscale connection. Keep the unzipped files together. Open `Review.html` in a browser and use the selector to compare the original, baseline, motion, spatial, combined and web outputs. Check the SHA-256 manifest before review.

```sh
cd "$HOME/Downloads"
unzip -n coresome-phase271-founder.zip
cd coresome-phase271
shasum -a 256 -c SHA256SUMS
open Review.html
```

The [packager](../scripts/phase27_1/package.py) verifies the approved outputs, copies only named media and review artifacts and checks the completed archive. The private videos and recordings stay out of Git. The repository contains code, documentation and pseudonymous evidence. The review package is not approved marketing material.

## Verification and release identifiers

Source `88445800b646572384b5842b675e980244fe86cc`. [The final suite](evidence/phase27-1/regression.json) passed **760 tests in 322.752 seconds**, including PostgreSQL integration, with no skips. The isolated test database was removed. The focused run passed 25 cases. Commercial and workspace builds, timestamp tests, 62 documentation examples, JavaScript syntax checks, Python error checks and production npm audit passed. The operational fleet check is separate and failed on the inspection hold. No independent security clearance is claimed.

[Real browser evidence](evidence/phase27-1/browser.json) includes a 24 fps MOV with sound, a timed sample and a 90-frame 30 fps download with 71 intermediate frames in each local browser engine. Six modal accessibility scans across Chrome, Firefox and WebKit reported no violations. The Chrome Ridge upload produced 184 UHD60 frames with 168 synthesized frames, 13 source samples and three endpoint holds in 169.833 seconds on CPU. The short timeline test verified refresh, download, replace, undo, redo, original restore and portable re-import. The standard export test produced 187 frames at 1080p24. Production public checks passed two packages, eleven product paths, five accessibility scans and six share pages. The local editor results do not cover the gated production customer interface.

No Phase 27.1 production release ID exists. Observed production remained on commercial `refinement-web-92f1ee3f008c`, gateway `phase254-workspace-fc9403e470b4` and controller `thermal-7654c90f88fe`. No shared-service restart or public publication was performed. Neither a grant nor service activation should be inferred from merging the source.
