# Coresome Video Studio · 29.9 · Private founder review

## What to watch first

**Hold commercial release.** Both Pro configurations rendered five and ten seconds directly at Full HD. The third walking extension changed the cast on both. A different continuation added a fourth person. The platform can make a short, scored commercial from selected material, but the unrevised automatic production failed its brief.

Extract the ZIP on your Mac and open `index.html` in Chrome. It runs offline. Click a chapter to jump to the cut. Use Space to play, arrow keys to step, and the wipe handle or A and B to inspect a comparison. Open an MP4 directly in QuickTime for a single stream. The smaller Highlights package uses viewing copies up to 720p. Use the complete room for original samples, project recordings, separate scores, full-resolution pairs and enhanced 4K. The standalone guide contains the measurements and stills. It does not contain the films.

| Search in the complete room | What to look for |
|---|---|
| Casa Lume | 30 seconds. The island, entrance, swimming pool, linen, interior, surf and blue hour. The hand edit cuts away before a boat disappears. Compare Aerial fault. Look at the timber screens. |
| Verre | 15 seconds. The flower, warm glass, cap detail and tracked printing. Compare Orbit to see why only a small portion of the rotation made the edit. |
| Maré | 15 seconds. Three fictional adults, a digitally reframed two-window walk and a cut to the shore. Eight interpolated pictures ease the join. The film does not demonstrate a continuous exit. |
| Casa Lume · First assembly and Casa Lume · Director | One 30-second brief. Watch the early waterline and boat, then see the revision after the selection rules changed. The six-shot format, library, graphics and reference were prepared in advance. |
| Remove the yacht, Violet and Verre · 4090 | The retained water, arm reflection and lettering. These are guided local edits. Earlier generative object, product and background tests have their own dated labels. Inspect the failed seaplane insertion and finger contact. |
| Walking · UHD, Walking · 60 fps, Half speed, 4K master | Compare the very same source through different treatments. View the separate B file to judge UHD without a second decoder. The complete films are 24 fps. The 60 fps studies are short. |
| Exit 4090, Exit 5080, Follow 5080 | Review the junctions at 15, 15 and 5 seconds respectively. All three are creative failures despite completing the technical checks. |
| Studio and Retiming | Full browser sessions, the actual Studio timeline export, uncompressed mix, source clock and saved replacement. The studio export does not have the additional editorial finishing of the film. |

The full room has two device-masked review sheets. Ask each independent reviewer to open only their own `Review-A.html` or `Review-B.html` before reading the comparisons. Each shows every Pro original in a different stable order, with the request, context length, first selected frame, midpoint and last frame. Watch at normal speed and timecode the first defect. Use **Save notes** before closing the tab. **Open notes** restores the matching sheet without overwriting existing feedback. File inspection can reveal the hardware. This is a viewing aid, without reviewer authentication or proof of attendance.

## Direct generation on physical GPUs

The [sampling protocol](PHASE_29_9_PROTOCOL.md) and [release criteria](PHASE_29_8_GATES.md) remain in force. The [take register](evidence/phase299/benchmarks.json) links hashes, prompts, seeds, device measurements, delivery intervals, inference settings and temporal checks. There were 45 Pro takes from eight starts, 20 matched requests on each configuration and five additional 5080 takes. **45 of 45 decoded and met the internal direct-grid criteria. Zero technical failures. No independently adjudicated takes yet.** The denominator per cell is at most six against a required 20. No percentages from this pilot establish release reliability.

| Recipe and selected duration | 4 × 4090 completed / attempted | 5 × 5080 completed / attempted |
|---|---:|---:|
| Text, 5 s | 2 / 2 | 4 / 4 |
| Image, 5 s | 5 / 5 | 6 / 6 |
| Continuation, 5 s new | 5 / 5 | 5 / 5 |
| Text, 10 s | 2 / 2 | 2 / 2 |
| Image, 10 s | 5 / 5 | 6 / 6 |
| Continuation, 10 s new | 1 / 1 | 2 / 2 |

