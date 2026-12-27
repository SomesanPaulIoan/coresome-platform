# Phases 22 and 23 commercial readiness

This checklist tracks Founding Beta. Each row has one state for the named capability. Physical tests of an isolated candidate are distinguished from checks of the running commercial application. The starting source commit was `9903246`. The catalog at that baseline had 69 configurations across 29 models. [Previous production release and acceptance](PHASE_22_23_PRODUCTION_ACCEPTANCE.md)

## Creator Studio

| Requirement | State | Evidence or prerequisite |
| --- | --- | --- |
| Persistent project library, create, open, rename, duplicate and archive/restore | LIVE AND VERIFIED | Encrypted instance workspace and durable project database. |
| Permanent project deletion | LIVE AND VERIFIED | The deployed TI2V Creator Studio Pro route deleted a confirmed archived record and retained its original media. |
| Autosave, reload recovery, interrupted jobs and retained workspace across Stop/Start | LIVE AND VERIFIED | The pinned TI2V application retained outputs and project records. |
| Scene selection, preview, timeline thumbnails, drag and keyboard reorder | LIVE AND VERIFIED | Creator Studio browser checks and physical project reordering. |
| Insert, duplicate, delete, change durations, regenerate individual scenes and select variants | LIVE AND VERIFIED | Scene changes preserve earlier outputs and assemblies. |
| Per-scene prompts, negative prompt, seed and supported settings | LIVE AND VERIFIED | The model-specific capability contract constrains settings. |
| Project and first/last-frame preview | LIVE AND VERIFIED | Authenticated workspace video and image routes. |
| Dependency-aware continuation and stale downstream indicators | LIVE AND VERIFIED | Saved clips retain their results and show when regeneration may be needed. |
| Editable storyboard from idea, target duration, aspect, style, language, destination and characters | LIVE AND VERIFIED | Local CPU planner and deterministic fallback with validation. |
| Storyboard camera directions, visual composition and continuity | LIVE AND VERIFIED | Structured editable scene record. |
| Planner-proposed narration and transition styles | BLOCKED BY SPECIFIC PREREQUISITE | The planner schema needs separate narration and transition fields, plus model and fallback validation. |
| Reference image as input to the local storyboard model | BLOCKED BY SPECIFIC PREREQUISITE | The current planner accepts text. Reference files are associated with scenes for conditioning. |
| Storyboards for 15, 30, 60, 90 and 120 seconds | IMPLEMENTED BUT NOT QUALIFIED | Planning supports targets up to 120 seconds. The generated clip count and qualified canvases constrain the achievable assembly. |
| Character, product, environment, style and generated-frame reference library | LIVE AND VERIFIED | Model-native still-image conditioning where supported. |
| Applying multiple reference images at once | BLOCKED BY SPECIFIC PREREQUISITE | Eligible video profiles use one input frame. A new measured conditioning path is required. |
| Single, selected and all-scenes jobs, ordering, queue pause, cancellation and retry | LIVE AND VERIFIED | Bounded durable queue, idempotent submission and actual worker cancellation. |
| Resuming existing project work and keeping completed outputs | LIVE AND VERIFIED | Restored jobs preserve existing work and allow interrupted jobs to be retried. |
| Accurate stage progress without fabricated percentages | LIVE AND VERIFIED | Runtime states and native step events where supported. |
| One-click, prompted and repeated extensions with append and frame overlap handling | LIVE AND VERIFIED | TI2V canary and 30.208-second Lantern Cove sample. |
| Retry only an extension, preserve earlier cuts and preserve aspect and resolution | LIVE AND VERIFIED | Physical last-frame continuation and native output assemblies. |
| Perfect motion continuation or multi-frame conditioning | BLOCKED BY SPECIFIC PREREQUISITE | The measured final-frame path has motion drift. Multi-frame controls need an exact model capability and physical measurements. |
| Manually carry a text-only clip into an explicitly selected I2V instance | LIVE AND VERIFIED | The text-only preview can download the native final frame. The customer chooses a compatible deployment through Apps and uploads the frame as a reference. |
| Automatically transfer and assemble across separate instance workspaces | BLOCKED BY SPECIFIC PREREQUISITE | Requires an authorized source-asset transfer and explicit user selection of the destination deployment. |
| Extension estimates, saved branches and combined authenticated MP4 | LIVE AND VERIFIED | Creator Studio estimates use comparable measurements and retained results. |
| Local five-language CPU TTS engine and licensed preset provenance | QUALIFIED BUT NOT YET LIVE | Exact Piper preset CPU timings and voice cards are recorded. |
| Voice selection, preview, per-scene and project synthesis, rate and generated WAV export | IMPLEMENTED BUT NOT QUALIFIED | The candidate UI and bounded worker require the reviewed signed voice image and authorized workspace acceptance. |
| Generate real caption timings from speech and transcribe uploaded audio in Studio | BLOCKED BY SPECIFIC PREREQUISITE | Whisper transcription is a separate application. Studio captions currently use edited timings and imported narration cues. |
| Edit caption text and timestamps, style, preview, burn, SRT and VTT | LIVE AND VERIFIED | Captioned, fully decoded vertical demo and product workflow. |
| Authorized audio uploads, multiple tracks, trim, fades, levels and narration attenuation | LIVE AND VERIFIED | Edited export pipeline and synchronized test tracks. |
| Original generated background music | BLOCKED BY SPECIFIC PREREQUISITE | Optional local music model needs commercial rights, deployment runtime and qualification. |
| 720p and 1080p export with qualified 24/30 fps paths | LIVE AND VERIFIED | CPU media processing and corrected exact MP4 clock. |
| 60 fps motion interpolation up to 720p | LIVE AND VERIFIED | Short vertical and landscape exports passed full frame, clock and audio checks. The deployed Creator Studio Pro job generated and interpolated a physical GPU clip. |
| 4K upscaled export | LIVE AND VERIFIED | Short 24 fps vertical and landscape exports passed with audio and captions. The deployed Creator Studio Pro path generated and upscaled a physical GPU clip. |
| GPU image/video enhancement and stabilization | BLOCKED BY SPECIFIC PREREQUISITE | Needs exact licensed GPU runtimes, storage preflight and playback/sync verification. |
| Social presets, custom layout, include audio, burned or separate captions, authenticated MP4 | LIVE AND VERIFIED | Vertical and landscape presets and qualified frame-size contract. |
| Multiple codec and rate/quality options beyond the qualified MP4 encoder | BLOCKED BY SPECIFIC PREREQUISITE | Needs interoperability, size estimate and timing verification. |
| Long-form bounded repeated sequences, duration presets, output-size preflight and cancellable durable export | LIVE AND VERIFIED | Deployed loop route, gateway duration presets and separate one-hour and 2:59:59.667 media checks. |
| One-hour loop with its source audio mix | QUALIFIED BUT NOT YET LIVE | The deployed loop uses the same bounded remux path. A separate signed CPU run decoded all 86,400 frames and audio to 3,600 seconds. Full authenticated one-hour acceptance remains. |
| Intelligent ambient seam selection and transitions in a long-form edit | BLOCKED BY SPECIFIC PREREQUISITE | The loop assesses the existing seam. Automatic cut selection and transition rendering need implementation and qualification. |
| Native A14B 49, 81, 121 and 161-frame presets on 4 × RTX 4090 | LIVE AND VERIFIED | 49 landscape and 720p, 81 vertical, 121 landscape and 161 compact vertical. |
| Native 193 frames on 4 × RTX 4090 | LIVE AND VERIFIED | Decoded 193 frames at 16 fps, RTC GPU placement verified, and deployed compact vertical preset confirmed. |
| Native 241-frame vertical preset | LIVE AND VERIFIED | The four-RTX 4090 physical test finished 15.0625 seconds, decoded every frame and released the reservation. Agent `0.4.34` enables the exact tuple. |
| Native 321-frame vertical preset | LIVE AND VERIFIED | The four-RTX 4090 physical test finished 20.0625 seconds, decoded every frame and released the reservation. Agent `0.4.34` enables the exact tuple. |
| Wan T2V-A14B on 5 × RTX 5080 and 6 × RTX 5080 through the commercial managed workflow | LIVE AND VERIFIED | Managed physical generation, cancelled worker reaping, Stop/Start and signed quote tests passed. |
| Creative model expansion across Ada and Blackwell | LIVE AND VERIFIED | Qualified FLUX.2 Klein variants on RTX 4080, 4080 SUPER and 5080. |
| Qwen-Image-Edit, additional FLUX/Wan variants and missing same-host GPU counts | BLOCKED BY SPECIFIC PREREQUISITE | Candidate-specific licensing, partitioning, physical evidence and release review. |
| Instance rate, included CPU/RAM/SSD, balance, state and estimated remaining runtime | LIVE AND VERIFIED | Existing commercial console and immutable billing snapshots. |
| Per-job cost/processing time based on measured data | LIVE AND VERIFIED | Supported Creator Studio estimates are separate from the complete READY billing interval. |

