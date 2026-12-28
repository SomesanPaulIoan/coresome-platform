# Phase 24.3 commercial activation and production acceptance

28 December 2026 · [Closure checklist](CORESOME_MASTER_REQUIREMENTS_CLOSURE.md) · [Capability and price matrix](CORESOME_FINAL_COMMERCIAL_CAPABILITIES.md) · [Security handoff](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md)

## Executive summary

The [managed inference API](evidence/phase24-3/paid/beta-api.json) and [portable Studio projects](evidence/phase24-3/paid/beta-transfer.json) are active for two explicitly approved Founding Beta accounts. Each gate was first exercised through two separate QA customers, then changed to the reviewed production cohort on both services. New accounts require explicit review. Unrestricted compute remains closed. The earlier failed USD 1 reserve checks and disabled canary flags are historical.

The production customer path was exercised using normal permissions. The [deployment record](evidence/phase24-3/paid/lifecycle.json) and [meter](evidence/phase24-3/paid/meter.json) use short aliases instead of instance identifiers. The first attempt at some checks found defects. The records include the failures and subsequent retests. No real payment or revenue entry was created. Only the approved Beta accounts received the two feature grants.

## Customer journeys and customer-facing changes

- [Two invitations and normal verification](evidence/phase24-3/ownership-final.json) preceded fresh administrator MFA and exactly one USD 10 internal adjustment per dedicated wallet. Both customers saw their balances. New campaign redemption and paid invoice issuance were outside these QA accounts.
- Apps opened a model before hardware comparison. GPU Cloud opened a hardware-first review. Customer requests sent the accepted server signature. One concurrent offer change failed before READY and cost zero. [Catalog replay](evidence/phase24-3/paid/quotes.json) checked 31 models, 75 choices and 45 matching signatures across 45 available rows. A read-only check does not redeem a quote. A [sample two seconds after test termination](evidence/phase24-3/paid/package-transition.json) recorded 16 SSD changes in Năsăud. The offer rose from 177 to 221 GiB per GPU as local capacity returned. The quoted GPU, CPU, RAM and rate matched. [Deployment review](../web/src/AppsPages.tsx) displays the updated package and a warning before submission. The final replay used a fresh catalog.
- [GPU Cloud](evidence/phase24-3/paid/cloud.json) launched Ubuntu on one RTX 4080 at USD 0.18/hour. Terminal, strict SSH host verification and a workspace marker survived Stop/Start. A headless native save picker was cancelled. The ZIP check initially expected 42 bytes instead of 43. [Independent verification](evidence/phase24-3/paid/file-check.json) confirmed the first file, and the post-restart ZIP matched. The test did not change forwarding policy.

## Inference, Playground and training

### Inference API

The [production TLS run](evidence/phase24-3/paid/inference.json) used DeepSeek R1 Distill Qwen 7B on one 4090, Qwen3 32B AWQ on two 4080 SUPERs, Qwen3 14B AWQ on two 5080s in Năsăud and Qwen2.5 72B AWQ on four 4090s. The multi-GPU managed rows use tensor parallelism. No other hardware choice acquires a key from a matching GPU name alone.

Model discovery, chat and SSE usage passed. An initial cURL call exited with status 22. Subsequent cURL, Python and JavaScript SDK checks passed on two profiles. Foreign credentials were denied in both directions. The three-request concurrency test returned two completed streams and one 429. A bounded discovery run reached 429. Oversized requests received 413. Long text was accepted within limits and rejected beyond them. The 7B and 32B stopped instances refused work, then accepted the same valid key after Start. A 32B stream ended 1.939 s after revocation. A short-lived credential expired. Explicit logout invalidated the browser session while an independent valid key continued working. Termination ended access. Six keys were [checked against stored hashes and revoked](evidence/phase24-3/paid/key-audit.json). [Selected service journals](evidence/phase24-3/paid/log-check.json) contained no matching raw secret. Legacy text completions, arbitrary upstream destinations and a general deployment API remain unavailable. See the [API guide](INSTANCE_INFERENCE_API.md).

### Playground

