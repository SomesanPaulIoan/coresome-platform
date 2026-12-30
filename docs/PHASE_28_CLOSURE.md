# Phase 28 requirements ledger

30 December 2026 · see the [founder report](PHASE_28_REPORT.md), [model register](PHASE_28_MODELS.md) and [production receipts](evidence/phase28/acceptance.json).

“Built” covers executable software or the requested deliverable. “Physical” covers the measured subset on real devices. “Browser” means authenticated production QA. “Founder” is the restricted production capability of the verified owner on eligible new rentals. It conveys no public entitlement. “Partial” applies only to the subset in the last column. A physical completion can still fail visual acceptance. A dash means that the stage does not apply. This release does not close Phase 28 in full.

## Original requirements

| § | Capability | Built | Physical | Browser | Founder | Evidence or open requirement |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Integrated Image Studio | Partial | Yes | Yes | Restricted | Existing commercial application, encrypted rental, tools and caches. No unrestricted tenant access. |
| 2 | Audit and preservation | Yes | Yes | Partial | — | Reviewed scheduler, runtime, storage, portability, pricing, access, docs and agent baselines. No blanket certification of unrelated products. |
| 3 | Workspace identity | Yes | — | Yes | Yes | Original panel and canvas design, keyboard controls, responsive layout and light/dark themes. |
| 4 | Hardware-first rental | Partial | Yes | Partial | Partial | Signed one-card 4080, 4080 SUPER and 5080 choices. Browser launched all three. 4090 lacks the dual-cache Studio scope. |
| 5 | Model integration and rights | Partial | Partial | Partial | Partial | Two pinned generators, two in-house neural models. Candidates with unresolved rights, components or admission remain excluded. |
| 6 | Same-rental switching | Yes | Yes | Yes | Yes | Serial unload and free, explicit model choice, job stages, compatible controls and retries. No fabricated weight-loading percentage or model fallback. No guarantee of recovery from every CUDA failure. |
| 7 | Unified layout | Yes | — | Yes | Yes | Tool rail, context panel, large canvas, filmstrip and queue. Inspector collapses. No arbitrary panel widths. |
| 8 | Text generation | Yes | Partial | Yes | Yes | Common ratios, bounded custom dimensions, seeds, quality, count and variations. Fixed qualified sampler, precision and schedule. No universal rank claim for step presets. |
| 9 | Natural-language editing | Partial | Yes | Yes | Yes | One image or composition, comparison and history. Strength and preserve mode on SDXL. No multi-reference generator. |
| 10 | Masked retouch | Partial | Yes | Partial | Partial | Freehand brush, eraser, rectangle, size, softness, opacity, grow/shrink, invert and feather. SDXL recomposes unchanged pixels. Verified unchanged pixels outside two masks. Rejected shadow sample retained. No polygon tool or approved automatic removal. |
| 11 | Outpainting | Yes | Trial | No | No | Four-edge canvas and masked inference. Preserved center bytes, inconsistent boundaries and repeated detail. Disabled. |
| 12 | Background | Partial | Partial | Yes | Partial | Edge-connected color selection, editable masks, manual corrections, solid, image or generated backdrops and shadow. No qualified automatic semantic hair, fur or glass segmentation. |
| 13 | Restoration and upscale | Partial | Yes | Yes | Partial | Detail and mild Noise, up to 4096 on qualified sources. 8K trial only. No validated deblur, face synthesis or dedicated JPEG restoration. |
| 14 | Non-destructive editor | Partial | — | Yes | Yes | Image, shape and text layers, transforms, crop, adjustable color and light, gamma, masks, blend modes, move groups, lock, stacking, visibility and opacity. No perspective warp, free-form curves, nested groups or independent adjustment layers. |
| 15 | Conditioning | Partial | Partial | Yes | Partial | One retained reference and denoise control. No separately admitted depth, edge, pose, sketch or multi-reference stack. |
| 16 | Product photography | Partial | Yes | Yes | Yes | Original pixels composited over generated environments, soft shadow, editable text and color. No guarantee of exact reconstruction from a prompt or automatic brand kit. |
| 17 | Starting templates | Yes | Partial | Partial | Yes | Editable composition guidance and aspect choices. No stock or customer previews. |
| 18 | Batches | Partial | Yes | Partial | Yes | Up to eight variations per submission, serial queue, resize, simple cutout, enhancement and ZIP. Individual cancellation and retry. No multi-GPU scheduling, guaranteed batch ETA or automatic product campaign. |
| 19 | Library | Partial | — | Yes | Yes | Project-local search, collections, favorites, thumbnails, parent links, prompts, seeds and reuse. No single cross-rig library or model-identical rerun guarantee. |
| 20 | Comparison | Yes | — | Yes | Yes | Split, before, after, side by side, shared pan and zoom, fit, actual-size and 200% / 400% inspection. |
| 21 | Projects | Yes | Yes | Yes | Yes | Autosave, manual save, rename, copy, versions, refresh, Stop/Start and authorized Rig 1 to 3 signed transfer. Undo is session-local. Unknown schema, unsupported layers and altered files are rejected. Fonts are system references. |
| 22 | Video integration | Partial | Yes | Yes | Yes | Explicit PNG download and reference upload, then a completed Wan clip. Existing account and separate quote required. Last frame decoded offline, reimported, adjusted and enlarged in production. No direct storage bridge. |
| 23 | Export | Partial | Yes | Yes | Yes | PNG with alpha, JPEG and supported WebP, quality, full composition, layer, source PNG, selected files and ZIP. 8-bit browser pipeline. No TIFF, AVIF, HDR, ICC or camera metadata round trip. |
| 24 | Performance | Partial | Yes | Partial | Partial | Bounded inputs, thumbnails, separate master preview and serial GPU work. Large browser exports still consume memory. No real mobile or sustained throughput qualification. |
| 25 | Feedback and costs | Partial | Yes | Yes | Yes | Actual state, measured tile progress, elapsed processing equivalent and Ready rate. Estimates require matching history. No invented load percentage. |
| 26 | Hardware matrix | Partial | Yes | Partial | Partial | Four installed GPU types, five rig/model groups. No arbitrary CPU floor or extrapolation of image identities. One physical inspection hold. |
| 27 | Quality acceptance | Partial | Yes | Yes | Partial | Matched prompts, windows, originals, local reader, technical failures and visible defects recorded. No blind expert panel or blanket quality guarantee. |
| 28 | Founder demonstrations | Partial | Yes | Yes | Private | Six image projects and one real clip. Two subsequent masked edits verified, generative expansion withheld, source is an authorized print. No engineering output substituted. |
| 29 | Security | Partial | Yes | Partial | Preserved | Account-bound signed archives, bounded parsing, protected session and origin controls, fixed workflows, encrypted storage, exact device mounts. Existing shared-kernel and sanitization risks remain. No independent review claimed. |
| 30 | Marketplace | Partial | — | Yes | Restricted | Hardware-first experience for entitled accounts. Showcase and marketing publication withheld by owner instruction. |
| 31 | Production acceptance | Partial | Yes | Yes | Restricted | Approved QA login with MFA, signed launches, Stop/Start and termination. Verified owner identity via normal entitlement checks. No founder impersonation. |
| 32 | Regression and accessibility | Partial | Yes | Partial | — | PostgreSQL, build, browser engines, axe, source security checks and real rentals. Emulated phone widths only. |
| 33 | Resources and budget | Partial | Yes | Yes | — | Approved credit only. Test claims released. Unrelated inspection hold prevents 20/20 mining. |
| 34 | Documentation | Yes | — | Partial | Yes | Integrated customer guide, private matrix, evidence and model register. No claims for withheld functionality. |
| 35 | Deployment | Partial | Yes | Yes | Restricted | Idle and backup checks, scoped changes, rollback links, no schema migration. No public activation. |
| 36 | Definition of done | Partial | Partial | Partial | Partial | Missing and rejected capabilities above remain open. |
| 37 | Founder delivery | Partial | Yes | Yes | Private | Review files and videos retained outside Git. Only sanitized measurements and evidence hashes are committed. |