[Creator Studio completion detail](PHASE_22_1_CREATOR_STUDIO_FINAL_COMPLETION.md) · [Physical demo and voice checks](PHASE_22_CREATOR_STUDIO_PRO_REPORT.md)

## Advanced AI and training

| Requirement | State | Evidence or prerequisite |
| --- | --- | --- |
| Commercial small, medium and 70B-class chat/coding/reasoning models | LIVE AND VERIFIED | Exact model scopes are discoverable from Apps, including previously verified Qwen 2.5 72B options. |
| Very large 100B–120B, additional general models and document/vision workloads | BLOCKED BY SPECIFIC PREREQUISITE | Per-model license, runtime, resource and actual input capability qualification. |
| Embeddings, reranking and structured output capability expansion | BLOCKED BY SPECIFIC PREREQUISITE | Exact runtime, endpoint and benchmark evidence required. |
| Existing tensor/pipeline, independent replicas, streaming, batching and measured performance | LIVE AND VERIFIED | Existing scopes distinguish single distributed models and independent replicas. |
| Qwen3 32B TP2 on two RTX 4080 SUPERs | LIVE AND VERIFIED | The signed vLLM 0.36.0 image passed streaming, eight concurrent requests, context and token limits, Stop/Start and cleanup. The signed commercial offer is $0.40/h. |
| Qwen3 14B TP2 on two RTX 5080s | LIVE AND VERIFIED | The signed vLLM 0.36.0 image passed streaming, eight concurrent requests, context and token limits, Stop/Start and cleanup after the scheduler fix. The signed commercial offer is $0.54/h. |
| Tensor parallel size 5 or 6 for Qwen 2.5 72B AWQ | NOT FEASIBLE, WITH TECHNICAL EVIDENCE | 64 attention heads do not divide across 5 or 6 tensor-parallel ranks. |
| Five-card Qwen 72B pipeline and additional Blackwell large distributed scopes | BLOCKED BY SPECIFIC PREREQUISITE | Five-stage RTX 4090 is historical internal evidence. Cross-NUMA RTX 5080 NCCL remains unqualified. |
| Playground model selection, streaming multi-turn, system prompt, stop, regenerate and sampling | QUALIFIED BUT NOT YET LIVE | Managed cold physical streams passed on the replacement Ollama runtime. Authenticated commercial browser gate for the updated workflow remains. |
| Playground formatting, safe copy, history persistence and input/output performance metrics | QUALIFIED BUT NOT YET LIVE | The Blackwell candidate persisted and cleared history and returned measured stream metrics. Updated authenticated browser acceptance remains. |
| Playground image/file inputs and structured controls | BLOCKED BY SPECIFIC PREREQUISITE | Needs qualified multimodal capabilities and bounded file processing. |
| Instance-scoped API keys, one-time secret display, hash, expiry and revocation | BLOCKED BY SPECIFIC PREREQUISITE | Needs an authenticated key service linked to account, instance and lifecycle state. |
| OpenAI-compatible instance endpoints, streaming, discovery, limits, usage and public examples | BLOCKED BY SPECIFIC PREREQUISITE | Existing services bind to loopback. Account scope and secure authorized routing need implementation and live verification. |
| Dataset JSON/JSONL/CSV validation, preview, field mapping, duplicate/invalid reporting and split | LIVE AND VERIFIED | Published guided profiles exercised real dataset validation against the deployed managed runtime. |
| Token-length statistics for the fixed, pinned chat template | QUALIFIED BUT NOT YET LIVE | Candidate validation and actual checkpoint/resume passed on RTX 4080 SUPER. |
| Parquet and selectable chat templates | BLOCKED BY SPECIFIC PREREQUISITE | Needs bounded parser and approved schema/template combinations. |
| Guided setup from objective/model and dataset through qualified quote/deploy | IMPLEMENTED BUT NOT QUALIFIED | Apps and signed quotes work. Dataset configuration is currently inside the candidate retained workspace after deployment. |
| Guided single RTX 4080 SUPER QLoRA and single RTX 5080 LoRA | LIVE AND VERIFIED | Deployed managed runtime passed on both hosts. Live Apps navigation verified both signed quotes. |
| Guided simple and advanced bounded rank, rate, seed, length, split and checkpoint interval | IMPLEMENTED BUT NOT QUALIFIED | Implemented options with server validation. The complete account-scoped browser flow has separate acceptance. |
| Advanced batch, accumulation, alpha, dropout, target modules, optimizer, warmup and other tunables | BLOCKED BY SPECIFIC PREREQUISITE | Needs exact per-runtime resource and parameter qualification before customer exposure. |
| Commercial CLI LoRA/QLoRA, signed pinned image and exact GPU visibility | LIVE AND VERIFIED | Both Qwen3 0.6B terminal scopes published with signed quotes. |
| Distributed two-RTX 5080 LoRA with checkpoint recovery | QUALIFIED BUT NOT YET LIVE | DDP measurement on two same-NUMA RTX 5080s. |
| Qwen3 4B Instruct 2507 terminal LoRA on one RTX 5080 | LIVE AND VERIFIED | Exact signed scope at $0.27/h with measured checkpoint restore and fresh-process adapter reload. |
| Qwen2.5 7B Instruct terminal QLoRA on one RTX 4080 SUPER | LIVE AND VERIFIED | Exact signed scope at $0.20/h with measured 68.11 tokens/s after recovery and fresh-process adapter reload. |
| Public QLoRA/LoRA for remaining 1B–8B variants, 14B, 32B and ~70B, and full fine-tuning | BLOCKED BY SPECIFIC PREREQUISITE | Requires pinned weights, measured exact placement and a checkpoint and adapter test for each configuration. |
| Guided step, progress, loss, throughput, resumable checkpoints and artifact export | LIVE AND VERIFIED | Physical deployed guided runs with checkpoints and adapter downloads. |
| Live SSE dashboard, run comparison, GPU/CPU/RAM/temperature graphs and bounded logs | BLOCKED BY SPECIFIC PREREQUISITE | Candidate dashboard uses bounded status polling. The metrics stream and run-comparison product need completion. |
| Base-versus-adapter output and evaluation loss | LIVE AND VERIFIED | Same test prompt and evaluation split measured in deployed guided code. |
| Saved evaluation notes, repeatable multi-prompt comparison and run/version management | BLOCKED BY SPECIFIC PREREQUISITE | Needs durable evaluation and artifact-version records. |
| Safetensors adapter and configuration export, customer ownership, CLI reload | LIVE AND VERIFIED | Checkpoint and fresh-process adapter reload on the qualified terminal path. |
| Hosted adapter loading into eligible inference instances and permitted merged outputs | BLOCKED BY SPECIFIC PREREQUISITE | Needs runtime compatibility enforcement and redistribution checks. |

