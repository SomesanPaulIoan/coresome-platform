# Coresome Video Studio · Founder review

31 December 2026 UTC · Private engineering candidate · **Hold commercial release**

## Start with the films

Extract the complete review ZIP and open **index.html** in Chrome on your Mac. Everything in the room runs locally. Choose a film or comparison, press Space to play, use the arrows to step and drag the comparison handle. A and B show the full picture. Use **Open B** to inspect the delivered file at its original resolution. Save timecoded notes before closing the page. The source files require no player installation beyond an H.264-capable browser or QuickTime.

Start with **Soleil**, then compare it with **Exit breakdown**. Compare **Azure** with **Azure · digital framing**. The first is a deliberately uncorrected automatic production. The second uses the same scene selection and sound mix, with three authored moves inside the recorded frames. Compare the villa spot with the direct captures in **Resolution and motion**. The **Failures and holds** section retains rejected shots. The browser recordings use a numbered test film for frame verification.

The strongest engineering results are complete retiming, deliberate selection at export, owner-checked image transfer and measurable control over framing. The most important unresolved problems are generated movement, identity under occlusion, architectural stability and the cost of reliable Full HD. No live release, model cache, product price, customer entitlement, thermal limit or mining policy was changed.

## What changed in the editor

- The source range is a half-open interval of native frames. The original implementation changed the source traversal speed while keeping the same number of project ticks. At half speed the old out point ended playback after just half the footage. The new implementation stores the exclusive source out separately, divides the source interval by the rate, rounds once on the project clock and moves subsequent clips. Repeated changes use the saved range. Intentional dissolves retain their overlap. A failed edit leaves the previous document intact.
- Picture and linked audio now share the cut, speed and trim across splits, duplication, replacement and undo/redo. Each export uses the same interval and absolute 48 kHz sample boundaries. WSOLA time stretching preserves pitch, with two stages for the extreme rates. A freeze mutes linked audio. Independent music beds retain their authored duration. The browser requests pitch preservation and waits for decoded frames while seeking. The renderer pins multi-frame endpoints within each cut and bounds interpolation to the source selection.
- Legacy saves without an explicit out point can be ambiguous. Their current trim is preserved. **Use through last frame** recovers the full remaining source when a previous speed edit already truncated the range. Quantization still applies to fractional durations. A single-frame delivery cannot show two distinct endpoints. The existing five-minute timeline limit remains. Speed changes alone do not request an AI model.
- The asset bin shows duration on the preview and moves technical metadata behind Clip options. Original uploads and stems remain available through filters. Picture replacement keeps duration and speed, rejects a short replacement and offers picture-only or replacement with linked sound. The server validates selected clip IDs against the saved revision. Selected clips render in timeline order with hard cuts and optional linked audio. Complete timeline export retains the wider mix, overlays and transitions. Choosing a clip is independent of playhead position.
- **Move within frame** pans, tilts or zooms through a 1–25% digital crop with four easing choices. Splitting preserves the two subranges of the same path. It creates no new perspective or parallax. The separate generation controls show the camera language added to the submitted prompt. Actual generation may ignore it. Extension still uses the original source frame in the product.
- The existing transfer gateway issues a fresh owner-bound receipt for the active account. In an enabled workspace, export an editable Image Studio project, open **Assets → From Image Studio**, select up to eight originals and choose **Use as reference**. The server verifies the manifest, account, all content hashes, selection, PNG dimensions, storage headroom and destination. Changed or conflicting files are refused. Only referenced asset entries are eligible. Uploaded archives retain their metadata and exact selected PNG bytes remain in Inputs. Existing conditioning makes a working copy up to 2048 px. The input limits are 16 MiB and 4096 px per side. This transfers asset originals, without flattening text, layer effects or masks. It requires the user to carry the signed archive between their own rentals. No cross-host mounts or owner overrides were introduced.
- Camera and tempo instructions, temporal review warnings, a bounded private Director experiment, comparison tools and reproducible qualification scripts are included. Release control is unchanged. The two editions remain Essential on one RTX 4080, 4080 SUPER, 5080 or 4090, and Pro on exactly four RTX 4090s at $1.40/h or five RTX 5080s at $1.35/h. Their 96 and 80 GB are sums of device-local memory. A single inference worker cannot address that sum as one device.

## Retiming evidence

