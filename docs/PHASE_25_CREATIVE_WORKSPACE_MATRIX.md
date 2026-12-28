# Creator Studio hardware and model matrix

## December 28, 2026 verification update

This update covers the signed, account-restricted acceptance deployment. Earlier measurements and release decisions below remain a record of the preceding build. See the [current requirements and release decision](PHASE_25_1_ACCEPTANCE.md).

All measurements in this table are seconds from the physical qualification queue. T2V and I2V refer to the 14B FP8 renderers. The two TI2V values are successive runs of 5B. Each video has 49 native 832×480 frames. The 16:9 media files contain 832×468 pixels. Frame rates are 16 for 14B and 24 for 5B. ACE times correspond to 10, 30 and 60 seconds in that order. Effects use a separate CPU-directed synthesis path.

| Physical allocation | USD/h | T2V | I2V | TI2V | ACE | Effect |
|---|---:|---:|---:|---:|---:|---:|
| [1 × 4080](evidence/phase25-1/ada1/run.json) | 0.18 | — | — | 43.120 / 34.860 | — | Earlier planner only |
| [1 × 4080 SUPER](evidence/phase25-1/super1/run.json) | 0.20 | — | — | 41.494 / 34.012 | [36.34 / 40.64 / 44.70](evidence/phase25-1/super3/run.json) | 7.53 |
| [1 × 5080](evidence/phase25-1/bw1/run.json) | 0.27 | — | — | 42.89 / 33.72 | 23.54 / 27.79 / 31.99 | 9.35 |
| [1 × 4090](evidence/phase25-1/high1/run.json) | 0.35 | — | — | 33.615 / 26.129 | 23.478 / 26.847 / 30.212 | 9.30 |
| [4 × 4090](evidence/phase25-1/proada1/run.json) | 1.40 | 237.747 | 231.660 | 31.731 / 29.990 | 24.657 / 34.286 / 32.540 | 9.831 |
| [5 × 5080](evidence/phase25-1/probw1/journal-report.json) | 1.35 | 290.709 | 293.493 | 38.133 / 30.670 | [25.870 / 29.558 / 36.834](evidence/phase25-1/probw2/run.json) | 9.034 |

A lost parent connection interrupted collection on the first five-device run. The recovered job journal and decoded files establish the video timings. The original 60-second music file was present but its completion timestamp was missing. A fresh five-device test measured all three tracks and the corrected surf effect. The time figures include model preparation, generation and encoding. They do not establish percentile performance.

The 16 GiB single-device tests succeeded with seven vCPUs and 16 GiB host RAM. This removes the need to reserve two GPUs just to fit the tested short clip. The existing public model contract still requires a 24 GiB device for TI2V. No lower-memory offer is implied by these results. The legacy six-card configuration keeps its original renderer and qualification.

## Previous release record

