# Coresome Image Studio · Phase 28 founder report

30 December 2026 UTC · Private Founding Beta review

## Scope and audit

The original guided Image Generation profiles, inputs, outputs and existing rentals remain available. Image Studio uses the same commercial identity, MFA, permission check, pricing snapshot, exact scheduler contract, allocator, quota-controlled encrypted workspace, browser gateway and signed ComfyUI runtime. No independent scheduler, billing path, per-operation fee, GPU pooling, third-party inference or public registration was introduced. The video editor, training, inference, GPU Cloud and legacy SSH tools retain their own routes and controls.

Before rollout the audit covered the live catalog and signed quotes, the four-rig inventory and cache revisions, the per-GPU miner membership, prior qualification records, Creator portability and enhancement implementations, account gates, public documentation, release pointers, service digests, backup verification and protected sites. New rentals opt in explicitly at review. They retain the consent snapshot for SDXL, mount both immutable caches and can switch engines without changing GPU ownership. Existing instances keep their deployment snapshot. A standalone 4090 SDXL test provides no evidence of a two-cache contract on Rig 2. A 5080 tested on Rig 4 does not confer the Rig 3 grant.

## How to read the evidence

* The [guide](../web/src/docs/content/comfyui.md) describes the customer controls. The [model register](PHASE_28_MODELS.md) records rights, versions, dependencies, SHA-256 values and rejected alternatives. The [corpus](../scripts/phase28/corpus.json) fixes prompt text and seeds. The [first probes](../scripts/phase28/probe.py) identify their own ordered prompts, including the reference and mask instructions.
* [Engineering runs](evidence/phase28/engineering.json) used one scheduler-assigned GPU, its actual allocation and an exact-container UUID check. Status timestamps and sampled device memory include the stack, driver and allocations. A switch time here includes the first complete result on the new model. The observed phase boundaries do not isolate pure weight-load time.
* [Resolution trials](evidence/phase28/quality.json) include failures. The harness sampled GPU MiB, temperature in °C, power in W, cgroup bytes and workspace usage. Peaks can miss short spikes. RAM includes caches and is not a minimum requirement. SSD is the maximum observed change in occupied workspace bytes relative to the trial baseline. It excludes in-memory PNGs, host image layers and the read-only caches. The allocator determined every reservation. CPU figures describe the grants, not tested minima.
* Native numbers use one image, Euler, four steps with the FLUX.2 scheduler or 25 steps on the normal SDXL schedule. The first product request includes cold initialization. Tests processed jobs serially. A three-image browser variation batch exercised this path. There is no measured benefit from introducing additional GPUs. No multi-GPU offer was added.
* The enhancement probe times the neural operation from an already running process. The second time includes encoding, decoding and proof preparation. The customer queue also loads the isolated process, validates media and writes the result. Use customer measurements for planning. Processing equivalents multiply seconds by the applicable hourly rate and divide by 3600. They overlap Ready time and must never be added to the bill.

## Physical measurements

The following 1024-square runs give representative individual seconds, with all repeats in the raw evidence. The 4090 has SDXL only. On the other rows the standard warm shot is Klein, then SDXL is selected for the same beach prompt. The reference edit switches back to Klein after several SDXL operations. The two 5080 hosts have separate runtime qualification scopes.

| Host and GPU | Trial | First | Warm | Switch through first SDXL image | Warm SDXL | Reference edit | Mask | Expansion | 2× | Noise | Peak MiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 · 4080 | 4080-e | 32.30 | 2.72 | 23.55 | 6.05 | 6.94 | 6.59 | 7.39 | 3.77 | 2.60 | 14763 |
| 1 · 4080 SUPER | 4080s-d | 32.44 | 2.75 | 22.86 | 5.15 | 7.26 | 5.78 | 6.57 | 3.84 | 2.63 | 14810 |
| 2 · 4090 | 4090-b | 16.54 | 4.60 | — | 4.79 | 5.09 | 5.35 | 5.40 | 5.00 | 3.33 | 9944 |
| 3 · 5080 | 5080-b | 21.18 | 2.46 | 16.82 | 5.18 | 9.71 | 5.83 | 5.57 | 4.66 | 3.21 | 14836 |
| 4 · 5080 | 5080b-c | 19.72 | 2.46 | 16.42 | 5.47 | 8.20 | 6.22 | 5.98 | 4.67 | 3.46 | 14876 |