Wan 2.2 TI2V 5B sampled a 1920 × 1088 field on one device per scene. The direct delivery crop removes four rows at each vertical edge. No spatial enlargement. Ordinary source lengths are 121 or 241 pictures. The 10-second grid is [1,48,61,68,120]. The conform selects 120 or 240 pictures at 24 fps. A parent attaching to its next window ends on the exact conditioned picture. A continuation excludes all 9 or 17 history pictures. Source and delivery clocks differ by design. No exact adjacent luma repeats were measured in the Pro originals. Very low motion remains possible.

The direct samples, edited HD timeline outputs, and learned 2× 3840 × 2160 viewing masters are distinct. A digital crop, title, mask, dissolve or interpolated join is an edit. None of the UHD versions is native generation. The [nine film checks](evidence/phase299/films.json) include both rejected first edits. The complete UHD versions kept every audio packet and all 1,440 picture times across the three films.

## What changed in generation

Limiting the temporary feed-forward and rotary tensors to blocks of 24,576 tokens preserved full-sequence attention. On the matched 16-step island run the measured 4090 peak fell from 18,112 MiB in 29.7 to 9,460 MiB. The highest device reading across the dedicated ten-second wave was 9,724 MiB on 4090 and 9,408 MiB on 5080. Mixed sessions, concurrent preparation and other recipes reached higher peaks. These are sampled driver readings. The process-level allocations and stage peaks are separate fields in the take register.

An Essential decoder control used the identical linen latent twice. Overlapping reconstruction and a cosine transition reduced the median local boundary ratio from 4.338 to 1.812 and peak luma step from 0.9913 to 0.4773. Neither decode lost a picture. The overlap created smaller residual peaks. It did not create curtain movement. Changing the sampler to DPM++ 2M with the same prompt and seed also left the curtain nearly static. The sampler comparison includes differences in worker and decode path, so it cannot isolate the sampler. No general quality preset was promoted.

On both rigs the terrace shifts vertically while the screen geometry changes. The island's boat dissolves, the bottle fails to slide as requested, the interior barely travels, and the portrait blinks without the intended downwards glance. The second hand study brings a cup up convincingly at normal scale, but finger contact and occlusion need review. The later pool move has the right vertical direction and unstable architecture. The perfume orbit turns the object so far that the lower bottle narrows while the background does very little. These defects remain in the collection. The two-of-five visual failure finding from 29.7 is still unresolved.

## Where continuity breaks

The [chain review](evidence/phase299/continuity.json) checked seven assembled walks. For each of four ten-second pace and slow-down comparisons the original head templates, order and fabric colours remained trackable for 240 of 240 pictures. This measures correspondence, without verifying facial identity, foot contact or deceleration. The assisted crop reduced median horizontal group offset from 36–38 pixels to 1.42–1.85 pixels. The camera experiment did not deliver the requested physical arc. A digital crop cannot add missing parallax.

Both 25-second chains retain the previous endpoint exactly once at each cut. The first large change at the last join was 4.294 times the local median on 4090 and 2.458 on 5080. On 4090 the subject tracker failed at picture 362, 15.0833 s. On 5080 it failed at picture 364, 15.1667 s. Garments turn white, people disappear or double and the exit is incomplete. Both attempts failed the identity requirement. A smoother edit cannot repair this.

In the 15-second 5080 follow shot the tracker retained all three people in all 360 pictures while an extra person in orange appeared on the right. A separate check for new regions outside the group flagged picture 124 at 5.1667 s. It was designed after observing this example. Neither this cue nor the four passes on the shorter chains establish general detection performance. Inspect any intended entrance or camera move before interpreting a warning.

The [finishing study](PHASE_29_9_FINISHING.md) covers the rejected two-picture join repair, the timing revision, motion reconstruction, guided masks, tracking, shake and restoration. The local motion variant reduced the measured peak across the full join on six of six short studies. The measured result does not repair the later cast change. The larger restoration model candidates remain quarantined. The small local reconstruction cleared all four thresholds on two of three withheld inputs. Glass missed the structural-similarity target. Confidence-weighted interpolation beat unmodified RIFE on six of six moving-region checks and simple blending on five of six. Prism failed the latter comparison.

## Throughput and internal cost

