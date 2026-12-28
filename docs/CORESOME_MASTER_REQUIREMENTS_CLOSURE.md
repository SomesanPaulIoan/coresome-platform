# Coresome master requirements closure

28 December 2026 · Founding Beta · [release report](PHASE_24_3_FINAL_COMMERCIAL_ACTIVATION_REPORT.md) · [capability matrix](CORESOME_FINAL_COMMERCIAL_CAPABILITIES.md) · [acceptance procedure](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md)

Each result is limited to the named scope. A live UI can coexist with a disabled service. Physical qualification covers only the measured model, image, helper, host and device count. Production customer acceptance requires a signed-in journey on production TLS. All linked browser fixtures are identified separately. No independent audit or real phone acceptance is recorded.

## Current release decisions

| Requirement | Status | Evidence, limits and next action |
|---|---|---|
| 21 · Studio, projects, prompts and exports | IMPLEMENTED AND LIVE | [Initial Studio](PHASE_21_AI_CREATOR_STUDIO_REPORT.md), [multi-GPU contracts](PHASE_21_1_APPS_FIRST_AND_MULTIGPU_AI_REPORT.md), [advanced creative profiles](PHASE_21_2_PREMIUM_CREATIVE_AI_REPORT.md). Keep exact model and host constraints. |
| 22 · Five Studio workspaces, hosted voices and included CPU storyboard | IMPLEMENTED AND LIVE | [Physical parity and licensing](PHASE_22_3_CREATOR_STUDIO_PARITY.md). Full voice and timeline recheck with customer lifecycle still depends on funding. |
| 23 · Inference engine and training compatibility | PHYSICALLY QUALIFIED | [Four inference bridges and training profiles](PHASE_23_2_FINAL_INFERENCE_AND_TRAINING_CLOSURE.md). Customer API release is separate. |
| 24 and 24.1 · Apps-first comparison, status, genuine marketplace previews, reduced motion | IMPLEMENTED AND LIVE | [Handoff](PHASE_24_HANDOFF.md), [24.1 report](PHASE_24_1_NEXT_LEVEL_PRODUCT_EXPERIENCE_REPORT.md) and [production preview](evidence/phase24-3/preview.json). Keep a static card if footage of the exact model is unavailable. |
| 24.2 · Selected duration and per-canvas controls | IMPLEMENTED AND LIVE | [Installed physical pairs](PHASE_24_2_FINAL_PRODUCT_QUALIFICATION_REPORT.md#4-native-durations-and-the-selector-incident) and [five-manifest replay](evidence/phase24-3/durations.json). The founder's original tab and the current funded browser check remain unobserved. |
| 24.2 · Conditioned extension, cancellation and regeneration | PHYSICALLY QUALIFIED | [Final-frame tests](PHASE_24_2_FINAL_PRODUCT_QUALIFICATION_REPORT.md#6-continuous-shot-and-extension). TI2V exposes approximate added time on current helpers. I2V adds a clip. T2V has no conditioning. |
| 24.3 §1–2 · Baseline, ownership and budget | IMPLEMENTED AND LIVE | [Ledger](evidence/phase24-3/ledger.json), [preflight](evidence/phase24-3/preflight.json). Usage includes failed attempts. |
| §3 · Managed inference API activation, key lifecycle, production TLS clients, usage, concurrency, limits and isolation | BLOCKED BY EXTERNAL DEPENDENCY | [Client exercise](evidence/phase24-3/clients.json) and [panel](evidence/phase24-3/panel.json). The issued invitations produced no test balance. Complete the [MFA adjustment and restricted production checks](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) before activation. |
| §4 · Playground conversations and streaming on the exact signed candidate | PHYSICALLY QUALIFIED | [Rig 3](evidence/phase24-3/play-rig3.json), [Rig 4](evidence/phase24-3/play.json). The [deployed helper](evidence/phase24-3/play-deployed.json) passed on Rig 3. The named UI requires a matching helper. Legacy workspaces retain their previous history contract. |
| §4 · Every Ollama and vLLM customer session, history isolation and Stop/Start | BLOCKED BY EXTERNAL DEPENDENCY | Fund the two accounts and check each published destination. The private vLLM terminal, managed API and Ollama Playground are different workloads. Do not promise shared instance use without an observed common deployment. |
| §5 · Guided LoRA and QLoRA, terminal continuation and adapter reload | PHYSICALLY QUALIFIED | [Ada guided](evidence/phase24-3/deployed-ada.json), [Blackwell guided](evidence/phase24-3/deployed-bw.json), [4B](evidence/phase24-3/terminal4.json) and [7B](evidence/phase24-3/terminal7-fixed.json). |
| §5 · Customer upload through adapter download, browser cancellation and instance restart | BLOCKED BY EXTERNAL DEPENDENCY | [Training browser fixture](evidence/phase24-3/training-browser.json). Use the two funded customers for signed quote redemption, owner denial and recovery. |
| §6.1–2 · Longer compact landscape trials | PHYSICALLY QUALIFIED | [Frame counts and timing](evidence/phase24-3/quality.json). Generation and decoding only. Trials showed opening artifacts. Withhold all six public choices until visual and installed-runtime acceptance passes. |
| §6.2 · Native Full HD and longer HD under the present memory layout | NOT SUPPORTED BY CURRENT HARDWARE | [Measured decoder and denoiser headroom](PHASE_24_2_FINAL_PRODUCT_QUALIFICATION_REPORT.md#5-resolution-and-memory). The nine-frame technical sample does not qualify a commercial duration. Vertical FHD remains inconclusive. A safer memory layout and new physical evidence are required before enabling either orientation. |
| §6.3–5 · Continuation, planner, generation feedback, timeline and cancellation | IMPLEMENTED AND LIVE | [Tracking and format checks](evidence/phase24-3/tracking.json), [queue and timeline](evidence/phase24-3/visual.json). The separate tracking template edits a sequence. Only conditioned profiles can link frames. |
| §6.6–7 · Narration, subtitles, sound and ambient delivery | PHYSICALLY QUALIFIED | [Previously qualified voices](PHASE_22_3_CREATOR_STUDIO_PARITY.md). [New isolated 60, 600 and 3600 second decodes](evidence/phase24-3/ambient.json) repeat ten seconds. Unique footage duration is unchanged. |
| §7 · Private archive round trip across physical GPU hosts | PHYSICALLY QUALIFIED | [Four-card source](evidence/phase24-3/portable-source.json) and [five-card destination](evidence/phase24-3/portable-target.json). Recovered eight files using a test receipt domain. |
| §7 · Portable projects in the signed-in customer gateway | BLOCKED BY EXTERNAL DEPENDENCY | [Transfer implementation](PRODUCT_QUALIFICATION.md#portability-boundaries), [round trip](../tests/test_phase24_3_archive.py). Test independent account denial, quotas and large/resumed transfers through the customer gateway after MFA funding. No centralized store or automatic rental. |
| §8 · Catalog, hardware visibility, destination and active rates | IMPLEMENTED AND LIVE | [75 choices](evidence/phase24-3/quotes.json), [hardware-first](evidence/phase24-3/cloud.json) and [model-first](evidence/phase24-3/quotes-final-ui.json). Quote presence and field consistency checked. Redemption still requires a funded launch. |
| §9 · Responsive layouts, progress and keyboard controls | IMPLEMENTED AND LIVE | [Release](evidence/phase24-3/release.json) and [visual review](evidence/phase24-3/visual.json). Physical screen-reader and phone testing requires an operator. |
| §10 A, E, F, G · Invitation, email, login, signed reviews, billing and SSH-key ownership only | PRODUCTION CUSTOMER ACCEPTED | [Two isolated customer sessions](evidence/phase24-3/ownership-final.json). Both own-key lists remained intact. No invoice issuance or charge tested. |
| §10 A–G · Campaign redemption, provisioning, Files, SSH, all workload ownership, billing and admin workflows | BLOCKED BY EXTERNAL DEPENDENCY | [Exact MFA action and journey sequence](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md). The accounts have no usable credits. Promotion testing additionally requires a designated eligible campaign identity. |
| §11 · Browser image fixes, application dependencies and release safety | IMPLEMENTED AND LIVE | [Isolated test image and npm](evidence/phase24-3/scan.json), [restore and rollback](evidence/phase24-3/rollback.json). Legacy Ollama image publication remains restricted. |
| §11 · Unrestricted launch, independent security review, real devices and sanitization | BLOCKED BY EXTERNAL DEPENDENCY | [Independent assessment](INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md), [operator checklist](PHASE_24_2_ACCEPTANCE_HANDOFF.md#physical-phone-and-assistive-technology). Requires independent reviewers, real devices, safe isolated reset hardware and owner acceptance. |
| §12 · Benchmark and price transparency | IMPLEMENTED AND LIVE | [Current scope and rates](CORESOME_FINAL_COMMERCIAL_CAPABILITIES.md). Prices and ranking unchanged. |
| §13 · First Light source generation | PHYSICALLY QUALIFIED | [Provenance](evidence/phase24-3/First-Light.json) and [visual review](evidence/phase24-3/First-Light-review.jpg). Private projects, one edit, CPU delivery. Funded customer reproduction remains blocked. |
| §14–15 · Released code, regression, accounting and recovery | IMPLEMENTED AND LIVE | [Tests](evidence/phase24-3/regression.json), [ledger](evidence/phase24-3/ledger.json) and [fleet](evidence/phase24-3/final-fleet.json). Applied to released scopes only. |
| §16–18 · Final commercial sign-off | BLOCKED BY EXTERNAL DEPENDENCY | The two-account resource workflow, restricted API acceptance and operator checks above remain. [Release report](PHASE_24_3_FINAL_COMMERCIAL_ACTIVATION_REPORT.md) distinguishes unresolved engineering and external work. |

## Decision boundaries

Unverified targets stay disabled. No 161-frame standard landscape, longer HD or commercial Full HD test succeeded on the installed hardware layout. The [private compact trials](PHASE_24_3_FINAL_COMMERCIAL_ACTIVATION_REPORT.md#new-physical-landscape-trials) have separate visual defects. Further work needs a changed memory or quality strategy with new samples. The manually reviewed [delivery](evidence/phase24-3/First-Light.json) earned no customer activation. The [postflight configuration](evidence/phase24-3/postflight.json) confirms both API and transfer gates stayed closed.

## Historical requirement index

All 141 original rows below link to their prior evidence, scope and remaining action. A carried result retains that scope and date. Later hosted voices supersede the 22.2 candidate. Planning targets remain constrained by a maximum of 30 scenes. The inactive API rows share the [two-account test procedure](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md#ordered-acceptance-after-adjustment). The hardware status describes the cited model and layout only.

### Carried requirements

| Evidence line | Requirement | Status | Scope or next step |
|---|---|---|---|
| [13](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L13) | Persistent project library, create, open, rename, duplicate and archive/restore | IMPLEMENTED AND LIVE | Original evidence |
| [14](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L14) | Permanent project deletion | IMPLEMENTED AND LIVE | Original evidence |
| [15](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L15) | Autosave, reload recovery, interrupted jobs and retained workspace across Stop/Start | IMPLEMENTED AND LIVE | Original evidence |
| [16](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L16) | Scene selection, preview, timeline thumbnails, drag and keyboard reorder | IMPLEMENTED AND LIVE | Original evidence |
| [17](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L17) | Insert, duplicate, delete, change durations, regenerate individual scenes and select variants | IMPLEMENTED AND LIVE | Original evidence |
| [18](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L18) | Per-scene prompts, negative prompt, seed and supported settings | IMPLEMENTED AND LIVE | Original evidence |
| [19](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L19) | Project and first/last-frame preview | IMPLEMENTED AND LIVE | Original evidence |
| [20](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L20) | Dependency-aware continuation and stale downstream indicators | IMPLEMENTED AND LIVE | Original evidence |
| [21](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L21) | Editable storyboard from idea, target duration, aspect, style, language, destination and characters | IMPLEMENTED AND LIVE | Original evidence |
| [22](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L22) | Storyboard camera directions, visual composition and continuity | IMPLEMENTED AND LIVE | Original evidence |
| [25](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L25) | Storyboards for 15, 30, 60, 90 and 120 seconds | IMPLEMENTED AND LIVE | [Nearest qualified durations, 30 scenes maximum](evidence/phase24-3/tracking.json) |
| [26](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L26) | Character, product, environment, style and generated-frame reference library | IMPLEMENTED AND LIVE | Original evidence |
| [28](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L28) | Single, selected and all-scenes jobs, ordering, queue pause, cancellation and retry | IMPLEMENTED AND LIVE | Original evidence |
| [29](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L29) | Resuming existing project work and keeping completed outputs | IMPLEMENTED AND LIVE | Original evidence |
| [30](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L30) | Accurate stage progress without fabricated percentages | IMPLEMENTED AND LIVE | Original evidence |
| [31](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L31) | One-click, prompted and repeated extensions with append and frame overlap handling | IMPLEMENTED AND LIVE | Original evidence |
| [32](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L32) | Retry only an extension, preserve earlier cuts and preserve aspect and resolution | IMPLEMENTED AND LIVE | Original evidence |
| [33](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L33) | Perfect motion continuation or multi-frame conditioning | NOT SUPPORTED BY CURRENT HARDWARE | Current renderer or model partition only |
| [34](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L34) | Manually carry a text-only clip into an explicitly selected I2V instance | IMPLEMENTED AND LIVE | Original evidence |
| [35](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L35) | Automatically transfer and assemble across separate instance workspaces | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [36](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L36) | Extension estimates, saved branches and combined authenticated MP4 | IMPLEMENTED AND LIVE | Original evidence |
| [37](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L37) | Local five-language CPU TTS engine and licensed preset provenance | IMPLEMENTED AND LIVE | [Signed voice release](PHASE_22_3_CREATOR_STUDIO_PARITY.md) |
| [38](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L38) | Voice selection, preview, per-scene and project synthesis, rate and generated WAV export | IMPLEMENTED AND LIVE | [Signed voice release](PHASE_22_3_CREATOR_STUDIO_PARITY.md) |
| [40](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L40) | Edit caption text and timestamps, style, preview, burn, SRT and VTT | IMPLEMENTED AND LIVE | Original evidence |
| [41](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L41) | Authorized audio uploads, multiple tracks, trim, fades, levels and narration attenuation | IMPLEMENTED AND LIVE | Original evidence |
| [43](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L43) | 720p and 1080p export with qualified 24/30 fps paths | IMPLEMENTED AND LIVE | Original evidence |
| [44](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L44) | 60 fps motion interpolation up to 720p | IMPLEMENTED AND LIVE | Original evidence |
| [45](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L45) | 4K upscaled export | IMPLEMENTED AND LIVE | Original evidence |
| [47](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L47) | Social presets, custom layout, include audio, burned or separate captions, authenticated MP4 | IMPLEMENTED AND LIVE | Original evidence |
| [49](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L49) | Long-form bounded repeated sequences, duration presets, output-size preflight and cancellable durable export | IMPLEMENTED AND LIVE | Original evidence |
| [50](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L50) | One-hour loop with its source audio mix | PHYSICALLY QUALIFIED | [Additional CPU replay](evidence/phase24-3/ambient.json) |
| [52](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L52) | Native A14B 49, 81, 121 and 161-frame presets on 4 × RTX 4090 | IMPLEMENTED AND LIVE | Original evidence |
| [53](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L53) | Native 193 frames on 4 × RTX 4090 | IMPLEMENTED AND LIVE | Original evidence |
| [54](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L54) | Native 241-frame vertical preset | IMPLEMENTED AND LIVE | Original evidence |
| [55](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L55) | Native 321-frame vertical preset | IMPLEMENTED AND LIVE | Original evidence |
| [56](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L56) | Wan T2V-A14B on 5 × RTX 5080 and 6 × RTX 5080 through the commercial managed workflow | IMPLEMENTED AND LIVE | Original evidence |
| [57](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L57) | Creative model expansion across Ada and Blackwell | IMPLEMENTED AND LIVE | Original evidence |
| [59](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L59) | Instance rate, included CPU/RAM/SSD, balance, state and estimated remaining runtime | IMPLEMENTED AND LIVE | Original evidence |
| [60](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L60) | Per-job cost/processing time based on measured data | IMPLEMENTED AND LIVE | Original evidence |
| [66](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L66) | Commercial small, medium and 70B-class chat/coding/reasoning models | IMPLEMENTED AND LIVE | Original evidence |
| [69](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L69) | Existing tensor/pipeline, independent replicas, streaming, batching and measured performance | IMPLEMENTED AND LIVE | Original evidence |
| [70](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L70) | Qwen3 32B TP2 on two RTX 4080 SUPERs | IMPLEMENTED AND LIVE | Original evidence |
| [71](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L71) | Qwen3 14B TP2 on two RTX 5080s | IMPLEMENTED AND LIVE | Original evidence |
| [72](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L72) | Tensor parallel size 5 or 6 for Qwen 2.5 72B AWQ | NOT SUPPORTED BY CURRENT HARDWARE | Current renderer or model partition only |
| [74](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L74) | Playground model selection, streaming multi-turn, system prompt, stop, regenerate and sampling | PHYSICALLY QUALIFIED | Original evidence |
| [75](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L75) | Playground history persistence and input/output performance metrics on Qwen2.5 0.5B, 1 × RTX 5080 on the six-card host | IMPLEMENTED AND LIVE | Original evidence |
| [77](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L77) | Instance-scoped API keys, one-time secret display, hash, expiry and revocation | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [78](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L78) | OpenAI-compatible instance endpoints, streaming, discovery, limits, usage and public examples | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [79](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L79) | Dataset JSON/JSONL/CSV validation, preview, field mapping, duplicate/invalid reporting and split | IMPLEMENTED AND LIVE | Original evidence |
| [80](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L80) | Token-length statistics for the fixed, pinned chat template | PHYSICALLY QUALIFIED | [Deployed helper](evidence/phase24-3/deployed-bw.json) |
| [82](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L82) | Guided setup from objective/model and dataset through qualified quote/deploy | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [83](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L83) | Guided single RTX 4080 SUPER QLoRA and single RTX 5080 LoRA | IMPLEMENTED AND LIVE | Original evidence |
| [84](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L84) | Guided simple and advanced bounded rank, rate, seed, length, split and checkpoint interval | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [86](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L86) | Commercial CLI LoRA/QLoRA, signed pinned image and exact GPU visibility | IMPLEMENTED AND LIVE | Original evidence |
| [87](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L87) | Distributed two-RTX 5080 LoRA with checkpoint recovery | PHYSICALLY QUALIFIED | Original evidence |
| [88](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L88) | Qwen3 4B Instruct 2507 terminal LoRA on one RTX 5080 | IMPLEMENTED AND LIVE | Original evidence |
| [89](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L89) | Qwen2.5 7B Instruct terminal QLoRA on one RTX 4080 SUPER | IMPLEMENTED AND LIVE | Original evidence |
| [91](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L91) | Guided step, progress, loss, throughput, resumable checkpoints and artifact export | IMPLEMENTED AND LIVE | Original evidence |
| [93](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L93) | Base-versus-adapter output and evaluation loss | IMPLEMENTED AND LIVE | Original evidence |
| [95](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L95) | Safetensors adapter and configuration export, customer ownership, CLI reload | IMPLEMENTED AND LIVE | Original evidence |
| [102](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L102) | Apps-first model selection, all exact configurations and signed quotes | IMPLEMENTED AND LIVE | Original evidence |
| [103](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L103) | Unavailable offers retained, sortable list, group/location, verified metrics and recommendation | IMPLEMENTED AND LIVE | Original evidence |
| [104](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L104) | Separate hardware-first GPU Cloud entry and existing billing rules | IMPLEMENTED AND LIVE | Original evidence |
| [105](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L105) | Cash, promotion, invitation, payment, invoice and restricted administration safeguards | IMPLEMENTED AND LIVE | Original evidence |
| [106](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L106) | Cross-account instance/file/gateway denial and origin/CSRF protections | IMPLEMENTED AND LIVE | Original evidence |
| [107](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L107) | Physical device acceptance and authenticated owner workflows requiring MFA | BLOCKED BY EXTERNAL DEPENDENCY | [Operator and reviewer procedure](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md#internal-security-review-and-external-handoff) |
| [108](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L108) | Independent audit, public launch and proof of GPU memory sanitization | BLOCKED BY EXTERNAL DEPENDENCY | [Operator and reviewer procedure](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md#internal-security-review-and-external-handoff) |
| [109](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L109) | Public documentation portal, screenshots, search and sitemap | IMPLEMENTED AND LIVE | Original evidence |
| [110](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L110) | Published guides for commercially unavailable APIs and advanced guided features | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [116](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L116) | A. Managed Wan T2V-A14B on five RTX 5080s | IMPLEMENTED AND LIVE | Original evidence |
| [117](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L117) | B. Managed Wan T2V-A14B on six RTX 5080s | IMPLEMENTED AND LIVE | Original evidence |
| [118](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L118) | C. Complete Creator Studio project with built-in voice and subtitles | IMPLEMENTED AND LIVE | [Signed voice release](PHASE_22_3_CREATOR_STUDIO_PARITY.md) |
| [119](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L119) | D. Consecutive video extensions | IMPLEMENTED AND LIVE | Original evidence |
| [120](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L120) | E. One-hour ambient audio and video export | PHYSICALLY QUALIFIED | [Additional CPU replay](evidence/phase24-3/ambient.json) |
| [121](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L121) | F. Advanced creative post-processing | IMPLEMENTED AND LIVE | Original evidence |
| [122](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L122) | G. Commercial TP2 Qwen3 32B inference | IMPLEMENTED AND LIVE | Original evidence |
| [123](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L123) | G. Commercial TP2 Qwen3 14B inference | IMPLEMENTED AND LIVE | Original evidence |
| [124](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L124) | H. Updated AI Playground streaming and history | PHYSICALLY QUALIFIED | Original evidence |
| [125](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L125) | I. Authenticated public instance inference API | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [126](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L126) | J. Instance key revocation | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [127](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L127) | K. Guided dataset validation and training | IMPLEMENTED AND LIVE | Original evidence |
| [128](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L128) | L. Guided checkpoint restoration | IMPLEMENTED AND LIVE | Original evidence |
| [129](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L129) | M. Export and load a compatible adapter | IMPLEMENTED AND LIVE | Original evidence |
| [130](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L130) | N. Cross-account denials for new owner workflows | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [131](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L131) | O. Commercial financial preservation | IMPLEMENTED AND LIVE | Original evidence |
| [132](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L132) | P. Fleet and storage cleanup | IMPLEMENTED AND LIVE | Original evidence |
| [138](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L138) | 0 · Baseline repository, services, catalog and exact evidence | IMPLEMENTED AND LIVE | Original evidence |
| [139](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L139) | 1.1 · Gateway account, instance, key ownership, lifecycle, readiness, billing, fixed upstream, streaming and cancellation | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [140](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L140) | 1.2 · OpenAI discovery, text chat, streaming, usage and clients | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [142](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L142) | 1.3 · Create, name, reveal once, copy, expiry, last used, revoke, replace and disable from instance page | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [143](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L143) | 1.4 · Provisioning/READY/STOPPING/STOPPED/STARTING/TERMINATED/FAILED behavior | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [144](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L144) | 1.5 · Request, connection, payload, context, concurrency, timeout, idle and backpressure | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [145](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L145) | 1.6 · Informational metrics and GPU-hour billing | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [146](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L146) | 1.7 · Copy-ready developer examples, settings, pricing, lifecycle and errors | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [147](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L147) | 2 · Physical API acceptance on Qwen3 14B TP2 on 2 × RTX 5080 | PHYSICALLY QUALIFIED | Original evidence |
| [148](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L148) | 2 · Physical API acceptance on Qwen3 32B TP2 on 2 × RTX 4080 SUPER | PHYSICALLY QUALIFIED | Original evidence |
| [149](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L149) | 2 · API acceptance on commercial single-GPU and large multi-GPU alternatives | PHYSICALLY QUALIFIED | Original evidence |
| [150](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L150) | 2 · Concurrency, long context, cancellation, invalid/revoked/expired/cross-account keys, incorrect ID, Stop/Start, termination, outage, gateway restart, TLS and limits | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [151](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L151) | 3 · Apps-first Playground end to end including signed quote, stream, stop, regenerate and history | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [152](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L152) | 3 · Markdown, code, copy, system/sampling controls, context usage, metrics and errors | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [153](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L153) | 4 · English Joe, Romanian Mihai, German Thorsten, Spanish Davefx and French MLS licensing and resource review | IMPLEMENTED AND LIVE | [Signed voice release](PHASE_22_3_CREATOR_STUDIO_PARITY.md) |
| [154](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L154) | 4 · Voice selector, previews, per-scene/project narration, editing, rate and regeneration | IMPLEMENTED AND LIVE | [Signed voice release](PHASE_22_3_CREATOR_STUDIO_PARITY.md) |
| [155](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L155) | 4 · Narration trim, levels, mix, attenuation, subtitle timing and MP4 | IMPLEMENTED AND LIVE | [Signed voice release](PHASE_22_3_CREATOR_STUDIO_PARITY.md) |
| [156](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L156) | 5 · Original feature audit for projects, timeline, references, extension, captions, audio, exports and long-form | IMPLEMENTED AND LIVE | Original evidence |
| [157](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L157) | 6 · Managed Creator Studio on 4 × RTX 4090, 5 × RTX 5080 and 6 × RTX 5080 | IMPLEMENTED AND LIVE | Original evidence |
| [158](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L158) | Owner addition · Local CPU storyboard for all qualified Creator Studio video configurations | IMPLEMENTED AND LIVE | Original evidence |
| [159](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L159) | Owner addition · Authenticated customer reproduction of the repaired 5 × RTX 5080 storyboard | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [160](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L160) | 7 · A Morning in Paradise original demo MP4, provenance and measured cost | IMPLEMENTED AND LIVE | Original evidence |
| [161](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L161) | 8 · Graphical Qwen3 0.6B objectives, signed quote, upload/schema/preview, training, chart, checkpoints, cancel/resume, adapter export/evaluation and loading | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [163](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L163) | 9 · Reconcile model and configuration counts and capacity semantics | IMPLEMENTED AND LIVE | Original evidence |
| [164](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L164) | 10 · Signed digests, SBOM, scan, artifact integrity and assigned GPUs | IMPLEMENTED AND LIVE | Original evidence |
| [165](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L165) | 10 · Replace the legacy Ollama image with the scanned and signed replacement | PHYSICALLY QUALIFIED | [Limited replacement scope](evidence/phase24-3/play-rig3.json), migration pending |
| [166](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L166) | 10 · Inference-specific access, flooding, SSRF, error, logging and resource review | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |
| [167](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L167) | 11 · Production customer and MFA admin authentication, isolation and physical phone | BLOCKED BY EXTERNAL DEPENDENCY | [Operator and reviewer procedure](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md#internal-security-review-and-external-handoff) |
| [168](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L168) | 12 · Preserve financial/legal/auth, support, active workloads, power limits, SSD reserve and protected services | IMPLEMENTED AND LIVE | Original evidence |
| [169](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L169) | 13 · Backend, PostgreSQL, browser, accessibility, build and documentation regression | IMPLEMENTED AND LIVE | Original evidence |
| [170](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L170) | 14 · Documentation, index, search, sitemap, qualification and benchmarks | IMPLEMENTED AND LIVE | Original evidence |
| [171](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L171) | 15 · Encrypted backup, protected deployment, rollback, commit and push | IMPLEMENTED AND LIVE | Original evidence |
| [172](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L172) | 16 · Reports, evidence, matrix and Phase 24 handoff | IMPLEMENTED AND LIVE | Original evidence |
| [173](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L173) | 17 · Full Founding Beta commercial closure | BLOCKED BY EXTERNAL DEPENDENCY | [MFA and authenticated acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) |

### Earlier expansion requests outside the current commercial contract

These historical requests do not describe the existing qualified workflows. They are excluded from release acceptance and remain open. The five release statuses would misclassify these engineering or licensing gaps. For example, machine transcription is a separate application and the supported instance API deliberately rejects unimplemented operations. No hardware impossibility, owner approval requirement or commercial launch is inferred from absence of a feature.

| Evidence line | Earlier expansion | Exact missing scope or prerequisite |
|---|---|---|
| [23](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L23) | Planner-proposed narration and transition styles | The planner schema needs separate narration and transition fields, plus model and fallback validation. |
| [24](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L24) | Reference image as input to the local storyboard model | The current planner accepts text. Reference files are associated with scenes for conditioning. |
| [27](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L27) | Applying multiple reference images at once | Eligible video profiles use one input frame. A new measured conditioning path is required. |
| [39](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L39) | Generate real caption timings from speech and transcribe uploaded audio in Studio | Whisper transcription is a separate application. Studio captions currently use edited timings and imported narration cues. |
| [42](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L42) | Original generated background music | Optional local music model needs commercial rights, deployment runtime and qualification. |
| [46](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L46) | GPU image/video enhancement and stabilization | Needs exact licensed GPU runtimes, storage preflight and playback/sync verification. |
| [48](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L48) | Multiple codec and rate/quality options beyond the qualified MP4 encoder | Needs interoperability, size estimate and timing verification. |
| [51](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L51) | Intelligent ambient seam selection and transitions in a long-form edit | The loop assesses the existing seam. Automatic cut selection and transition rendering need implementation and qualification. |
| [58](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L58) | Qwen-Image-Edit, additional FLUX/Wan variants and missing same-host GPU counts | Candidate-specific licensing, partitioning, physical evidence and release review. |
| [67](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L67) | Very large 100B–120B, additional general models and document/vision workloads | Per-model license, runtime, resource and actual input capability qualification. |
| [68](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L68) | Embeddings, reranking and structured output capability expansion | Exact runtime, endpoint and benchmark evidence required. |
| [73](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L73) | Five-card Qwen 72B pipeline and additional Blackwell large distributed scopes | Five-stage RTX 4090 is historical internal evidence. Cross-NUMA RTX 5080 NCCL remains unqualified. |
| [76](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L76) | Playground image/file inputs and structured controls | Needs qualified multimodal capabilities and bounded file processing. |
| [81](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L81) | Parquet and selectable chat templates | Needs bounded parser and approved schema/template combinations. |
| [85](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L85) | Advanced batch, accumulation, alpha, dropout, target modules, optimizer, warmup and other tunables | Needs exact per-runtime resource and parameter qualification before customer exposure. |
| [90](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L90) | Public QLoRA/LoRA for remaining 1B–8B variants, 14B, 32B and ~70B, and full fine-tuning | Requires pinned weights, measured exact placement and a checkpoint and adapter test for each configuration. |
| [92](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L92) | Live SSE dashboard, run comparison, GPU/CPU/RAM/temperature graphs and bounded logs | Candidate dashboard uses bounded status polling. The metrics stream and run-comparison product need completion. |
| [94](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L94) | Saved evaluation notes, repeatable multi-prompt comparison and run/version management | Needs durable evaluation and artifact-version records. |
| [96](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L96) | Hosted adapter loading into eligible inference instances and permitted merged outputs | Needs runtime compatibility enforcement and redistribution checks. |
| [141](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L141) | 1.2 · Legacy text completions, embeddings, tools, structured output, multimodal and Responses | The gateway rejects unsupported methods and input fields. Separate exact runtime contracts and physical model qualification are required before exposure. |
| [162](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md#L162) | 8 · Promote Qwen3 4B LoRA and Qwen2.5 7B QLoRA to guided | Physical CLI training and reload passed. Guided launch uses exact 0.6B pins and limits. Add exact per-model guided configurations and physically validate the graphical workflow before promotion. |
