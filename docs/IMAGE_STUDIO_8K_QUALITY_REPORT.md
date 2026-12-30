# Image Studio 8K visual and engineering review

30 December 2026 · Resolve v1 is enabled for bounded neural enlargement on the five approved single-card placements. 8K describes the output dimensions. Maximum native generation is 2048 × 2048 on the approved Klein square preset. Neither an upscaled file nor a synthetic texture proves that an original scene contained a particular detail.

## What changed

The earlier Detail pipeline sometimes emphasized irregular texture. Increasing the generation canvas also introduced duplicate objects and distorted glass or materials. The fixed high-resolution [native trials](PHASE_28_REPORT.md) still make those large canvases poor defaults. A tiled decoder addresses decoder memory. It cannot repair erroneous global composition. No causal attribution to precision, aspect conditioning or latent training is established by these trials.

Resolve is a new, locally trained residual 2× network. The [training recipe](../scripts/phase28_1/train.py) uses procedural charts with deliberately varied edges, lines and texture and no customer data. The [inference code](../coresome/creator_resolve.py) combines its predicted detail with a conventional base, bounds local color excursions and repeats the learned step for larger targets. A requested intermediate size can require a final Lanczos fit. The browser's ordinary resize remains separate. For a 2048² source, an 8192² master uses 2048 → 4096 → 8192. A 4096² source needs one pass. Import limits, canvas size and available disk still apply.

The default Preserve profile uses 82% residual mix before strength. Product uses 74% with a one-level overshoot allowance. Portrait uses 58% and a small first-pass Noise blend. Landscape uses 94%, Maximum detail 100% and Restoration 78% with stronger first-pass denoising. Strength scales these effects. They are tunings of a common model, not six independently trained networks. Creative refinement is an explicit separate SDXL operation at a supported source size. It can change identity, text or geometry. No automatic face generation, colorization or assertion of historical accuracy.

The worker starts with a 512, 256 or 128 pixel tile according to free memory, reads neighboring pixels, discards the halo and blends tile intersections with a cosine ramp. Opaque and premultiplied-alpha paths are separate. Unload precedes the isolated process. Cancellation, low-space checking, source hashes and temporary-directory lifetime protect existing work. Recoverable CUDA OOM halves the tile to a floor of 32 and replays the affected pass. A CPU test injected OOM and verified retry. None of the physical matrix runs required retry, so actual CUDA OOM recovery is not certified. The maximum measured difference in the tiled vs single-pass unit check was bounded by one 8-bit level.

## Evidence and gate

* Five matched 20-job hardware sequences and a 23-job two-vCPU sequence produced 86 results with a long edge of 7680 or 8192. These include harder low-source experiments withheld from customers. The same 2048² Alpine source was repeated twice per sequence, with equal complete PNG hashes within each pair. The physical cases included 8192², 7680 × 4320 and the portrait rotation. The extra sequence also covered 4096 → 8192 and 5632 custom. Engineering files larger than 2048 retain the complete-output digest plus actual 1024² pixel windows. The browser evidence contains the real full-size downloads.
* The 11 held-out source crops were reduced from 512² to 256² and 128². Each input was processed by Lanczos alone, previous Detail at 45 and Resolve Preserve at 90. The [source-level scores](evidence/phase28-1/matched.json) and [comparison procedure](../scripts/phase28_1/compare.py) can be checked against the images in Technical/matched. Average PSNR is in dB. Higher is better. Lower error is better. This measures a known degradation. It cannot judge true unknown detail on a new photograph.
* The previous native, Lanczos, earlier 4K, earlier experimental 8K and new 8K matched windows are in Technical/inspect. Compare contains three different fields for each production project at 100%, 200% and 400%. Crops contains the underlying pixel windows. Inspect the downloaded PNG for the whole field. A result can be sharper without being more accurate.

| Scale | Method | Mean absolute pixel error | Mean PSNR | Gradient error |
| --- | --- | ---: | ---: | ---: |
| 2× | Lanczos | 4.4160 | 30.7994 | 5.4135 |
| 2× | Prior Detail | 4.0275 | 31.7101 | 5.0714 |
| 2× | Resolve | 3.9013 | 32.0354 | 4.9901 |
| 4× | Lanczos | 7.1623 | 26.2682 | 6.7991 |
| 4× | Prior Detail | 6.7679 | 26.7034 | 6.6564 |
| 4× | Resolve | 6.6444 | 26.9266 | 6.6157 |

## Visual judgement

| Area | Inspection and decision |
| --- | --- |
| Perfume | The large AMBRE type edges are cleaner than the pixelated original. The glass keeps the bottle geometry. Small type still benefits from a real text layer. Translucent edges may need manual work. |
| Caribbean | Reef color and overall palm structure are consistent. The individual fronds remain soft at high zoom. Use Preserve for natural transitions. |
| Alpine | Rock ridges and snow boundaries benefit from local contrast. Fine rock and snow can still repeat. Avoid treating new texture as geological detail. |
| Villa | Vertical window edges remain continuous in the samples. Reflected foliage is softly resolved. No promise of architectural accuracy. |
| Portrait | Eyes and lashes retain their positions. Some eyelashes and colored noise remain visible at 400%. Hair wisps need inspection after matting. The additional 4080 SUPER run put the subject on a solid background before enlargement. |
| Lucerne | Gentler grain in the selected areas with residual noise and lost microdetail at the roofline. The 1024 × 775 photochrom was limited to a 4096 × 3100 deliverable. The 8× trial is excluded. |
| Repair | Earlier samples showed a colored rectangle and a vertical expansion seam. Local scanline estimates, measured texture from outside the mask and separate tone and detail transitions reduced these artifacts. The retest changed only x 271–370, y 730–859. At high zoom a slight texture transition remains. A narrow edge can reflect nearby patterns. Always inspect the result before use. |
| Text, wildlife, vehicles, fashion | Included in matched corpus or matte checks. Fine lettering, fur strands, transparent material and repeated fabric are still difficult. A successful matte on a product does not establish semantic accuracy on every object. |

Review supported a conservative, opt-in enlargement for design and photography. It did not establish superiority for every image or quality equivalence to native 8K. No continuous tile grid was apparent in the inspected regions. The review was an engineering visual check, without an independent panel or exhaustive examination of every pixel in the 86 experimental results. Preserve the source. Switch back to 4K when added texture is distracting.

## Production masters

| Project | Source | First master | Largest delivered | Recorded job seconds | Processing equivalent |
| --- | --- | --- | --- | ---: | ---: |
| Ambre | Klein 2048² plus a Z-Image set and type | 4096² | 8192² | 72.770 | $0.007075 |
| Caribbean | Klein 2048² | 4096² | 8192² | 66.329 | $0.004975 |
| Alpine | Klein 2048² | 4096² | 8192² | 54.593 | $0.004094 |
| Villa | Klein 2048² | 4096² | 8192² | 55.085 | $0.004131 |
| Portrait | Klein 2048² | 4096² | 8192² | 55.186 | $0.004139 |
| Lucerne | [Library of Congress photochrom](https://www.loc.gov/pictures/item/2001703039/) | 4096 × 3100 | 4096 × 3100 | 7.428 | $0.000557 |

Times sum jobs with recorded settings in the exported projects. Review, compositing, file transfer and idle time belong to the separate Ready ledger. Additional independent 8192² browser exports came from the 4080 and 4080 SUPER. The first Caribbean download named 8k was actually the previous 4096² queue item. Its dimensions and hash remain in the original receipt. The package uses only the independently decoded Caribbean-master-8k.png for that 8K deliverable.
