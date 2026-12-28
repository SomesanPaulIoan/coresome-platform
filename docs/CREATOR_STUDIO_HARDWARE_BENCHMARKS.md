# Creator Studio hardware benchmarks

28 December 2026 UTC · [Profile limits](CREATOR_STUDIO_FINAL_CAPABILITIES.md) · [Signed production prices](evidence/phase25-2/quotes-refined.json) · [Per-job observations](evidence/phase25-2/production-browser.json)

## Choosing an Essential configuration

Each comparison below uses one Wan 2.2 TI2V 5B 832 × 480 text shot at 49 frames, 24 fps and 20 steps with seed 614275. The first three measurements are the previously recorded signed-runtime controls, linked individually. The two paired runs used the same protocol. The subsequent warm shot was conditioned, so timing differences include a change in workflow. Equivalent cost is the measured first generation in seconds times the hourly rate divided by 3,600. Billing covers the entire READY interval.

| Device and evidence | USD/h | Text s | Next shot s | Text equivalent USD | Video max MiB per board |
| --- | ---: | ---: | ---: | ---: | --- |
| [1 × 4080 SUPER](evidence/phase25-1/super1/run.json) | 0.20 | 41.494 | 34.012 | 0.002305 | 15,660 |
| [1 × 5080](evidence/phase25-1/bw1/run.json) | 0.27 | 42.890 | 33.717 | 0.003217 | 15,350 |
| [1 × 4090](evidence/phase25-1/high1/run.json) | 0.35 | 33.615 | 26.129 | 0.003268 | 23,164 |
| [2 × 4080 SUPER](evidence/phase25-2/dual-super/run.json) | 0.40 | 44.456 | 33.637 | 0.004940 | 15,932 / 258 |
| [2 × 5080](evidence/phase25-2/dual-bw/run.json) | 0.54 | 42.917 | 33.605 | 0.006438 | 15,810 / 270 |

The 4080 SUPER had the lowest cost on this comparison. The 4090 was fastest. The 5080 provides an 81-frame landscape option. On each pair the second board stayed at its initial memory footprint through text, handoff, synthesis and music. Doubling the hourly rate bought no material improvement. Paired offers are withheld. These results apply to the observed workloads and placements only.

The short single-device tests had already demonstrated inference. The missing step was admission against an exact signed, 16 GiB system memory profile. The release adds scoped rows on Rig 1 and Rig 3, each requiring seven vCPUs, 16,384 MiB and the approved local cache and image identities. It keeps the 4090 placement and existing floor for other offers. The runtime keeps the existing memory-efficient engine and sequential release of resources. No untested quantizer, alternate CUDA package or blanket resource reduction was introduced. The signed quote determines available SSD and resource guarantees.

### Additional physical runs

Each source and continuation was decoded. Durations below are paired wall times in seconds. [Unmodified trial](evidence/phase25-2/canvas-super/run.json) · [Revised conditioning](evidence/phase25-2/canvas-refined/run.json) · [5080](evidence/phase25-2/canvas-bw/run.json)

| Device | Canvas and frames | Text | Conditioned | Decision |
| --- | --- | ---: | ---: | --- |
| 4080 SUPER | 480 × 832, 49 | 43.943 | 35.701 | Reject initial handoff due to a visible horizontal artifact |
| 4080 SUPER | 480 × 832, 49 | 42.252 | 40.690 | Retain 20-step profile after review |
| 4080 SUPER | 832 × 480, 49 | 37.289 | 38.960 | Retain 20-step profile, repeated in the 12-shot production film |
| 4080 SUPER | 832 × 480, 81 | 62.926 | 52.150 | Abrupt shoreline change |
| 4080 SUPER | 832 × 480, 81 | 62.923 | 61.270 | Higher step count reduced the jump but shoreline distortion persisted |
| 4080 SUPER | 480 × 832, 81 | 61.258 | 56.395 | Decoded, no matching 20-step pair, withheld |
| 5080 | 480 × 832, 49 | 43.758 | 35.425 | Retain |
| 5080 | 832 × 480, 81 | 63.874 | 52.135 | Retain |
| 5080 | 480 × 832, 81 | 61.398 | 55.520 | Retain |