## Supplementary quality work

| § | Capability | Built | Physical | Browser | Founder | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Quality-first selection | Partial | Yes | Yes | Partial | Evaluated installed checkpoints. No unapproved full, quantized or alternative weights. |
| 2 | Native ceiling | Partial | Yes | Partial | Partial | Tested through 4096 where applicable. Maximum approved is 2048 square for Rig 3 Klein. Oversized SDXL and unstable larger Klein results rejected. |
| 3 | Four settings | Yes | Partial | Partial | Partial | SDXL 12/25/32/40 Euler steps verified on one signed 4080 rental. Rig 3 Klein square 768/1024/1536/2048, four steps throughout. Standard Klein elsewhere stays at approved sizes. No claim that every step increment improves quality. |
| 4 | Enhance | Partial | Yes | Yes | Partial | Learned residuals and mild denoising with conventional manual tools. Face restoration, dedicated deblocking and deblur withheld. |
| 5 | Exact targets | Yes | Yes | Partial | Partial | 2×, 4× and custom long edge on the eligible profile. 2K and 4K exposed where dimensions allow. 8K measured privately. |
| 6 | Preserve / Detail / Creative | Yes | Yes | Yes | Yes | Two strengths of Detail plus an explicit separate SDXL pass. Creative changed text and is unsuitable for faithful brand restoration. |
| 7 | Tiling | Yes | Yes | Yes | Partial | Valid centers, overlap, adaptive splitting, CPU assembly, cancellation and memory bounds. No guarantee against every possible seam or OOM. |
| 8 | Fleet | Partial | Yes | Partial | Partial | Physical trials on every requested GPU family. Hosted availability remains exact to runtime and rig. |
| 9 | Enhancement inspection | Yes | Yes | Yes | Yes | Masters and original media inspected separately from interactive proxies. |
| 10 | One project | Partial | Yes | Yes | Partial | Same allocation for models, revisions and enlargement. Unqualified workflows stay disabled. |
| 11 | Professional export | Partial | Yes | Yes | Partial | True selected dimensions verified. High bit depth and TIFF remain unsupported. |
| 12 | Thirteen cases | Yes | Yes | Partial | Private | Eleven fixed generative subjects plus an archival photograph and a deliberately compressed version. |
| 13 | Visual acceptance | Partial | Yes | Yes | Partial | Actual crops and matched enlargement control. No exhaustive pixel-by-pixel audit of every batch or paid service quality certification. |
| 14 | Six projects | Yes | Yes | Yes | Private | Browser originals, 4K, restricted 8K trials, projects, recordings and timings. Native generation is distinct from composition and enlargement. |
| 15 | Marketing review | Partial | — | Yes | Private | Approved QA material collected for owner review. No external post, public Showcase update or publication consent assumed. |
| 16 | Acceptance | Partial | Partial | Partial | Restricted | Measured subset only. No commercial 8K claim. |