The larger native ladder used the same single-bottle prompt, seed 28041. Each group lists seconds in the order 1536 square, 1536 × 1024, 1024 × 1536, 2048 square. The original 5080 attempt rejected both graphs because the installed tiled decoder requires temporal arguments for still images too. The corrected graph passed all eight reruns. This table combines those 5080 runs with its original successful neural trials. Reported maxima are for this set of runs only.

| GPU | vCPU / RAM GiB / SSD GiB | Klein | SDXL | VRAM MiB | RAM GiB | SSD MiB | °C | W |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 4080 | 10 / 16 / 327 | 37.21 / 4.61 / 4.62 / 14.51 | 31.73 / 9.51 / 9.39 / 28.46 | 14121 | 3.51 | 15.99 | 71 | 251.72 |
| 4080 SUPER | 10 / 16 / 327 | 36.96 / 4.32 / 4.62 / 14.01 | 30.57 / 8.16 / 8.37 / 25.70 | 14168 | 3.50 | 16.06 | 68 | 316.42 |
| 4090 | 8 / 20 / 147 | — | 19.03 / 6.88 / 6.93 / 20.57 | 8536 | 3.31 | 10.62 | 62 | 308.51 |
| 5080 · Rig 3 | 7 / 16 / 176 | 19.60 / 4.10 / 4.11 / 13.35 | 19.71 / 7.89 / 7.97 / 24.30 | 14260 | 7.46 | 15.91 | 70 | 323.95 |

All four variants decoded the target sizes. The archive input was 1024 × 775. The widescreen trial cropped a 1024 × 576 field and tested both orientations. The square 8K stress input was prepared by conventionally scaling an archive crop to 1024 square. These trials measured Noise 1 and Detail 1 together at 45% unless specified. The tiler uses a 16-pixel halo on each edge, keeps valid centers, picks the initial size from current free memory and splits on CUDA memory exhaustion. It assembles the surface on CPU. Higher than 4× requires two neural passes. The rate column gives the engineering reference in USD per hour, including the 4090 compute reference.

| GPU | Rate | 2048 × 1550 | 4096 × 3100 plus encode | 4096 strength 100 | 8192 × 6200 | 8192 strength 100 | 7680 × 4320 | 4320 × 7680 | 8192 square plus encode | Square peak MiB |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| 4080 | 0.18 | 0.72 | 0.46 / 2.54 | 0.25 | 2.56 | 1.32 | 1.41 | 1.63 | 3.27 / 12.43 | 829 |
| 4080 SUPER | 0.20 | 0.72 | 0.42 / 2.48 | 0.26 | 2.55 | 1.36 | 1.43 | 1.76 | 3.32 / 12.50 | 857 |
| 4090 | 0.35 | 0.82 | 0.53 / 2.64 | 0.26 | 3.13 | 1.57 | 1.49 | 1.49 | 3.72 / 12.96 | 1143 |
| 5080 | 0.27 | 0.86 | 0.57 / 2.70 | 0.36 | 3.10 | 1.56 | 1.52 | 1.48 | 3.61 / 12.80 | 739 |

Preserve takes extra time to compute and blend the conventional base. A faster 100% run does not mean better quality. At 512 × 388, JPEG quality 30, the 4080 trial's 45% reconstruction had RGB RMSE 23.38 / 23.34 / 21.66 compared with 23.67 / 23.64 / 22.08 for Lanczos against the original. This is a small improvement on one degradation. It cannot certify professional restoration.

## Visual acceptance and production work

The 5080 corpus ran 11 text prompts and used two additional source cases from the archive trials. The 1024-square Klein shots took 14.587 s cold and 2.054–2.342 s warm in the engineering harness. “SLOW LIGHT” was legible. The carton lettering was ambiguous at the D in “HIGH MEADOW”. The automotive example resembles a recognizable sports car with a badge despite the unbranded prompt. Keep generated logos and packaging out of fidelity claims. The fox fur, jacket weave, night reflections and small architectural details are included for private inspection. These are engineering samples, separate from the production projects.

| Klein 4B FP8, Rig 3 | Seconds | Peak MiB | Cgroup GiB | °C | Equivalent USD | Visual decision |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 2560 square | 22.942 | 15474 | 2.34 | 68 | 0.001721 | Reject for the distorted neck and mottled metal |
| 3072 square | 36.806 | 13490 | 2.62 | 68 | 0.002760 | Reject for broken glass and smeared reflections |
| 4096 square | 86.320 | 14676 | 6.83 | 68 | 0.006474 | Reject for a second object at the edge, loss of structure and blown highlights |