The maximum adjacent-frame mean luminance difference for the affected 81-frame landscape continuation was [12.345](evidence/phase25-2/canvas-super/frames.json), [4.849](evidence/phase25-2/canvas-refined/frames.json) after the change, and [1.967](evidence/phase25-2/canvas-bw/frames.json) on the 5080. Review included the actual pictures. These numbers alone are not quality thresholds. All 18 new canvas takes decoded with zero duplicate frames. The five infrastructure probes closed five READY intervals with zero customer charge and $0.093814 total equivalent at the individually rounded reported values.

## Both Pro libraries in the production browser

| Measurement | 4 × 4090, Rig 2 | 5 × 5080, Rig 3 |
| --- | ---: | ---: |
| USD per READY hour | 1.40 | 1.35 |
| A14B FP8 text, 49 frames | 226.296 s | 293.233 s |
| Conditioned A14B FP8 image, 49 frames | 230.358 s | 292.116 s |
| First TI2V after image engine | 27.152 s | 35.648 s |
| First observed text weight loading | 6.615 s | 6.624 s |
| First observed text motion phase | 18.424 s | 21.419 s |
| First observed image weight loading | 6.513 s | 6.531 s |
| I2V peak MiB per device | 19,186 / 18,781 / 8,356 / 5,503 | 11,639 / 11,119 / 11,637 / 11,119 / 11,535 |
| Highest job temperature | 71 °C | 76 °C |
| Browser delivery | 32.333 s, 15 takes | 7.875 s, 3 takes |

The 4090 pair of A14B jobs cost approximately $0.178 in generation time versus $0.220 on the lower hourly rate 5080 configuration. The browser observed the first motion phase after the T2V to I2V switch at 21.365 s on the 4090s. On the 5080s the first prompt-encoding observation was 18.362 s and the first motion observation was 21.295 s. See the event records for each phase. Observation times include preparation and polling. They do not measure an isolated CUDA load. The smaller engine exposes total generation time without a reliable separate loader clock. The 4090 film's 13 TI2V takes ranged from 22.1 to 31.5 s. These results establish sequential switching and nonuniform per-device memory use. No claim is made that every model uses every reserved GPU or that distributed VRAM is one memory pool.

## Audio timings

Previously measured worker seconds on the same pinned runtime. The [browser trials](evidence/phase25-2/production-browser.json) add customer UI generation, waveform inspection, mixing, playback, export and recovery. Each column includes setup for that job.

| Device | 10 s ACE-Step | 30 s ACE-Step | 60 s ACE-Step | Directed synthesis |
| --- | ---: | ---: | ---: | ---: |
| [1 × 4080 SUPER](evidence/phase25-1/super3/run.json) | 36.345 | 40.638 | 44.696 | 7.526 |
| [1 × 5080](evidence/phase25-1/bw1/run.json) | 23.538 | 27.792 | 31.986 | 9.348 |
| [1 × 4090](evidence/phase25-1/high1/run.json) | 23.478 | 26.847 | 30.212 | 9.300 |
| [4 × 4090](evidence/phase25-1/proada1/run.json) | 24.657 | 34.286 | 32.540 | 9.831 |
| [5 × 5080](evidence/phase25-1/probw2/run.json) | 25.870 | 29.558 | 36.834 | 9.034 |

## Live resource and cost observations

Each row is one signed browser deployment with two READY intervals. The [ledger](evidence/phase25-2/production-browser.json) includes individual job clocks, observed phases, source hashes and billing intervals. [Telemetry](evidence/phase25-2/production-power.json) uses three-second GPU samples and five-second readings of the customer cgroup high-water mark and workspace filesystem before the first Stop. The RAM value includes charged page cache. Workspace usage excludes the protected shared cache, image and host filesystem. A sample maximum is a lower bound on an instantaneous peak.