The [accounting record](evidence/phase299/accounting.json) covers all ten test rentals. Rates are per complete configuration. They are never multiplied by the number of boards. Totals use full-precision Ready time before rounding. These are internal equivalents. No customer funds or payment transactions were used.

| Configuration | Batch | Takes | Ready s | Wall s for batch | Takes / Ready h | Peak MiB on one card | USD |
|---|---|---:|---:|---:|---:|---:|---:|
| 4 × 4090 | Five seconds | 4 | 854.92 | 828.43 | 16.84 | 19,316 | 0.33247 |
| 5 × 5080 | Five seconds | 5 | 1,078.35 | 1,055.90 | 16.69 | 15,826 | 0.40438 |
| 4 × 4090 | Ten seconds | 4 | 2,428.03 | 2,395.56 | 5.93 | 9,724 | 0.94423 |
| 5 × 5080 | Ten seconds | 5 | 3,037.33 | 3,006.66 | 5.93 | 9,408 | 1.13900 |
| 4 × 4090 | Context and pool | 4 | 1,124.44 | 1,089.99 | 12.81 | 16,580 | 0.43728 |
| 5 × 5080 | Context, pool and surf | 5 | 1,351.66 | 1,323.19 | 13.32 | 13,916 | 0.50687 |
| 4 × 4090 | Two per GPU | 8 | 3,358.35 | 3,330.23 | 8.58 | 16,352 | 1.30603 |
| 5 × 5080 | Two per GPU | 10 | 4,023.02 | 3,984.49 | 8.95 | 13,754 | 1.50863 |
| 1 × 4080 SUPER | Decoder and sound | 1 | 1,218.15 | 1,091.94 | 2.96 | 13,886 | 0.06768 |
| 1 × 4080 SUPER | Director coverage | 1 | 968.99 | 896.92 | 3.72 | 8,640 | 0.05383 |

The Pro campaigns yielded 140 and 175 selected seconds respectively, including failed creative material. The 4090 group used 7,765.73 Ready seconds at $1.40 per hour, costing $3.02001. The 5080 group used 9,490.36 seconds at $1.35 per hour, costing $3.55889. The two separate Essential trials used $0.12151. **Total $6.70040. The difference from the approved $7.60 pilot is $0.89960.** No additional allowance was consumed. The rounded $9.26 in the ledger is the internal timeout ceiling, separate from the pilot. The corresponding Pro cost per technical completion is $0.15100 and $0.14236. Cost per visually accepted scene is undefined pending independent review. Mixed shot lengths and five extra requests prevent treating this as a price comparison on identical content.

Five-second cold and ten-second warm median total shot times in the reuse sessions were 853.69 and 1,946.35 seconds on 4090, and 1,009.75 and 2,444.65 seconds on 5080. Second shots used fewer steps and different content. Median preparation fell from 16.16 to 0.57 seconds and 15.71 to 0.93 seconds respectively. Model reuse helped preparation. It did little for the longer diffusion time. The spread between fastest and slowest sums of shot clocks was 801.45 seconds and 591.50 seconds. Shot clocks accounted for 85.95% and 89.74% of the corresponding available device time within those batches. This leaves an opportunity to dispatch independent coverage to freed workers while preserving dependencies and per-device memory limits. Driver utilization averages of 72.33–97.61% and 75.10–97.62% across the Pro waves are diagnostic only. They are not customer utilization or billable time.

The first five-second 5080 wave left little per-card memory headroom. There was no pooled-memory assumption, cross-NUMA collective or deployment of a distributed single-shot path. No end-to-end single-rental cost can be inferred for a production assembled from shots reused across experiments.

## Editing and production

The [Director breakdown](PHASE_29_9_DIRECTOR.md) documents one local brief, one new shot, five library shots, one failed initial arrangement and one revision. Humans set the production format, diagnosed the missing boat and revised the ordering and cut rules. The two arrangements do not count as separate briefs. The edited commercial has its own selection and score. Exact tempo, musical originality, clearance for commercial hosting and exclusivity are unproven. Local instrumental generation and original ambience studies provide the sound in these private edits. No new narration qualification was performed.

