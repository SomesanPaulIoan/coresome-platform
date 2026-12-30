# Image Studio master closure

30 December 2026 · Phase 28.1. This ledger supersedes the [previous status](PHASE_28_CLOSURE.md) for the new restricted release. The first table covers every 28.1 section. The following tables retain the original 37 and supplementary 16 sections. A row can have multiple decisions because different parts of a request have different release gates.

| Mark | Meaning |
| --- | --- |
| A | Implemented and commercially active for the approved founder and two existing beta members only |
| Q | Implemented and qualified but not activated as customer functionality, including verified private evidence and operator tools |
| E | Experimental or a limited trial, withheld beyond the stated scope |
| U | Unqualified, missing or insufficiently measured |
| L | Blocked by license or unresolved checkpoint-specific rights |
| O | Blocked by independent review, owner permission or physical action |

**Evidence key.** [H](IMAGE_STUDIO_HARDWARE_QUALIFICATION.md) covers physical hosts, [V](IMAGE_STUDIO_8K_QUALITY_REPORT.md) visual acceptance, [C](IMAGE_STUDIO_COMMERCIAL_CAPABILITIES.md) the customer contract, [L](IMAGE_STUDIO_MODEL_LICENSE_REGISTER.md) rights, [B](evidence/phase28-1/browser/) production QA, [T](evidence/phase28-1/tests.json) regression and [F](evidence/phase28-1/fleet.json) infrastructure. [P](evidence/phase28-1/postcheck.json) is a read-only production catalog check for the approved identities. It did not sign in as any real customer. The [release receipt](evidence/phase28-1/stage1-promote.json) binds the installed files.

## Phase 28.1 decisions

