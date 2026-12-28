# Phase 25.2 Creator Studio closure report

28 December 2026 UTC · [Capabilities and customer instructions](CREATOR_STUDIO_FINAL_CAPABILITIES.md) · [Hardware and cost measurements](CREATOR_STUDIO_HARDWARE_BENCHMARKS.md) · [Acceptance matrix](CREATOR_STUDIO_FINAL_ACCEPTANCE_MATRIX.md) · [Independent review packet](CREATOR_STUDIO_SECURITY_REVIEW.md)

## Release decision

The restricted Founding Beta now has five complete Creator Studio profiles across two tiers. The two original approved accounts retain access. The temporary test grants have been removed from the commercial service and workspace gateway. Public enrollment remains closed. The separate thermal, listening, physical-device and independent-review findings below prevent unconditional sign-off.

| Product | New rentals with the unified editor | Hourly USD |
| --- | --- | ---: |
| Essential | 1 × RTX 4080 SUPER, 1 × RTX 5080, 1 × RTX 4090 | 0.20, 0.27, 0.35 |
| Pro | 5 × RTX 5080, 4 × RTX 4090 | 1.35, 1.40 |

The low-cost configurations passed with their existing signed runtime, a reviewed seven-vCPU and 16 GiB system memory package, and a device-specific list of permitted canvases and frame counts. The 4080 SUPER requires 20 steps and stays at 49 frames. An 81-frame handoff distorted the shoreline even on retry. The single 5080 also qualifies at 81 frames. On the paired 16 GiB tests the second board showed no material memory use above baseline. Both pairs remain withheld.

Both Pro options ran Wan 2.2 T2V-A14B FP8, I2V-A14B FP8, TI2V 5B, ACE-Step 1.5 Turbo and directed sound synthesis sequentially in one rental. Previous standalone offers retain their original scope. The three-engine 4090 rental was faster and cheaper per measured A14B pair. The five 5080s cost less per READY hour. See [measurements and limitations](CREATOR_STUDIO_HARDWARE_BENCHMARKS.md).

## Customer experience

The two cards show qualified capabilities, current configuration, price and the signed review action. The recommendation compares measured work within a compatible set. Occupied options remain visible. Review and launch each require an explicit customer action. Existing signed rates, scheduler authority, access policy and Stop/Start terms are unchanged.

| View | Prior release | Current build |
| --- | --- | --- |
| Desktop offers | [1440](evidence/phase25-1/browser/studio-1440-1.png) | [1440](evidence/phase25-2/browser/studio-1440-1RTX4080SUPER.png) |
| Mobile offers | [390](evidence/phase25-1/browser/studio-390-1.png) | [390](evidence/phase25-2/browser/studio-390-1RTX4080SUPER.png) |
| Editor checks | [Customer guide](CREATOR_STUDIO_EDITOR.md) | [Desktop](evidence/phase25-2/browser/editor-1440.png) · [Laptop](evidence/phase25-2/browser/editor-1280.png) · [Tablet](evidence/phase25-2/browser/editor-820.png) · [Phone](evidence/phase25-2/browser/editor-390.png) · [Long edit](evidence/phase25-2/browser/long-edit.png) |

Offer captures use authenticated production quotes. Editor layout captures use local playback and deliberately have no billable rate. The private evidence includes real production editor screens and recordings. This release improves focus retention, keyboard resizing, horizontal scrolling, measured progress, duration choices and identification of regenerated audio takes. At 184.58 seconds, the long edit retained 10,596 pixels of scroll and had eight clips visible. Chrome, Firefox and WebKit passed the [local checks](evidence/phase25-2/checks.json). The production workflow used Chrome.

## Production films

| Customer download | Essential · Salt and Sun | Pro · Above the Clouds |
| --- | ---: | ---: |
| Hardware | 1 × 4080 SUPER | 4 × 4090 |
| Original video takes | 12 | 15 |
| Conditioned handoffs | 6 | 8 |
| Timeline items including separate audio | 17 | 22 |
| 1080p24 frames | 578 | 776 |
| Picture length | 24.083 s | 32.333 s |
| Decoded audio end relative to picture | +2 ms | +8 ms |
| READY, including editing and recovery | 820.366894 s | 1,194.584454 s |
| Metered QA credit USD | 0.04557594 | 0.46456062 |

Both films were created in the production editor through customer controls. Browser automation entered prompts, selected shots, generated continuations, split and trimmed clips, adjusted transitions, added independent audio and branding, previewed the edit and downloaded the application render. The [numeric decisions](evidence/phase25-2/timeline-decisions.json) include source offsets, positions, gain, fades and two dissolves per film. Neither project uses looped audio. The first shot was split into two source ranges. A response timeout on Essential take nine was resolved by locating the already accepted job in the project queue. It was not charged or generated twice.