The [editor notes](PHASE_29_9_EDITOR.md) detail the range comparison, corrected tail interpolation, music fitting, filmstrip, shot navigation, motion warnings, colour and queued WAV export. The wrong interval could be previewed after a speed change because the comparison ignored trim and speed, and a background save could reset the range. The fixed path shares the selected source interval across review and replacement. The affected original speed workflow also used the previous output duration to stop playback. Ordinary retiming now keeps source selection and computes timeline length independently of optional interpolation.

| Rate on a ten-second source | Output pictures at 24 fps | Duration | Final source index |
|---|---:|---:|---:|
| 0.25× | 960 | 40 s | 239 |
| 0.5× | 480 | 20 s | 239 |
| 0.75× | 320 | 13.333 s | 239 |
| 1× | 240 | 10 s | 239 |
| 1.5× | 160 | 6.667 s | 239 |
| 2× | 120 | 5 s | 239 |

These six numbered source exports and the mixed-speed example are retained from 29.8. The pitch check was 440 Hz, with a maximum absolute cue error of 7.23 ms. New browser checks on 29.9 trimmed the source to nine seconds, slowed it to 18 seconds, reviewed and replaced 36 pictures, exercised undo, redo and reopen, and decoded the 432-picture export. The last source picture survived in all six navigation runs. For legacy cuts with an ambiguous out point, use **Use through last frame** only if the whole source was intended. **Relink original sound** can recover an eligible unlinked original WAV. Existing intentional trims must survive migration.

## Recovery and operational checks

The [thermal investigation](PHASE_29_9_THERMAL.md) covers the original two stops, confirmed physical inspection, restart, measured fan response and per-device limits. Rig 3's inspected RTX 5080 resumed mining at a supported 252 W limit. The limit alone did not keep it cool. A graphics ceiling increased in steps from 2,100 to 2,250 MHz, reaching a steady mean of 70.92°C and 184.23 W at about 189 TH/s over the last 98.5 minutes of the one-second study. Both automatic fans averaged 1,859 rpm. There were 58 accepted and zero rejected submissions throughout the 6,592-sample witness. No thermal slowdown, brake time or NVIDIA Xids were identified on that card in that interval. The installed driver exposes no separate memory or hotspot channel on this card. The exact physical cause remains unconfirmed. The independent shutdown at 80°C remains active.

The scheduler matched ten closed usage intervals and 38 board intervals. There were zero open internal test intervals, test claims, active test instances, other claims or orphans at reconciliation. Every test released its storage. The fifth Rig 2 miner remained uninterrupted during each four-card test. Nine unrelated mining identities remained unchanged and one separately witnessed Rig 3 recovery accounts for the previously idle board. All 20 returned positive hashrates. Adaptive limit changes are expected and recorded separately.

The [post-test host checks](evidence/phase299/thermal/returned.json) subsequently verified one isolated CUDA miner per device, 20 healthy ownership checks, active safety services, zero blocked devices, 98 accepted and zero rejected shares across approximately ten minutes per host. The last inspected Rig 3 reading was 71°C, 184.06 W, 189.42 TH/s, 50% fan demand and 17°C of slowdown margin. The [fleet history](evidence/phase299/thermal/fleet.json) includes earlier admission holds and slowdown counters on Rig 2. Two more boards now have conservative idle handoffs. Their next real transitions still need observation. No test restart was forced to demonstrate them.

## What was tested and what remains open

The [test register](evidence/phase299/tests.json) lists 318 passing CPU tests in 43 modules, including Image Studio regression coverage. The [playback log](evidence/phase299/playback.json) covers all 192 distinct screening entries, 117 with a second synchronized stream. Offline Chrome reached the end of each presentation. Across 60,792 browser-reported frames there were 18 drops in eight entries. The worst pair's 95th percentile media-clock difference was 20 ms. The corresponding maximum across display callbacks was 50 ms, on the half-speed comparison. The source clocks, actual monitor refresh, film quality and what an independent reviewer perceives are separate questions. I inspected sampled frames, sequences, junctions and failures. Automated browser playback is not an independent human screening.

