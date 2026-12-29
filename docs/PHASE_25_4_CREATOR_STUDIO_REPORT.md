# Creator Studio 25.4 · Continue this shot

Production verification on 29 December 2026 UTC. This report covers the reference and continuation correction. No price, model grant, power policy or commercial access policy changed permanently.

## Diagnosis

The previous workspace had terminated and no verified generation record survived. The original native size, timeline settings, display size and export cannot be reconstructed from “1080p”. The checks below use known source media and the previous production bundle. The account audit found the unified editor enabled. No founder session, customer file or customer workspace was needed.

* The old uploader used an auto-sized controls column next to a shrinking caption. The viewport remained wide when the left panel was narrow. The caption could shrink to one character. The new picker stacks by panel width and keeps the preview, dimensions, image controls and validation messages in separate rows.
* When no conditioned model exactly matched the native size, the old editor selected “Independent scene”. Its submission omitted the reference. Manually forcing a different conditioned canvas could instead trip the queue’s same-canvas rejection. These were two separate failure paths.
* A production 720p MP4 import also exposed a conversion error in the signed runtime. An integral PyAV rate was a rational object. The importer now matches exact allowed values before arithmetic. It continues to reject unsupported rates.

| Reproduction | Before | After |
| --- | --- | --- |
| Narrow panel | [Old upload](evidence/phase25-4/before-uploader.png) | [Responsive upload](evidence/phase25-4/after-uploader.png) · [Mobile viewport](evidence/phase25-4/after-mobile.png) |
| Continue a matching shot | [Old controls](evidence/phase25-4/before-continuation.png) | [Production mountain shot](evidence/phase25-4/after-continuation.png) |
| 1280 × 720 mismatch | [Independent fallback](evidence/phase25-4/before-720p.png) | [Explicit fit](evidence/phase25-4/after-720p.png) · [Trimmed production example](evidence/phase25-4/production-720p.png) |

Before captures replay the verified earlier assets locally. The narrow, mobile and matched 720p comparisons use the isolated browser harness. Production captures use authenticated customer roles. They do not purport to show the lost original project.

## Customer workflow

Select a main video clip and choose **Continue this shot** under the preview or in the inspector. From Media the action uses the whole asset. Click the thumbnail to inspect the exact frame. Choose the visible end, visible start, playhead or an image. The picker supports PNG, JPEG, WebP, drag and drop, saved references, replace and remove. Enter the next action and choose a qualified duration. Confirm **Fit entire frame** only when a conversion is needed. **Generate continuation** uses the existing workspace. Independent creation remains a separate explicit choice.

The editor selects conditioned models by available workspace profiles, preferring identical native and visible sizes, then aspect and frame rate. A model change recomputes qualified durations and resets any conversion consent. It never submits a text-only job as continuation. The queue checks both submission and dispatch, including persisted jobs. A missing image, invalid frame, stale edit or missing model fails closed. A failed extraction can be retried. After insertion the next visible endpoint is prepared only if the form has stayed unchanged. Drafts and other open tools survive completion. No second submission occurs automatically.

The server checks source ownership within the authenticated workspace, clip ID, trim, speed, freeze and timeline cadence. The reference is the selected source frame before titles, compositing and overlays. Main-track insertion shifts later video. Independent audio tracks, titles and overlays retain their times. If placement becomes unsafe during generation, the new take stays in Media. Existing files are never replaced. Matching native endpoints preserve the original PNG. Internal frames come from the decoded clip. Conversion fits a copy into the actual output aperture with padding as needed, without stretching. The project canvas, on-screen preview scale and export size are separate. A plain import has no claimed generation resolution.

## Compatibility evidence

[All decisions](evidence/phase25-4/profile-decisions.csv) come from the real capability and queue code with no inference. Each mismatched pair was rejected without consent and accepted with explicit fitting. A matching canvas may still use a different frame rate. These counts include different durations and presentation aspects on the same underlying canvas.