The native 832 × 480 canvas was cropped to 832 × 468 for 16∶9. The delivered H.264 MP4s are upscaled. A14B ran at 16 fps and TI2V at 24 fps. Each film decoded with sequential timestamps, no identical adjacent picture pairs and no trailing black frames. The music and effects were independently detected in both AAC stereo mixes. Review of contact sheets shows strongly saturated coastal colors in the Essential film and several slow-moving alpine shots in the Pro film. These are candidates for private review. No external publication took place.

The private review ZIP opens at **Start.html**. It contains both original downloads, thumbnails, generation provenance, technical measurements, contact sheets, screenshots, the six music briefs and separate effects. The separate Sources ZIPs include project files and original takes. The Workflow ZIPs include the selection, editor, Stop/Start and restored tabs in sequence. Account details are masked in dashboard recordings. Login is excluded. Browser recordings are silent. Play the MP4s to assess sound. No external editor assembled the films. [Recording checks](evidence/phase25-2/recordings.json) and the [production ledger](evidence/phase25-2/production-browser.json) identify the recordings and corresponding generation jobs.

## Persistence, transfer and sound

The signed projects remain bound to their creating accounts. Both marketing projects were produced before the final archive writer update. Their signed archives contain the linked sources and edits. The render and audio instructions for these two projects are supplied alongside the archives. The later writer includes the latest completed render and validated settings for linked generated music and effects. The first 4090 transfer test assumed an optional field on an earlier manifest. That test client failed after import and re-export. The corrected test passed from a new deployment through saving a new edit. The original run remains in all cost totals.

| Same-account browser transfer | Files | Timeline items | Result after reopening |
| --- | ---: | ---: | --- |
| 4 × 4090 → 5 × 5080 | 49 | 22 | Matched Pro sources and edit, saved a change |
| 4080 SUPER → 4090 | 39 | 17 | Matched Essential sources and edit, saved a change on the rerun |
| 4080 SUPER → 5080 | 39 | 17 | Matched Essential sources and edit, saved a change |
| 4090 → 5080 | 12 | 6 | Matched sources, edit, both audio recipes and MP4 hash, saved a change |

The other account's signed archive was rejected with HTTP 400 before confirmation. On all five accepted configurations Stop/Start returned the same MP4 bytes and project in one rental. The final single 5080 test also generated distinct replacement music and effects. The [audio review set](evidence/phase25-2/audio-review.json) includes a previous cinematic control and five current briefs. The environmental effects use a local Qwen3 planner driving procedural synthesis. No separately qualified neural effects model is offered. See [commercial license and component assessment](CREATOR_STUDIO_SECURITY_REVIEW.md).

## Production control and recovery

The audited starting commit was `50a2c8edaeef73b17911e65293a8b4fe4973a04d`. The [first release](evidence/phase25-2/release-activate.json) installed the restricted catalog and pilot. The [refined production release](evidence/phase25-2/refine-activate.json) pins web and gateway to `485340185bf0`. Agents on Rigs 1–3 received individually validated 0.4.56 Studio packages. Rig 4 remained untouched. The [release verification](evidence/phase25-2/promote-verify.json) checks current files, policy, five editor profiles, six transfer profiles including the existing standalone image path, backup and service health. The [activation receipt](evidence/phase25-2/promote-activate.json) records the protected-service identity comparison.