| § | Scope and original cause | Implementation and acceptance criterion | Decision and residual action |
| --- | --- | --- | --- |
| 1 | Earlier founder-only release and incomplete evidence | Trace the baseline, live versions, 53 prior sections and new acceptance | Q. All rows retained here. See [final report](PHASE_28_1_FINAL_REPORT.md). |
| 2 | Mixed rig releases, missing 4090 and second 5080 placement | Attest each package and exact digest, run single-card cycles at the dynamic floor and signed browser jobs | A. Five placements in H and P. One unrelated device stays isolated. |
| 3 | Model-first deployments and ambiguous variants | Match signed one-card prices, actual variants and included resources on each route | A. Four hardware choices. Both 5080 packages available. No commercial price change. |
| 4 | Two default models, cache and rights constraints | Verify immutable release and license, use safe graph, test precision and images by host | A for two new generators on Rigs 2–4, BiRefNet and Resolve across all. E/U/L for candidates in L. |
| 5 | Loading several families can exhaust VRAM | Serial queue, unload, process isolation, protected cache and repeated authenticated switches | A. B includes generation, matting, new generator, enlargement, another family and local repair. U for fine-grained checkpoint load percentages. |
| 6 | Large canvases distorted geometry | Retain earlier 2560–4096 rejection, add Klein ladder on Rigs 2 and 4, compare with SDXL | A through approved 2048² Klein. E/U above that and for additional per-model ladders. Reopen only on matched visual evidence. |
| 7 | Generic steps ineffective for distilled models | Four SDXL step values, four Klein native sizes, fixed recipes for new generators, optional refinement | A for listed controls. U for automatic selection of a universally superior multistage pipeline. |
| 8 | Prior 8K texture inconsistency | Train Resolve, compare held-out controls and real production downloads, verify 2× and 4×, wide, square and rotated targets | A within C. E for aggressive 8× and earlier Detail at 8K. |
| 9 | Different subjects need different treatment | Bounded residual, noise and overshoot settings, explicit strength, separate creative variation | A for six profiles and optional SDXL step. U for identity-aware face synthesis. |
| 10 | Tile edges and allocation pressure | Halo, cosine overlap, CPU assembly, adaptive retry and isolated lifetime | A. T includes injected OOM. U for deliberate hardware OOM and interrupted-job resume mid-tile. |
| 11 | Pixel dimensions alone gave false confidence | Repeated hashes, matched old/new windows, 100/200/400% inspection, independent decode | A/Q. Quantified and visual evidence in V. No universal texture guarantee. |
| 12 | Manual background selection was laborious | Fixed Lite graph, retained RGB, editable alpha and replacement | A. Perfume and portrait reviewed in B. U for dependable glass, flyaway hair or translucent shadow preservation. |
| 13 | Unwanted color stamp and smoothing | Repair using contextual crops, mask-only blending and local grain. Repeat masks on all five placements and compare browser pixels | A for manual selection plus automatic fill. U for click-to-detect arbitrary objects and verified large occlusion reconstruction. |
| 14 | Extension seams | Four margins, bounded rectangular input, separate structure and lighting transitions, exact center checks | A for bounded expansion. E for severe perspective changes, mirror-like edge patterns can remain. |
| 15 | Reference workflows lacked locality distinction | Separate one-reference edits, masked inpaint and denoise where supported | A. U for multiple simultaneous references and exact identity constraints. An editing-specific checkpoint still requires rights and physical tests. |
| 16 | Old-photo damage can invite fabrication | Noise model and conservative Resolve Restoration on the authorized photochrom | A for mild noise and texture. U for specialist deblocking, automatic scratch repair and colorization. L/U for face models. |
| 17 | Missing tone curve, alignment and saved versions | Render actual tonal curve, movement groups, anchors, transforms, masks, text, layer effects and saved copies | A. U for hierarchical folders, free perspective and independent adjustment layers. |
| 18 | Thumbnail review hid defects | Synchronized split and side-by-side, masters, 1:1, 200% and 400%, asset comparison and provenance | A. B and V cover actual downloads. |
| 19 | Browser export risked downsampling | Separate master download, full-canvas export and 8-bit TIFF, alpha and independent dimensions | A for C limits. U for 8K TIFF, high-bit-depth, arbitrary ICC and resumable download after network loss. |
| 20 | Local storage and account boundaries | Project versions, favorites, batch, signed transfer, restore, stopped workspace and rejection under different owner | A. R2 → R3 and R4 → R1 confirmed. U for retained raw camera metadata. |
| 21 | No shared host storage | Explicit authorized PNG handoff into Wan, verify first frame, decode all frames and import a still back | A for file transfer. Q for the final-frame extraction with a local decoder. U for direct cross-product transfer in one click. |
| 22 | Desktop and narrow controls | Production project review, light/dark editor, comparison and mobile emulation, three engine lab | A. O for physical device lab. Remaining long inspectors scroll. |
| 23 | Performance numbers confused compute with Ready billing | Measure first/warm jobs, switching, PNG encoding, memory, temporary volume and actual intervals | A/Q. U for isolated model-load latency on every SKU, sustained browser heap and throttled transfer profiles. |
| 24 | Incomplete reproducible corpus | Preserve 11 subject images, real photo, low-resolution pairs, mattes, removal and extension including failures | Q. Source digests, model settings, controls and windows in complete package. U for every possible cross-product of content and GPU. |
| 25 | Founder-only entitlement | Normal two-account QA, seven authenticated rentals, five placements, cohort gate, two negative postchecks | A. No impersonation or customer funds. Actual beta customer sign-in was not performed. |
| 26 | Untrusted files and shared hardware | Preserve bounded inputs, signatures, owner checks, fixed graph, quotas, telemetry and constrained access | A for current controls. O for independent security review and broader launch. |
| 27 | Xid 32 on a single SUPER | Inspect logs, controller and device, maintain fence, verify all other miners | O for physical inspection and supervised requalification. A for all 19 healthy GPUs subject to capacity. See H. |
| 28 | Missing real masters and end-to-end demonstrations | Six production projects, five main 8K masters, six 4K outputs, alternate 8K trials, crop sheets and recording | Q. Lucerne capped at 4K. No 8K restoration claim for this source. |
| 29 | Marketing required real approved media | Private review site, 4:5 promotional drafts, recordings, Studio guide and account-gated offers | A for guide and verified selector. Q/O for external posts, public gallery and Showcase publication. Founder approval needed. |
| 30 | Internal allowance, concurrent workloads and recovery | Reconcile both accounts to actual intervals, check unrelated containers, restore evidence and exact revision | Q. $0.15881806 spent, $3.64433844 remains. |
| 31 | Full verification and release state | Repeat full suite after fixing the clock fixture, verify 9 services, backup, browser and release catalog | Q. 846 passing. O for independent review and physical client testing. |
| 32 | Missing cohesive evidence | Three verified packages, checksums, receipts, SCP instructions, owner-bound projects | Q. See final report. Raw dashboard sessions and unrelated data are excluded. |

## Original Phase 28 sections

The measurement and follow-up column points to the specific 28.1 row above. “Browser” refers to authenticated production coverage of the described subset. “Lab” refers to local automation. A dash means no physical or production claim is made for that item.