Measured or observed on 28 December 2026. A row is a package on one eligible host. A GPU count, a nominal VRAM total or a compatible family elsewhere in the fleet gives no entitlement. See the [deployed selector](https://coresome.eu/apps/video) and [coverage report](PHASE_25_CREATOR_STUDIO_REPORT.md).

| Product | Candidate | Nominal GiB per GPU / total | USD per hour | Customer access and evidence |
|---|---|---|---:|---|
| Essential | 1 × RTX 4080 | 16 / 16 | 0.18 | Withheld for TI2V. Current package requires a 24 GiB device. |
| Essential | 1 × RTX 4080 SUPER | 16 / 16 | 0.20 | Same restriction. No new low-memory profile validated. |
| Essential | 1 × RTX 5080 | 16 / 16 | 0.27 | Same restriction. Different architecture alone gives no exception. |
| Essential | 1 × RTX 4090 | 24 / 24 | 0.35 | Existing Wan 2.2 TI2V 5B. Text, image and conditioned generation. [Private music trial](evidence/phase25/ace-4090.json). |
| Essential | 2 × RTX 4080 | 16 / 32 | 0.36 | No such homogeneous pair in this fleet. |
| Essential | 2 × RTX 4080 SUPER | 16 / 32 | 0.40 | No distributed TI2V qualification. |
| Essential | 2 × RTX 5080 | 16 / 32 | 0.54 | No distributed TI2V qualification. |
| Pro | 4 × RTX 4090 | 24 / 96 | 1.40 | Existing T2V-A14B FP8. [Private switch to TI2V and back, then music](evidence/phase25/wan-4090.json). No large I2V cache in this package. |
| Pro | 5 × RTX 5080 | 16 / 80 | 1.35 | Existing T2V-A14B FP8 or I2V-A14B FP8 with different qualified launch contracts. [Private T2V → I2V → T2V](evidence/phase25/wan-5080.json). No TI2V cache or audio qualification here. |
| Pro | 6 × RTX 5080 | 16 / 96 | 1.62 | Existing T2V-A14B FP8 retained. No additional switch grant. |

Prices for withheld candidates are arithmetic equivalents of the GPU rates. There is no offer for these rows. The live scheduler and signed quote determine the precise package, availability, balance and price. Only an unchanged offer can proceed. Busy choices remain visible and disabled. A change to the selected offer requires another selection or review. Extra storage and stopped storage follow the accepted quote.

## Native profiles retained

| Renderer | Native fps | Native raster and allowed frames |
|---|---:|---|
| TI2V 5B | 24 | 832×480 (49), 480×832 (49, 81), 672×896 (49) |
| T2V-A14B on four 4090s | 16 | 832×480 (49, 81, 121), 1280×720 (49), 480×832 (81), 384×672 (161, 193), 288×512 (241, 321) |
| T2V-A14B on five or six 5080s | 16 | 832×480 (49, 81) |
| I2V-A14B on five 5080s | 16 | 832×480 or 480×832 (49) |

These are the existing [renderer contracts](../coresome/creator_capabilities.py) and [prior native qualification](PHASE_24_2_FINAL_PRODUCT_QUALIFICATION_REPORT.md). Crops, interpolation and enlargement are separate operations. No new long landscape or Full HD generation profile was added. Wan 2.1 stays on its legacy path. The current two products share the same editor policy.

## Selection and evidence

The selector groups equivalent model, location, hardware, entitlement, limit and price combinations. It prefers an available offer with measured value evidence. Lowest hourly price is sorted within the selected workload. Value and speed chips require backend comparison flags. Absent a comparable sample, the UI omits the corresponding claim. The canaries used different continuation models and do not establish comparative ranks. GPU Cloud keeps its infrastructure controls.

The new runs are exploratory. Each winning sequence ran once. Cold and warm distributions, PCIe transfer volume, isolated host RAM, failure rates, cancellation during distributed initialization, Stop/Start with the candidate editor, physical devices, cache failure and repeated full project delivery remain open. No result from another model substitutes for a missing measurement. Neither Pro choice has passed the complete library requirement.

## Customer-path timing comparison

These are worker times from [signed browser deployments](evidence/phase25-1/production-browser.json), separate from the direct qualification queue. All sources used 49 native 832 × 480 frames. The samples are insufficient to predict tail latency.

| Package | First T2V | Conditioned I2V | First 5B | Second 5B |
|---|---:|---:|---:|---:|
| Essential, one 4090, successful restart | — | — | 32.088 s | 24.274 s |
| Pro, four 4090s, founder project | 227.582 s | 233.582 s | 30.515 s | 29.771 s |
| Pro, five 5080s, initial attempt | 294.538 s | 293.790 s | 38.852 s | — |
| Pro, five 5080s, successful restart | 291.681 s | 296.924 s | 37.356 s | — |

The four-card rate exceeds the five-card rate by $0.05/h. At the observed first-shot times the equivalent compute cost was about $0.089 on the four-card run and $0.109 on the five-card rerun. These are job-only equivalents at the signed rates. The customer pays for the actual READY intervals under the quoted policy. The selector makes a comparison only for a matching workload.
