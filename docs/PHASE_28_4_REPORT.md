# Image Studio export guide and release verification

30 December 2026

## Export from the editor

Choose **Export** in the top right. The preview identifies the active composition. Changing the export selection leaves the canvas and layer stack in place.

| Choice | Download | What it contains |
| --- | --- | --- |
| Current image | One flattened image | Visible layers at the canvas dimensions, or the full protected master when inspecting a large result |
| Selected images | ZIP | The checked variants, even for a single image |
| All project images | ZIP | Every stored image and each changed composition in the current project, subject to the variant filters |
| Editable project | Signed .csproject | Supported images, layers, masks, metadata and saved editing state. Import in Projects with the same account. Session undo history is excluded. |

Batch filters include **Original**, **Edited** and **Enhanced**. A stored source and its edited sheet can both appear, so the count can exceed the number of thumbnails in Assets. Names retain their stems and duplicate archive entries get numbered suffixes. The output filename carries a short unique identifier. **ZIP selected** and **ZIP all** in Assets still download stored PNGs.

PNG supports Standard, Fast and Smallest compression. WebP supports lossy quality or lossless compression. TIFF supports 8-bit uncompressed or Deflate output. Use **Keep transparency** in those formats to retain alpha. JPEG has adjustable quality and a white background.

**Original resolution** keeps each image's dimensions. **4K AI enhancement** targets a 3840 px long edge, or 4096 px for square images. **8K AI enhancement** targets 7680 or 8192 px respectively. Aspect ratio is preserved to the nearest pixel. The dialog identifies incompatible images. Choose a lower target, keep the original dimensions or exclude those variants. It never uses conventional upscaling as a fallback.

Resolve uses Preserve original at strength 90. The workspace reuses a matching project master with the same source, recipe and dimensions. Duplicate requests within a batch share one inference. For new work, review the number of new masters, estimated rental time and credit before confirming. The allowance of three minutes per new master comes from the existing inference timeout. Actual processing time varies. The existing rental meter continues during rendering, processing and packaging. This check creates no additional charge or credit reservation.

**Cancel export** interrupts the batch without publishing a partial ZIP. Finished masters remain reusable on retry. Closing a running job's dialog leaves the workspace processing it. Open Export again to check progress or download a completed file. **Recent exports** lists up to 30 available outputs per project. Files use workspace storage and disappear on permanent termination. Signed transfers retain the existing 512 MiB media limit.

## Verification

The [Chrome](evidence/phase28-4/browser/chrome.json), [Firefox](evidence/phase28-4/browser/firefox.json) and [WebKit](evidence/phase28-4/browser/webkit.json) runs used isolated projects and actual editor code with a local workspace, the gateway header builder, bridge filtering, a test credit response and an ephemeral signing identity. No customer session, entitlement change or paid GPU rental was used. The screenshots and [recordings](evidence/phase28-4/browser/recordings.json) come from those runs.

- 52 saved downloads across the three engines. Each engine exported 1, 10, 50 and 100 images. Tests checked member count, names, collisions, source hashes and decoded dimensions, then checked every pixel in the 100-image TIFF retry. Chrome's retry archive was 549,657,720 bytes.
- The active layered PNG matched the canvas RGBA hash. Repeat download produced identical bytes. PNG, lossless WebP and TIFF retained the cutout's RGBA pixels. JPEG matched a white composite within the tested lossy tolerance.
- Chrome ran the pinned Resolve model on CPU with two passes and 83 tiles to make a new 3840 × 2880 export. All engines reused the [previously measured GPU masters](evidence/phase28-2/browser/masters2.json) at 4096 × 4096 and 8192 × 8192. No new GPU inference was run in production.
- Signed recovery restored the recorded layers, assets, mask and settings. A different signing owner failed verification. Tests also rejected another project's render and stale revisions, insufficient credit, missing capabilities, unsafe names, insufficient space and forged credit approval.
- Four accessibility scans per engine found no violations in the tested WCAG A/AA rules. Keyboard tests covered scope changes, Escape and focus return. Layout checks covered widths from 320 to 1366 px.
- The [Phase 28.2 selection regression](evidence/phase28-4/browser/phase282.json) matched 20 canvases across 67 rapid activations and checked both Assets ZIP actions. The [Phase 28.3 listing regression](evidence/phase28-4/browser/phase283.json) passed without provisioning. The [codec check](evidence/phase28-4/codecs.txt) exercised all four formats in the installed application image without GPU access.