| Deployment | GPU | Peak MiB per board | Peak cgroup GiB | Used workspace MiB | Max °C | Highest sampled W | READY s | QA credit USD |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| summit | 4 × RTX 4090 | 23388 / 18781 / 8356 / 5503 | 12.71 | 96.46 | 71 | 326.60 | 1194.584454 | 0.46456062 |
| tide | 1 × RTX 4080 SUPER | 15564 | 7.39 | 47.90 | 66 | 294.04 | 820.366894 | 0.04557594 |
| arc | 5 × RTX 5080 | 15112 / 11119 / 11637 / 11119 / 11671 | 21.88 | 18.43 | 76 | 320.43 | 848.466812 | 0.31817505 |
| ember | 1 × RTX 4090 | 23036 | 12.21 | 9.25 | 60 | 321.33 | 295.945890 | 0.02877252 |
| ember2 | 1 × RTX 4090 | 23164 | 5.42 | 16.47 | 61 | 320.67 | 264.559840 | 0.02572110 |
| glass | 1 × RTX 5080 | 15174 | 11.09 | 30.62 | 71 | 322.58 | 382.241904 | 0.02866815 |

Summit and Tide are the marketing-review films. Arc is the second Pro regression. Ember's first test client read an absent optional field after the older project was re-exported. Its successful generation, import and expense are retained. Ember2 passed from launch through saved edit. Glass is the new single-5080 profile.

| Deployment | Text / next s | Total video generation s | Music s | Synthesis s | Export s | Picture s | Decoded audio end difference ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| summit | 226.296 / 230.358 | 817.429 | 32.655 | 9.023 | 83.334 | 32.333 | +8.000 |
| tide | 38.504 / 38.480 | 460.226 | 43.592 | 7.026 | 73.663 | 24.083 | +2.000 |
| arc | 293.233 / 292.116 | 620.997 | 25.430 | 8.112 | 19.181 | 7.875 | +18.333 |
| ember | 33.674 / 25.390 | 59.064 | 25.162 | 9.025 | 10.114 | 3.875 | +7.667 |
| ember2 | 30.998 / 24.762 | 55.760 | 23.611 | 8.024 | 10.249 | 3.875 | +7.667 |
| glass | 47.344 / 38.066 | 85.410 | 23.923 | 9.064 | 11.772 | 3.875 | +7.667 |

The Glass regeneration times and SHA-256 values are separate entries in the job ledger. Narration uses the CPU. The production progress clock is a browser observation, so the task breakdown is not a sum of billing intervals. In particular READY includes user actions, preview, export, persistence checks and idle time.

## Operational power review

All hosts retained the 320 W configured limit for mining and rental. The limit is a controller setting. Short telemetry samples above 320 W are reported as observed and do not indicate that a higher power limit was set. No sampled generation job reported a hardware or software thermal slowdown or electrical brake. This is not a guarantee of cooling margin under continuous load.