| Workspace | Same canvas | Fit required | No conditioned model |
| --- | ---: | ---: | ---: |
| Essential · 4080 SUPER | 6 | 30 | 0 |
| Essential · 5080 | 24 | 120 | 0 |
| Essential · 4090 | 13 | 68 | 0 |
| Pro · four 4090 | 10 | 12 | 0 |
| Pro · five 5080 | 8 | 0 | 0 |
| Legacy standalone I2V · five 5080 | 2 | 2 | 0 |
| Legacy standalone T2V · six 5080 | 0 | 0 | 2 |

The Pro switched profiles remain I2V-A14B FP8 at 49 frames and 16 fps, and TI2V 5B at 49 frames and 24 fps. Both use a landscape 832 × 480 model canvas and 832 × 468 media. The four-card Pro text renderer also offers 1280 × 720. An imported 720p clip on the five-card Pro exercises the same conversion. Neither Pro configuration advertises native Full HD or experimental 720p continuation. No new standalone options were added.

## Light over the Ridge

[Timeline](evidence/phase25-4/production-timeline.png) · [Export](evidence/phase25-4/production-export.png) · [Frame comparisons at all five joins](evidence/phase25-4/handoffs.jpg) · [Prompts, timing, revisions, checksums and edit decisions](evidence/phase25-4/mountain-provenance.json)

One signed Pro deployment on Rig 2, four RTX 4090s at $1.40/hour. Playwright drove the customer browser from selection to export. The first shot was generated from text. Each subsequent shot came from the selected preceding timeline clip. No handoff upload, operator render or external editor contributed to the film. The separate technical 720p trials below do not contribute any film media.

| Operation | Measured seconds |
| --- | ---: |
| Wan 2.2 T2V-A14B FP8 | 242.34 |
| Wan 2.2 I2V-A14B FP8 · five continuations | 243.46, 240.23, 232.24, 235.38, 235.15 |
| Original instrumental · ACE-Step 1.5 Turbo | 29.04 |
| Mountain wind · local Qwen3-directed procedural synthesis | 9.02 |
| Final editor export | 43.12 |

All six generations used 49 frames at 16 fps. The first I2V job reached prompt and reference encoding about 27 seconds after browser observation began. This includes preparation and polling latency. A separate exact unload-only timer was unavailable. The six generation jobs took 1,428.803 seconds in total. The READY ledger includes editing, review, recovery and re-export across two intervals of the same deployment, totaling 2,554.537 seconds and $0.99343108 internal credit. The storage entries were zero.

All five prepared PNG hashes match their preceding native final frames. Native model input was 832 × 480, with an 832 × 468 delivered picture. The shot boundaries show the same central peak, sunrise and horizon. Mean absolute brightness changes across joins ranged from 1.72 to 3.50 on the 0–255 scale. Some speed, fine detail and exposure drift remains. No aircraft was apparent in the reviewed frames. One frame and a motion prompt guide the model. They cannot encode a measured camera trajectory or guarantee uniform motion. The worker does not provide a qualified multi-frame or overlapping video input. Only exact duplicate boundary frames qualify for non-destructive suppression. No artificial loops or unrelated shots were used.

The first review found an early fade on the split opening clip. After Stop/Start, the original export was checked byte for byte, the fade was corrected using the editor and the ending was trimmed. The revised 292-tick timeline has seven video pieces and independent music and wind stems, with gains 0.65 and 0.30 and individual fades. The final scaled 1920 × 1080 H.264 export contains 438 frames at 24 fps over 18.25 seconds. The cadence is converted from 16 fps. Stereo AAC at 48 kHz ends 11.33 ms after decoded video, with sample peak 0.601 and RMS 0.067. No identical adjacent frames, interior black frames or trailing black frames were detected. Audio validation covered levels, channel data and synchronization. A subjective listening review remains outstanding.

The signed project contains 21 files, nine timeline items, both audio recipes and the final MP4. It remains bound to its issuing QA account. A separate source package contains ordinary media, all five actual conditioning images and the edit decisions. The screen recording is in parts, including the first cut, the dashboard Stop and Resume, correction and final export. Dashboard captures mask account and connection areas. Sign-in, operator checks and failed connections are omitted.

## Second Pro configuration