| § | Requirement | Physical | Browser | Decision, measurement and remaining action |
| --- | --- | --- | --- | --- |
| 1 | Mission | Yes | Yes | A/U · 1, 25. Integrated application with the scoped exceptions below. |
| 2 | Audit | Yes | Yes | Q · 1, 30. Mixed predecessors separately attested. |
| 3 | Product identity | — | Yes | A · 22. Responsive editor and original branding. |
| 4 | Hardware-first | Yes | Yes | A · 2–3. One GPU and signed rate by variant. |
| 5 | Models | Yes | Yes | A/L/U · 4. Four generators on larger menu, two on Rig 1. |
| 6 | Switching | Yes | Yes | A · 5. Serialized UNet and enhancement work with project retained. |
| 7 | Workspace | — | Yes | A · 22. Canvas, rail, inspector, filmstrip and queue. |
| 8 | Text generation | Yes | Yes | A/U · 6–7. Approved aspect presets and advanced settings by family. |
| 9 | Image-to-image | Yes | Yes | A/U · 15. One composition or reference, no multi-reference promise. |
| 10 | Masked retouch | Yes | Yes | A · 13. Brush, eraser, rectangle and freehand, morphology and feathering. |
| 11 | Outpaint | Yes | Yes | A/E · 14. Edges remain subject to visual review. |
| 12 | Background | Yes | Yes | A/U · 12. Editable subject masks and real alpha. |
| 13 | Restoration and upscale | Yes | Yes | A/U · 8–11, 16. Conservative processing and explicit limits. |
| 14 | Editor | — | Yes | A/U · 17. Group motion and per-layer adjustments. |
| 15 | Conditioning | Partial | Yes | A/U · 15. No pose, depth or edge network. |
| 16 | Product photography | Yes | Yes | A · 12, 28. Authentic cutout, generated set and real type. |
| 17 | Templates | Yes | Partial | A · 7. Editable prompts and framing. No third-party generated sample substitution. |
| 18 | Batch | Yes | Partial | A/U · 5, 20. Sequential variations and asset actions. No measured parallel acceleration. |
| 19 | Library | — | Yes | A/U · 20. Project-local assets and provenance. No global cross-rig search. |
| 20 | Comparison | Yes | Yes | A · 18. Full PNG inspection and linked views. |
| 21 | Projects | Yes | Yes | A · 20. Signed migration, Stop/Start and visible recovery. Session undo is local. |
| 22 | Video | Yes | Yes | A/U · 21. Explicit handoff, no automatic rental. |
| 23 | Export | Yes | Yes | A/U · 19. Full master PNG and standard composition formats. |
| 24 | Responsiveness | Partial | Yes | A/U · 23. Measured physical processing, incomplete browser memory matrix. |
| 25 | Costs and progress | Yes | Yes | A/U · 23. Tile progress and elapsed cost. Estimates require prior matching samples. |
| 26 | Hardware | Yes | Yes | A · 2, 23. Five exact single-GPU placements. |
| 27 | Image quality | Yes | Yes | Q · 11, 24. Actual-size inspection, no independent panel. |
| 28 | Founder flow | Yes | Yes | Q/U · 28. Product and localized repair shown in separate projects. Direct frame extraction used a decoder. |
| 29 | Security | Yes | Partial | A/O · 26. Controlled beta only. |
| 30 | Marketplace | — | Yes | A/O · 29. No public media replacement without approval. |
| 31 | Production acceptance | Yes | Yes | A · 25. QA acceptance, then cohort access. |
| 32 | Regression | Yes | Lab + QA | Q/O · 31. Three engines tested, physical phones pending. |
| 33 | Resources | Yes | Yes | Q/O · 27, 30. One historical hold remains. |
| 34 | Documentation | — | Yes | A · 29. Customer guide and release matrices. |
| 35 | Release | Yes | Yes | A · 25, 30–31. Restricted production activation. |
| 36 | Definition of done | Partial | Partial | A/U/L/O · 1–32. Broad unconditional completion is not claimed. |
| 37 | Delivery | Yes | Yes | Q · 32. Private hashes, media, instructions and receipts. |

## Supplementary quality sections

| § | Requirement | Physical | Browser | Decision, evidence and next gate |
| --- | --- | --- | --- | --- |
| 1 | Quality-led selection | Yes | Yes | A/L · 4. Rights and precision judged separately. |
| 2 | Native ceiling | Partial | Yes | A/E · 6. 2048² remains the highest released native square. |
| 3 | Quality presets | Yes | Yes | A/U · 7. Do not inflate steps for fixed models. |
| 4 | Photo enhancement | Yes | Yes | A/U · 9, 16. No claim of authentic face reconstruction. |
| 5 | 2K, 4K, 8K | Yes | Yes | A · 8. Square, wide, portrait and bounded custom long edge. |
| 6 | Preserve, Detail, Creative | Yes | Partial | A/E · 9. Creative uses an explicit generative step. |
| 7 | Memory efficiency | Yes | Yes | A/U · 10. Simulated OOM retry remains separate from physical pressure testing. |
| 8 | Fleet | Yes | Yes | A/O · 2, 27. All suitable families. |
| 9 | Enhance user experience | Yes | Yes | A · 18. Resolution, MP, strength and full-size review. |
| 10 | Unified workflow | Yes | Yes | A · 5, 28. One product project retained layers and masters. |
| 11 | Professional export | Yes | Yes | A/U · 19. No higher-bit-depth claim. |
| 12 | Corpus | Yes | Partial | Q · 24. Matched comparisons and controlled degradations. |
| 13 | Visual gate | Yes | Yes | Q · 11. Matched crops and limitations retained. |
| 14 | Six projects | Yes | Yes | Q · 28. Five 8K subjects and one 4K archival restoration. |
| 15 | Marketing | Yes | Yes | Q/O · 29. Private package and founder approval required for publication. |
| 16 | Activation | Yes | Yes | A/U/O · 25–32. Closed for the measured subset only. |