The test source is ten seconds at 24 fps. Each picture encodes its index. The final green picture is 239. A 440 Hz tone includes a level cue at source second five. Every delivered picture was decoded in order, compared with its expected index and checked for presentation time. Audio and video start at zero and end together across the matrix. Positive cue offsets mean late.

| Speed | Measured seconds | Pictures | First–last | Cue offset ms | Pitch Hz |
|---|---:|---:|---|---:|---:|
| 0.25× | 40 | 960 | 0–239 | 7.23 | 440 |
| 0.5× | 20 | 480 | 0–239 | 2.98 | 440 |
| 0.75× | 13.3333 | 320 | 0–239 | 2.92 | 440 |
| 1× | 10 | 240 | 0–239 | 0.19 | 440 |
| 1.5× | 6.6667 | 160 | 0–239 | 1.67 | 440 |
| 2× | 5 | 120 | 0–239 | 2.10 | 440 |
| 4× | 2.5 | 60 | 0–239 | −3.19 | 440 |

Three trimmed clips at 0.5×, 1.5× and 2× produced 240 pictures at 30 fps over eight seconds. Decoded boundaries were 48–95, 144–215 and 24–119. No excluded audio marker leaked through. A separate real import survived a queue close and reopen and a sealed project export and restore into a fresh test workspace. The restored render decoded all 480 expected pictures and the cue within 50 ms. This is process and project persistence evidence. Physical Stop/Start with saved work still needs a rental test.

All six final browser sessions used an isolated real CPU queue with a 1440 × 960 or 390 × 844 viewport. Chrome 158, Firefox 141 and WebKit 26 each exercised ten sequential changes, undo/redo, save/reload, timed playback, split, consecutive copies, selection while viewing a different clip, replacement and linked sound. Each session produced three checked MP4s, including a 20 s timeline, a silent 5 s selected range and a 161-picture eased pan. Comparing the canvas with decoded frames 0, 80 and 160 of the pan at 192 × 108 yielded mean absolute RGB differences of 1.98–3.37 levels out of 255. The image transfer walkthrough used an already uploaded archive with a local test receipt and two real Soleil candidates. The chosen PNG matched byte for byte and one animation reference was created.

Desktop Chrome additionally played all seven rates uninterrupted to picture 239. Its 0.5× run took 20.092 s with startup. The six half-speed sessions took 20.218–21.158 s including startup and buffering. The encoded file duration is exactly 20 s. The browser transport clock and decoded frames can diverge during playback, especially at high speed. At 4× the 95th percentile source-clock difference was 169 ms, equivalent to about 42 ms of playback. This is not a measurement of acoustic lip sync. Headless audio used virtual output. Physical phone, Safari hardware, actual speakers and assistive-technology qualification remain open. Early WebKit seeking failures and a missing audio sink in the isolated lab preceded the successful reruns. The UI test intercepted the final generation request after checking the actual prompt and before inference.

## Creative and model findings

The [frozen protocol](PHASE_29_8_GATES.md) predates the new physical runs. A formal visual pass requires two independent reviewers. This campaign has one engineering review and no two-reviewer accepts. Results below include playback, sampled frame inspection, decoded motion and measured timing. A low warning count does not prove a good shot.

| Internal Pro canary | Requested clips | Complete | Wave seconds | Ready seconds | Peak MiB on one board | Mean reported GPU use | Cost |
|---|---:|---:|---:|---:|---:|---:|---:|
| 4 × 4090 | 4 | 4 | 223.20 | 246.83 | 19,596 | 73.57% | $0.095990 |
| 5 × 5080 | 5 | 5 | 278.78 | 309.11 | 14,366 | 67.00% | $0.115916 |

Each worker used one assigned device. The waves completed 1.08 and 1.08 shots per worker-wave minute across the rental, with 44.7 and 55.3 GiB peak container memory. Reported utilization is sampled driver telemetry. Maximum temperatures were 67 and 74 °C. These were cold independent jobs. Their mixed resolutions, different prompts and extra 5080 interior make a direct speed ranking inappropriate. Cost per completed clip was $0.0240 and $0.0232. Cost per accepted scene is undefined. Worker reuse for video, distributed denoising and sustained warm throughput remain unproven.