| Scope | Decision |
|---|---|
| Product and pricing | Two editions unchanged. Essential retains one 4080, 4080 SUPER, 5080 or 4090. Pro retains four 4090s or five 5080s. Only the single 4080 SUPER was used for the two new Essential trials. No new listings or prices. |
| Native HD | Hold. Both lengths completed on both configurations. No task and duration cell meets the sample floor. No native 4K, physical camera-control or Full HD generative edit qualification. |
| Movement and continuity | Hold. Both attempted long exits and the additional follow failed. Several prompts barely moved. The directional checks exclude orbit and complex tracking. No general motion preset is justified. |
| Enhancement and editing | Hold. Evidence includes a glass regression, a failed interpolation baseline and guided examples. Automatic general segmentation, occlusion handling, inpainting, face restoration and arbitrary uploaded footage remain unqualified. |
| Director and sound | Hold. One brief, failed first assembly, revised rules. Independent briefs on both shapes at all five durations, commercial music clearance and the requested audio breadth are outstanding. |
| Editor | Retiming, range selection, navigation, mix export and signal metadata passed the listed isolated tests. No production rollout. Cross-account transfer, signed Stop/Start, every export format, interruption and low-storage paths still need end-to-end staging coverage. |
| Accessibility | Chrome, Firefox and WebKit desktop builds at two widths with contrasting themes covered the specified workflows. Real phones, VoiceOver, a complete keyboard audit, Safari and remaining paths are open. |
| Orchestration | The ten internal allocations reconciled. The required cold and warm cycle count, fault-injection series, simultaneous independent customer proof, and commercial Stop/Start checks are incomplete. No uncertain ownership was released to shorten a test. |
| Commercial rights | Hold. Read the [checkpoint review](PHASE_29_9_MODELS.md) and prior register. No new weights or hosted-service rights were promoted. Required licensing, security, signed release, founder and visual approvals remain open. |

The most useful next experiment is **conditioning before more volume**. Use the same scene endpoints and seeds, vary only the retained motion history and persistent reference to the original cast, compare to the rejected exits, and require independent review of subject count and clothing before spending on the full matrix. Test any new weights only after a complete checkpoint and dependency review. Additional identical runs would not address the demonstrated failure.

## Reproduction and rollback

Use the repository revision in the package and a private copy of the qualification artifacts. The published evidence omits credentials, raw scheduler receipts, account details and private service configuration. The full room contains screening media and results. It does not contain model weights, a runtime or a signed rental workspace. A local Studio workspace is required to reopen project assets through authenticated product paths.

- Run the modules in the test register with `python -m unittest` and the private CPU environment described in the editor notes. No paid inference is needed to replay the review.
- To regenerate the evidence from the original private runs, use `scripts.phase299.measure`, `scripts.phase299.joins`, `scripts.phase299.benchmark` and `scripts.phase299.screenstats`. Keep the original receipts and verified sources. A ledger reread is an operations action and requires the private bridge.
- On a clean checkout, run `python -m scripts.phase299.review DATA OUT --complete --zip REVIEW.zip --guide FOUNDER.html`. Use a separate output directory with `--compact --encoder FFMPEG` for the viewing copies. The ZIP verifier checks member hashes and links, including both independent sheets. Inside the extracted folder on macOS, `shasum -a 256 -c SHA256SUMS.txt` provides a second file check.
- After two genuine reviews, run `python -m scripts.phase299.panel docs/evidence/phase299/benchmarks.json Coresome-review-A.json Coresome-review-B.json`. A missing vote leaves the take unreviewed. Disagreement means hold. The result cannot enable release.
- The Studio work is a repository candidate. No production Studio deployment or schema migration occurred. To reverse a staging deployment, drain its queue, snapshot project storage, restore the matched application and static resources from the previously validated release, and check authentication, project reopen, timing and export. Use `cd33569` as the pre-29.9 source comparison. Avoid a blanket branch reset on production.
- Keep the live thermal changes independent. Follow the [fenced rollback and per-device procedures](PHASE_29_9_THERMAL.md) if a thermal change must be reversed. Preserve the 80°C interlock, active allocation guards and existing miner identities. No rollback requires a reboot or fleet-wide miner restart.