- **Regression.** All 679 tests passed with zero skipped against isolated PostgreSQL 17.12. Frontend and workspace builds passed. The documentation checks covered 41 articles and 62 code blocks. The [dependency record](evidence/phase25-2/checks.json) and [security packet](CREATOR_STUDIO_SECURITY_REVIEW.md) distinguish the raw container findings from the header-only dispositions.
- **Quotes.** [Fourteen authenticated signed reviews](evidence/phase25-2/quotes-refined.json) exercised both widths without launching compute. Separate customer sessions submitted real signed orders. The [post-release negative check](evidence/phase25-2/quotes-restricted.json) uses both QA accounts after removing their special access. An initial desktop quote wait timed out on the standalone five-5080 image row. The full retry passed all ten signed reviews across both viewport sizes. Neither account saw the new low-memory offers or the combined libraries. Neither submitted an order.
- **Money.** [QA account balances](evidence/phase25-2/reconciliation.json) fell from $17.14639534 to $16.23492196. Six deployments and twelve READY intervals consumed exactly $0.91147338 of authorized internal credit over 3,806.165793 READY seconds. This includes the earlier 4090 test client failure. The separate five infrastructure trials had $0.093814 of measured usage equivalent and zero customer charge. No top-up, new payment order or external inference bill was needed. [Database verification](evidence/phase25-2/financial.json) covers other usage, changes to other accounts' meters, unbilled closed intervals and open intervals.
- **Narration.** Five downloads with speech matched the signed projects' caption frame ranges. Comparing the mixed waveform to the original spoken sample gave a best lag of zero milliseconds in all five, with [correlations](evidence/phase25-2/narration-sync.json) from 0.918 to 0.992. The fourteen isolated WAVs have signal and sample peaks below full scale. These tests establish timing and signal presence. They cannot establish artistic quality or musical originality.
- **Listening levels.** [EBU R128 analysis](evidence/phase25-2/ebu-r128.json) measured Salt and Sun at −18.2 LUFS integrated, 3.1 LU range and −3.9 dBTP. Above the Clouds measured −22.0 LUFS, 14.6 LU range and −3.0 dBTP. The Pro mix has substantially greater dynamic range. Check the quiet sections on phone speakers. No mastering pass was applied outside Studio.
- **Concurrent mining.** The [per-service journal check](evidence/phase25-2/mining-sessions.json) found a continuous service session on the unallocated board in each main Pro generation interval. The fifth 4090 had 130 progress readings and 11 accepted shares. The sixth 5080 had 88 readings and 11 accepted shares. Their longest progress gaps were under 12 seconds. The check used stable UUID aliases and service invocation identity.
- **Release recovery.** The first promotion attempt encountered an inactive service during the final health check. Four socket relays briefly deactivated at 21:02:35 UTC, coincident with an unsuccessful scheduled public monitor check. They returned to active state the following second. The operator rolled back both grants. Both files were checked against the exact pilot bytes. Public site tests passed and the monitor succeeded at 21:03:22 UTC. The same release then passed preflight, idle checks, activation and verification without relaxing the checks. The public monitor succeeded again at 21:03:53 UTC. The post-release encrypted backup passed restore and replica verification at 21:04:55 UTC. The promotion used release evidence from commit `6788775d5707`.
- **Fleet.** [Final recovery](evidence/phase25-2/recovered.json) covers four online hosts, 20 individual miners with an accepted share in their current sessions, 11 terminated test instances, 17 closed test intervals, no open or duplicate intervals, no GPU claims, no retained test storage and no new Xid errors. The last Rig 3 miner needed a second observation window to produce its first accepted share. It was left running. The unaffected Rig 4 miner identity set and all per-board limits matched the baseline. [Public health](evidence/phase25-2/static-health.json) covers both protected websites, Creator Studio documentation and the expected anonymous HTTP 401.

Two [scheduled control-plane checks](evidence/phase25-2/control-check.json) exceeded the three-second overview timeout at 21:04:25 and 21:05:30 UTC. Database integrity remained OK. The next two checks passed at 21:06:32 and 21:07:34 UTC, measuring 1,991 ms and 894 ms respectively. These readings overlapped release verification and browser activity. The cause was not established. The timeouts remain an operational observation for latency monitoring. No thresholds or health gates were changed.

## Remaining conditions and next actions

1. **Cooling.** Rig 2 logged thermal slowdown on three boards during the observation window. One mining sample showed a −2 °C thermal margin with a 98% fan reading. None of the sampled browser jobs showed a thermal slowdown or electrical brake. Arrange physical inspection of airflow, fans and cooler contact before power tuning. Keep the approved 320 W ceilings. A controlled maintenance window and an isolated canary are required for disruptive recovery or power experiments.
2. **Subjective review.** Listen to the separate tracks and both finished films at consistent volume on headphones and speakers. Record any defects by timestamp, including musical resemblance, repetition, voice intelligibility, ambience and handoff artifacts. A human marketing and rights decision is still required. The supplied files are private.
3. **Devices.** Run the [physical checklist](CREATOR_STUDIO_FINAL_ACCEPTANCE_MATRIX.md#physical-device-acceptance-checklist) in Safari on Mac and on an actual tablet and phone. Cover screen reader, touch, rotation and audio resume. Browser viewports and the WebKit test engine cannot certify these devices.
4. **Security.** Commission independent review using the [assessment packet](CREATOR_STUDIO_SECURITY_REVIEW.md). Record findings, any remediations, independent rechecks and owner risk acceptance. Shared-kernel, NVIDIA driver and reassignment risks remain. Sanitization-sensitive workloads and unrestricted onboarding are excluded.

The [acceptance matrix](CREATOR_STUDIO_FINAL_ACCEPTANCE_MATRIX.md) distinguishes active, withheld, failed and external items. The verified release applies only to the listed configurations and existing controlled cohort.