The workers decoded full files, retained their hashes and returned 1024-pixel inspection windows and scaled overviews above 2048. These engineering trials cannot stand in for the browser exports. At 1536 square SDXL generated a pair of perfume bottles on a prompt asking for one. The 2048 version detached the glass and caps. The same defect occurred on the other GPU models. Higher SDXL rungs were stopped. Klein held the count at 1536 and 2048, with imperfect tubing and cap shape. On Rig 3 the four independent 2048 scenes below retained coherent geometry. This supports a 2048 square option on this exact profile. Balanced remains 1024. The more expensive choices change composition and do not guarantee superior results.

### Six projects from authenticated Chrome

All PNGs in the two customer comparisons came through the production browser. Each downloaded before-image and enhancement was decoded and checked against the corresponding media inside its own signed project. The first rental used the 4080 SUPER and the second used the 5080. The signed layered project from Rig 1 reopened on Rig 3 with byte-identical exported PNG. A Stop/Start on the original rental preserved the project and exported composition as well. Job costs shown below are rounded and overlap the hourly rental.

| 5080 project | Native or source | Native generation seconds / USD | 4K seconds / USD | 8K trial seconds / USD |
| --- | --- | --- | --- | --- |
| Caribbean | 2048 square | 26.47 / 0.00199 | 14.42 / 0.00108 | 28.93 / 0.00217 |
| Alpine | 2048 square | 16.37 / 0.00123 | 14.33 / 0.00107 | 29.52 / 0.00221 |
| Villa | 2048 square | 16.16 / 0.00121 | 14.11 / 0.00106 | 28.14 / 0.00211 |
| Portrait | 2048 square | 16.08 / 0.00121 | 13.99 / 0.00105 | 26.53 / 0.00199 |
| Perfume | 1024 square campaign | Imported layers | 9.36 / 0.00070 | 25.58 / 0.00192 |
| Lucerne | 1024 × 775 | Original scan | 7.60 / 0.00057 | 20.58 / 0.00154 |

4K means 4096 square or 4096 × 3100 here. 8K means 8192 square or 8192 × 6200. Each starts from its own original composition. The 5080 projects use Preserve at 45%, with Noise enabled for Lucerne. The 4080 SUPER review is a separate 4× run from 1024 sources with 4× job times of 8.2, 8.2, 7.6, 8.2, 8.1 and 6.3 s respectively. The original interface rounded job times and did not store elapsed time in each project. No missing per-job times have been inferred from the video. The new archive includes exact job seconds.