The prior matched pilot rejected two of five on each configuration. The new pilot isolated flow shift 8 → 5 on both failed architectural prompts, preserving the reference, seed, guidance 5, 16 UniPC steps, simple schedule and 1280 × 736 × 121 grid. The median luma reversal metric fell from 19.859 to 13.108 on 4090 and 19.889 to 12.372 on 5080. The facade still collapses. The blue-hour request produces a shrinking building and border artifacts. Perimeter tracking estimates −29.13% and −33.08% expansion. The 5080 comparison crosses hosts. On both shapes the orbit deforms the perfume cap and the text-only beach shot sends four subjects away from the lens. All four shared shots on each shape are held. The fifth 5080 interior is usable as quiet coverage but fails the requested dolly. The new reversal warning catches the severe facade wobble. It misses subject count and the dusk composition error. No new quality preset is justified.

No new native Full HD inference was charged this phase. The room preserves both 29.7 direct five-second samples at 1920 × 1088 and the staged 241-frame 4090 sample. Removing four rows at top and bottom preserves the 1920 × 1080 grid. The earlier paired shots took 670.1 and 816.5 seconds on individual lanes. Ten-second memory pressure, interrupted attempts and the untested 5080 ten-second case remain material risks. Preserve the crop records and inspect each VAE window boundary before admitting any direct profile. No native 4K claim is made.

### Continuation and automatic production

Four new Image Studio candidate photographs took 32.45, 2.12, 2.09 and 2.11 seconds on one 4080 SUPER. I selected the first. Wan 2.2 generated the first 1024 × 576 take in 160.85 s and three successive nine-frame-history windows in about 174.8 s each. Each adds 120 new frames at 24 fps after discarding its conditioning interval. The soundtrack was generated locally using ACE-Step and a 120 BPM request. The 15 s cut uses Detail 1 for 1080p. The original 20 s cut is retained. The fourth window stretches the central subject around 1.88 s into the take. The first three retain three adult subjects, with weaker framing and foot visibility as the camera gets closer. A stronger three-person result than the text-only clip does not isolate a causal effect of the reference because the seed and hardware changed too.

| Requested instruction | Evidence and hold |
|---|---|
| Continue walking in the same direction | The trio advances toward camera. Inspect gait and facial stability. |
| Gradually slow down | Shorter steps are not established reliably. |
| Continue the existing camera rotation | No independently qualified rotation. Check parallax and angular velocity through the join. |
| Follow the subject | Partial backward tracking with increasing subject scale. |
| Move the camera farther away | Failed on the second window. The framing tightens. |
| Let the subjects naturally exit the frame | First cut rejected. Compare the follow-up attempts. |
| Continue the previous scene into a new environment | No qualified environment transition. Preserve subject and motion through the transition in the next campaign. |

**Azure** is the automatic 30 s draft. I supplied six existing reference options, the brief, the three-pair template and a two-retake ceiling. A local planning pass, reference selection, shot generation, history, review, retries, score, surf, color, title and assembly ran without manual shot selection. I launched the local finishing script after the rental closed. The planner had to match the prior plan, asset hashes, planner code and pinned model revisions before reusing prior SigLIP scores. It selected references 4, 5 and 0. This is a narrow cached case. A different brief needs a live approved ranker. The first attempt failed to load a dependency and is charged in the accounting. The retry produced six first takes plus two replacement takes. Five first takes were flagged as nearly static. Both replacement scores cleared, while three of six chosen takes still have warnings. Automatic assembly is coherent but too still for release.

In the alternative cut, the same decoded inputs receive an authored crop path across each pair of shots. Between frames 16–231, measured expansion rose from 0.91% to 18.38%. Across 248–471, horizontal displacement changed from +0.04% to −8.89%. Across 488–629, expansion changed from −0.07% to −7.78%. The fit found support in all sampled windows. These are image-space estimates. The original draft is unchanged and the second edit is clearly labeled.

## Restoration and editing

The enhancement sequence uses frames 0–119 of one verified 832 × 480 Wan take. Every delivery uses the same center framing. The wipe applies the same crop for display. The A file retains its whole source. Detail 1 is the local spatial model. RIFE estimates intermediate pictures between actual adjacent samples, with boundaries checked by the existing compositor. Ordinary speed adjustment never invokes either model.

| Delivery | Duration | Pictures | Intermediate pictures | Local CPU seconds |
|---|---:|---:|---:|---:|
| Detail 1 at 1080p24 | 5 s | 120 | 0 | 40.61 |
| Detail 1 at 2160p24 | 5 s | 120 | 0 | 47.30 |
| Detail 1 and RIFE at 2160p60 | 5 s | 300 | 238 | 167.59 |
| Half speed at 1080p30, RIFE | 10 s | 300 | 238 | 79.38 |
| Half speed at 1080p60, RIFE | 10 s | 600 | 476 | 150.15 |

