# Light over the Ridge · private comparison and visual decision

The new spatial candidate improved the controlled reconstruction test that blocked Phase 27. The improvement is clearest on edges, shaded contours and modest motion. The master remains a private review candidate. The test does not establish true UHD detail, faithful face reconstruction, artifact-free interpolation or commercial readiness.

## Review set

The [saved film](PHASE_25_4_CREATOR_STUDIO_REPORT.md) used a native 832 × 480 Wan canvas at 16 fps with an 832 × 468 visible area. The render starts from six verified video takes, seven picture edits and the two original sound stems. It does not enhance the old 1080p24 delivery. The earlier reference, standard and isolated motion files were retained. No music or environmental material was generated. The same 18.25-second edit is used throughout.

| File in private package | Delivery | Pictures | Bytes |
| --- | --- | ---: | ---: |
| original.mp4 | Approved 1920 × 1080 at 24 | 438 | 7,525,798 |
| baseline.mp4 | Standard fit, 3840 × 2160 at 16 | 292 | 23,779,609 |
| fullhd.mp4 | Detail 1, 1920 × 1080 at 16 | 292 | 13,352,778 |
| spatial.mp4 | Detail 1, 3840 × 2160 at 16 | 292 | 40,850,577 |
| motion.mp4 | RIFE 4.26, 832 × 468 at 60 | 1,095 | 2,237,269 |
| combined.mp4 | RIFE 4.26 and Detail 1, 3840 × 2160 at 60 | 1,095 | 42,947,965 |
| web.mp4 | H.264 fast start, 1920 × 1080 at 60 | 1,095 | 12,172,601 |
| mobile.mp4 | H.264 fast start, 1280 × 720 at 60 | 1,095 | 3,857,840 |

The standard file is the previous project's bicubic compositor fit. The controlled measurements below use a separate explicit Lanczos baseline. Detail 1 learns a 4× luma residual and uses conventional chroma scaling. 832 × 468 becomes 3328 × 1872 before the last fit to UHD. RIFE uses the actual fractional source interval for each layer. Original edit boundaries, endpoints, detected cuts and exact duplicate inputs prevent synthesis across those joins. Text is composed after picture processing. Embedded cuts rely on a heuristic, which can miss subtle changes or conservatively hold on fast motion.

The private CPU master used four bounded lanes and libx264 veryfast, CRF 16 with a 48 Mbps cap. Its elapsed time was 304.178 seconds. The CUDA comparisons use CRF 19, 26 Mbps and a separate continuous final encode. In the four-4090 film the 1,095 picture samples comprise 73 exact source samples, 998 RIFE evaluations and 24 endpoint holds. These are layer counts. The CPU render started before the source and endpoint counters were instrumented. Its zero values for those two fields are unavailable data. The CUDA attribution comes from actual later processing.

[Full decode and audio checks](evidence/phase27-1/ridge.json) show matching MP4 audio and video track end times, a decoded AAC padding tail of 11.333 ms and approximately 0.999677 correlation with the approved mix. The web and mobile encodes copy the master AAC packets. [Chrome playback](evidence/phase27-1/playback.json) reached the end of each. The combined and web tests reported two dropped pictures each during playback under concurrent CPU load. Decoder timing and container frame count are separate checks. Open Review.html from the extracted folder for synchronized playback, a draggable divider, stepping and detail inspection. Frame extracts are genuine decoded pixels. The files are private and contain no account credentials.

## Controlled reconstruction

Training used procedural patches only. The [fixed interval test](../scripts/phase27_1/quality.py) verifies the source hash for every signed Coresome shot and uses frames 8–15 of each. It reduces each clean reference 4× with Lanczos, reconstructs the original size, and also measures synthetic luma noise at standard deviation 8 on a 0–255 scale. This is deliberately matched to one downsampling kernel. A more damaged or differently sampled upload can behave differently.

| Method | RGB PSNR, dB ↑ | Luma SSIM, 8 × 8 blocks ↑ | Edge error ↓ | Temporal error ↓ |
| --- | ---: | ---: | ---: | ---: |
| Lanczos | 32.317 | 0.89712 | 2.725 | 3.099 |
| Phase 27 SPAN | 30.478 | 0.87899 | 3.333 | 3.463 |
| Detail 1 | 33.377 | 0.90948 | 2.651 | 2.919 |

[All 32 shots and 256 pictures](evidence/phase27-1/reconstruction.json) are included. Detail 1 won on mean PSNR in 32 of 32 shots. On the first 11, 34.201 dB compares with 32.992 Lanczos and 31.010 SPAN. On the additional 21 it scored 32.946 versus 31.963 and 30.199. Edge error measures differences in horizontal and vertical luma gradients. Temporal error is the absolute change in reconstruction error between successive pictures. It does not measure optical-flow-compensated flicker or guarantee motion stability. Structural similarity is a perceptual proxy. No unlicensed learned metric weights were introduced.

Noise 1 raised the noisy reference from 30.457 to 35.355 dB and SSIM from 0.72924 to 0.92626. Applying it to clean footage also changed the image (43.979 dB, SSIM 0.99123). Leave it optional and off. This is insufficient evidence for deblocking, camera-noise restoration or face enhancement.

## Independent pictures and motion

