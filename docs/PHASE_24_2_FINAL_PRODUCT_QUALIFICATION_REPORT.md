# Phase 24.2 final product qualification report

28 December 2026 · Founding Beta · Production baseline `4c9d15fb2756e9ce3f82fee37c92960a821a046a`

## 1. Executive summary

The Continuous shot selector displays every supported duration for the selected native canvas. Wan 2.2 T2V-A14B FP8 now offers 81 frames at 832×480 on four RTX 4090s and on five or six RTX 5080s. Production Studio generated the 81- and 121-frame versions. A 720p landscape still supports only 49 frames. The [full matrix](CURRENT_MODEL_CAPABILITIES.md) covers 31 public model entries, 75 hardware choices and six entries awaiting a deployable profile.

Internal production qualification used the normal scheduler, pinned image and SSH host key, a dedicated qualification identity and the managed Studio application. An authenticated customer must also pass through the commercial account, signed quote, ownership and browser gateway checks. Those checks remain open. No unrestricted launch, new public inference endpoint or portability rollout was authorized by these results.

## 2. Remaining work from Phase 24.1

The [previous product review](PHASE_24_1_NEXT_LEVEL_PRODUCT_EXPERIENCE_REPORT.md), [creator measurements](PHASE_24_1_CREATOR_QUALIFICATION.md), [handoff](PHASE_24_HANDOFF.md) and [commercial evidence index](PRODUCT_QUALIFICATION.md) describe the baseline. This pass concentrated on the live selector report, real video, physical duration and resolution limits, continuation, archive reliability, the test image, the demonstration and customer acceptance. Earlier physical measurements are explicitly identified below.

## 3. Requirement status

Implemented means present in source. Internally qualified identifies a measured scope. Activated identifies the installed audience. Authenticated production acceptance requires a signed-in test customer. External audit requires an independent reviewer.

| Workstream | Evidence and current boundary |
|---|---|
| Marketplace | Genuine silent 6.375-second T2V clip, poster, three attributed video samples, static image card and accessible controls. A model without matching footage stays static. |
| Native generation | New 81-frame standard landscape on four 4090s and five or six 5080s. Longer native 720p and native Full HD remain disabled. |
| Continuous shot | Installed selector and managed generation exercised. The founder's signed-in tab was unavailable. |
| Extension | Single final-frame conditioning, sequential assembly, cancellation and regeneration tested on TI2V. The 5, 10 and 15 second targets passed on TI2V. I2V retains single continuations. |
| Portability | Hardened implementation and isolated tests. Production import and export remain disabled. |
| Planning | Long coastline plans retain forward travel and lighting constraints. The local CPU planning option remains included. No external service or separate rental. |
| Progress | Job stages and completed outputs measured in the runtime. Reconnection, duplicate requests and recovery exercised in isolated tests. End-to-end signed-in recovery remains open. |
| Model performance | Actual READY cost and stage timings recorded. No ranking or pricing changes from unmatched jobs. |
| Audio and exports | All five voice files verified. New single-GPU speech and extension checks, plus CPU export comparisons. Earlier five-profile evidence remains separate. |
| API, Training, Playground | Internal tests and documentation. Two-account production acceptance pending. API activation unchanged. |
| Supply chain | Both isolated browser HIGH findings remediated. No external audit or commercial image substitution. |
| Operations and release | Idle-only allocation, restoration and usage evidence below. No owner session, unrelated media, fabricated payment or customer funds used. |
| Responsive review | Production builds with local account fixtures, public smoke tests and screenshots. Physical devices and assisted reading remain open. |

## 4. Native durations and the selector incident

The original browser computed a maximum for the hint and showed a separate select defaulting to 49. The reviewed baseline manifest already listed 49 and 121 at 832×480. The original dropdown offered both in an isolated reproduction. The precise state of the reported tab could not be reproduced. A higher maximum alone was never evidence that a specific queued job requested the longer take.

Open **Creator Studio → Continuous shot → 16:9 Landscape**. The duration choices show seconds and frame counts simultaneously. The summary reports the selected length, native dimensions and rate. Switching to **16:9 HD** discards incompatible selections. Simple mode retains its dropdown. Both use the same validated native-size row. Unsupported dimensions fail closed. The custom input allows exact qualified 720-pixel height even though it falls between the generic 32-pixel increments.