The half-speed studies use conventional spatial resizing. The last source picture occupies its own presentation interval. At higher delivery rates this includes two or four endpoint holds across the above interpolated files. No extra time is appended. The native source, encoder metadata and model counters accompany each comparison. These are engineering outputs. No hardware enhancement profile has been promoted.

### Does the result recover information?

I tested against known source pictures using a direct 4090 lagoon shot and a separate direct 5080 curtain shot. For each, the reference is 120 pictures cropped from 1920 × 1088 to 1920 × 1080, encoded at CRF 10. The damaged input was reduced to 960 × 540 and encoded at CRF 31. Four methods reconstructed 1080p at the same CRF 16. The temporal method warps both neighbors to the current frame, rejects inconsistent forward/backward flow, bad residuals, disocclusions and low-support boundaries, blends supported samples, then runs Detail 1. A second experiment limits that correction to textured regions. It uses the original compressed input in a new pass.

| Sequence and method | Luma PSNR dB ↑ | 8 × 8 block SSIM ↑ | Temporal error ↓ | P95 temporal error ↓ |
|---|---:|---:|---:|---:|
| Lagoon · Lanczos | 26.5789 | 0.739135 | 10.28982 | 11.28460 |
| Lagoon · Detail 1 | 26.5505 | 0.738222 | 10.31483 | 11.29790 |
| Lagoon · Aligned Detail 1 | 26.6044 | 0.739535 | 10.18574 | 11.19560 |
| Lagoon · Texture blend | 26.5853 | 0.738773 | 10.24140 | 11.23535 |
| Curtain · Lanczos | 40.2155 | 0.962737 | 0.41526 | 1.14871 |
| Curtain · Detail 1 | 40.1266 | 0.961832 | 0.41566 | 1.14167 |
| Curtain · Aligned Detail 1 | 40.1200 | 0.961785 | 0.41349 | 1.06871 |
| Curtain · Texture blend | 40.1840 | 0.962655 | 0.41525 | 1.14817 |

Temporal error is the average absolute first difference of reconstruction error in gray levels over 119 adjacent pairs. The aligned pass modestly improves the moving lagoon on all three averages. On the curtain, temporal error decreases but spatial fidelity is lower than Lanczos. Blending recovers some of that loss and gives up most of the stability gain. There is no evidence for a universal Maximum Detail preset or face restoration claim. Two short sequences cannot establish performance on faces, architecture, occlusion, rapid motion or noisy customer footage. No artificial sharpening is counted as recovered detail.

**Selective editing.** One point at (381, 256) on the right boat seeds a high-contrast tracker for 33 frames. A real Bernini-R clean plate from 29.7 replaces only the feathered region. The maximum mask covers 1.255% of the frame. The bright hull count fell from 3,460 to zero and the left boat remains. Zero pixels outside the feather changed before H.264 compression. This test assumes a distinctive white hull. It does not qualify generic segmentation, tracking through occlusion or arbitrary prompt editing. The room also preserves the original removal, insertion, stopper, recolor, day/night, product and background pairs. Insertion drift, hand contact and unrequested lighting changes remain visible. Earlier VACE experiments are retained as originals.

## Model and service limits

The [model review](PHASE_29_8_MODELS.md) and [revision register](evidence/phase298/model-cards.json) separate upstream declarations, repacks, model use, attribution, hosted access, runtime dependencies and outstanding evidence. A download or permissive code license alone cannot authorize a checkpoint. No additional commercial model rights were inferred. Unverified stacks remain outside customer controls. No paid generation service was used. Music was newly generated locally from descriptive prompts with no song reference or borrowed audio. Originality, likeness clearance, distribution and applicable codec rights still need release review.

This is a candidate for another internal round. It does not complete the entire requested roadmap. In particular, reliable native generation and editing, long continuous trajectories, general-purpose tracked edits, qualified restoration presets and the full automatic Director duration/category matrix remain open. No added customer-facing native Full HD, enhanced 4K or interpolation claim is authorized. The customer delivery path tested here is H.264/AAC MP4 plus the existing signed project mechanism. No new in-app WebM, MOV, audio-only, still-sequence or all-assets ZIP exporter was qualified. Offline review ZIPs and browser recordings are separate artifacts. No additional host-level recovery or commercial controls were deployed.

