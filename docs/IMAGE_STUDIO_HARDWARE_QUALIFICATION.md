# Image Studio hardware qualification

30 December 2026 · Single-GPU, signed runtime, CUDA 12.8 and dynamic allocation policy 2. Availability and SSD are recalculated by the scheduler. Rates below were confirmed by signed production offers. No tariff was edited.

## Physical placements

| Host | Installed | Driver | Qualified image models | Large native canvases | Resolve |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 × 4080, 3 × 4080 SUPER, one SUPER isolated | 580.178.04 | Klein FP8, SDXL | Klein up to 2048² | Up to 8192² |
| 2 | 5 × 4090 | 580.178.04 | Klein FP8, SDXL, Z-Image Turbo and Klein Base in BF16 | Klein up to 2048² | Up to 8192² |
| 3 | 6 × 5080 | 580.178.04 | Klein FP8, SDXL, Z-Image Turbo and Klein Base converted to FP8 | Klein up to 2048² | Up to 8192² |
| 4 | 5 × 5080 | 580.196.07 | Same menu as Rig 3, independently exercised | Klein up to 2048² | Up to 8192² |

BiRefNet Lite, masking, restoration, object repair and canvas extension use the same allocation. This is placement qualification by exact host, device family and signed runtime. It is not a claim that every individual board ran every prompt. The 4080 is a separate SKU. The isolated SUPER was excluded from every test. Eighteen other boards plus the separate 4080 are normally eligible, subject to current holds and free resources.

## Reproducible measurements

Values below are seconds. CPU, RAM and SSD show the observed enhancement rental package in vCPUs and GiB. Separate switching cycles used the 2-vCPU floor on all five placements. The generation columns are first Klein, next Klein and first SDXL after switching. These are whole operations including loading where necessary. Select is the first perfume matte. The three neural times exclude PNG encoding. With encode is the mean of the repeated 2048² to 8192² pair. Equivalent dollars use that mean. All Ready time, including editing time, counts toward the actual rental. Sampled peaks over the large Resolve cases include GPU memory, container RAM, temporary filesystem delta and GPU core temperature. The final compressed download and stored workspace originals require additional space.

| Host and card | $/h | CPU · RAM · SSD | Klein · next · SDXL | Select | 2K · 4K · 8K | 8K with encode | 8K equiv. | 8K MiB · RAM GiB · temporary MiB | °C |
|---|---:|---|---|---:|---|---:|---:|---|---:|
| rig1 RTX 4080 | 0.18 | 10 · 16 · 327 | 33.34 · 2.82 · 24.23 | 1.24 | 0.14 · 0.32 · 1.46 | 12.66 | 0.000633 | 925 · 2.43 · 1.7 | 49 |
| rig1 RTX 4080 SUPER | 0.20 | 10 · 16 · 327 | 33.17 · 2.76 · 23.02 | 1.23 | 0.14 · 0.33 · 1.47 | 12.71 | 0.000706 | 983 · 2.46 · 1.7 | 45 |
| rig2 RTX 4090 | 0.35 | 8 · 20 · 143 | 15.32 · 2.46 · 13.83 | 1.24 | 0.15 · 0.32 · 1.42 | 12.96 | 0.001260 | 1281 · 2.44 · 1.7 | 48 |
| rig3 RTX 5080 | 0.27 | 7 · 16 · 176 | 20.41 · 2.46 · 15.58 | 1.50 | 0.15 · 0.33 · 1.53 | 13.01 | 0.000976 | 1015 · 2.70 · 1.7 | 45 |
| rig4 RTX 5080 | 0.27 | 8 · 16 · 217 | 17.79 · 2.87 · 13.52 | 1.56 | 0.15 · 0.32 · 1.54 | 13.24 | 0.000993 | 1023 · 2.90 · 1.8 | 46 |

The 2K case used a 1024² product. The 4K and 8K cases used a 2048² mountain scene. The repeated 8192² PNG digests matched within all five placements. Every placement also produced 7680 × 4320 and 4320 × 7680. See the [complete per-job samples](evidence/phase28-1/) and [table generator](../scripts/phase28_1/measurements.py). The customer-facing wall clock includes model release, isolated process start, file I/O and queue handling. Do not promise the neural-only number to users.