On five RTX 5080s, the production browser imported a known 49-frame 1280 × 720 clip and trimmed it to 44 frames. The decoded 44th frame matched the selected image exactly and differed from the file endpoint. The prepared PNG matched the expected aspect-preserving fit pixel for pixel. I2V took 294.93 seconds and the next conditioned TI2V shot took 38.10 seconds within that rental. Music, environmental sound, preview, export, signed project, Stop/Start and restored media were exercised. The 1080p24 test export decoded to 189 frames and 7.875 seconds with 18.33 ms audio end difference. The first deployment used an earlier build that recorded the imported media size as native. The final build explicitly labels it as imported and leaves unverified native metadata empty. Both Pro hardware tests checked this correction.

[Production upload](evidence/phase25-4/production-upload.png) · [Enlarged frame](evidence/phase25-4/production-preview.png) · [Conversion measurements](evidence/phase25-4/trimmed-reference.json)

## Native 720p investigation

Two separate short-lived Pro QA workspaces ran the signed image’s installed I2V worker against the same final lighthouse frame and seed 325410. The customer permission boundary and exact allocation applied. These isolated engineering probes used the authorized workspace shell to test a size outside the editor catalog. The film used only the normal production browser workflow. Each successful trial decoded 49 native frames at 1280 × 720, 16 fps, without upscaling or frame interpolation.

| Pro configuration | Load | Sampling | Total probe | Peak sampled VRAM per board, MiB | Max sampled core | READY cost, USD |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| 4 × 4090 | 9.790 s | 806.829 s | 837.195 s | 23895, 23885, 11177, 7984 | 72°C | 0.35377926 |
| 5 × 5080 | 9.992 s | 995.615 s | 1036.006 s | 15827, 15827, 15443, 15617, 15455 | 80°C | 0.41315255 |

[Worker measurements, CUDA placement and reservations](evidence/phase25-4/i2v-720p.json) · [4090 samples](evidence/phase25-4/i2v-720p-4090.png) · [5080 samples](evidence/phase25-4/i2v-720p-5080.png)

The 4090 worker distributed the two denoisers, text encoder and decoder across four devices. The 5080 worker split each denoiser across two boards and shared the fifth between text encoding and decoding. The 5080 reached a sampled 80°C during decode. Adaptive protection remained in charge. The images preserve the lighthouse and adjacent boat but water detail softens quickly and motion is limited. Each machine has only one complete sample. The slow turnaround, limited VRAM margin and insufficient motion and reliability evidence rule out a commercial expansion. The signed worker fixes I2V length at 49 frames. Extending it would require a separately qualified worker. No longer or Full HD option was enabled.

An earlier five-card trial lost its browser session during a period of 503 responses. It terminated without a decoded result. The retry kept one dashboard active only through launch and retried transient status reads, never launch mutations. This incident and the earlier PyAV import failure are included in the cost evidence. Neither is counted as a successful generation. The 503 root cause was not conclusively established.

## Regression and release

* The complete backend suite, including PostgreSQL, passed 724 tests with no skips in 298.596 seconds. Nine focused cases cover conversion consent, missing conditioning, metadata, native endpoint preservation, trim math, invalid requests, isolated decoding, occupied placement and the profile matrix.
* The commercial and workspace frontend builds, TypeScript, date/time checks and documentation validation passed. Documentation validation covered 41 articles and 62 code examples. The legacy duration, timeline and director browser regressions passed.
* [Chrome 158, Firefox 141 and WebKit 26 results](evidence/phase25-4/browser-results.json) cover 1440 × 1000, 1280 × 800, 820 × 1040 and 390 × 844 viewports, narrow and wide resize limits, light and dark themes, keyboard focus, reduced motion and unnamed controls. Each engine exported the 187-frame local regression composition. The post-completion draft tests replayed an existing asset in the isolated HTTP fixture and issued no inference. Production browser work used Chrome. Mobile and tablet results are emulation. WebKit is engine coverage, separate from physical Safari testing.
* The first client release enabled the customer film run. The signed-runtime import correction preceded the successful 5080 conversion. The final host check revalidates persisted conditioning at dispatch and distinguishes raw imports from signed endpoints. The final client revision adds automatic frame preparation without submitting another job. The complete film was created before that last convenience change.
* The three Studio hosts were updated serially while idle, preserving independent miners and their effective power limits. Initial comparisons that saw autonomous power changes triggered rollback and fresh review. The protection was left intact. Rig 4 has no applicable video profile and was left at its existing version. No scheduler, container image, commercial rate, power profile or database schema changed. Old deployments retain their runtime. An older workspace without frame tools reports that a scheduled update is needed. Save an authorized archive before any lifecycle change and never terminate to upgrade.
* [Final client receipt](evidence/phase25-4/editor-release.json) · [Guides](evidence/phase25-4/guides-release.json) · [Rig 1](evidence/phase25-4/rig1-guard.json) · [Rig 2](evidence/phase25-4/rig2-guard.json) · [Rig 3](evidence/phase25-4/rig3-guard.json). The offsite encrypted backup passed restore and replica checks at 11:33:55 UTC. The gateway switch requires an idle window, exact predecessor checksums, protected service continuity and private authentication. The previous gateway release is retained for rollback. Host rollback uses the recorded prior archive under the same scheduler fence. No independent security approval or unrestricted launch is implied.