## The creative cuts

**Azul** runs 30 seconds at 1920 × 1080 and 24 fps. Its 720 pictures cover the lagoon approach, treetops, facade, pool, salon, curtain, rooms and dusk. I combined the direct renders with the new 5080 salon shot, fit the sources to the delivery frame, added four digital moves using the timeline compositor, then graded, mixed and titled the spot. The architecture and room layout are suggestive of a shared location. Their physical correspondence is unproven. This is a mixed-resolution edit.

**Néroli** runs 15 seconds at 720 × 1280 and 24 fps. The first 29 frames of the 4090 orbit lead into silk, fruit, petals, resin and 107 frames of the new amber take. The closing bottle stays much steadier at the expense of the requested arc. I chose the trims and the four digital moves. Compare the full orbit with the closing take before judging product consistency.

**Soleil · island cut** is a 20-second editorial alternative. It plays three successive five-second windows and cuts to a generated aerial under the end title. There is no continuous subject exit in this version. All the source clips, including failures, are available in the full room. The accompanying 15-second and original 20-second versions distinguish a tighter edit from a successful model continuation.

### Audio decisions and verification

The four scores use local ACE-Step runs. The mixes retain the separate WAVs. I measured attacks using positive spectral change at 5 ms intervals and checked repeating pulses by autocorrelation. These are diagnostic estimates. A strong percussion subdivision can be mistaken for a beat.

| Film | Requested BPM | Strongest candidate | Correlation | Decision |
|---|---:|---:|---:|---|
| Azul | 96 | 95.24 | 0.621 | Trim 400 ms from the music head. Average attack strength at the seven cuts rose from 1.048 to 4.172. |
| Néroli | 96 | 142.86 | 0.159 | No reliable global pulse. Shift three cuts by one or two frames. Across five cuts the mean rose from 2.476 to 4.511. |
| Soleil | 120 | 120 | 0.797 | Keep the joins at 5 and 10 s. |
| Azure | 96 | 75.47 | 0.534 | Keep the automatic draft as generated. The score fades early, leaving ambience. |

Across these four delivered MP4s, 12 audible one-second windows correlated most strongly with the matching stem at 0 ms residual offset within a ±5 ms search. Peak correlations ranged from 0.9108 to 0.9999. The original late Azure probe at 27 s yielded 0.0228 as the music fell away. It is recorded as unmeasurable in the [audio evidence](evidence/phase298/rhythm.json), with an additional probe at 26 s. The test verifies local alignment where music is audible. It cannot certify musical originality, all beats, narration or device output latency.

## Continuation retakes

I ran six more shots on the 4080 SUPER. Under a static blue-hour instruction the building stays much steadier, with correspondingly little activity. A moving daytime take introduces a photographer. The restrained fragrance orbit retains the product better, but barely moves. One walking continuation loses the woman in coral. The rightward pan produces an extra figure and pink sky. A turn toward the water keeps the group better and shows some slowing. It misses the side-on view. The [coverage measurements](evidence/phase298/coverage.json) missed the disappearing subject.

A final matched study reused the same nine pictures of the third fashion take, seed 29843, prompt, 1024 × 576 × 129 target, simple schedule, 20 steps and shift 5. The baseline uses UniPC at guidance 5. The first new run changes only guidance to 3.5. The others change the sampler relative to that new run. All three decoded, cleared the picture of subjects and triggered a temporal warning near 0.50 s. Inspect the moment the rear subject passes behind the group.

| Sampler at 3.5 | Worker seconds | Peak MiB | Cumulative horizontal flow as % of width | Review |
|---|---:|---:|---:|---|
| UniPC | 175.10 | 12,976 | −104.30 | An extra head emerges between subjects around frame 33. Hold. |
| DPM++ 2M | 174.84 | 12,912 | −111.53 | Best candidate for the alternate ending. Abrupt crossing and exposure change. Check frames 38–52. Hold. |
| Euler | 174.09 | 12,912 | −85.00 | The center figure becomes translucent during the pass. Hold. |