[Production sessions](evidence/phase24-3/paid/playground.json) tested Qwen2.5 0.5B, Mistral 7B and DeepSeek R1 7B on the Năsăud RTX 5080. The older helper did not persist named conversations. The [verified helper update](evidence/phase24-3/paid/history-release.json) was followed by actual streaming, cancellation, conversation creation, rename, reload, deletion, original response recovery and Stop/Start on all three. Code and response copy were compared against controlled text. Qwen regeneration passed. Interrupted DeepSeek requests produced no completed answer. Chrome reported a network change on the instrumented interruption. A fresh request completed and its exact answer survived restart. An immediate edit after cancellation sometimes saw a busy lock. The [browser regression](evidence/phase24-3/paid/history-ui.json) checks bounded retries only on that explicit pre-write refusal. Stale versions and ambiguous failures are never replayed. The final production browser run on the Qwen2.5 0.5B RTX 5080 profile at 390 px reproduced the busy condition after cancellation. The waiting message appeared. Creation succeeded without a second click, and rename, reload, delete, original response recovery, copy response and copy code passed. See the [stoptest events](evidence/phase24-3/paid/playground.json).

The other six Ollama placements, including Qwen2.5 Coder 7B and Qwen3 8B, had no admissible CPU and RAM package in the captured catalog. Repeat the signed launch and history tests when those exact packages are available. No admission check or resource entitlement was relaxed. Private vLLM terminals, managed vLLM and Ollama Playground use different entry points. No shared Ollama/vLLM instance is advertised.

### Training

[Customer training runs](evidence/phase24-3/paid/training.json) used Qwen3 0.6B QLoRA on one 4080 SUPER and LoRA on one 5080. Each validated 32 examples, displayed real loss, saved a step-2 checkpoint in the final run and resumed to step 100. Validation, base comparison and adapter download passed. Stop/Start preserved configuration and the exact 20,236,472-byte adapter hashes. Foreign downloads were denied. Initial recovery checks failed, then passed after fresh connections. The [scheduler fix](evidence/phase24-3/paid/control.json) selects the original GPU family on mixed-host restart. The UI and server reject a checkpoint already at the target step. [Qwen3 4B](evidence/phase24-3/terminal4.json) and [Qwen2.5 7B](evidence/phase24-3/terminal7-fixed.json) retain physical terminal-only evidence.

## Creator Studio and the selector incident

For **Wan 2.2 T2V-A14B FP8 on 4 × RTX 4090**, choose **Continuous shot → 16:9 Landscape** for 832×480 native generation cropped to 832×468. The valid choices are **49, 81 and 121 frames** at 16 fps, or 3.0625, 5.0625 and 7.5625 seconds. **16:9 HD 720p** supports only **49 frames**. Standard landscape on five and six RTX 5080s allows 49 and 81. There is no five-4090 A14B offer. Longer portrait durations do not authorize rotated landscape sizes.