The [Xiph collection](https://media.xiph.org/video/derf/) marks FourPeople, Johnny, KristenAndSara, vidyo1, vidyo3 and vidyo4 as public domain. The [test](../scripts/phase27_1/portrait.py) reads only the first 22,120,001 bytes of each 720p60 uncompressed Y4M, verifies fixed geometry and uses the first 15 frames per clip. No sound, model training, marketing or distribution of the people samples. The [source prefix hashes and scores](evidence/phase27-1/portraits.json) cover 90 additional pictures. Detail 1 won all six shot averages at 30.877 dB, compared with 29.651 Lanczos and 28.867 SPAN. Block SSIM was 0.90592, 0.88481 and 0.88561 respectively. Detail's temporal error was 2.084 versus 2.161 Lanczos.

In the [independent motion retest](evidence/phase27-1/portrait-motion.json), each sequence's second picture was identical to its first. These six perfect hold matches dominate the dB average because the test floors MSE at 1e-8. Over all 42 withheld pictures the hold averaged 46.080 dB and RIFE 39.046. RIFE won 36/42 and averaged higher SSIM (0.96441 versus 0.94162). The 36 distinct targets averaged 39.309 dB RIFE versus 32.405 hold. This duplicate-reference analysis is supplemental. A hidden repeat between two different input pictures cannot reliably be inferred from those endpoints. In [the 99 Coresome comparisons](evidence/phase27-1/held-motion.json), RIFE beat nearest in 92, including every Ridge case. Seven coastal losses remain. [Synthetic cadence](evidence/phase27-1/cadence.json) also tests 16→30, 16→60, 24→60, 25→60, 24→25 and 30→50.

For the 42 combined HD midpoints, motion first averaged 0.124 s/pair and 29.998 dB. Detail first averaged 1.476 s/pair and 30.672 dB, with smaller temporal error (2.623 versus 3.050). These are CPU timings without caching the two reconstructed endpoints across pairs. The current pipeline chooses source-size motion to bound memory and compute. A higher-cost order deserves separate acceleration and review. It has no activated preset. The [three prior encoding measurements](evidence/phase27/orders.json) show increasing source preservation and size at 24/19/16 CRF. The three names do not indicate three different model qualities.

## Encoding and compressed sources

In a [second encoding study](evidence/phase27-1/encoding.json), each of the six original Ridge shots and the public coast clip contributed 32 consecutive pictures at 832 × 468 and 16 fps. Each row is a mean over seven decoded two-second files, using the Studio H.264 encoder on CPU. The noise test takes the decoded result as input to Noise 1. The reference is the original decoded shot.

| Preset | CRF | Video cap Mbps | Mean bytes | Encode seconds | PSNR dB | After noise filter |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fast | 24 | 16 | 105,308 | 0.377 | 40.247 | 40.245 |
| Balanced | 19 | 26 | 226,604 | 0.458 | 44.438 | 43.742 |
| Maximum Quality | 16 | 32 | 306,650 | 0.480 | 45.805 | 44.707 |
| Deliberately degraded control | 38 | 1 | 14,121 | 0.257 | 32.208 | 32.257 |

The first three rows support meaningful encoding choices with one model recipe. The degraded control improved by only 0.049 dB, and filtering the higher-quality encodes reduced accuracy. Do not offer Noise 1 as a compression repair feature. The encoding times exclude enhancement and are specific to those inputs.

## Fast traffic

A second [held-out test](evidence/phase27-1/traffic.json) uses frames 82–102 of [A1 Koeln Zeitraffer](https://commons.wikimedia.org/wiki/File:A1_Koeln_Zeitraffer.webm) by Superbass under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The 1920 × 1080 VP9 time-lapse has no soundtrack. We downsampled locally to 480 × 270 for spatial testing, and to 960 × 540 for ten withheld midpoints. We measured the whole frame and a fixed rectangle intersecting both carriageways. No original or adapted traffic pictures are included in the repository, package or marketing. No training on this clip.

Full-picture reconstruction averaged 25.69 dB and 0.6733 SSIM for Detail, 25.47 and 0.6526 for Lanczos, 24.73 and 0.6076 for SPAN. RIFE beat the hold on all ten road crops, averaging 24.89 dB compared with 20.54. Yet at frame 99 the leading white lorry is displaced, the right side is smeared and small cars change position. The time-lapse produces extreme displacement between consecutive observations. Static background accuracy dominates the metric. Exclude rapid traffic and time-lapse from any fidelity claim. The editor advises checking a sample.

## Visual review and publication decision

At the 1, 7, 13 and 17 second Ridge checkpoints, the new result retains more variation in dark rock, snow boundaries and shaded ridges than the earlier SPAN result. At full pixel size the mountain remains soft and some high-frequency surfaces are ambiguous. First Light preserves distinct areas of wave reflections, while distant palm clusters remain soft. In the FourPeople test the sweater contours and high-contrast banner edges are crisper, but the lettering remains distorted at 4× reconstruction and eyes are soft. The motion sample retains the broad gestures and glasses more convincingly than spatial reconstruction recovers lost text. These are inspection findings, without a blind panel or an identity guarantee.

The material covers alpine rock and snow, coastline, water, boats, foliage, architecture, indoor people, clothing, fine signage, hand movement and calibration charts. The traffic pan failed the small-object check. Extreme occlusion, severe low light, compressed faces and animation still lack representative coverage. Public assets and broader product claims stay unchanged. No approval is implied by a file's resolution.