The large signed displacement supports a rightward pan. Parallax, person motion and a moving horizon preclude treating it as calibrated camera rotation. The table covers one seed on one device. The [motion study](evidence/phase298/study.json) and full 129-frame takes are included. The 20 s alternate edit uses all 120 new pictures from DPM++ 2M. It demonstrates the improvement and retains the questionable crossing. No exit has two independent approvals. The island edit is the more conservative choice.

## Internal usage and safety

The frozen protocol records the reconciliation before any paid work. The [closing reconciliation](evidence/phase298/closeout.json) matches every trial interval against the controller by start, stop, count and seconds. These are internal Ready-time equivalents. No customer credit or payment was used. The nine attempts included one pre-Ready refusal and one failed Ready job. Seven produced media.

| Workload | Boards | Ready s | Internal USD |
|---|---:|---:|---:|
| Rig 2 · power-profile refusal | 4 | 0 | 0 |
| Rig 4 · paired wave | 5 | 309.111 | 0.1159165 |
| Rig 2 · repeat | 4 | 246.832 | 0.0959901 |
| Rig 1 · stills | 1 | 54.599 | 0.0030333 |
| Rig 1 · fashion | 1 | 740.952 | 0.0411640 |
| Rig 1 · failed automatic setup | 1 | 34.086 | 0.0018937 |
| Rig 1 · automatic draft | 1 | 904.841 | 0.0502690 |
| Rig 1 · additional coverage | 1 | 1,155.323 | 0.0641846 |
| Rig 1 · sampler comparison | 1 | 535.741 | 0.0297634 |

Opening allowance $0.431848864, consumed $0.402214564, remaining $0.029634299. Values above are individually rounded. The guard rounded down the opening cap and reserved an additional three minutes for shutdown. No further rentals were started.

**Rental cleanup passed. Fleet continuity is on hold.** All nine test instances terminated. All eight Ready intervals closed, covering 15 board intervals. No remaining test claim, orphan, open test billing, retained test storage or other active claim was detected. Rig 2's fifth miner retained its identity during both attempts. The five independent rental boards that were busy at the initial snapshot had completed their separate rental. They were excluded from unchanged-miner counts only after checking their authoritative interval and device assignments. The remaining four uninvolved active miners retained their original IDs. Nine adaptive limits differed between snapshots. No protection was overridden.

At 12:57:34 UTC there were 19 unique active miners with positive reported hashrate across 20 devices. **Rig 3, RTX 5080, alias a1b3d11aacd7eb7b, PCI address 81:00.0 at inspection**, was not part of this campaign. The controller recorded a persistent 79 °C at 252 W, then a critical 80 °C while mining at 12:46:43 UTC and an inspection latch at 12:46:48. The idle reading subsequently fell to 53 °C. Both the isolation and admission block remained set. Leave the card isolated pending physical inspection and the established supervised return procedure. The diagnostic closeout writes evidence and exits unsuccessfully while the fleet is below 20 active miners. The first reconciliation crossed the last rental shutdown. A new complete snapshot and a separate read of the controller confirmed the independent thermal hold.

A [second read-only snapshot](evidence/phase298/recheck.json) at 13:09:03 UTC still showed the same isolated card, 19 active miners with positive reported hashrate and zero claims or orphans.

The private trial client retries reads and idempotent termination after a connection loss. A timeout during creation is never blindly resubmitted. This improves the qualification harness. No change was made to production scheduler fencing, controller authority or worker lifecycle.

## Reopen the reported speed bug

For a new clip, select the picture, trim it and set **Speed**. The inspector shows selected source time and new timeline time. Scrub to the last frame. Confirm the next clip still starts where the cut ends. Independent music remains editable. For a previously saved half-speed edit, first confirm the intended out point. Use **Use through last frame** if the intended source extends to the end. Use **Relink original sound** when the original WAV is still present as one unlinked, non-looping clip at the same start on the audio lane. This action matches its trim and rate to the picture and retains its level. Undo and redo are available for both changes.

I reproduced the broken save with the actual old field layout. The picture stopped at 119 while the WAV advanced through ten seconds. An early recovery attempt also found that loading a project before the first queue snapshot could leave Speed disabled until the next selection. The inspector now refreshes when workspace capabilities arrive. [Three additional recovery sessions](evidence/phase298/recovery.json) exercised the repair in Chrome and Firefox at desktop width and WebKit at phone width. Each decoded export had 480 frames, first and last 0 and 239, exactly 20 seconds of audio and video, a 440 Hz tone and its marker at 10.002771 s. The old-cut recordings include the repair, undo, redo, subsequent rate changes and final exports. A deliberate unlink remains available. The editor never silently lengthens all older projects.