## Final signed transfer and access closure

On the last deployed client, a separate transfer-only rental on five RTX 5080s inspected and imported the four-4090 project on the issuing QA account. Re-export matched all 21 media entries, the nine edit items, two audio recipes, delivery settings and final MP4 digest. A rename persisted. The first split selected frame 18 of 49 and the correct I2V model without conversion. An archive issued to the other QA account returned HTTP 400 before confirmation. The first transfer check had already verified the full round trip when a browser assertion matched an ambiguous label. The repeat used the visible model combobox and completed every check. Neither transfer trial generated media.

[Transfer receipt](evidence/phase25-4/transfer.json) · [Restored selection](evidence/phase25-4/restored-clip.png) · [Frame 18](evidence/phase25-4/restored-preview.png) · [Narrow replacement picker](evidence/phase25-4/restored-uploader.png)

Only the two existing approved QA accounts received temporary editor and transfer grants. A 90-minute expiry was armed before granting access. At 11:42:31 UTC, both original policy files had been restored byte for byte and verified. Both QA customers then had zero active instances and zero open usage. Eight test deployments and ten READY intervals consumed **$2.38125508** of existing internal credit, including failed attempts. Both ending balances reconcile exactly. There was no top-up, external payment or change to a customer’s terms.

| Test | READY seconds | Existing credit, USD |
| --- | ---: | ---: |
| Mountain film and revised export | 2554.537 | 0.99343108 |
| First import attempt | 368.629 | 0.13823590 |
| Trimmed 720p conversion and TI2V | 551.865 | 0.20694919 |
| Interrupted native 5080 trial | 588.828 | 0.22081041 |
| Completed native 5080 trial | 1101.740 | 0.41315255 |
| Completed native 4090 trial | 909.718 | 0.35377926 |
| Transfer and ambiguous locator | 76.276 | 0.02860365 |
| Completed transfer and frame check | 70.115 | 0.02629304 |

The closing snapshot showed all four hosts online, 20 independent mining containers, progress on every board, 56 accepted shares across the preceding five minutes, zero outstanding claims and no kernel Xid entries since 09:40 UTC. One unclaimed Rig 2 board was still verifying sustained thermal recovery at 11:42:40 UTC with 5°C reported headroom. It continued mining. Four other 4090s were eligible at that snapshot. The scheduler and safety guard made those decisions independently. No thermal overrides were applied. Public site, video application, project guide and both protected sites returned 200. Unauthenticated private access still returned 401.

Each of the ten READY intervals had one continuous unallocated miner session on its host. The longest observed gap in progress was under 12 seconds. The film’s two intervals each recorded nine accepted shares on the respective spare GPU. These are bounded journal observations. An individual short interval can have no accepted share despite ongoing progress. Per-card peaks are sampled, and memory and workspace readings are reported only where captured. The five-card conversion memory sampler started after launch. No sampled figure is presented as an absolute reservation requirement.

[Usage ledger](evidence/phase25-4/qa-usage.json) · [Runtime samples](evidence/phase25-4/runtime-observations.json) · [Unallocated miner checks](evidence/phase25-4/sibling-miner-sessions.json) · [Fleet snapshot](evidence/phase25-4/fleet-end.csv) · [Health and revocation](evidence/phase25-4/closeout.json)
