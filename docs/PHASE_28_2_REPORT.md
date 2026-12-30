# Coresome Image Studio · Phase 28.2 release review

## What changed

The two thumbnail handlers used the content digest as a library pointer. The filmstrip opened Assets, and a tile updated the inspector. Neither replaced the working layer stack or requested a new composition. The old **Open** button performed that extra step. As a result, a selected original could download correctly while generation references and composition exports still used the first image. Changing the cache or regenerating the images would not fix this.

The [authenticated reproduction](evidence/phase28-2/browser/baseline3.json) generated four 1024 × 1024 villa images on a 4090, with FLUX.2 Klein 4B and seeds 281090–281093. All four source PNGs were distinct. All four selections showed the same canvas RGBA digest, beginning with `34b46485ad8c`. Just one selection matched. A separate [local reproduction](evidence/phase28-2/reproduction.json) showed the same issue on earlier production photographs.

The [corrected run](evidence/phase28-2/browser/tour2.json) regenerated those same four PNGs byte-for-byte. The two sets of matching file hashes rule out duplicate generation. All four canvas digests now match independent decodes of the corresponding sources. This result is specific to the tested runtime, weights and hardware.

| Seed | Stored PNG SHA-256 prefix | Old canvas | Current canvas |
| --- | --- | --- | --- |
| 281090 | `32564b8c5ec7` | Matched | Matched |
| 281091 | `a9ecdfca6370` | Wrong | Matched |
| 281092 | `0c6091fad159` | Wrong | Matched |
| 281093 | `3a3bc7d0935b` | Wrong | Matched |

## How selection works

- Filmstrip, Assets, keyboard navigation and completed jobs open a document by asset ID. The stored PNG still uses its SHA-256 digest. Two imports of the same pixels may have different names, layers, masks and bulk selection.
- Leaving a document parks its editable composition. Returning restores the layers, canvas dimensions, brush selection and active layer. Each open document has its own in-session Undo and Redo stacks. Save and reload preserve the edits. Undo history is session-only. The first output fills an empty canvas. A later result cannot take over an active composition.
- Switching clears the visible plane, resets comparison and starts a new draw sequence. Stale decodes cannot publish into the new view. Cached image promises are capped at two entries, with a separate full-resolution master element. This bounds references held by the editor. Browser-managed decoded image memory can differ.
- A single unmodified image supplies its stored digest directly. A transformed or layered input is rendered at working resolution before submission. Masked edits capture the corresponding mask. The source and derived result remain separate. Fit uses a preview. Full master inspection requests original pixels.
- The original schema accepts older projects. Inactive views are bounded and validated, including their mask and media references in the signed graph. Project and archive limits still apply. The selected ZIP and all-assets ZIP collect stored files. Export renders the current composition or layer. See the [customer guide](PHASE_28_2_GUIDE.md).

## Evidence and scope

The production recordings come from the two designated test accounts in Chrome. They exclude authentication, private dashboard captures and customer projects. The editable QA archive is owner-bound. The founder can use the PNGs in a new project. The viewport captures are browser emulation. They do not establish physical-device acceptance or independent security review.

The [browser test](evidence/phase28-2/browser/tour2.json) alternated filmstrip and library clicks, verified matching highlights and 20 independent rendered pixel hashes, then exercised a text layer, Undo, selection changes, Redo, save and reload. The median for a click plus independent decode and both SHA-256 calculations was 1018.5 ms. This includes network and verification time. The three checked images and all 20 stored assets matched the expected ZIP contents in order. PNG and 8-bit TIFF exported with zero RGB differences. JPEG and WebP mean absolute per-channel differences were 1.74867 and 1.67588 on the 0–255 scale.

## Rental and operating boundaries

The web and gateway release used an idle window, retained the earlier assets, verified source hashes and checked the existing restore-tested replica. A first post-switch probe unpacked the HTTP result incorrectly. The guard restored the previous pointers and services. The [next preflight](evidence/phase28-2/stage2-check.json) verified that exact predecessor before the [successful release](evidence/phase28-2/stage2-deploy.json). The catalog, prices, runtime images, model weights, entitlement policy and database schema stayed unchanged.