## Reproduction and rollback

The [test register](evidence/phase298/tests.json) lists 254 passing tests across 25 modules in 112.595 seconds. These include the editor, rendering, import, signed project restore, Image Studio regressions, commercial rules, thermal fixtures and failure handling. They do not qualify production hardware. Additional media evidence is stored alongside that register. See the [editor runs](evidence/phase298/browser.json) for the individual browser versions and decoded results.

Run from the candidate checkout in an isolated test environment with the validated local packages. Use fresh scratch paths and no live workspace. The following commands do not start a rental.

```sh
python -m unittest tests.test_phase298_retiming tests.test_phase298_quality tests.test_phase298_sampling
python -m scripts.phase298.retiming "$SCRATCH/numbered"
python -m scripts.phase298.browser "$SCRATCH/recovery" chrome 1440 "$LAGOON_MP4" --legacy
node web/e2e/phase298-screen.mjs "$EXTRACTED_ROOM" "$SCRATCH/screening" "0.5× speed"
```

The Python checks need PyAV, NumPy and Pillow. Use the repository Playwright installation and a test browser for UI work. The original signed trial receipts and verified local weights are required for experiments in `scripts/phase298`. The distributable evidence contains sanitized results. Private credentials and model weights are excluded. The `interpolation`, `reference_test`, `finish` and `motion` modules perform separate CPU experiments. `production`, `spots` and `rhythm` assemble or measure the commercial studies. The hardware harness is separate and requires an authorized operator and a fresh budget reconciliation.

**Rollback.** No production deployment or schema migration occurred. Keep the existing published releases and private entitlements in place. To reverse the candidate in staging, first drain the test queue, save signed project archives and make a protected copy of the isolated workspace. Retain the candidate runtime for edits that use the new range, linked sound or crop fields. Older clients may discard them. From a clean review branch at the recorded candidate tip, verify that the commits in `Review/Revision.txt` are the intended range. Use `git revert --no-commit 1dff185..HEAD` only on that isolated branch, rerun the previous suite, review the result and commit. If the branch also contains unrelated changes, revert only the listed candidate commits in reverse order. Restore the matching previous gateway and worker together on the staging environment. Reopen a copy of the baseline project, check access, preview and export. Leave all real rentals, storage, mining, power controls and unrelated services alone.

## Does interpolation reconstruct the missing picture?

I withheld every odd picture from 121 consecutive real pictures in each of three Coresome takes. Given only each pair of even neighbors, I predicted 60 missing midpoints with RIFE 4.26. Controls repeated the prior picture or averaged the two neighbors. All three methods had the same real endpoint pictures. Each file plays 120 frames at 24 fps. No resizing or new generation was involved. Scores were calculated on the withheld luma values before encoding. The [full scores](evidence/phase298/interpolation.json) include the source and checkpoint hashes, guard holds, worst missing picture and error over moving regions.

| Sequence | Repeat PSNR | Blend PSNR | RIFE PSNR | Better than repeat | Better than blend |
|---|---:|---:|---:|---:|---:|
| Walking | 25.071 dB | 28.728 dB | 33.193 dB | 60/60 | 60/60 |
| Crossing | 21.947 dB | 24.638 dB | 30.847 dB | 59/60 | 59/60 |
| Surf | 18.709 dB | 20.859 dB | 21.989 dB | 58/60 | 50/60 |

On the walking example, look at the hands and the contours of the legs at frame 119. Blending leaves a double outline. The interpolation is closer to the source. On crossing frame 25 the rear face is softer and partly hidden. Surf frame 27 is particularly difficult. Look at the palms, horizon and boat positions. The mean absolute luma error reaches 31.09 levels there. Even on this small set, interpolation loses to blending on 11 of 180 withheld frames. The room includes all nine comparisons under **Frame interpolation**. These measurements concern midpoints at one sampling interval. They do not prove accurate arbitrary-rate motion, solve source anatomy errors or justify always enabling AI. Ordinary speed changes stay independent.

## Screening evidence and downloads