* **Perfume.** Three seeds, a chosen product, a separate generated background, a conventional cutout, opacity and shadow controls, real text and adjustments. Glass fringes remain near the collar. The rejected masked edit produced an obvious bright object. The first comparison preserves the original product layer. In a separate branch, SDXL at 0.22 strength changed the accent in SÉRAC, the subheading and the glass before Detail enlargement. Do not select this branch for finished packaging.
* **Caribbean.** The same-rental comparison used the same prompt and seed. Klein better matched the foreground palm in my judgment. The edit introduced a sailboat. The 2048 generation is a fresh scene with a different palm arrangement. Ripples still look soft at 8K. Expansion preserved center pixels in physical probes, but edge reflections and seams disqualified the workflow from this demonstration.
* **Alpine and villa.** The stronger edge response can accentuate crosshatching on snow. The glazing and timber stayed aligned on the villa. Shaded stone gained little discernible texture. Inspection windows included tile crossings. No consistent hard tile boundary was visible in the selected crops.
* **Portrait.** The adult is generated. Skin grain, hair and tiny colored speckles remain visible. There is no face replacement. Stable framing cannot prove identity preservation.
* **Lucerne.** [Library of Congress, The Alps, Lucerne, Switzerland](https://www.loc.gov/pictures/item/2001703039/), Prints and Photographs Division, LC-DIG-ppmsc-07206. The [archive JPEG](https://cdn.loc.gov/service/pnp/ppmsc/07200/07206v.jpg) is a historic photochrom with [no known publication restrictions](https://wwws.loc.gov/rr/print/res/244_phot.html). It tests a real photographic print, not modern portrait restoration. The roof edges become clearer. Foliage turns painterly at high strength. Preserve the original for historical interpretation.

These are qualitative judgments with matched samples. A conventional browser resize is included as a control. The restrained neural correction is useful for edges at 4K. It does not consistently recover trustworthy fine texture at 8K. A successful 67.11 MP download alone cannot justify enabling 8K.

### Framing and repeatability

A further 29 Klein shots held prompt, seed and sampler constant. Each pair below gives landscape and portrait seconds, with a warm model. The first 768-square request on each was cold. The [resolution evidence](evidence/phase28/quality.json) records dimensions, cgroup and GPU samples, digests and the different cache scopes.

| GPU | 768 cold | 1216 × 832 | 1856 × 1216 | 2048 × 1344 | 2496 × 1664 | 2560 square | Max MiB / °C |
| --- | ---: | --- | --- | --- | --- | ---: | --- |
| 4080 | 31.18 | 3.09 / 3.06 | 6.89 / 6.84 | 8.82 / 8.63 | 13.88 / 13.98 | 25.15 | 15177 / 72 |
| 4080 SUPER | 31.49 | 2.84 / 2.83 | 6.54 / 6.35 | 8.46 / 8.42 | 13.22 / 13.24 | 23.78 | 14936 / 67 |
| 5080 | 16.68 | 2.55 / 2.57 | 6.14 / 6.13 | 7.92 / 7.66 | 12.27 / 12.32 | separate trial | 14388 / 68 |

The portrait and landscape framing retained one product. At 2560 both 4080 variants showed the same rough metal and warped neck as the 5080. Larger 3072 and 4096 rungs on these cards would repeat a failed composition with less operating margin. They were not run. Successful framing probes alone do not add those shapes to the production allowlist. The private Framing folders include the evaluation windows. Above 2048 the file without the overview suffix is a crop, even when the name describes the original full canvas.

### Image and video exchange

The existing download and upload path kept the accounts and local workspaces isolated. A 4090 rental received the Caribbean reference for the approved Wan 2.2 TI2V 5B workflow. The first attempt timed out because the browser harness failed to recognize the Simple interface. The rental was terminated and accounted for. The corrected run verified the uploaded first-frame reference and downloaded an H.264 file in 38.907 seconds of video processing, equivalent to about $0.00378. It decoded to 49 distinct luma frames at 24 fps, 2.042 seconds without sound. The generation setting was 832 × 480 with crop. The delivered file is 480 × 480. It must not be presented as a widescreen export.

## Production capability matrix

| Exact scope | Native generation | Editing and neural output | Availability |
| --- | --- | --- | --- |
| Rig 1 · RTX 4080 16 GiB and 4080 SUPER 16 GiB | Standard Klein four-step and SDXL Base settings up to roughly one megapixel | One reference, masked SDXL, Noise at original size up to 1536 per side, Detail 2× and 4× from at most 1024 per side | New signed founder Studio rentals, subject to availability and health |
| Rig 3 · RTX 5080 16 GiB | Standard settings plus Klein 1536 square, 1536 × 1024, 1024 × 1536 and 2048 square | Same editor plus Preserve, Detail strength, optional independent SDXL variation and custom enlargement from at most 2048 per side up to a 4096 long edge within factor limits | New signed founder Studio rentals on this exact profile |
| Rig 2 · RTX 4090 24 GiB | Existing SDXL profile, separate video qualification | Engineering tests only for still enhancement | Existing guided application and video catalog, no new dual-model Studio |
| Rig 4 · RTX 5080 16 GiB | Existing guided profiles | Initial qualification evidence only | No new Studio grant |

Review the [requirements ledger](PHASE_28_CLOSURE.md) for all 37 original and 16 supplementary sections. In particular, edge-connected cutouts require manual checking. No automatic subject model, turnkey object removal, accepted generative expansion, identity restoration or 8K product was activated. The editor uses an 8-bit browser canvas. Retain the source for metadata, high bit depth and color-managed work.

### Validation

The final full backend run passed 834 tests in 341.116 seconds with the PostgreSQL integration flag enabled, a dedicated local temporary database and an isolated Docker ID. A separate neural and image run passed 22 tests in 1.844 seconds. These suites overlap. The frontend and workspace bundles built. Documentation validation reported 41 articles, 349 sections, 86 sitemap URLs and 62 code examples. The production npm dependency audit reported zero known findings at the time checked. Existing signed runtime and artifact controls still apply. This pass did not re-certify the full supply chain.

The [browser results](evidence/phase28/browser.json) cover Chrome 158.0.8127.107, Firefox 141 and WebKit 26 with local editor fixtures, projects, export, dimensions and browser decoding. Axe recorded no findings in the tested layers, light and mobile states on each engine. Tested responsive widths include 320 pixels. These are emulations. They do not prove physical mobile performance, full WCAG compliance or signed production behavior in every browser. The production recordings are from authenticated Chrome.

### Original RTX 4080 follow-up

A third authenticated still rental started with both models mounted. It submitted five images sequentially with the same product prompt, 1024 square resolution and seed 28041. The exported ZIP contained five distinct images with exactly the same bytes as the five corresponding media objects in the project.

| Model or setting | Steps | Seconds | Processing equivalent USD |
| --- | ---: | ---: | ---: |
| Klein cold | 4 | 32.171 | 0.001609 |
| SDXL Fast, including switch | 12 | 20.804 | 0.001040 |
| SDXL Balanced | 25 | 5.756 | 0.000288 |
| SDXL High Quality | 32 | 7.395 | 0.000370 |
| SDXL Maximum Quality | 40 | 8.775 | 0.000439 |

Klein matched the requested cylindrical cap. All SDXL variants gave a square cap. The 25, 32 and 40 step images retained a curled tube and very similar lighting. I would use Balanced here. The first Fast job includes loading, so these rows cannot establish a warm speed ranking.

The signed campaign reopened with the same pixels. A new small brush stroke above the cap softened a distracting shadow. A second, larger feathered rectangle with seed 63882 removed it more completely but left a slightly smoother plaster patch. In both tests every RGBA pixel outside the saved alpha mask matched the original campaign. The second mask covered 16,391 pixels including its feather. The edit took 6.700 seconds. Its 4096-square neural result took 8.103 seconds and matched the original media bytes in the exported campaign archive. Both versions and the separate text and product layers are preserved.

Chrome then decoded the final frame of the real Creator Studio video offline. The PNG was uploaded to a fresh project on that same 4080 rental. An exposure adjustment and 4× neural enlargement produced a 1920-square still in 3.223 seconds of processing. The downloaded PNG and the saved project media matched pixel for pixel. This return path requires local download and import.

## Release, access and rollback

Production is **image-28.1** on `image28-web-92998605ad4c` and `image28-workspace-92998605ad4c`. [Image Generation](https://coresome.eu/apps/image) shows the hardware-first selector to the approved founder account after normal sign-in and MFA. Launch a new eligible rental to use Studio. Existing rentals keep their original capabilities. Confirm the price, local resources and license at the review step. No additional GPU is reserved when opening a project or changing a model.

The application source is `92998605ad4cd8d88eaaf5f05621914e252d1412`. The promotion check is from `addc807bbbadea3953156f5dde187a1f674c7f87`. Rig 1 uses the first helper from `e052809f7f57d680f3c8d076b56b2bea4010238b` in agent 0.4.68-images-rig1. Rig 3 uses 0.4.68-images-rig3 from the production source. Their agent installations retained all four and all six miner container identities respectively. Rigs 2 and 4 retained their agents. The concurrent site changes already on main were preserved.

The [operations evidence](evidence/phase28/operations.json) contains the live file hashes, release history, backup receipts, signed-project scope and health samples. Before founder activation the release operator verified the encrypted backup completed at 15:43:32 UTC with a passing restore drill and verified second replica. The operator checked the installed sources, release links, activity, existing configuration, license and protected services under the deployment lock. The founder change needed only a scoped commercial-service restart. The two previous QA deployments used the Coresome gateway and commercial services. No database migration or system-wide service restart was performed.

The follow-up read verified one approved MFA-enrolled owner, zero temporary grants, both QA identities denied Image Studio access, nine healthy services, four protected service entries, matching installed files, expected public responses and the anonymous private-catalog denial. The founder's personal session was never used. The existing Founding Beta perimeter remains. No unrestricted tenant access, Showcase updates, social posts or public presentation campaign were authorized or made.

Keep the versioned previous web, gateway and agent releases and private pre-change configuration links. For a rollback, fence new grants and recheck idle state, hashes and current access policy with the deployment lock held. Restore the last compatible web and gateway pair with a reviewed configuration excluding temporary QA accounts. Validate the public routes, protected service identities, default-deny account behavior and existing rental contracts before reopening grants. Never restore an expired trial grant as the steady state. No production rollback was exercised. The backup restore drill and retained rollback files are separate evidence.

## Billing and infrastructure reconciliation

The [production receipts](evidence/phase28/acceptance.json) include signed quote decisions, upload and download actions, file hashes, timings, recovery, authorization closure and failures. The 17 single-GPU engineering allocations returned 202 successful operations and two failed requests. All 17 released storage and restored the selected miner. Combined recorded operation time was 1722.713 seconds. Engineering Ready time was 2237.896 seconds, equivalent to $0.14386674 at the reference rates. That amount was not a customer charge.

| Authenticated run | Ready seconds | Actual internal credit used, USD |
| --- | ---: | ---: |
| 4080 SUPER · two Ready intervals | 673.531 | 0.03741838 |
| 5080 · detailed comparison | 779.344 | 0.05845083 |
| 4090 · first video attempt | 115.834 | 0.01126163 |
| 4090 · successful reference clip | 70.739 | 0.00687737 |
| 4080 · settings, mask and return frame | 288.612 | 0.01443059 |
| **Total** | **1928.060** | **0.12843880** |

The earlier phase left $3.93159530 of the authorized internal QA allowance. The remaining allowance is **$3.80315650**, separate from the QA account ledger balance of $5.81157769. No customer funds, payment provider or paid external generator were used. The scheduler recorded 4165.955 seconds across 23 closed usage intervals and 22 terminated allocations. This includes engineering and authenticated rentals. Each browser credit delta reconciled to its Ready intervals to within one millionth of a dollar. The browser reported zero open usage and confirmed logout for each attempt. The original Stop took 27 seconds and Start took 81 seconds by browser polling. These are elapsed transition observations, not billed durations.

| At 15:59:17 UTC | Installed | Mining / eligible | Highest sampled °C | Applied power limit range W |
| --- | --- | --- | ---: | --- |
| Rig 1 | 1 × 4080, 3 × 4080 SUPER | 3 / 3 | 75 | 150–320 including the hold |
| Rig 2 | 5 × 4090 | 5 / 5 | 73 | 235–320 |
| Rig 3 | 6 × 5080 | 6 / 6 | 78 | 252–320 |
| Rig 4 | 5 × 5080 | 5 / 5 | 73 | 250–320 |

All 19 active miners showed positive reported hashrate. No GPU had an active or orphaned claim. Commercial eligibility refers to the general fleet, not a Studio entitlement. The per-device records include thermal status, actual power and limit, PCIe link, accepted shares, hashrate and pseudonymous miner identity. Adaptive power changes were left in effect. The final 4080 pilot changed only its own miner identity.

**Physical inspection remains necessary on Rig 1.** At 14:45:19 UTC the kernel logged NVIDIA Xid 32 for miner-cuda13 on the RTX 4080 SUPER at 0000:65:00.0, device alias `cf1e9164e91a2844` (UUID suffix `e37bd`). The protection service latched its inspection hold at 14:45:23. The concurrent QA rental used a different SUPER, alias `cbfb8f72f4942915`. The held board is unclaimed, isolated, non-mining and commercially ineligible. Its last sample was 49 °C with a 150 W ceiling. No physical cause has been established. No reset, forced restart, hold clearance, driver change or override was attempted. The initial 20/20 mining state was not recovered. Keep this board excluded until inspected and requalified.

## Private founder delivery

Use the private `coresome-phase28.zip` supplied with the handoff or the owner-authorized file transfer path `/mnt/data/coresome-phase28.zip` on Rig 2. Verify the archive hash against the handoff, extract into a fresh folder and run `sha256sum -c SHA256SUMS` inside `coresome-phase28`. Open **Index.html** locally, then the two interactive review pages. **README.md** maps the projects, master images, comparison windows, product alternatives and workspace recordings. Only sanitized receipts and validation scripts are in Git. Signed project archives stay bound to the QA owner. A different account can import the PNG files but cannot open the QA signatures. No ownership check was relaxed for delivery.

The [media receipt](evidence/phase28/media.json) records 287 decoded PNG and JPEG files, five complete VP8 workspace recordings and the H.264 clip. A smaller review ZIP includes the native stills, selected comparison sheets, the finished campaign, interface screenshots and video. It omits the heavy 8K masters and account-bound archives. The full package contains the raw trial masters and the signed projects.

For a reproducible offline check, run `python3 scripts/phase28/reconcile.py` from the repository. Add `--private /path/to/coresome-phase28` with Pillow installed to match the private recordings, downloaded ZIP, matched settings, edited regions, enhanced campaign and returned video frame against the evidence. Local digest verification does not confer import rights.