The first two concurrent QA launches reached Ready but the test clients timed out reading status. Agent logs also recorded controller read timeouts. Both termination commands stayed fenced until the normal 300-second delivery retry. Both completed on attempt two with storage released. [The 4090 receipt](evidence/phase28-2/browser/tour.json) and [separate 4080 SUPER settlement](evidence/phase28-2/browser/masters-closure.json) account for $0.06462261 in internal charges. No manual release, GPU reset, billing adjustment or safety override was used. The runner now follows the instance page's lifecycle events instead of polling the full list in parallel. Subsequent tests ran serially. Concurrent provisioning under the observed controller load remains a reliability risk. One [initial 4080 visit](evidence/phase28-2/browser/baseline.json) stopped at hardware review without a launch. The next baseline run on the 4080 exposed a focus loss when renaming the project. Its [receipt](evidence/phase28-2/browser/baseline2.json) is included. Renaming now leaves the prompt mounted.

## What the recording proves

The [4080 trial](evidence/phase28-2/browser/retouch.json) used a second project containing 20 different frames. Its subjects include architecture, a city at night, portraits, packaging, a vehicle, wildlife, mountains and tropical beaches. The test switched between filmstrip and library with a pause for each picture. Both highlights agreed with the document identity. Each of the 20 independently decoded images matched the RGBA bytes of the canvas.

The founder package includes the original 1440 × 950 WebM and a 38.04-second H.264 excerpt in real time. An [independent video check](evidence/phase28-2/navigation.json) found every source in the correct order in both files. It sampled every fourth frame at the canvas rectangle, reduced the video samples and originals to 24 × 24 RGB and required a mean absolute error below 8 with the second closest source over twice as far away. The original recording had at least five matching samples per picture. These approximate checks accommodate lossy video encoding. The browser's RGBA comparison is exact.

### Browser performance and accessibility

The isolated editor runs used the real browser modules, loopback project store, authorized images and local file decoding. They did not run GPU inference. Timings cover a click through publication of the visible decoded plane, measured at the change to the canvas busy flag. This excludes the independent comparison, browser automation delay and production network latency. Different browser and container environments preclude comparing engines as a performance ranking.

| Engine and evidence | Images matched | Median milliseconds | Slowest milliseconds | Burst selections |
| --- | ---: | ---: | ---: | ---: |
| [Chrome 158](evidence/phase28-2/lab/chrome.json) | 20 | 103.45 | 115.9 | 67 |
| [Firefox 141](evidence/phase28-2/lab/firefox.json) | 20 | 127 | 145 | 67 |
| [WebKit 26](evidence/phase28-2/lab/webkit.json) | 20 | 184.5 | 269 | 67 |

Each engine exercised a delayed earlier response, a 920 ms delayed brush upload, two rapid switches during that save, name editing on blur, duplicate media with different IDs, deletion protection, filters, keyboard browsing, comparison with stored PNG pixels and both ZIP modes. Canvas, layers, mask, Undo, Redo and refresh were checked across two edited documents. Editor checks covered 1440, 1280, 1024, 820, 768, 600, 390 and 320 CSS pixels. Axe found no violations in the scanned Assets, model and mobile states under WCAG 2.0 and 2.1 A/AA tags. Automated checks only cover the exercised states and rules.

### What changed outside the selected area

The 4080 test chose a perfume bottle for automatic background removal, then switched to a beach before submitting two localized jobs. The transparent cutout includes alpha 0 and 255. Both SDXL operations used the beach and the same mask. The [decoded bounds](evidence/phase28-2/decoded.json) of changed pixels were x 277–419 and y 389–552 inclusive in both files. No pixels outside this rectangle changed. The 768 × 768 working composition expanded by 128 pixels on each side to 1024 × 768. The generated sail shows a hard transition at the selection and the right edge of the expanded beach repeats foliage. These are examples of exact targeting with imperfect generated content. Feather the mask and inspect the join at 100% before approving work.

### Resolve downloads