[Advanced AI completion detail](PHASE_23_1_ADVANCED_AI_FINAL_COMPLETION.md) · [Existing model and topology matrix](CROSS_ARCHITECTURE_MODEL_COMPATIBILITY.md)

## Shared commercial and operational requirements

| Requirement | State | Evidence or prerequisite |
| --- | --- | --- |
| Apps-first model selection, all exact configurations and signed quotes | LIVE AND VERIFIED | Existing Apps path lists qualified alternatives and uses the existing scheduler. |
| Unavailable offers retained, sortable list, group/location, verified metrics and recommendation | LIVE AND VERIFIED | Existing live Apps workflow and measured configuration ranking. |
| Separate hardware-first GPU Cloud entry and existing billing rules | LIVE AND VERIFIED | Existing resource guarantees, protection for stopped workspaces and signed immutable snapshots. |
| Cash, promotion, invitation, payment, invoice and restricted administration safeguards | LIVE AND VERIFIED | Established Founding Beta controls and previous preservation evidence. |
| Cross-account instance/file/gateway denial and origin/CSRF protections | LIVE AND VERIFIED | Existing authorized workspace and authentication regression suites. New features inherit scope only after release verification. |
| Physical device acceptance and authenticated owner workflows requiring MFA | BLOCKED BY SPECIFIC PREREQUISITE | Requires the approved owner session or physical device for the specific acceptance case. WebKit emulation is browser testing. |
| Independent audit, public launch and proof of GPU memory sanitization | BLOCKED BY SPECIFIC PREREQUISITE | Outside the sprint's commercial Founding Beta authority and independently reviewed gates. |
| Public documentation portal, screenshots, search and sitemap | LIVE AND VERIFIED | Existing Creator Studio and terminal training guides, benchmark pages and search index. |
| Published guides for commercially unavailable APIs and advanced guided features | BLOCKED BY SPECIFIC PREREQUISITE | Publish tested customer workflows after the corresponding release gates pass. |