The earlier hint showed a maximum separately from the selected value. The current controls derive displayed lengths, the selected value and the submission from the active native row. The [previous physical manifest and validation evidence](PHASE_24_2_FINAL_PRODUCT_QUALIFICATION_REPORT.md#4-native-durations-and-the-selector-incident) and [ten current browser cases](evidence/phase24-3/durations.json) cover these contracts. Those cases used intercepted metadata. This phase also exercised the [actual customer controls and live runtime manifests](evidence/phase24-3/paid/studio.json) with keyboard selection, including the [standard canvas](evidence/phase24-3/paid/ui-foreign-standard.png) and [720p](evidence/phase24-3/paid/ui-src-continuous.png). These were new dedicated test deployments. The founder's private workspace was not opened. Existing instances may retain an earlier helper. Save work and compare the actual instance manifest before considering a new launch. No running workspace was replaced to update a selector.

The [planner replay](evidence/phase24-3/tracking.json) verified 10 and 30 scenes. The latter is the current limit. A coastal setting no longer overrides format-specific ambient or social direction. The narrative template gives the subject a goal, obstacle and outcome. Forward tracking maintains route, pace, horizon and light, with explicit disclosure of independent clips versus previous-frame conditioning. A conflict test caught a false match between “text” and “texture”. Whole-word exclusions fixed it. Drone-view phrasing in a native aerial prompt is converted to an aerial viewpoint. Continuous shot makes one native take. The [existing TI2V and I2V trials](PHASE_24_2_FINAL_PRODUCT_QUALIFICATION_REPORT.md#6-continuous-shot-and-extension) cover conditioned generation, sequential extension and cancellation. A single final frame cannot guarantee velocity or identity. No multi-frame or optical-flow guarantee is made.

## New physical landscape trials

These are private managed Studio trials with signed images, exact GPU scopes, FP8, 20 steps, native 16 fps and verified timestamps. None is a new selectable commercial profile. The six [full decodes and sampled RAM results](evidence/phase24-3/quality.json) retain frame counts, MP4 hashes, memory and luma changes. Each linked run includes the device placement checkpoints and a per-GPU array of peak MiB, °C, watts and raw utilization percent. Samples can miss short spikes. Host RAM includes other system activity. Cgroup memory includes charged cache. Per-job CPU utilization was not separately measured.

| GPU count and family | Native pixels · frames · seconds | Job / READY s | Job / READY USD | Sampled peak MiB by GPU | Host / cgroup GiB |
|---|---|---|---|---|---|
| [4 × 4090](evidence/phase24-3/native161.json) | 672×384 · 161 · 10.0625 | 632.696 / 657.57 | 0.246048 / 0.255720 | 22791 / 22803 / 7965 / 4913 | 10.72 / 2.89 |
| [5 × 5080](evidence/phase24-3/bw161.json) | 608×352 · 161 · 10.0625 | 623.778 / 641.72 | 0.233917 / 0.240646 | 14287 / 13599 / 14287 / 13599 / 10629 | 9.88 / 3.04 |
| [4 × 4090](evidence/phase24-3/native193.json) | 672×384 · 193 · 12.0625 | 842.635 / 864.35 | 0.327691 / 0.336137 | 22799 / 23041 / 7965 / 5387 | 10.96 / 2.99 |
| [6 × 5080](evidence/phase24-3/six161.json) | 608×352 · 161 · 10.0625 | 626.175 / 647.30 | 0.281779 / 0.291284 | 14287 / 13599 / 14287 / 13599 / 7697 / 4163 | 9.79 / 3.13 |
| [6 × 5080](evidence/phase24-3/six241.json) | 512×288 · 241 · 15.0625 | 648.207 / 671.62 | 0.291693 / 0.302230 | 14459 / 13759 / 14459 / 13759 / 7697 / 3601 | 9.84 / 3.14 |
| [4 × 4090](evidence/phase24-3/native321.json) | 512×288 · 321 · 20.0625 | 766.229 / 794.07 | 0.297978 / 0.308806 | 23803 / 23815 / 7965 / 4393 | 10.69 / 2.95 |

The first two takes showed little travel and conspicuous opening texture. The 193-frame take and the six-card 161-frame take improved forward motion after an opening exposure change. The 241-frame sample showed banding and a weak approach. The 321-frame sample retained a repeating pattern in foliage and sand despite a level horizon. Technical decode passed, visual release criteria did not. The edited demonstration trims both openings. Enabling raw profiles would expose the rejected frames.

GPU rates were USD 1.40, 1.35 and 1.62 per hour respectively for four 4090s, five 5080s and six 5080s. Generation cost uses the job clock. READY includes time for review, setup after readiness and retrieval. The jobs differ in pixels, prompt or duration. No rate or recommendation changed. Loading took 9.166–9.451 seconds against 595.150–808.938 seconds of denoising. The 4090 layout separates denoisers, text and VAE. The 5080 layout stages weights on CPU, splits each denoiser across two cards and uses the fifth for text. Decode shares the fifth or uses the sixth. CPU encoding remains in the path. Additional aggregate VRAM does not change the peak on a particular card.

## HD limits and delivery

The [existing 720p and aligned Full HD measurements](PHASE_24_2_FINAL_PRODUCT_QUALIFICATION_REPORT.md#5-resolution-and-memory) govern. Single-card peaks reached 23,843 MiB at 720p with 49 frames. Moving to 81 raises latent tokens from 46,800 to 75,600. The current allocation offers insufficient demonstrated headroom. The technical 1920×1088 test cropped four pixels at each opposing edge to 1920×1080. Nine frames took 291.918 seconds with 23,717 MiB on the decoder and visible startup artifacts. Vertical 1088×1920 on six 5080s yielded no retained sample. No new FHD claim is supported. Preserve native 720p where listed and label 1080p or 4K CPU enlargement as upscaling. Frame interpolation changes playback cadence. It adds no new generated seconds.

The [ambient recheck](evidence/phase24-3/ambient.json) decoded 1,440, 14,400 and 86,400 video frames at 24 fps with matching audio endpoints at one, ten and sixty minutes. Repeating the ten-second source used 20,648,491, 206,469,997 and 1,238,811,697 bytes. This is a CPU loop test.

## First Light

[Provenance](evidence/phase24-3/paid/First-Light.json) · [Visual review](evidence/phase24-3/paid/First-Light-review.jpg) · [Queue links](evidence/phase24-3/paid/chain-5.json) · [Delivery checks](evidence/phase24-3/paid/film-delivery.json)

The signed-in Studio customer generated a Wan 2.2 T2V-A14B FP8 coastal sunrise on four 4090s. The same account transferred the saved project to five 5080s and used **Extend video** four times with I2V-A14B FP8. Every 49-frame take used 20 steps. Each extension used its predecessor's final frame. The camera approaches the same palm-lined headland throughout. Sampled joins kept the horizon and light, with softer water detail and some variation in motion. No obvious text, aircraft, abrupt scene substitution or severe artifacts were visible in the reviewed frames.

The original Studio MP4 contains 245 frames at 16 fps, totaling 15.3125 seconds. Each take was generated at 832×480 and cropped to 832×468. The 1920×1080 upscale and original stereo surf mix used the Studio CPU encoder on the qualification workstation because the detached extension sequence lacks the project mix controls. Matching decoded audio and video durations, exact video timestamps and no identical adjacent samples were verified. There is no loop or interpolation. The sequence combines five conditioned or source takes. The longest single native take in it is 3.0625 seconds. No external publication took place.

The five generation jobs took 1399.068 seconds, equivalent to USD 0.52787948. The two generating rentals used 2411.033663 READY seconds and USD 0.91472131 including review, editing, import tests and restart. Other test rentals are counted separately in the overall ledger.

## Portable projects and audio

The customer exported a 6,877,412-byte archive. A first import caught a mismatch between the editor's 81-frame default and the valid 49-frame saved take. The destination now verifies the original profile, migrates only compatible defaults and refuses an unsupported existing scene without silently shortening it. A narration-only edit also used to invalidate video. The corrected helper preserved the clip and updated the cue. See [source contract](evidence/phase24-3/paid/source-canvas.json), [field and digest checks](evidence/phase24-3/paid/content.json) and [browser events](evidence/phase24-3/paid/studio.json).

The other account received 401 on download and 400 on its attempted import. Damage and interruption prevented confirmation. A successful retry and duplicate import retained one project. Eight media digests, including audio, video, reference frames, captions and the latest delivery, survived the round trip. The compatible I2V destination reopened the timeline, two sound tracks, captions, 1080p settings and linked sequence after Stop/Start. Studio did not rent another instance. The [archive tests](../tests/test_phase241_portability.py) and [boundary design](PRODUCT_QUALIFICATION.md#portability-boundaries) cover quota, path, symlink, 512 MiB and storage reserve enforcement. No live disk was filled to force an error.

The [five-language physical matrix](PHASE_22_3_CREATOR_STUDIO_PARITY.md) remains in force. Live QA verified the licensed voice choices, English regeneration, imported background audio, fades, volume, SRT, VTT and MP4 downloads. The included CPU planner produced editable tracking scenes without fallback on both five-card profiles, the six-card T2V profile and TI2V. [Mobile](evidence/phase24-3/paid/ui-vid5-board.png) and [desktop](evidence/phase24-3/paid/ui-vid6-board.png) customer screenshots exposed a truncated tracking label. The corrected label passed a browser text-width check at both sizes. All five Studio profiles played five voice previews. A T2V plan still renders independent takes unless the customer uses supported conditioning.

## Release, regression and security

The [final deployment check](evidence/phase24-3/paid/post-release.json) records web `phase243-web-0384be731c82` and workspace `phase243-workspace-457a060cd83e`. The [control plane](evidence/phase24-3/paid/control.json) runs the family-specific restart fix. The [workspace release](evidence/phase24-3/paid/transfer-ui.json) and [web release](evidence/phase24-3/paid/web-final.json) include rollback targets. The [release guard](evidence/phase24-3/paid/rollout-guard.json) deferred the switch while an unrelated four-card rental was active. At 15:48:24 UTC it confirmed zero claims, zero active instances and an idle gateway. A first staging attempt expected a full backend tree and stopped before the web switch. The corrected installation reused the previous backend and verified that the one overlaid backend file had an identical SHA-256 digest. No workload was stopped to open a deployment window. Encrypted restore and second-replica checks preceded activation. The protected websites, HTTPS 401 response and public monitor were verified.

[643 backend tests](evidence/phase24-3/paid/regression.json) passed without skips against isolated PostgreSQL 17.12. Both production builds, TypeScript, 41 documentation articles and 62 example blocks passed. The [API panel accessibility fixture](evidence/phase24-3/paid/api-panel.json), [earlier multi-viewport evidence](evidence/phase24-3/visual.json) and actual customer screenshots have different scopes. Device emulation cannot verify a physical phone or spoken output. The [mobile Apps screenshot](evidence/phase24-3/paid/apps-live-390.jpg) shows the static image card, playing video and pause control at 390 px. The [production preview run](evidence/phase24-3/paid/preview.json) covered autoplay, reduced motion, data saving and failed-media fallback. [HTTPS smoke](evidence/phase24-3/paid/studio-smoke.json) verified the deployed media hashes and signed reviews. The [dependency audit](evidence/phase24-3/paid/audit-prod.json) and [security handoff](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) distinguish browser-image findings, historical Ollama advisories and the outstanding independent review.

## Reconciliation

| Item | USD |
|---|---:|
| Original qualification ceiling | 25.00000000 |
| Phase 24.2 | 3.01458300 |
| Earlier Phase 24.3 internal tests | 2.03177500 |
| Authorized remaining before customer QA | 19.95364200 |
| Dedicated QA credit debits | 1.58415610 |
| Cumulative equivalent | 6.63051410 |
| Remaining allowance | 18.36948590 |
| A / B closing credits | 8.73024626 / 9.68559764 |
| Real payments or unrelated customer charges | 0.00000000 |

[Previous internal ledger](evidence/phase24-3/resume/ledger.json) · [Adjustment receipts](evidence/phase24-3/paid/credits.json) · [Interval reconciliation](evidence/phase24-3/paid/meter.json) · [Budget](evidence/phase24-3/paid/paid-reconciliation.json)

21 dedicated rentals terminated. The declined quote had no READY interval. The [closing wallet reads](evidence/phase24-3/paid/closing-wallets.json) matched both ledger chains with no outstanding test usage. Run [the evidence verifier](../scripts/phase24_3/verify_acceptance.py) to check usage, owner denials, recovery and hardware totals offline. The [fleet check](evidence/phase24-3/paid/fleet.json) accounted for four hosts with 20 GPUs mining and 0 valid claims. No test claim, orphan claim or new Xid remained. GPU limits and current accepted shares were checked independently of service status. The [last pair of miner snapshots](evidence/phase24-3/paid/mining-intervals.json) confirms that the 19 other miners kept their container IDs while the twentieth returned. The [last two customer sessions](evidence/phase24-3/paid/session-exit.json) were revoked on logout. Three earlier sessions from closed browser processes remain subject to the two-hour idle rule. With no further use the latest expires at 17:07:23 UTC on 28 December. No reusable session cookies were saved.

## Remaining acceptance

A campaign redemption requires a designated eligible identity. Neither QA wallet was given promotional credit. No real payment, invoice issuance or payment-provider transaction was attempted. Hands-on device and screen-reader testing, independent review, formal risk acceptance and hardware sanitization remain separate prerequisites. The [master matrix](CORESOME_MASTER_REQUIREMENTS_CLOSURE.md) retains unsupported and previously deferred expansion requests. The external release receipt records the final Git revision to avoid a self-referencing commit.