| Exact T2V-A14B profile | Native canvas → delivery | Frames at 16 fps | Duration in seconds |
|---|---|---|---|
| 4 × 4090 | 832×480 → 832×468 | 49, 81, 121 | 3.0625, 5.0625, 7.5625 |
| 4 × 4090 | 1280×720 | 49 | 3.0625 |
| 4 × 4090 | 480×832 → 468×832 | 81 | 5.0625 |
| 4 × 4090 | 384×672 → 378×672 | 161, 193 | 10.0625, 12.0625 |
| 4 × 4090 | 288×512 | 241, 321 | 15.0625, 20.0625 |
| 5 × 5080 | 832×480 → 832×468 | 49, 81 | 3.0625, 5.0625 |
| 6 × 5080 | 832×480 → 832×468 | 49, 81 | 3.0625, 5.0625 |
| 5 × 4090 | No qualified deployment contract | — | — |

The [installed runtime result](evidence/phase24-2/t2v-4090-81-managed.json) records the manifest, accepted and cancelled jobs for all nine exact pairs, rejection of 121 at HD, and a completed 81-frame job. The [121-frame generation](evidence/phase24-2/t2v-4090-121.json) completed independently. Paused-queue validation does not repeat the prior vertical or HD physical runs. The [browser test](evidence/phase24-2/duration-browser-81.json) exercised touch and keyboard at 390 and 1440 pixels across five scopes. It read back deployed assets and used the live four-card manifest, with intercepted submissions. The production queue was tested separately. The [attended check](../web/e2e/phase24-2-signed-studio.mjs) remains available for an authorized customer session.

On five RTX 5080s, a private worker run and a separately provisioned managed application produced identical MP4 files. For the second run, the canary used the host's read-only application configuration, verified installed helper hashes, an isolated job directory and a private loopback port. The service accepted and cancelled both landscape choices, rejected 121 frames on standard landscape and HD, and generated the 81-frame project. The [browser replay](evidence/phase24-2/duration-browser-5080.json) used its metadata with the deployed controls. The 832×468 delivery dimensions produced no native choices. Tests also covered every supported custom input, including 1280×720 on four 4090s.

On six RTX 5080s, the [managed physical run](evidence/phase24-2/t2v-6x5080-81-managed.json) executed the same project with a separate decoder GPU. It also accepted both standard durations, denied both 121-frame attempts and matched the five-card MP4 byte for byte. The [final UI replay](evidence/phase24-2/duration-browser-final.json) checked the six-card contract with the deployed assets. None of these 5080 tests changes the I2V model.

Reload Studio to get the browser change. The running instance's own manifest governs available lengths. A workspace created before the agent update can retain the earlier runtime. Save first and review capacity and storage terms before choosing Stop and Start. Nothing here automatically creates or restarts an instance.

## 5. Resolution and memory