The [4080 SUPER session](evidence/phase28-2/browser/masters2.json) used the authorized Phase 28.1 villa, a different source from the Palm House camera study. The verified source was a native 2048 × 2048 PNG. Coresome Resolve Preserve original produced 4096 × 4096 (27,932,845 bytes) and 8192 × 8192 (83,524,865 bytes). Both jobs referenced the same native SHA-256. A separate decoder read the entire downloaded PNGs. The 4096 master and 4096 composition matched at every RGB pixel. The 8192 result is a neural enlargement. Fit is a preview and the protected full PNG is the delivery file. No change was made to the existing model, source-size rules or commercial quality qualification.

### Full-resolution inspection and repeatability

The [Rig 4 session](evidence/phase28-2/browser/rig4.json) rendered the same seed through Klein → SDXL → Klein and then selected the earlier 2048-square villa. It opened the second 8192 × 8192 master at actual size. The browser decoded the full 8192-square image. Its media digest matched the 83,524,734-byte download. Both 8K downloads are in the Resolve folder. The 4080 SUPER and 5080 requests matched exactly. The PNG hashes differ. A separate band-by-band comparison of all 67,108,864 pixels found maximum absolute differences of 2 red, 2 green, 2 blue and 0 alpha on an 8-bit scale. Mean absolute differences in each RGB channel were below 0.002. This comparison measures repeatability. It cannot measure recovered detail.

The project then returned to a 1024-square composition. After saving a text layer, Stop took 21 seconds and Start took 84 seconds as observed from the QA browser. The same project name, selected thumbnail, original reference and editable text returned. The first recovery screenshot caught the loading state. It is included to show that state. It is insufficient on its own to prove rendered pixel recovery.

The [additional recovery session](evidence/phase28-2/browser/recovery.json) imported the signed Palm House project from the terminated Rig 2 4090 into a Rig 1 4080 workspace under the same QA owner. All nine source references matched in order. Separate text layers marked the day and night images. The 4080 stopped in 15 seconds and restarted in 79 seconds. The active night composition and the inactive day composition both retained the expected source, editable text, full RGBA digest and byte-identical exported PNG after reopening. Each edited export differed from its own original. The Recovery folder includes both recordings and all four exports.

## Architectural variation

All four 4090 batch outputs were saved separately. The five 4090 reference jobs and six [follow-up 5080 jobs](evidence/phase28-2/browser/rig3.json) carried the full SHA-256 of villa 0 as input. Each output downloaded under its own digest. The first side and street prompts barely moved the camera. The first drone request changed the upper part of the building without a convincing aerial view. The night result preserved the front composition and lit the interior and pool convincingly in this example.

The follow-up prompts specified camera position, framing and visible landmarks. The left request produced a garden path and a view down a wall. The right request looked along the pool terrace. The street request replaced the pool with access paving and a garage. The overhead request produced a top-down roof and garden. Two more requests gave wider corner studies. The glass divisions, timber screen, pool shape and relationship of the side walls vary. The multiple views are inventions from a single reference. They cannot establish unseen geometry, dimensions or property accuracy.

The archive presents the original, side studies, street, overhead and night together. It also retains the less successful first attempts, the camera prompts, seeds and unedited browser recordings. The studies are suitable for concept review. Use measured drawings or a 3D scene for a survey, construction or exact property representation.

## Rental path

The application page uses six authorized production examples, including a restored Lucerne photochrom with a Library of Congress link. The [preview manifest](evidence/phase28-2/preview-sources.json) records the source digest and web file digest for each size. The complete set of optimized files is 642,202 bytes. Lazy loading and responsive thumbnails avoid fetching all large examples on the initial visit. The public Showcase was left alone.

Hardware selection groups live packages by model. The selected location, included resources, capabilities and offer carry into review. A signed recheck immediately before the deployment request compares the price, policy, model configuration and included resources. The scheduler retains the final decision. SDXL acceptance remains mandatory. Provisioning is free. Editing and idle time count during Ready. Stop releases compute under the quoted storage terms. Terminate permanently removes the workspace. Closing the page leaves billing running.

The table records individual successful signed test packages. Prices and resources for a new rental come from a fresh quote. The 4090 baseline, for example, had 8 vCPU and 138 GiB SSD. Its subsequent test had 10 vCPU and 172 GiB. The UI displays package differences without exposing internal hosts.