## Final acceptance cases

| Case | State | Evidence or prerequisite |
| --- | --- | --- |
| A. Managed Wan T2V-A14B on five RTX 5080s | LIVE AND VERIFIED | Native generation and output verification, exact assignment, signed offer, cancellation, retained workspace, Stop/Start and miner restoration. |
| B. Managed Wan T2V-A14B on six RTX 5080s | LIVE AND VERIFIED | Same checks on the six-device placement, including the dedicated VAE. |
| C. Complete Creator Studio project with built-in voice and subtitles | BLOCKED BY SPECIFIC PREREQUISITE | The narrated and captioned physical project used an authorized imported track. Signed local preset voice delivery still needs licensing and runtime packaging. |
| D. Consecutive video extensions | LIVE AND VERIFIED | Deployed final-frame workflow and eight consecutive handoffs in the original Lantern Cove demonstration. |
| E. One-hour ambient audio and video export | QUALIFIED BUT NOT YET LIVE | One-hour signed runtime decode and shorter deployed route acceptance passed. An authenticated customer-session one-hour export remains. |
| F. Advanced creative post-processing | LIVE AND VERIFIED | The signed CPU worker passed four A/V tests. The deployed guided path generated a native clip and exported both post-processed profiles. |
| G. Commercial TP2 Qwen3 32B inference | LIVE AND VERIFIED | Exact Ada same-NUMA profile on signed vLLM 0.36.0 passed physical inference and lifecycle checks. |
| G. Commercial TP2 Qwen3 14B inference | LIVE AND VERIFIED | Exact Blackwell same-NUMA profile on signed vLLM 0.36.0 passed physical inference and lifecycle checks after the scheduler rollout. |
| H. Updated AI Playground streaming and history | QUALIFIED BUT NOT YET LIVE | Real bounded Blackwell stream and workspace history test passed. Updated customer browser path remains. |
| I. Authenticated public instance inference API | BLOCKED BY SPECIFIC PREREQUISITE | Needs a public gateway credential and ownership contract with bounded forwarding. |
| J. Instance key revocation | BLOCKED BY SPECIFIC PREREQUISITE | Depends on the account-scoped key service and fail-closed in-flight revocation. |
| K. Guided dataset validation and training | LIVE AND VERIFIED | Both deployed runtimes completed training and signed quote tests. Owner-authenticated browser acceptance remains. |
| L. Guided checkpoint restoration | LIVE AND VERIFIED | Physical Ada and Blackwell runs stopped after a checkpoint and resumed to the final step. |
| M. Export and load a compatible adapter | LIVE AND VERIFIED | Deployed guided adapter export and local inference, plus fresh-process terminal adapter reload. |
| N. Cross-account denials for new owner workflows | BLOCKED BY SPECIFIC PREREQUISITE | Existing ownership regression passed. Live verification requires two authorized Founding Beta test accounts. |
| O. Commercial financial preservation | LIVE AND VERIFIED | Each rollout compared protected financial state before and after the change. Qualification compute intervals use existing control-plane reconciliation. |
| P. Fleet and storage cleanup | LIVE AND VERIFIED | Successful physical records verify their own cleanup and unrelated miner placement. Final fleet sweep records aggregate state. |