The [Wan architecture](https://github.com/Wan-Video/Wan2.2/blob/main/wan/configs/wan_t2v_A14B.py) uses temporal stride four, spatial stride eight and a 1×2×2 patch. For this worker the token count is `((frames - 1) / 4 + 1) × width / 16 × height / 16`. 1080 is off the spatial grid. Full HD needs 1088 and a four-pixel crop on each opposing edge. The private worker checks the full native last-frame dimensions before accepting a cropped delivery.

At 832×480, 81, 121 and 161 frames require 32,760, 48,360 and 63,960 tokens. At 720p, 49 and 81 require 46,800 and 75,600. At 1920×1088, 9 and 49 require 24,480 and 106,080. These counts describe workload size. They do not predict a memory peak. Earlier native 720p reached 23,843 MiB on one 4090. The current 121-frame run reached 22,867 MiB. There was insufficient measured headroom to justify longer landscape trials on that layout. Longer portrait runs trade spatial detail for time.

Four 4090s hold the FP8 high-noise and low-noise networks, text encoder and VAE on separate cards. The 5080 layout stages weights on CPU during load and splits each network over two devices. The fifth GPU handles text and shares decode on the five-card layout. Six cards give the VAE its own device. The worker verifies placement at load, after text encoding, both denoising stages and decode. Decoded pixels return to CPU for encoding. No new tensor or sequence parallel runtime, attention package, or driver was installed. TI2V uses the existing ComfyUI memory manager. Its sampled VRAM does not establish full-time GPU residency.

In a [private four-4090 trial](evidence/phase24-2/t2v-4090-fhd-probe.json), the full **1920×1088** worker output produced exactly nine decoded 1920×1080 frames at 16 fps with no resampling. The first sky frames showed pronounced block patterns that largely settled by frame four. The reef retained fine texture. At 291.918 seconds for 0.5625 seconds of motion and 23,717 MiB on the decoder, the trial provides no basis for larger production shots. The six-5080 vertical 1088×1920 trial closed after 402.406 READY seconds before the runner retained an artifact. Its result is inconclusive. The 4090 decoder alone peaked at 16,908,631,040 allocated bytes in the equivalent landscape case. No further vertical attempt on a 16 GiB decoder was justified without a separate memory qualification. Neither experimental canvas is in the public runtime manifest.

The [export comparison](evidence/phase24-2/exports.json) reuses the earlier 49-frame 1280×720 native result. CPU re-encoding took 6.669 s at 1920×1080 and 14.867 s at 3840×2160. All decoded at 16 fps with the same 49 frames. Mean absolute luma errors against a common downsample were 1.216 and 1.414. Upscaling preserves the original composition and motion without adding captured detail. No new GPU rental was involved. Native 720p with explicitly upscaled delivery remains the qualified high-resolution landscape option.

## 6. Continuous shot and extension

A native take uses one generation. A montage joins independent shots. A conditioned extension generates new motion from the previous native final frame. A loop repeats existing material. Slow motion and interpolated frames change playback without extending the generated action. The released renderer accepts one conditioning image, with no multi-frame motion prefix or guarantee of velocity continuity. Text-only A14B has no reference input. The customer chooses a compatible deployment separately.

On one 4090, [TI2V](evidence/phase24-2/ti2v-4090-continuation.json) consumed the final 832×480 PNG from the 121-frame take. A queued extension and its assembly were cancelled. Two successive extensions and a replacement for the second extension completed. All three native handoffs matched pixel for pixel. Replaying a request returned its original IDs. Both the original and the earlier assembly remained available. The final three-clip assembly decoded as 147 frames at 24 fps, 6.125 seconds, with join luma differences of 1.844 and 1.798 on an 8-bit scale. The same shoreline remained in view. Lighting and horizon were stable, with some softening in the palms. [Matched textured regions](evidence/phase24-2/continuation-motion.json) moved by roughly one to four pixels per quarter-second at 320×180, with a faster sideways drift in the middle clip. The two boundary steps had zero median displacement. A single input frame did not lock apparent velocity. This measures continuity for this example only.

The [I2V result](evidence/phase24-2/i2v-5080-continuation.json) on five 5080s started from the 49-frame T2V sample. The next clip used the exact native final image. Both 20-step jobs completed in about 291.5 seconds each. Studio assembled 98 frames at 16 fps into 6.125 seconds of upscaled 1080p with synchronized AAC. The coastline, warm light and forward direction persisted. The boundary was the largest adjacent luma change at 3.431 levels. No hard cut appeared in the inspected frames. The test used the Studio project workflow. The separate extension action was exercised on TI2V.

The [additional duration test](evidence/phase24-2/ti2v-targets.json) exercised a private copy of the TI2V service with an isolated job database, the real ComfyUI backend and exactly one RTX 4090. Each target started with the same 49-frame source. Fourteen generated clips used the exact native pixels of their immediate predecessors. The three assemblies decoded at 24 fps with 147, 292 and 390 frames. The added durations were 4.0833, 10.125 and 14.2083 seconds. A queued five-clip extension and its assembly were cancelled. A replacement removed the whole seven-clip tail in its plan and was cancelled before generation. The original stayed unchanged. Earlier single-clip regeneration completed separately. The run lasted 397.351 READY seconds, equivalent to USD 0.038631. The driver peak was 23,388 MiB and 66 °C.

The horizon and beach position remained consistent across the three reviewed sequences. The longer runs showed softer foliage, a darker tree line and changes in apparent speed. The output is useful for further editing. The [Rig 2 release](evidence/phase24-2/agent-targets-release.json) installs the measured extension methods for new TI2V workspaces. It leaves the single-clip I2V runtime on Rig 3 unchanged.

The server plans 5, 10 or 15 additional seconds using the nearest whole number of qualified clips. Actual duration is disclosed, with a possible one-frame trim at a matching boundary. It rejects overlong timelines and edited sequences that cannot be safely appended. Production servers offering single extensions continue to expose just that action. No unqualified duration is added to a native selector.

## 7. Portable projects

[Implementation and boundaries](PRODUCT_QUALIFICATION.md#portability-boundaries) and [tests](../tests/test_phase241_portability.py) cover account receipts, checksums, media validation, size and free-space limits, safe paths, failed publication, retry and duplicate imports. The store uses uncompressed records and opaque file names. A committed archive is linked atomically. Invalid partial archives fail without publishing a project. Settings, scene prompts, references, clips, timeline, audio, captions, seeds and provenance remain local to the encrypted workspace. Incompatible scene lengths are rejected. No centralized store or additional rental is created.

The demonstration transfers three authorized reference frames. That does not validate project archives. Production activation still requires the signed-in, same-owner cross-instance workflow and a second-account denial, including interrupted transfer and storage checks on physical destinations.

## 8. Inference API

The [client evidence](evidence/phase24-2/clients.json) covers curl streaming, a Python SDK stream and a JavaScript SDK completion through the gateway with an isolated upstream. The [API guide](INSTANCE_INFERENCE_API.md) includes key handling, examples, errors, lifecycle and charges. The production flag remains unchanged. Key creation, presentation, hashing, storage and revocation, per-request ownership, direct cross-instance denial, concurrent and long-context requests, cancellation, limits, session expiration, restart, stopped and terminated behavior and billing require two verified accounts on production TLS. No customer API key was issued during this work.

## 9. Training, Playground, Studio and account acceptance

The [handoff](PHASE_24_2_ACCEPTANCE_HANDOFF.md) separates authenticated requirements from test fixtures. Training still needs upload through adapter download, metrics, stop and resume, checkpoint and evaluation with comparison to the base model for each qualified LoRA and QLoRA scope. Playground still needs signed-in history, selection, streamed responses, cancellation, context limits, recovery, isolation and lifecycle checks. Existing scopes are unchanged.

All [five hosted voice files](evidence/phase24-2/voices.json) were checked. The TI2V run generated real preview and narration WAV files for each voice and regenerated a narration as a new asset. See [earlier five-configuration qualification](PHASE_22_3_CREATOR_STUDIO_PARITY.md) for prior physical coverage. No voice rights or source files changed. New signed-in tests of language choice, SRT and VTT, audio editing, fades, mixing, interpolation and downloads remain in the checklist. A silent project needs neither narration nor subtitles.

## 10. Supply chain

The previous two HIGH results were the plugin and library packages from the same GStreamer source. Untrusted media could reach affected parsing code. The [test-only build](../scripts/phase24_2/Browser.Dockerfile) moves both packages from 1.24.2-1ubuntu4 to 1.28.2-1ubuntu1.3. See the [security handoff](PHASE_24_2_ACCEPTANCE_HANDOFF.md#security-review-scope) for vendor notices, isolation and external review scope. An earlier alternative image with unresolved findings was rejected. The [fresh scan](evidence/phase24-2/security.json) identifies the image, database, SPDX digest and zero HIGH or CRITICAL findings on the final browser and PostgreSQL test images. No finding was suppressed. The separately mounted host Chrome is outside that result. Production registry images, signatures and SBOMs were unchanged.

## 11. Browser, accessibility and reliability

The [browser results](evidence/phase24-2/browser.json) cover 112 general, 64 Studio and eight preview captures across 390, 768, 1280 and 1440 pixels in light and dark. Reviewed pages include Apps, hardware, quote review, instances, Studio, queue, extension, library, audio, export, Training, Playground, Files and API Access. No overflow or page error was reported in these sets. Keyboard, touch emulation and automated accessibility checks supplement the [Chromium and WebKit workflows](evidence/phase24-2/creator-browser.json). Phone hardware, VoiceOver, TalkBack and desktop screen-reader use require an operator.

Ten- and thirty-scene plans retained timeline scroll position with zero outer vertical displacement. Thirty is the current scene limit. Tests exercised creative constraints and distinct camera descriptions. Real generation recorded state changes, measured steps where exposed, elapsed job time and cancellation. The UI uses indeterminate feedback where the service has no total. Local recovery checks do not prove every long-running operation through real SSE disconnects, panel changes or a lost browser session. Signed-in image generation, provisioning, training, portability and export recovery remain open.

The [final regression](evidence/phase24-2/final-regression.json) passed all 621 tests in 280.211 seconds with isolated PostgreSQL 17.12. Another 37 focused checks passed. The final selector replay covered 24 custom-canvas cases and 44 intercepted submissions. The live documentation browser displayed the updated duration guide, extension results and compute benchmarks. The least-privilege application-role check also passed. TypeScript, both production builds, the review and date tests, documentation validation, design token checks, dependency audit and 11 additional local browser suites passed. A prior test asserting rejection of 81 frames on standard landscape was corrected to reject 161 there and 81 and 121 at 720p. The focused tests include incremental capture, motion matching, missing results, duplicate accounting, budget limits and isolated application startup settings.

## 12. Physical results and measurement limits

All T2V samples below used seed 614275, the same prompt and exclusions, FP8, 20 Euler steps, simple schedule and guidance 3.5. Job seconds are the Studio worker interval. READY includes idle, preparation inside the running application, checks and output transfer. Provisioning before READY is excluded. Prices are the complete configuration's hourly rate, USD 1.40 on four 4090s, USD 1.35 on five 5080s and USD 1.62 on six 5080s.

| Evidence | Native frames and size | Job s | READY s | READY USD | Sampled peak MiB per device | Peak cgroup bytes |
|---|---|---:|---:|---:|---|---:|
| [T2V 5 × 5080](evidence/phase24-2/t2v-5080-49.json) | 49 · 832×480 | 289.566 | 302.736 | 0.113526 | 11599 / 11119 / 11619 / 11119 / 11671 | 2,969,473,024 |
| [Five-5080 worker](evidence/phase24-2/t2v-5080-81-candidate.json) | 81 · 832×480 | 580.781 | 596.801 | 0.223800 | 13991 / 13323 / 13991 / 13323 / 11627 | 3,234,291,712 |
| [Five-5080 Studio](evidence/phase24-2/t2v-5080-81-managed.json) | 81 · 832×480 | 580.948 | 605.037 | 0.226889 | 13991 / 13323 / 13991 / 13323 / 11627 | 3,249,750,016 |
| [Six-5080 Studio](evidence/phase24-2/t2v-6x5080-81-managed.json) | 81 · 832×480 | 581.883 | 602.923 | 0.271315 | 13991 / 13323 / 13991 / 13323 / 7697 / 5101 | 3,349,524,480 |
| [T2V 4 × 4090](evidence/phase24-2/t2v-4090-121.json) | 121 · 832×480 | 814.510 | 836.415 | 0.325272 | 22627 / 22867 / 7965 / 6499 | 3,087,388,672 |
| [81 candidate](evidence/phase24-2/t2v-4090-81-candidate.json) | 81 · 832×480 | 444.116 | 465.872 | 0.181172 | 21135 / 21135 / 7965 / 5369 | 3,133,853,696 |
| [81 installed](evidence/phase24-2/t2v-4090-81-managed.json) | 81 · 832×480 | 443.033 | 462.424 | 0.179831 | 21135 / 21135 / 7965 / 5369 | 2,884,349,952 |
| [Landscape feasibility only](evidence/phase24-2/t2v-4090-fhd-probe.json) | 9 · 1920×1088 | 291.918 | 315.420 | 0.122663 | 19563 / 19563 / 7965 / 23717 | 3,158,188,032 |
| [TI2V 1 × 4090](evidence/phase24-2/ti2v-4090-continuation.json) | 4 × 49 · 832×480, one replaced | 106.894 generation | 179.030 | 0.017406 | 23452 | 15,840,985,088 |

The [I2V sample](evidence/phase24-2/i2v-5080-continuation.json) used 613.653 READY seconds, USD 0.230120 and 3,068,096,512 peak cgroup bytes. Device peaks were 11,639 / 11,119 / 11,637 / 11,119 / 11,535 MiB. All five GPUs kept the expected parts of the model resident at the instrumented checkpoints. The single-4090 TI2V extension run sampled real diffusion step changes. CPU cache and generic ComfyUI offloading on that profile were not independently traced.

At 81 frames and 20 steps the five-5080 run was 137.915 seconds slower than the four-4090 run. It cost USD 0.047058 more in READY time despite the lower hourly rate. The five-card peak on each leading denoiser rose by about 2,380 MiB from 49 to 81 frames. That increase is comparable to the remaining space on those cards. A jump to 121 frames was unjustified with the same split. The sixth card moved decode off the text GPU while leaving the first four device peaks unchanged. The matched sample is too narrow for a general ranking change.

On four RTX 4090s the 81-frame candidate and installed MP4 hashes matched. The installed model took 9.387 seconds to load and 416.354 seconds to denoise. At 121 frames those stages took 9.570 and 783.276 seconds. An optimization that removes all loading time would recover only about two percent of the 81-frame job. The dominant cost here is inference. These are individual samples, with different durations and GPU layouts. They do not establish a general hardware ranking.

The 121-frame clip showed a brief starting exposure change. The marketplace uses frames 17 through 118 inclusive with the original 16 fps cadence and no soundtrack. It restarts at the end. The [preview manifest](evidence/phase24-2/preview.json) identifies the source, exact trim, MP4 and poster. No private customer files were used.

An initial landscape provisioning attempt failed safely before READY when the isolated PostgreSQL test container completed. Docker events identified that container as the test database. Mining returned, the check remained enabled, and an isolated provisioning retry succeeded. The vertical attempt and the initial long I2V attempt both closed without retrievable artifacts. Their full READY time is included in the budget. Neither is counted as a passed generation.

### First Light — Created with Coresome

The [provenance and decode results](evidence/phase24-2/first-light.json) accompany the separate owner MP4. The project used the managed Studio application on production GPUs through pinned SSH under the internal qualification identity. No customer session or unrelated customer media was used. Dashboard acceptance and publication to LinkedIn did not occur.

Three native T2V-A14B final images came from the reviewed 49-frame five-5080 take and the 81- and 121-frame four-4090 takes. The final project used Wan 2.2 TI2V 5B on a single RTX 4090, ten 49-frame passes at 16 sampling steps and the original 24 fps. Each group starts with one of those images. The remaining seven inputs matched the previous native final frame pixel for pixel. Studio cropped the 832×480 frames to 832×468, upscaled to 1920×1080 and assembled 490 generated frames lasting 20.4167 seconds. No slow motion, loop or interpolation was used. The original procedural surf fades in and out. The 48 kHz AAC and video durations matched. There is no narration, music or subtitle track.

Two earlier full edits were rejected because colored marks and then letter-like details appeared. The selected version reproduces the first seven approved clips exactly and uses a previously checked three-clip close. Review covered the opening, all three camera angles, scene boundaries, the previously affected edge and the ending. Warm light, shoreline and horizon remained coherent. The two intentional cuts at frames 196 and 343 have mean luma changes of 35.898 and 27.623. The seven conditioned boundaries measured 1.499 to 1.840. Slight motion variation and softer palm detail remain visible. No aircraft, text or watermark was visible in the reviewed frames.

The final ten generations took 258.889 seconds. Studio assembly took 64.203 seconds. The rental was READY for 375.389 seconds, equivalent to USD 0.036496. With all three source runs, generation took 1,805.998 seconds and READY time was 1,976.963 seconds, equivalent to USD 0.655126. Including conditioning trials, unavailable output and rejected edits, the demonstration accounted for 5,605.248 READY seconds or USD 1.769029. These are nested totals. The ledger counts each interval once. Actual charge was zero.

## 13. Budget and production recovery

The [reconciled scheduler ledger](evidence/phase24-2/budget.json) contains 16 closed READY intervals for the isolated qualification identity. They total **8,991.058039 instance-seconds** across both hosts. At the accepted whole-configuration rates, the equivalent cost was **USD 3.014583**. The remaining allowance is **USD 21.985417** of USD 25.00. The total includes the two unretained renders. One further attempt failed before READY and incurred no usage. No customer charge, payment or funding adjustment occurred. Rates and historical commercial terms were left unchanged.

[Decode and memory measurements](evidence/phase24-2/quality.json) cover every retained run. Sampled host memory in use reached 11.025 GiB during the four-4090 121-frame test, 10.557 GiB for its managed 81-frame run, 9.858 GiB on five 5080s, 9.389 GiB on six 5080s and 10.999 GiB during the extension test. These are whole-host samples, including unrelated system use, measured as total memory minus available memory. The initial 49-frame sample lacks a host trace. Per-container peak memory was measured separately and includes charged cache.

The [starting snapshot](evidence/phase24-2/before.json) showed one existing four-card customer allocation. It was left alone. Qualification waited for the relevant host to become idle. The [final snapshot](evidence/phase24-2/after.json) recorded four online hosts, 20 individual mining containers with accepted shares, zero active instances, zero claims or orphans, no unreleased test storage, no open or duplicated test intervals and no new NVIDIA Xid errors. Host storage remained above the mandatory reserve. Peak current temperatures by host were 78, 74, 81 and 75 °C. Rig 3 had also measured 81 °C before the tests. Per-UUID power limits were unchanged. The two unused hosts retained their miner identities. The measured four-4090 jobs verified one uninterrupted fifth miner. The five-5080 jobs verified the unallocated sixth miner.

## 14. Production releases

| Component | Current release | Prior release |
|---|---|---|
| Web | `phase242-web-7838a1721062` | `phase242-web-afac0ebb43a8` |
| Workspace | `phase242-workspace-afac0ebb43a8` | `phase242-workspace-d3eb880118ba` |
| Rig 2 agent | `0.4.46-creator-extension-targets` | `0.4.44-creator-ada-81` |
| Rig 3 agent | `0.4.45-creator-blackwell-81` | `0.4.42-creator-unified-blackwell` |

The [selector hotfix](evidence/phase24-2/hotfix-release.json), [four-card manifest](evidence/phase24-2/agent81-release.json), [marketplace and workspace release](evidence/phase24-2/release.json), [TI2V queue](evidence/phase24-2/agent-targets-release.json), [five- and six-card manifest](evidence/phase24-2/agent-blackwell-release.json) and [documentation release](evidence/phase24-2/guide-release.json) record the individual changes. The host updater fenced each idle target, verified its installed baseline and reviewed archive digest, then checked the heartbeat, mounted files, miners and power settings. The most recent encrypted backup passed restore and second-replica verification at 11:16:36 UTC. The [first rollback check](evidence/phase24-2/rollback.json) and [final rollback check](evidence/phase24-2/rollback-final.json) switched isolated symlinks to each retained release and back and verified the entry files. Production traffic did not change during those rollback exercises.

Both protected sites returned HTTP 200. Unauthenticated administrative overview and financial requests returned 401. Protected container identities and financial snapshots were unchanged across deployment. The [live browser check](evidence/phase24-2/apps-live.json) reached the public four-4090 signed review on desktop and mobile and stopped at sign-in. The [final public smoke test](evidence/phase24-2/quotes-final.json) verified the catalog, published footage hashes, signed quotes on all five video configurations, three additional model families and 20 inference compatibility combinations. No authenticated customer operation is inferred from those public requests.

## 15. Git and evidence

The baseline is `4c9d15fb2756e9ce3f82fee37c92960a821a046a`. The workspace source is `afac0ebb43a82a7fef4598c0ea6f8e294f948bca`. The final web source is `7838a1721062f4fc5f8dc881b3474ae3ba7452fb`. Agent evidence identifies each separately packaged immutable archive. The evidence commit follows those releases. To resolve the report commit in the checkout, use `git log -1 --format=%H -- docs/PHASE_24_2_FINAL_PRODUCT_QUALIFICATION_REPORT.md`. The delivery message records the final pushed SHA. Owner downloads include the separate MP4, provenance, report, capability matrix, evidence archive and checksums.

## 16. Remaining prerequisites

- An administrator with fresh MFA must authorize promotional invitations or audited internal funding for two dedicated Founding Beta test identities. Use the supported sign-in flow. No owner credential or customer session was used here.
- Complete the [attended acceptance checklist](PHASE_24_2_ACCEPTANCE_HANDOFF.md) through production HTTPS. It covers the actual selector and generation request, both deployment journeys, registration, verification, promotion, lifecycle, persistence, Files, SSH, billing, invoices, administration and ownership denial. The affected founder tab remains unobserved.
- Keep project portability and customer inference API activation gated until their respective production checks pass. Finish Training Studio, Playground and job recovery on the authenticated path. Physical-phone and hands-on screen-reader checks require an operator.
- Native Full HD, longer native 720p, a five-4090 A14B configuration and unmeasured canvas combinations remain unavailable. A separate six-card vertical test is inconclusive. The measured film uses the production Studio application under the internal qualification identity. Customer dashboard delivery needs its own acceptance.
- Independent security review and the existing public-launch gates remain open. No unrestricted compute, new payment flow or public model runtime was enabled.