| GPU and test placement | Hourly USD | vCPU | RAM GiB | SSD GiB | Included generation models |
| --- | ---: | ---: | ---: | ---: | --- |
| RTX 4080 · Rig 1 | 0.18 | 10 | 16 | 327 | Klein 4B and SDXL Base 1.0 |
| RTX 4080 SUPER · Rig 1 | 0.20 | 10 | 16 | 327 | Same two |
| RTX 5080 · Rig 3 | 0.27 | 7 | 16 | 173 | Both plus Z-Image Turbo and Klein Base 4B |
| RTX 5080 · Rig 4 | 0.27 | 8 | 16 | 217 | All four |
| RTX 4090 · Rig 2 | 0.35 | 10 | 20 | 172 | All four |

The Rig 3 5080 ran Klein 4B → SDXL Base 1.0 → Z-Image Turbo → Klein Base 4B → Klein 4B. It used the same glass cabin prompt, 1024 × 1024 and seed 28622 with 4, 25, 9, 50 and 4 steps respectively. The final Klein PNG matched the first byte for byte. The model names in the catalog describe the family. For placement-specific precision see the [hardware register](IMAGE_STUDIO_HARDWARE_QUALIFICATION.md) and [model licenses](IMAGE_STUDIO_MODEL_LICENSE_REGISTER.md).

A [pre-launch 5080 attempt](evidence/phase28-2/browser/rig4-entry.json) could not obtain a usable rate and some previews failed to load. All four cards withheld review. The commercial service recorded preview and quote requests, but its access log did not establish the failure cause. The account logged out without a deployment or charge. A fresh visit obtained a signed Rig 4 offer. A future occurrence should be checked with request status and transport telemetry. Never substitute a listed price for a missing signature.

### Regression scope

[Two backend runs](evidence/phase28-2/regression.json) passed all 849 tests, including integration with an isolated PostgreSQL server on loopback. The runs took 341.952 and 342.460 seconds. The TypeScript build and both Vite builds passed. Validation covered 41 documentation articles, 350 headed sections and 62 example blocks. The earlier Chrome, Firefox and WebKit editor regressions also passed. All generated evidence is from authorized material. The previous model licenses, hardware qualifications and access restrictions remain in effect.

## Release and rollback

| Change | Commit or receipt |
| --- | --- |
| Starting tree | `e5cf30495370cba2e3701f99041203fdf7f32efc` |
| Session document storage, validation, archive graph and agent payload | `81dbad71f49f48861fead31b6b89d8bdc0e9b1e5` |
| Entry, review, editor, selection and initial browser suite | `0912067a01a47cb8487165ca59f511cf01fd8ec7` |
| First successful web and gateway rollout, 19:36:05 UTC | `eedca2f0630adb1164de7f586a9ef29b33353757` |
| Mask timing, prompts, inspection and guide, 19:57:38 UTC | `c94754a4af63e757d619e902956cc2e24c206dbb` |
| Current web and gateway, 30 December 2026 | [Verified file digests and deployment receipt](evidence/phase28-2/stage3-deploy.json) |
| Agent receipts | [Rig 1](evidence/phase28-2/agents/rig1.json) · [Rig 2](evidence/phase28-2/agents/rig2.json) · [Rig 3](evidence/phase28-2/agents/rig3.json) · [Rig 4](evidence/phase28-2/agents/rig4.json) |

The two authenticated 4090 and 4080 SUPER successes used the first 28.2 release. The 4080 and both 5080 package checks used the follow-up. The agent-side change was already in place for all five. Current web is `image282-web-c94754a4af63` and gateway is `image282-workspace-c94754a4af63`. The [release backup](evidence/phase28-2/backup2.json) passed restore and replica verification at 19:56:10 UTC. No database or cache migration was required. The later evidence commit changes tests and delivery records only.

### Operator rollback procedure