## Releases and evidence

Founding Beta lists **75 qualified configurations across 25 models**, with 22 models deployable at the time of the snapshot. The public catalog includes 31 model entries. The commercial backend is `apps-compatibility-a0edaf6`, the scheduler is `numa-restart-b5ccf1d`, the workspace gateway is `creator-studio-pro-9aeb09f` and the documentation bundle is `creator-training-docs-0542ced`. The agents are `0.4.32-training-ada`, `0.4.34-wan-long-native`, `0.4.30-wan-blackwell` and `0.4.32-training-blackwell`. [Commercial release](evidence/phase22-1/production-commercial.json) · [Snapshot of all model configurations](evidence/phase23-1/fleet-model-compatibility.json) · [Scheduler release](evidence/phase23-1/production-control-numa.json) · [Gateway release](evidence/phase22-1/production-gateway-frames.json) · [Documentation release](evidence/phase22-1/production-documentation-qualified.json)

The backend regression ran 593 tests with 20 skips. Separate PostgreSQL integration passed all 16 tests, and the same-NUMA Stop/Start regression reproduced the failure on the previous scheduler and passed on the replacement. Both frontend builds and validation of 41 articles, 86 sitemap URLs and 59 code examples passed. The repository scan reported zero HIGH/CRITICAL findings and zero secret detections. Chromium exercised the live signed quotes and accessibility on four emulated viewport sizes. The guided training and Creator Studio fixtures each passed eight viewport/theme combinations. The current WebKit binary requires a missing system library. [Live Apps browser](evidence/phase22-1/apps-browser.json) · [Commercial quote browser checks](evidence/phase22-1/commercial-browser.json) · [Training Studio browser fixture](evidence/phase23-1/training-browser.json) · [Creator Studio browser fixture](evidence/phase22-1/creator-browser.json) · [Live documentation browser](evidence/phase22-1/docs-browser.json)

