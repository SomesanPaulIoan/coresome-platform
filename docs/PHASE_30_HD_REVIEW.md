# Shore • direct Full HD review

The benchmark remains the [reviewed 720p source](PHASE_30_BASELINE.md). The [protocol](PHASE_30_NATIVE.md) records the source grid, clocks, model and acceptance criteria. All timings below are private internal rentals. Each stage adds newly generated pictures to the previous motion state. The study has no release effect.

## 4 × RTX 4090, direct opening

**Continue for evaluation.** The brunette looks over and the blonde and redhead turn towards each other. The last second feels like a real exchange. The different hair colors and the sheen on the green fabric hold. The feet sink into the sand, sometimes with a grainy clump where the lifted toes should be distinct. Look at frames 30, 44 and 75 at full size. The footfalls look too coordinated.

The [76-picture record](evidence/phase30/rig2-opening.json) shows three detected bodies and three face detections in every picture. The costume sampler saw green, white and burgundy in the expected order on all of the first 75 pictures. These observations cannot establish identity. The matched first five seconds give the following correlations of normalized left-minus-right ankle height. A high positive score flags a matched step pattern.

| First five seconds | Left and center | Center and right | Left and right |
|---|---:|---:|---:|
| Reviewed 720p | .750 | .665 | .280 |
| Direct Full HD | .865 | .825 | .947 |

The opening is more synchronized, especially the two outside walkers. The larger grid also changes how the original random stream falls on the subjects. The result warrants testing the performance over time and trying a separate initial noise pattern. No preference for the whole HD take is implied.

### Measured execution

Each board executed 1,200 transformer blocks in the actual 50-step sample. A separate 187,680-token block ran on each board before generation. Sampling took 9,702.40 seconds. Ready time was 10,868.63 seconds, $4.226689 equivalent. The four VRAM peaks in logical device order were 19,613, 19,233, 19,233 and 19,613 MiB. Driver utilization averaged 42.82%, 45.78%, 40.24% and 43.86% over setup and generation. Those percentages include loading and periods when the other shard was running. The maximum measured temperature was 77 °C. All four cards returned to mining after the opening. The fifth miner kept its identity. There was no memory kill or safety trip.

The native H.264 presentation has SHA-256 `87821bd5a45b4034a2f04690828363587fb9e6e1edb430e638aff35382e6c0f6`. All 76 sets of visible luma and chroma samples matched the same four-line crop of the 1920 × 1088 source. Playback is exactly 76/15 seconds. The reduced comparison uses identical timestamps and the original 720p performance as its left source.

## A controlled alternative for the opening

The 720p source has more independent footfalls. Using the same seed over a larger tensor does not align its random values spatially. Test a second Full HD input noise field that retains the coarse spatial pattern of the original random draw while supplying new independent fine detail. Keep prompt, shot timing, source still, network, sampling and guide strength unchanged. Judge the footage and the walking rhythm on the same board type. Check for improved staggering of the steps, natural contact and intact expressions. A more independent rhythm at the expense of anatomy or stable identity still fails.

[Couple to Control](https://arxiv.org/abs/2605.11311) motivates testing correlations between random draws while preserving individual Gaussian distributions. This implementation is an independent cross-resolution experiment. For each channel, time cell and offset within a 2 × 2 transformer patch, form an orthonormal two-dimensional cosine transform. Replace the first 45 × 80 coefficients of a fresh 68 × 120 random field with the corresponding coefficients of the original **noise**, then invert. The original seed supplies the coarse field. The independent stream uses that seed plus 2³¹. There is no input MP4, resized image sequence, precomputed 720p output latent or low-resolution diffusion pass. All denoising takes place at 1920 × 1088.

The [CPU checks](evidence/phase30/shared-field-cpu.json) cover each scheduled shape and seed. Projection back to the original coordinates recovered the coarse random draw with a worst absolute error under 2.1 × 10⁻⁷. The tests also check the small operator's output covariance against the identity and verify time and patch separation. This does not predict whether the characters will move differently or whether the audience will prefer the result. Inspect the new footage independently. Keep any inherited state within the branch that produced it.

## 5 × RTX 5080, direct opening

The founder liked the 4090 opening. Its exact source, display crop and state are preserved alongside the 5080 control in the [opening checkpoint manifest](evidence/phase30/openings.json). The two performances have almost the same glances, hair motion and timing. Three bodies and three face detections were present in every picture on both rigs. In the first 75 pictures on the 5080s, the three ankle correlations were .858, .827 and .953. The synchronized steps are visible on both. The [full observation record](evidence/phase30/rig4-opening.json) retains the flags and measured device usage.

| Direct trial | 4 × 4090 | 5 × 5080 |
|---|---:|---:|
| Pictures and native fps | 76 at 15 | 76 at 15 |
| Full HD sampling | 2 h 41 min 42 s | 4 h 47 min 01 s |
| Total Ready interval | 3 h 01 min 09 s | 5 h 05 min 44 s |
| Fetch time, included | 918.33 s | 850.73 s |
| Logical transformer shard transfers | 124.91 GiB | 249.81 GiB |
| Maximum VRAM on any card | 19,613 MiB | 15,225 MiB |
| Maximum temperature | 77 °C | 69 °C |
| Internal equivalent | $4.226689 | $6.879025 |

The 5080s executed 800, 800, 800, 800 and 1,600 transformer blocks. Peak VRAM was 14,841, 14,455, 14,455, 15,225 and 14,851 MiB. Driver utilization averaged 23.29%, 23.44%, 24.21%, 47.05% and 23.37% across the in-rental measurement. Logical order and the device enumeration order of the telemetry tool can differ. The shared final shard serializes the two guidance branches. The per-board maximum-context probes succeeded and the smallest observed free memory immediately after a probe was 1,297 MiB. Repeated full-context execution still requires measurement.

The same reference image produced slightly different clean conditioning cells. Relative RMS difference, normalized by the 4090 array, was .00306 in the anchor and .06322 across the 19 newly generated cells. Mean absolute difference over the visible 8-bit luma plane was 1.353 across the 76 pictures, with a maximum per-picture mean of 2.358 at frame 65. The footage is visually close in the opening. It is too early to infer equivalence later in the scene. The extra board has shown no visible advantage in this shot.

Both opening rentals closed, with automatic mining recovery. The two complete 15.2-second reviews have separate leases and costs. Preserve the 4090 branch for continued evaluation. A reported elapsed time covers the measured session, including setup and return. It is not a guaranteed service time.
