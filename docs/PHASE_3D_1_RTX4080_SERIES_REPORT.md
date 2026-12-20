# Phase 3D.1 RTX 4080 Series Catalog Follow-up

## Outcome

The public GPU Cloud catalog now shows exactly one row for Rig 1:
**RTX 4080 Series**, with four available GPUs and supported quantities 1, 2, 3
and 4. The separate `RTX 4080`, `RTX 4080 SUPER` and `Mixed NVIDIA GPUs` rows
are inactive and no longer returned by the public API or rendered in the
catalog.

The simplification is presentation-only. Physical model names, UUIDs,
per-model pricing, qualification rules, topology checks and hardware telemetry
remain separate internally. A fully available fleet now returns exactly four
offers for four hosts and twenty unique GPUs.

## Pricing and qualification

The existing rates were not changed:

| Physical model | GPU-hour rate |
| --- | ---: |
| NVIDIA GeForce RTX 4080 | $0.18 |
| NVIDIA GeForce RTX 4080 SUPER | $0.20 |
| NVIDIA GeForce RTX 4090 | $0.35 |
| NVIDIA GeForce RTX 5080 | $0.27 |

The backend keeps the series offer in `mixed_rates` mode with the exact
allowlist `NVIDIA GeForce RTX 4080` and `NVIDIA GeForce RTX 4080 SUPER`. Each
quote retains a component for every selected UUID, and the total sums those
components. Live quotes on the fully available fleet are:

| Workload | GPUs | Exact models | Total GPU rate |
| --- | ---: | --- | ---: |
| Ubuntu + CUDA | 1 | 1 × RTX 4080 | $0.18/h |
| Ubuntu + CUDA | 2 | 1 × RTX 4080 + 1 × RTX 4080 SUPER | $0.38/h |
| Ubuntu + CUDA | 3 | 1 × RTX 4080 + 2 × RTX 4080 SUPER | $0.58/h |
| Ubuntu + CUDA | 4 | 1 × RTX 4080 + 3 × RTX 4080 SUPER | $0.78/h |
| vLLM RTX 4080 SUPER configuration | 1 | 1 × RTX 4080 SUPER | $0.20/h |
| vLLM DP2 RTX 4080 SUPER configuration | 2 | 2 × RTX 4080 SUPER | $0.40/h |
| vLLM DP3 RTX 4080 SUPER configuration | 3 | 3 × RTX 4080 SUPER | $0.60/h |

Qualification is planned against concrete models. Only an explicit measured
`__MIXED__` rule may combine models; generic Ubuntu has that rule for 1–4
GPUs. Workload-specific runtimes continue to use their exact RTX 4080 or RTX
4080 SUPER rules. Model-first configuration IDs constrain both the quote and
allocation so a RTX 4080 SUPER configuration cannot silently receive the
cheaper RTX 4080.

## Implementation

- `commercial/migrations/020_rtx4080_series_offer.sql` renames the Rig 1
  series row, retires the two separate Rig 1 rows, and renames historical
  mixed deployment labels without changing their pricing snapshots.
- `commercial/service.py` synchronizes the catalog without recreating retired
  rows, plans concrete qualification scopes, prices exact UUID sets, preserves
  exact models in allocation and usage records, and exposes exact model counts
  and saved total rates in instance details.
- `commercial/server.py` accepts the optional `model_configuration_id` query
  value for configuration and pricing endpoints.
- `web/src/MarketingPages.tsx`, `web/src/DeployPage.tsx`,
  `web/src/InstancePage.tsx`, `web/src/DashboardPages.tsx`,
  `web/src/SupportPages.tsx` and `web/src/gpu.ts` display one series row,
  exact allocated models, and exact hourly totals while keeping light, dark
  and mobile layouts intact.
- `web/src/AppsPages.tsx` forwards the selected model configuration when it
  requests constraints and a quote.
- `tests/test_phase3c_workspace.py` covers four offers, twenty unique GPUs,
  quantities 1–4, exact prices, exact UUID/model persistence, unavailable
  homogeneous allocations, model-first configurations and deployment.
- `web/e2e/phase3d2-gpu-series.mjs` provides the repeatable live catalog,
  configuration-review, instance-detail, termination and mining-restoration
  acceptance run.