1. Reconcile any subsequent production changes. Obtain the same Coresome-only idle window and acquire the existing exclusive, nonblocking `/run/lock/coresome-commercial-deploy.lock`. Pause if either current pointer or any reviewed hash differs from the stage 3 receipt.
2. Use the reviewed deployment checkout `/root/image282-c94754a4af63` and the functions in `scripts/phase28_2/release.py`. Check `idle()`, `site.verify_backup()`, `healthy()` and `protected()`. Preserve the returned protected state and both current release paths. Refuse on active work, absent recovery evidence or policy drift. Verify stage 2 web and gateway files against the stage 2 receipt. Do not copy the temporary QA configuration.
3. For an authorized rollback to the immediately preceding compatible editor, call `activate()` on the retained gateway sibling `image282-workspace-eedca2f0630a`. Check idle again and call `restart()` on the retained commercial sibling `image282-web-eedca2f0630a`. These helpers switch only Coresome release pointers and restart only their respective service. Leave document-aware agent version 0.4.72 installed. Reverting to 28.1 would remove selection fixes and risks losing inactive composition data on a subsequent save.
4. Require the exact stage 2 index and gateway hashes, nine healthy services, `check_pages()`, the same protected state, unchanged account configuration and normal application access. If that rollback fails, restore the saved matching stage 3 pair under the same lock and verify again. Do not restore an older customer database over live data. The initial automatic fallback was exercised. A deliberate reversal of the final production release was not performed.

## Live discovery and confirmation

Authenticated [Chrome](evidence/phase28-2/journey/production.json), [Firefox](evidence/phase28-2/journey/production-firefox.json) and [WebKit](evidence/phase28-2/journey/production-webkit.json) each passed 36 combinations of entry and review, theme and viewport on the deployed site. The three runs observed the same layout. No document overflow or clipped labels were detected by these checks.

| Viewport width in CSS pixels | Hardware columns |
| --- | ---: |
| 1600, 1366 | 4 |
| 1120, 1024, 820, 768, 600 | 2 |
| 390, 320 | 1 |

All three visited the separate Klein FP8, Qwen-Image-2512 FP8, Stable Diffusion 1.5, SDXL Base and FLUX.1 Schnell setup destinations. A reachable details page does not mean a model is currently rentable. In particular, Schnell remains unavailable and Qwen is a separate multi-GPU offer. The checks selected a 5080 package and followed its exact configuration into review. The license box initially blocked launch. A browser-injected HTTP 409 during the final recheck cleared acceptance and stopped submission on all three engines. A [candidate-build test](evidence/phase28-2/journey/candidate.json) also simulated a one-cent rate change and required review. These faults were injected only into the QA browser. The actual signed launches used real prices and production responses.

Across 24 automated production scans of entry and review (desktop and mobile, light and dark), axe reported zero violations for the configured WCAG tags. The authenticated generation, editing and lifecycle runs were in Chrome. The editor's Firefox and WebKit tests used isolated real project storage. Responsive screenshots are viewport tests on Linux. No physical phone, tablet, Safari or macOS certification is claimed. A commercial background worker logged an infrastructure overview timeout during the WebKit window. The browser checks completed. That timeout does not establish a cause for the earlier failed previews.

## Operational closeout

All [10 signed deployments](evidence/phase28-2/operations.json) were terminated and storage was released. The two Stop and Start cycles account for the difference between 10 deployments and 12 Ready intervals. They totalled 2,062.688 seconds. Charges include the full Ready time for the baseline, interrupted attempts and successful sessions.

| Internal qualification budget | USD |
| --- | ---: |
| Previously authorized remainder | 3.64433844 |
| Charged to designated internal test accounts | 0.14756929 |
| Remaining allowance | 3.49676915 |
| External payments and customer funds used | 0.00000000 |

Every charge reconciled to the corresponding closed controller interval, actual rate and two test-account balance deltas. The accounts use the production credit ledger. [Funding references](evidence/phase28-2/credit-origins.json) show administrative credit and a usage adjustment, with no paid order credit. No top-up or billing adjustment was initiated during this work.

[Temporary access was removed](evidence/phase28-2/grant-close.json) with the existing backup of the account policy. The [live policy audit](evidence/phase28-2/postcheck.json) confirmed one MFA-enrolled founder, two approved beta accounts, no temporary grants, both QA identities denied, anonymous access denied, matching release hashes and nine healthy monitored services. No founder workspace was opened or modified. The test only used the designated QA workspaces.