The complete offline room contains 87 entries. The smaller Highlights archive contains 14 viewing copies, with a maximum frame size of 1280 × 720. The separate Speed archive keeps the original encodes for all rates, the paired last-frame comparison, consecutive trims and the three legacy repair recordings. A source comparison plays the ten-second input at half speed on A and the completed twenty-second file at normal speed on B. Open the individual file for its own sound. Extract a complete archive before opening its index. The three archives overlap by design.

Headless Chrome in offline mode reached the end of each of the 77 film, comparison and retiming entries across multiple passes. The ten full-length browser walkthroughs separately decoded to 14,030 pictures with increasing presentation timestamps. All entries were opened, sought and stepped. The room also tested its feedback download and narrow layout. No generated test verdict is counted as a human rating. The first long harness completed the media rows before a shutdown signal. Separate checks completed for the controls, titles, mobile layout and added media. See the [screening log](evidence/phase298/screening.json).

Across 83 primary playback observations, including repeats, the browser reported six dropped presentations in 25,401 counted frames. These are player counters including preroll and repeated decoder work. The original 4K60 and half-speed 60 fps pairs each dropped one picture in each of two passes. All 300 and 600 pictures respectively are present in the encoded files. The browser test ran muted. It measured player behavior separately from the PCM and waveform checks.

A comparison of the original 0.5× source with the 1× retimed export initially showed a 50 ms 95th-percentile clock difference. The muted side now converges gradually on the other player's clock, with a seek for gaps above 100 ms. The repeated test measured 8 ms on the full files and 7 ms on the compact copies. Using video-frame callbacks and expected display time, the respective 95th-percentile presentation offsets were 42 and 25 ms. These include the different sampling periods of the two sources. Use single-frame inspection for close calls. The files retain their original presentation rates.

## Release decision by gate

| Gate | Decision and evidence still needed |
|---|---|
| Retiming | Pass in the isolated editor and checked encodes. Keep the recovered-project test. Check real devices, browser audio and long material in staging. |
| Native Full HD | Hold. Zero new native attempts. Prior five-second and ten-second evidence is below the frozen sample floor. No 5080 ten-second result. |
| Camera and continuation | Hold. The authored crop path measures correctly. Requested physical camera motion, gait, occlusion and exits remain unreliable. |
| Visual acceptance | Hold. Nine complete Pro clips, no formal accepts. Four paired briefs failed on both shapes. The additional interior missed the move. No second independent reviewer. |
| Enhancement and editing | Hold. Specific improvement on the lagoon, regression on the curtain, one constrained 33-frame selective removal. No generalized mask, face or 4K qualification. |
| Automatic Director | Hold. One constrained automatic 30-second draft after a failed setup. Two bounded retakes. Three unresolved warnings. No general 15–120 s result. |
| Products and billing | Two editions and existing pricing unchanged. Trial receipts balance. Actual customer access, billing and Stop/Start require a staging pass on the eventual signed release. |
| Browser, accessibility and projects | Partial. Three engines at two widths, both color schemes across the matrix, three old-cut repairs and an owner-bound handoff. Hardware mobile, assistive technology, interrupted downloads and physical persistence remain open. |
| Worker and fleet safety | Hold. Recovery matrix incomplete, one failed provisioning attempt and one unrelated physical inspection hold. Zero orphan or open trial records. |
| Licensing and launch | Hold. Independent clearances, final dependency review, signed artifacts, security approval, both visual reviews and founder authorization are outstanding. |

## Next physical experiment

**Requested additional ceiling of $7.60. No approval assumed.** Allow at most 2 h 45 min of Ready time per configuration, $3.85 on four 4090s and $3.7125 on five 5080s, $7.5625 combined before rounding. Keep the residual allowance untouched unless explicitly allocated. Recheck signed eligibility, the ledger and thermal state before each start. Use only independently eligible boards under the established scheduler and normal release path. Never repurpose the inspection-held device.

Target three paired five-second waves and two paired ten-second waves per shape, subject to measured time and memory. Use the same seed list and reference assets on each. Include text, image, history-conditioned motion and a difficult human shot at a logged direct 1920 × 1088 grid. Compare first load with sequential reuse. Decode and inspect all joins, actual output dimensions and source endpoints. Capture per-device peaks, retries and every rejected take. Reserve cleanup time, end early on an unsafe result or approaching the cap and reconcile before any subsequent run. There is no assumption that a full parallel wave fits in host RAM. The experiment is intended to identify a viable direct profile or a reproducible failure boundary. Even perfect pilot results would fall short of the full commercial acceptance matrix.