## Automated validation

- `python3 -m unittest discover -q`: **233 tests passed**.
- `npm --prefix web run build`: commercial and workspace production bundles
  passed.
- Targeted commercial and workspace suites: **66 tests passed**.

## Live acceptance

The controlled production test deployed one GPU from the unified offer using
the approved test customer:

- deployment: `dep-c5c09860-4e9b-473e-bbe1-964dffa3e442`;
- exact instance allocation: `1 × RTX 4080`, 16.0 GB nominal VRAM;
- saved running rate: `$0.1800/hour simulated`;
- instance reached `READY`, displayed the exact model and rate, then was
  permanently terminated;
- final fleet: 4/4 hosts online, 20/20 qualified GPUs `MINING`, zero available
  allocations and zero active instances.

The full browser regression visited **25 public, customer and administrator
pages/interactions** with zero console, page, network or HTTP errors. It
verified GPU Cloud's four rows and filters, model-first multi-GPU choices,
customer deployment flow, administrator Operations (all eight tabs), the
support queue, and public/admin authorization boundaries.

## Production deployment

- Commit: `6a54c4348043b9dfb9650a8acff409952d27dac2`
- Commercial release: `phase3d2-6a54c43-commercial`
- Previous release: `phase3d1-270c662-commercial`
- Release artifact SHA-256:
  `579b3c625dcd7a417e6400f73878d1ab327c9a9739b77782e2b4d424ef739200`

Consistent pre-deployment snapshots of the control and commercial SQLite
databases were written under
`/var/backups/coresome-phase3d2/20261220T082633Z/`; both reported
`PRAGMA integrity_check = ok`. The release installer retained its separate
commercial database backup at
`/var/backups/coresome-commercial/phase3d2-6a54c43-commercial-before.db`.

All 19 unallocated-GPU miner containers kept their original IDs. The RTX 4080
used by the live test was released and its independent miner was restored as
`41caf180d3c2 coresome-pearl-c4883078`. The protected `zle-prod` container
identities remained `27f3c9f251b1`, `66e392389e1f` and `d9ae6154d8f2`;
`zecelaexamene.ro` returned HTTP 200. No rig reboot, driver change, Docker
daemon restart or global prune was performed.

## Before and after evidence

Before:

- [`gpu-cloud-light-1440.png`](../screenshots/phase3d2/before/gpu-cloud-light-1440.png)
- [`configuration-review-light-1440.png`](../screenshots/phase3d2/before/configuration-review-light-1440.png)

After:

- [`gpu-cloud-light-1440.png`](../screenshots/phase3d2/after/gpu-cloud-light-1440.png)
- [`gpu-cloud-dark-1440.png`](../screenshots/phase3d2/after/gpu-cloud-dark-1440.png)
- [`gpu-cloud-light-390.png`](../screenshots/phase3d2/after/gpu-cloud-light-390.png)
- [`configuration-review-light-1440.png`](../screenshots/phase3d2/after/configuration-review-light-1440.png)
- [`instance-details-light-1440.png`](../screenshots/phase3d2/after/instance-details-light-1440.png)
- [`admin-operations-after-light-1440.png`](../screenshots/phase3d2/regression/admin-operations-after-light-1440.png)

Evidence files:

- [`phase3d2-production-rollout.json`](evidence/phase3d2-production-rollout.json)
- [`phase3d2-gpu-series-before.json`](evidence/phase3d2-gpu-series-before.json)
- [`phase3d2-gpu-series-after.json`](evidence/phase3d2-gpu-series-after.json)
- [`phase3d2-full-regression.json`](evidence/phase3d2-full-regression.json)

## Remaining limits

No new hardware, runtime, quantization or multi-GPU qualification claim was
introduced. Existing shared-kernel/NVIDIA trust-boundary, GPU sanitization,
independent security review and PostgreSQL/HA launch gates remain unchanged.
Full-fleet occupancy continues to use the existing truthful CPU/RAM capacity
model: all 20 GPUs remain commercially rentable through the configured
capacity-balanced package, while the standard fixed-package shortfall remains
reported separately.