| Host and board alias | Model | Default W | Mining W | Rental W | Final limit W | Final draw W | Final °C | Thermal margin °C | HW / SW slowdown delta s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rig1 · 6625af26edad | RTX 4080 | 320 | 320 | 320 | 320 | 319.46 | 78 | 6 | 0.000 / 0.000 |
| rig1 · cf1e9164e91a | RTX 4080 SUPER | 320 | 320 | 320 | 320 | 319.86 | 74 | Unavailable | 0.000 / 0.000 |
| rig1 · cbfb8f72f494 | RTX 4080 SUPER | 320 | 320 | 320 | 320 | 318.80 | 71 | Unavailable | 0.000 / 0.000 |
| rig1 · b00c679f97ad | RTX 4080 SUPER | 320 | 320 | 320 | 320 | 318.13 | 75 | Unavailable | 0.000 / 0.000 |
| rig2 · 74d03a90e62a | RTX 4090 | 500 | 320 | 320 | 320 | 311.32 | 70 | -2 | 1.761 / 3081.079 |
| rig2 · 408ba247e05d | RTX 4090 | 450 | 320 | 320 | 320 | 319.97 | 74 | 9 | 0.000 / 0.000 |
| rig2 · ec074a8c3c5a | RTX 4090 | 450 | 320 | 320 | 320 | 273.44 | 64 | 0 | 3.559 / 3293.623 |
| rig2 · 95cc03f1ddc9 | RTX 4090 | 500 | 320 | 320 | 320 | 319.02 | 62 | 3 | 0.064 / 41.515 |
| rig2 · eb204fe27ab5 | RTX 4090 | 450 | 320 | 320 | 320 | 319.44 | 62 | 22 | 0.000 / 0.000 |
| rig3 · cec39a988eba | RTX 5080 | 360 | 320 | 320 | 320 | 297.66 | 74 | 14 | 0.000 / 0.000 |
| rig3 · b3bdfdbcfb11 | RTX 5080 | 360 | 320 | 320 | 320 | 297.58 | 78 | 10 | 0.000 / 0.000 |
| rig3 · f3e32df89faa | RTX 5080 | 360 | 320 | 320 | 320 | 310.92 | 69 | 18 | 0.000 / 0.000 |
| rig3 · 8ed215b8c659 | RTX 5080 | 360 | 320 | 320 | 320 | 319.74 | 74 | 14 | 0.000 / 0.000 |
| rig3 · a1b3d11aacd7 | RTX 5080 | 360 | 320 | 320 | 320 | 294.86 | 80 | 7 | 0.000 / 0.000 |
| rig3 · d6ade9ff3bed | RTX 5080 | 360 | 320 | 320 | 320 | 294.00 | 76 | 11 | 0.000 / 0.000 |
| rig4 · b43690be9202 | RTX 5080 | 360 | 320 | 320 | 320 | 319.94 | 74 | 14 | 0.000 / 0.000 |
| rig4 · cf8d9f4cb6d7 | RTX 5080 | 360 | 320 | 320 | 320 | 319.90 | 75 | 12 | 0.000 / 0.000 |
| rig4 · 2f87dc3562e0 | RTX 5080 | 360 | 320 | 320 | 320 | 319.96 | 70 | 18 | 0.000 / 0.000 |
| rig4 · 5f49bb856eaa | RTX 5080 | 360 | 320 | 320 | 320 | 320.00 | 72 | 14 | 0.000 / 0.000 |
| rig4 · 1dbdbf32aa01 | RTX 5080 | 360 | 320 | 320 | 320 | 320.02 | 74 | 14 | 0.000 / 0.000 |

The counter window begins at [the in-trial snapshot](evidence/phase25-2/thermal-trial.json) and ends at [recovery](evidence/phase25-2/thermal-after.json). It includes mining, rental activity and transitions. Each alias is derived from the durable UUID and checked against the same boot. No production GPU was reset. The [initial profile audit](evidence/phase25-2/power-before.json) predates the counter window.

Rig 2 needs a cooling inspection before any performance tuning. At an intermediate mining observation, board ec074a8c3c5a showed 0 °C thermal headroom at 100% fan speed. A [later observation](evidence/phase25-2/thermal-fans.json) showed software slowdown at −2 °C margin and 98% fan speed on 74d03a90e62a and +1 °C at 100% on ec074a8c3c5a. The [earlier observation](evidence/phase25-2/thermal-intermediate.json) records the zero margin. Unavailable cells reflect a missing driver reading. The driver also recorded slowdown time on 74d03a90e62a and 95cc03f1ddc9. A temperature reading alone cannot identify the limiting component. Inspect airflow, fans and cooler contact during approved maintenance. Do not infer a PSU defect from these counters. No hardware power-brake counter increase was observed.

No alternative AI limit has a demonstrated time-per-joule advantage here. Many jobs ran well below the limit, while several requests reached it. There was no paired lower-cap experiment with controlled temperatures and external energy metering. Retain the approved limits. A separate maintenance canary could compare lower settings with identical seeds, scene fidelity, elapsed time and measured energy after the cooling finding is resolved.