The workspace writes one encoded member at a time to a ZIP64-capable output and publishes the completed file atomically. The browser submits edited canvases in chunks of at most 4 MiB. Downloads use the existing authenticated file stream. A separate [ZIP64 test](evidence/phase28-4/zip64.json) packaged 100 copies of a 3328 × 3328 RGBA image as uncompressed TIFFs in 18.08 seconds. The 4,430,260,086-byte archive had a ZIP64 end record. All member hashes and CRCs matched, including the final member beyond the 4 GiB boundary. Peak writer process memory was 166,656 KiB. This measured workspace packaging and local readback. The largest end-to-end browser transfer was the 549,657,720-byte retry. Production network throughput was not tested.

## Production

[Deployment receipt](evidence/phase28-4/deployment.json) · [Final checks](evidence/phase28-4/final-verify.json) · [Before](evidence/phase28-4/before.json) · [After](evidence/phase28-4/after.json) · [Miner continuity](evidence/phase28-4/continuity.json) · [77 tests](evidence/phase28-4/tests.txt)

Gateway release `image284-workspace-aeed7651469f` went live at 22:32 UTC. The gateway installer verified a restore-tested, replicated backup, idle workspaces and the installed file hashes. It switched the four gateway files and restarted only the Coresome gateway on the VPS. The commercial release stayed at `image283-web-21bccbeccc02`. Nine service checks, three gateway roles, public assets, authenticated catalog protection and checks on protected state passed. The closing observation showed zero active instances, GPU claims or orphaned claims.

The host packages changed only the Image Studio helper and agent version. The [Rig 4](evidence/phase28-4/agents/rig4.json), [Rig 1](evidence/phase28-4/agents/rig1.json), [Rig 3](evidence/phase28-4/agents/rig3.json) and [Rig 2](evidence/phase28-4/agents/rig2.json) updates ran sequentially. The update restarted each Coresome agent. Every new agent reported its version, passed file verification and retained all miner IDs and power limits during its own update. Across the wider observation window, the thermal controller recorded one independent step on Rig 2 from 290 W to 275 W at 22:30:25 UTC. The release issued no power or scheduling commands.

The first Rig 2 preflight stopped before activation when the existing release check encountered a rental hold. The helper-only rollout added read-only verification of the independent thermal service, guard timer, driver readings, ownership and scheduler exclusion. The installer changes in `c11732b` did not alter any release archive. The controller cleared Rig 2's hold after its stability check. Rig 3 retained a rental hold on one RTX 5080, measured at 78 °C and 252 W. The controller and guard stayed active. Continue to monitor cooling under the existing policy. At the closing observation, 19 boards were eligible and all 20 were mining with nonzero hashrate and accepted shares. No existing customer project was opened or migrated.

### Repeat and recover

Run the browser lab with `scripts/phase28_4/browser.py` using a fresh output directory, the verified Phase 28.2 sample directory and Chrome or Firefox. The browser test requires Playwright, the existing reviewed axe script in AXE_CORE, Pillow and the CPU Resolve dependencies. The isolated WebKit runner is `scripts/phase28_4/webkit.sh`. The optional large archive check takes a private lab directory with 16 GiB free and runs via `scripts/phase28_4/zip64.py`.

The gateway installer retains the previous managed release. From the staged release directory on the VPS, use the installer's rollback action with the full application revision in an idle window. It rechecks the expected pointers, backup, protected state and service health. The agent packages retain their predecessors. Restore a host only through the reviewed idle-host procedure with the recorded baseline and verified hashes. Keep existing admission holds and recheck miner identity, controller activity and limits. No project conversion or database rollback is required.