| Machine | Peak MiB in floor cycle | Masked edit · remove · expand, s | Additional generator trial, first then warm, s |
| --- | ---: | --- | --- |
| 4080 | 14795 | 6.73 · 6.67 · 7.72 | Two generators only |
| 4080 SUPER | 14810 | 6.05 · 6.03 · 6.90 | Two generators only |
| 4090 | 14970 | 7.22 · 5.75 · 6.57 | Z 31.28 / 5.57, Base 43.52 / 34.77 |
| 5080 Rig 3 | 14868 | 7.69 · 5.80 · 6.79 | Z 35.04 / 6.62, Base 51.89 / 40.26 |
| 5080 Rig 4 | 14844 | 7.78 · 6.36 · 7.17 | Z 33.63 / 6.88, Base 53.82 / 41.57 |

Each floor cycle ran 13 sequential jobs. A batch submits individual jobs and preserves successful outputs. The limit is eight variations per submission, with one active inference. Cold and warm prompts are identified in the JSON. These figures do not isolate model loading from sampling or predict simultaneous throughput. The matched repair trials repeat the original timings with the final compositor. See the individual grain receipts for the revised jobs. A failed initial Rig 2 provisioning attempt detected an unrelated test container change, opened no Ready interval and was rerun after isolating the test schedule.

## Native and memory limits

The [earlier sweep](PHASE_28_REPORT.md) and [raw high-resolution trials](evidence/phase28/quality.json) document deterioration above the approved range. On Rig 2 the additional Klein sweep took 17.31, 3.34, 3.61 and 10.54 s at 1536², 1536 × 1024, 1024 × 1536 and 2048². Rig 4 measured 19.67, 4.35, 4.37 and 13.44 s. SDXL was also run at these sizes and remains bounded to its regular aspect and pixel limits. See [4090](evidence/phase28-1/native4090.json) and [5080](evidence/phase28-1/native4.json). No inference of higher visual quality is made from VRAM headroom. New generators stay at 1024². A fresh complete 2560–4096 sweep for every host and variant remains unqualified.

The additional generator sequences peaked at 22834 MiB on Rig 2, 15218 MiB on Rig 3 and 15834 MiB on Rig 4. The highest observed container RAM in those trials was 10.84 GiB. The [Rig 4 BF16 sequence](evidence/phase28-1/models4.json) was curtailed at the headroom guard. Its [FP8 run](evidence/phase28-1/compact4.json) completed eight images with limited remaining headroom. No 16 GiB BF16 option was promoted. Primary hardware limits were 16376 MiB on the SUPER, 16303 MiB on the 5080 and 24564 MiB on the 4090. Exact sampled values, GPU aliases, power draw, runtime digests and cache revisions are in each receipt. The RTX 4090 single-card qualification matches its measured topology. Multi-card and existing NUMA rules are unchanged. No measured multi-GPU advantage justified a second rental.

## Inspection hold

The Rig 1 kernel recorded Xid 32 on the SUPER associated with bus 65:00.0 at 14:45:19 UTC. The stable UUID hash prefix is `cf1e9164e91a2844`. The control loop latched inspection five seconds later at 47 °C and 19.17 W in the idle sample. A subsequent P8 sample showed 50 °C, 13.86 W, a 150 W ceiling and Gen1 ×16 idle. The captured PCIe status showed no latched corrected, uncorrected or fatal error flags. That sample cannot rule out intermittent faults. No remote reset, forced mining start, fabricated inspection or policy override was performed.

The owner needs an approved on-site maintenance window. Isolate power safely and inspect the card, seat, riser or slot, power connectors, cabling, cooling and fans. Record findings by UUID in the existing inspection workflow. Only after a real acknowledgement should an operator run the supervised review, check Xid, AER, link state and temperatures under load, and restore eligibility through the controller on a clean result. A recurrence needs hardware or power-path diagnosis. The rest of the fleet does not depend on this clearance.
