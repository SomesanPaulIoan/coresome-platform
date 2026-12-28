# Creator Studio hardware and model matrix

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
