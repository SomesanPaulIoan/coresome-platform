# Coresome Image Studio · Phase 28.1 founder report

**30 December 2026 · Production release image-28.2 · Restricted Founding Beta**

The founder and the two currently approved beta members can launch the unified editor on all five qualified single-GPU placements. The release includes neural 4K and 8K masters, automatic foreground selection and two additional generators on selected hardware. It retains the earlier guided profiles. The broader specification has open items, including independent security review and physical client testing. This release does not authorize public tenant access.

Start at [Image Generation](https://coresome.eu/apps/image) or open the private gallery in the delivery. Read the [customer guide](../web/src/docs/content/comfyui.md), [capabilities](IMAGE_STUDIO_COMMERCIAL_CAPABILITIES.md), [hardware measurements](IMAGE_STUDIO_HARDWARE_QUALIFICATION.md), [image quality review](IMAGE_STUDIO_8K_QUALITY_REPORT.md), [license register](IMAGE_STUDIO_MODEL_LICENSE_REGISTER.md) and [85-row closure matrix](PHASE_28_1_MASTER_CLOSURE.md). The matrix records each of the 32 new sections, 37 original sections and 16 supplementary sections.

## What customers can use

| GPU | Placement | Verified rate | Generation within one rental | Resolve 2048² → 8192², including PNG encode |
| --- | --- | ---: | --- | ---: |
| RTX 4080 | Rig 1 | $0.18/h | Klein 4B FP8 and SDXL Base | 12.66 s |
| RTX 4080 SUPER | Rig 1 | $0.20/h | Klein 4B FP8 and SDXL Base | 12.71 s |
| RTX 5080 | Rig 3 | $0.27/h | Both plus Z-Image Turbo and Klein Base at FP8 | 13.01 s |
| RTX 5080 | Rig 4 | $0.27/h | Both plus Z-Image Turbo and Klein Base at FP8 | 13.24 s |
| RTX 4090 | Rig 2 | $0.35/h | Both plus Z-Image Turbo and Klein Base at BF16 | 12.96 s |

Measurements are means for repeated Alpine runs and exclude browser transfer, queueing and other workspace overhead. Both 5080 placements have independent measurements. The signed offer controls the available CPU, RAM, SSD and charge. All five placements ran serial model-switching trials at two vCPUs. No rates changed. The single-card 4090 record now matches the tested single-device topology where a NUMA identifier was unavailable. No multi-GPU constraint changed.

Use Klein up to 2048² for native square generation. Higher native sizes had unreliable materials and geometry. SDXL stays within its qualified pixel envelope. The two new text generators are qualified at 1024². An early BF16 trial on the 16 GB 5080 stopped at the memory guard. FP8 was separately exercised. The released editor also supports single-reference instructions, masked SDXL editing, manual selection with automatic reconstruction, bounded four-sided expansion, BiRefNet Lite matting, layer masks, text, tone curves and 8-bit TIFF.

**8K is an enhanced PNG.** Resolve v1 uses locally trained residual inference, adaptive tiles, overlap and a conservative color bound. The square 2048 → 4096 → 8192 path uses two learned passes. The large-output guard limits the ratio above 4096 to 4×. Square, widescreen and portrait results were decoded and inspected. Normal composition editing and conventional export remain limited to 4096 pixels per side. Download larger files from Queue. Six strength profiles share one network. Optional creative refinement can invent content.

An 11-image matched reduction test measured mean 4× PSNR of 26.93 dB for Resolve, 26.70 for prior Detail and 26.27 for Lanczos. That modest gain applies to these reductions. Zoomed inspection still shows soft fronds, noise, difficult translucent edges and occasional repeated textures. The revised repair reduced visible color stamps and expansion seams. Inspect each mask boundary before accepting. Earlier failures and the unsuccessful low-source 8K approach remain in the technical evidence.

## How to review the demonstration

Extract each ZIP into its own directory. Open **index.html** locally. Review **Compare** at 100%, 200% and 400%. Gallery previews are compressed viewing copies. **Masters** contains unchanged downloads in the marketing and complete packages.

1. Open **Ambre** and recording **01-Product-and-models** for a generated perfume bottle, cutout, generated set, editable typography, model switching and master export. The production composition has three image layers and two text layers.
2. Compare the Caribbean, Alpine, villa and portrait originals against their 4096² and 8192² masters. The independently decoded Caribbean file is **Caribbean-master-8k.png**. An earlier selection downloaded the 4096² item and remains documented in the receipt. The corrected file is in the gallery.
3. Review the [Library of Congress Lucerne photochrom](https://www.loc.gov/pictures/item/2001703039/) (LC-DIG-ppmsc-07206). Its 1024 × 775 source supports 4096 × 3100 under the released enlargement limit. The package deliberately omits an 8K master for this photograph.
4. See **06-Revised-repair** and the port comparison for the later repair. The additional 4080 and SUPER masters demonstrate the lower-price hardware. Per-project costs in **Provenance** sum only recorded operations.
5. Play **Video/caribbean.mp4**. The production Image Studio PNG fed a separately authorized Wan session. The 832 × 480 generation was center-cropped to 480 × 480, with 49 distinct decoded frames at 24 fps. A local decoder extracted the final frame for a browser import back into Image Studio. This is a file handoff.

The complete package contains 11 owner-signed project archives. They remain tied to their originating QA accounts. The founder can use the PNG files under a different account. Same-owner transfer succeeded from Rig 2 to Rig 3 and from Rig 4 to Rig 1. The other QA identity could not import the first account's archive. The private gallery, 39 editor screenshots, eight workspace recordings and three 4:5 promotional drafts contain no public Showcase placement or LinkedIn publication. Review the drafts and rights before any publication.

## Release and regression evidence

| Item | Verifiable result |
| --- | --- |
| Starting point | Git `654acc2fc4d737902617889e913e096bbe156c6d`, live image-28.1 from `92998605ad4c` |
| Commercial and gateway | `image281-web-3524dc2eaa8a` and `image281-workspace-3524dc2eaa8a`, source `3524dc2eaa8a93d51de6799056268cc777183182`. [Installed hashes](evidence/phase28-1/stage1-deploy.json) and [promotion](evidence/phase28-1/stage1-promote.json) |
| 4090 topology | [Single placement correction](evidence/phase28-1/single.json) from `232fdf7073d36a4b5ecce9a39732eb41af7711ef` |
| Rig helpers | `0.4.71-texture-rig1` through `rig4`, final compositor source `87941a38c3c705ed6c714a525e06235daba95adc`. [Per-rig receipts](evidence/phase28-1/agents/texture/) |
| Acceptance | [Evidence commit](evidence/phase28-1/acceptance.json) `6ce697dd3762ce6b3075b32a727e9c1f303580e9`. Seven successful production browser rentals across two authorized QA accounts including one video rental. Rig 4 Stop/Start restored the project. |
| Access | [Live check](evidence/phase28-1/postcheck.json) confirmed five offers for the authorized cohort, owner MFA enrollment, two former QA identities denied, no temporary access and anonymous denial. This used normal QA browser sessions and read-only cohort checks. No real customer's session was used. |
| Regression | [846 tests passed](evidence/phase28-1/tests.json) in 345.595 s including isolated PostgreSQL. Commercial and workspace builds passed. A clock-dependent resend test was fixed with a deterministic window and an additional rollover assertion. Authentication policy stayed intact. |
| Browser | Production Chrome. Local Chrome 158, Firefox 141 and WebKit 26 ran the editor checks. Zero automated accessibility violations in the scanned layer, light and narrow states. Narrow views used emulation. npm audit reported zero known findings across 128 dependencies. |
| Recovery | [Replica and restoration verified](evidence/phase28-1/backup4.json) at 18:29:16 UTC before promotion. Prior releases and configuration retained. Nine services and protected site checks passed. Gated Coresome-only restarts occurred in idle windows. No schema migration or live rollback was performed. |

The browser harness initially timed out waiting for a deployment. The allocation closed before Ready and the subsequent test used a longer response wait. A separate engineering preparation detected a changed unrelated test container and failed closed. It was retried after the test was isolated. Post-run charges were reconciled after settlement. No retry disabled a safety check.

## Budget and infrastructure closure

| Scope | Closed Ready intervals | Ready seconds | Internal credit debited |
| --- | ---: | ---: | ---: |
| QA A | 3 | 857.281 | $0.07763645 |
| QA B | 5 | 1129.988 | $0.08118161 |
| Engineering | 29 | 3735.455 | $0 |
| Total | 37 | 5722.725 | $0.15881806 |

The [usage ledger](evidence/phase28-1/operations.json) reconciles the authorized $3.80315650 opening allowance to **$3.64433844 remaining**. Engineering completed 301 operations in 2263.10 job seconds. Its Ready-time equivalent was $0.27095628, uncharged. No customer credit, external payment or additional budget was used.

At [18:41:58 UTC](evidence/phase28-1/closing-health.json) all 38 test allocations were terminated, with zero retained test storage claims, orphan devices or open usage intervals. All four hosts were online. Rigs 1–4 reported 3, 5, 6 and 5 active miners with positive hashrates. Core temperatures on those boards ranged from 70–73, 63–72, 69–78 and 63–73 °C respectively. Nine were under adaptive protection and retained commercial eligibility. No unrelated miner ID changed. No new Xid or fallen-off-bus kernel event was found since 16:45:34 UTC.

**On-site action required.** Rig 1's fourth board, the SUPER identified by UUID hash prefix `cf1e9164e91a2844`, remains isolated following Xid 32. Inspect the physical card, seating, PCIe path, power leads and cooling during approved maintenance. Record the actual findings in the safety workflow and supervise requalification before release. See the [diagnostic evidence and sequence](IMAGE_STUDIO_HARDWARE_QUALIFICATION.md).

## Outstanding decisions

Keep the current restricted access gate. Arrange independent review of the tenant security boundary and real client-device acceptance. No test in this delivery substitutes for either. Obtain checkpoint-specific rights before evaluating restricted alternatives. Use separately budgeted cache capacity for additional large variants without evicting live models. Additional native resolutions, aggressive restoration, multi-reference conditioning and automatic face synthesis require their own physical and visual qualification. Direct cross-product transfer, perspective editing, independent adjustment layers, resumable master downloads and high-bit-depth color handling remain open engineering work. The [matrix](PHASE_28_1_MASTER_CLOSURE.md) identifies the rest by requirement.

## Retrieve the files on a Mac

Use the authorized private network and the existing verified Rig 2 SSH identity. The files are in `/mnt/data/` on Rig 2. Run the following in Terminal.

```sh
cd "$HOME/Downloads"
scp paul-ioan-somesan-rig-ai-2@100.106.202.56:/mnt/data/coresome-phase28-1-highlights.zip .
scp paul-ioan-somesan-rig-ai-2@100.106.202.56:/mnt/data/coresome-phase28-1-marketing.zip .
scp paul-ioan-somesan-rig-ai-2@100.106.202.56:/mnt/data/coresome-phase28-1-complete.zip .
scp paul-ioan-somesan-rig-ai-2@100.106.202.56:/mnt/data/coresome-phase28-1-SHA256SUMS.txt .
shasum -a 256 -c coresome-phase28-1-SHA256SUMS.txt
```

All three should report OK. After extraction, run `shasum -a 256 -c SHA256SUMS.txt` inside the chosen folder to verify its contents. The highlights and complete packages include the source revision in RELEASE.txt. The Git delivery receipt records the final external hashes separately to avoid self-referential checksums.