The [closing inventory](evidence/phase28-2/closing-health.json) at 20:27:20 UTC was compared with the [starting inventory](evidence/phase28-2/initial-health.json). There were no active claims, orphan claims, open usage intervals, unreleased test workspaces or new Xid or fallen-off-bus kernel events. All 19 eligible GPUs were mining with nonzero hashrate and accepted shares. No inspection or thermal safety gate was lifted.

| Rig | Mining / installed | Mining GPU temperatures at close | Test GPU count |
| --- | ---: | --- | ---: |
| 1 | 3 / 4 | 70–73 °C | 2 |
| 2 | 5 / 5 | 63–73 °C | 1 |
| 3 | 6 / 6 | 69–77 °C | 1 |
| 4 | 5 / 5 | 63–73 °C | 2 |

The first continuity check flagged one more changed miner than the terminal instance records showed. [Historical placement evidence](evidence/phase28-2/placements.json) identified two separate qualified 5080s used by the same Rig 4 workspace before and after Start. Each Ready interval was then matched to its completed GPU preparation, device, model, host, stop time and released storage. Exactly those six GPU miners changed container identity. All 13 unrelated miners retained their container identities. The excluded RTX 4080 SUPER on Rig 1 remains on its pre-existing physical-inspection hold. The owner must use the established physical inspection and supervised requalification procedure before that card can return.

## Remaining limits

- The observed controller read timeouts under concurrent load need a separate control-plane investigation. A single price and preview failure also remains unexplained. Every successful package test ran serially. This release does not establish a concurrency capacity guarantee.
- The production camera tests show concept views. Inspect invented geometry, mask joins, repeated content and fine detail before approving visuals. None of the private examples was published to the public Showcase or social media.
- An 8K master is protected from composition edits. Reopen its source to make a revised version. Signed archives stay bound to the owning account. Undo history is session-only. The changes do not reconstruct work already overwritten before this release.
- The tests used real production GPUs, desktop browsers and emulated viewport sizes. They did not cover physical handheld devices, independent security certification or repeated GPU qualification of each board in the fleet.

## Founder review map

The private archive opens locally. Extract it and open `index.html`. The QA customer name, sign-in screen, dashboard and private capture folder are excluded. Review screenshots show the test credit displayed by the product. That balance is separate from the authorization ceiling for these tests. The signed project can be imported only under the QA account that created it. Its image exports are available independently.

| Request | Evidence in the archive |
| --- | --- |
| 1–2. Reproduce the stale canvas and explain the fix | This report, `Before/workspace-0.webm`, `Editor/workspace-0.webm`, decoded reproduction hashes |
| 3–4. Entry and hardware before and after | `Before` and `Rental` including `hardware.png` and `package.png` |
| 5–7. Catalog, review and editor picker | `Rental/models.png`, review images, `Editor/models-in-rental.png`, `Models-5` and `Models-3` |
| 8–9. Theme and responsive evidence | Dark and light entry and review images, additional browser captures in `Rental`, editor states in `Isolated` |
| 10. Navigate 20 images | `Editor/navigation.mp4`, `Retouch/workspace-0.webm`, frame timestamps and RGBA comparisons |
| 11. Villa workflow | `Villa`, `Angles`, `Editor`, `QA project`, `Recovery` and the session requests |
| 12. Downloads | `Resolve`, `Exports` and `docs/evidence/phase28-2/decoded.json` |
| 13–14. Regression, accessibility and performance | `regression.json`, `lab`, `journey` and browser receipts in the evidence directory |
| 15–16. Release, fleet and charges | Deployment receipts, agent receipts, access checks, initial and closing health, `operations.json` |
| 17–18. Remaining limitations, release commits and rollback | This report, including the operating boundaries and rollback procedure |

Use the included `SHA256SUMS.txt` to validate extracted files. The archive's separate SHA-256 file verifies the entire download. The delivery commit is recorded by Git after the evidence is sealed. It is separate from the production source commit.