The final fleet sweep recorded four online hosts, 20 healthy mining GPUs with accepted shares, zero remaining GPU claims, zero orphan claims, zero unreleased test workspaces and zero new NVIDIA Xid errors. The 28 recorded usage intervals were closed, with zero duplicate or overlapping intervals. Twenty-six test instances terminated and the two earlier failed provisioning attempts had released storage. Power limits and the mandatory storage reserve passed on all hosts. Production deploys preserved protected services and financial state. [Final fleet and reconciliation](evidence/phase22-1/fleet-final.json)

For owner acceptance, open Apps after normal Founding Beta authentication. Select either guided Qwen3 0.6B offer and use the accepted signed quote. Open **Training Studio** after READY. Upload an authorized JSONL dataset, validate it, checkpoint and stop a short run, resume, download the adapter, and reopen the same workspace after Stop/Start. On the Wan TI2V 5B offer, preview both clip frames, append a continuation and save a captioned MP4 with authorized narration. Open the same authorized workspace on a physical phone and exercise the controls and download. A second authorized test account should receive a denial when opening the first workspace. Existing GPU-hour billing applies to customer-session actions.

Implementation milestones include `cdd1bd7` for managed Wan and guided training, `4f40618` for long native durations, `b5ccf1d` for qualified NUMA placement, `46af1ef` for ambient duration presets, `c674722` for signed inference and terminal training qualification, and `9aeb09f` for native frame previews.

[Phase 22.1 evidence](evidence/phase22-1/) · [Phase 23.1 evidence](evidence/phase23-1/)
