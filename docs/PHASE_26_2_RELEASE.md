# Coresome public website · Phase 26.2

29 December 2026 UTC · [Homepage](https://coresome.eu/) · [GPU Cloud](https://coresome.eu/gpu-cloud) · [Benchmarks](https://coresome.eu/docs/compute-benchmarks) · [Showcase](https://coresome.eu/showcase) · [Request Early Access](https://coresome.eu/early-access)

**The public refinement is live.** Production serves `refinement-web-92f1ee3f008c` from code revision `92f1ee3f008ce94ce9007e535aa40de5a440e47a`. Later evidence commits leave that bundle unchanged. The owner authenticated successfully. The remaining production acceptance gap is the email and invitation lifecycle with the owner’s internal test inbox.

## What visitors see

| Area | Verification and scope |
| --- | --- |
| Homepage | Retained “Your ideas. Our infrastructure.”, the cinematic hero, both themes, Create with AI and Build with AI, four illustrated servers, GPU Cloud, Studio, gallery and Early Access. The full benchmark cards and launch steps live on GPU Cloud to keep the homepage concise. |
| GPU Cloud | Leads with dedicated hourly GPUs. Covers CUDA, PyTorch, JupyterLab, SSH, browser terminal, custom supported workflows, vLLM, supported inference APIs, LoRA and QLoRA. The five existing interactive examples link to the relevant products or guides. Launch requires a verified, approved account and a qualified configuration. |
| Early Access | Initially shows name, email and intended use. The optional disclosure groups company, profile, GPU requirements, project and referral. Guidance changes by workload. Entries survive collapse and workload changes. The privacy notice, manual review and existing security checks remain in place. |
| Navigation | Product links carry only a recognized workload when useful. Unknown values fall back to an empty choice. No form details travel in those links. GPU configuration links seed model and count filters. Sign-in, invitation redemption, app selection and Studio remain reachable. |
| Gallery | Preserved six projects and all six share pages. Filters show counts, thumbnails include rounded playback duration, and details retain exact duration, source, settings, generation, export and cost when available. Copy links, social metadata and product destinations were checked without posting to external services. |
| Media policy | Existing public media only. Diagrams are the approved infrastructure presentation. No hardware photos, synthetic facilities, private recordings, new AI output or unqualified Studio enhancements were published. The [media register](PHASE_26_1_MEDIA.md) separates future intake, native generation, processing, delivery, approval and cost evidence. |
| Measurement | Optional interaction collection remains off. The signed-out browser runs observed no interaction event submission. The owner view retains its existing operational counts. No visitor conversion rate is inferred from tests. |

### Installed fleet and rental examples

The [installed manifest](../web/src/home/infrastructure.json) records four Romanian servers with 20 GPUs, 360 GiB distributed VRAM, 90 CPU cores, 180 threads, 512 GiB RAM and 8.10 TB nominal NVMe. Each server includes its model mix, per-board memory, CPU, RAM and physical drive capacity. Installed totals include hardware outside the commercial pool. The homepage shows no live occupancy.

| Representative configuration | Per board | Distributed VRAM | USD per GPU-hour | USD per hour total | Included vCPU / RAM / SSD |
| --- | ---: | ---: | ---: | ---: | --- |
| [4 × RTX 4090](https://coresome.eu/gpus?setup=four-4090) | 24 GiB | 96 GiB | $0.35 | **$1.40** | 32 / 80 GiB / 588 GiB |
| [5 × RTX 5080](https://coresome.eu/gpus?setup=five-5080) | 16 GiB | 80 GiB | $0.27 | **$1.35** | 35 / 80 GiB / 880 GiB |

The [production check](evidence/phase26-2/public-paths.json) compared the [pricing registry](https://coresome.eu/api/v1/public/pricing) with the exact qualified [Studio catalog](https://coresome.eu/api/v1/public/models?view=studio) entries for Wan 2.2 T2V-A14B FP8 Pro. The UI takes package totals and resources from the same configuration. A missing match gives a pricing link. Each GPU has separate memory. Software must distribute the work. A Studio qualification does not establish support for arbitrary PyTorch, vLLM or cross-NUMA configurations. The signed quote determines rental terms.

## Evidence behind the workload cards

| Workload | Measurement and boundary |
| --- | --- |
| [Qwen3 32B AWQ](evidence/phase23-1/vllm-remediated-ada.json) | Two same-NUMA RTX 4080 SUPERs, vLLM 0.36.0, FP16, 4,096 context. The 25-input, 64-output stream reached first content in 81.921 ms. Dividing the remaining 63 tokens by post-first-content duration gave **15.647 decoded tokens/s**. The eight-request batch reached **116.921 output tokens/s in aggregate** over its wall time. See the [timing code](../scripts/phase23/probe_vllm_remediation.py). |
| [Historical input test](evidence/phase23/cross-architecture/qwen3-32b-awq-2x4080super-tp2.json) | vLLM 0.33.0 on two RTX 4080 SUPERs. The 3,834 prompt tokens divided by the unrounded wait to first token gave **1,192.69 tokens/s**, including request and first-token overhead. This is a separate historical probe. |
| [Guided LoRA](evidence/phase23/guided-training-blackwell.json) | Qwen3 0.6B on one RTX 5080, FP16, 128-token cap, microbatch 1, two accumulation steps. **61.37 training tokens/s** after resuming from step 3 through step 20 with adapter export. A [separate NF4 QLoRA run](evidence/phase23/training-ada-qlora.json) on one RTX 4080 SUPER recorded 46.86 training tokens/s. Different workloads preclude a hardware ranking. |
| [PyTorch all-reduce](evidence/phase18/rig2-nccl4.json) | Four RTX 4090s, 64 MiB per rank, PyTorch 2.14.0, CUDA 13.0 and NCCL 2.30.7. Slowest rank median **29.56 ms**, ten iterations after three warmups. This measures a collective operation only. |
| [Image and video runs](../web/src/docs/content/compute-benchmarks.md) | FLUX.2 Klein 4B FP8 at 1024 × 1024, four steps, one RTX 5080 took 6.02 s then 2.51 s. Wan 2.2 TI2V 5B at 832 × 480, 49 frames and 20 steps on one RTX 4090 took 31.06 s then 29.06 s. These are first and same-process repeat timings with different seeds. |
| [Light over the Ridge](evidence/phase25-4/mountain-provenance.json) | Six jobs, 832 × 480 native at 16 fps with an 832 × 468 picture. Delivery was 1920 × 1080 at 24 fps. At $1.40/h, 1,428.803 generation seconds alone equate to about **$0.56**. Two full READY intervals totaled 2,554.537 s and **$0.99343108**, including editing and review. The two amounts overlap. Internal qualification credit covered the demonstration. No customer paid. Actual costs vary. |

The historical Qwen 2.5 cost per million output tokens uses the total hourly rate multiplied by 1,000,000 and divided by 3,600 and the measured full-request output rate. The denominator includes time to first token, excludes prompt tokens from the count and assumes continuous use. It is an estimate. It is separate from the decode-only card and actual READY-time rental.

**Remaining benchmark gap.** For a future authorized measurement, pin model revision, runtime digest, quantization, precision, context, prompt and output lengths, parallelism and batch size. Repeat identical warm and cold requests at concurrency one and eight. Record prompt processing separately from first-token latency, decode rate, aggregate wall time and complete READY cost. Retain raw counts, repeat count and variability, plus failures. No additional GPU run or qualification credit was used here.

## Acceptance and outstanding scope

| Environment | Result |
| --- | --- |
| Production, owner present | The first private browser session authenticated the owner with MFA. Owner gallery and scoped Early Access search returned HTTP 200. Optional measurement was off. The matching test request was absent at that check. The temporary session ended before inbox verification. Explicit server logout of that first session could not be confirmed. The replacement session was signed out and disconnected at closure. The temporary profile and all three private listeners were removed. |
| Production, signed out | Admin access denied, protected deployment redirected to login, public metadata and products served correctly. No new test request, invitation, account, grant or charge was initiated by the release operator. No production draft was changed. The [Phase 26.1 record](PHASE_26_1_RELEASE.md) documents earlier live test submission, outbox, search, note persistence, deletion, draft save and preview. |
| Isolated browser | The [owner replay](../web/e2e/discovery-owner.mjs) used a fixture and capture-only email. It covered optional details, validation and recovery, verification, saved review notes, approval, explicit campaign authorization, issuance, withdrawal, deletion, draft save, private preview, removal and republication. A separate three-field mobile request received HTTP 202 with every optional field empty. |
| Isolated backend | [Discovery tests](../tests/test_discovery.py) passed through verification, approval and email-bound invitation redemption. Wrong recipient and reuse failed. Tests covered no grant on issuance, duplicate protection, rate limits, honeypot, expiry, mail failure, cancellation, redaction, deletion, analytics defaults and private publication boundaries. A disposable PostgreSQL test included concurrent submissions. |
| Still requires owner attendance | A verified internal mailbox and fresh owner MFA are needed to confirm actual receipt, verification and review of a new request. Issuance and redemption use the existing campaign and can create an account with $10 promotional terms. The owner must explicitly authorize that route. Exercise withdrawal and deletion against the specific test record and check redaction. Avoid external recipients, production gallery edits and any GPU launch. |
| Separate qualifications | Browser emulation only. Physical phones, a screen-reader user study, independent security review and field traffic percentiles were outside this evidence. No private QA or authenticated recordings are in the delivery. |

### Regression and accessibility

The [acceptance record](evidence/phase26-2/acceptance.json) separates public tests, authenticated production checks, isolated mail and backend regression results.

- The full backend run passed **735 tests** in 326.400 s with SQLite and disposable PostgreSQL. The post-integration focused run passed 11 tests in 16.157 s. Commercial and workspace builds passed. Existing bundle-size and mixed import warnings remain.
- Documentation validation passed for 41 articles, 342 sections, 86 sitemap URLs and 62 code blocks. Browser validation covered 15 documentation checks, all 30 legal routes, branding, both themes and timestamp handling.
- Production Chrome passed [16 homepage layouts and 39 route checks](evidence/phase26-2/public-home.json) plus [80 page layouts](evidence/phase26-2/public-pages.json). Widths were 360, 390, 430, 768, 1024, 1280, 1440 and 1920 px in both themes. Supplementary checks covered headers down to 320 px, [11 interest paths and six share links](evidence/phase26-2/public-paths.json), plus [five examples and five quickstart destinations](evidence/phase26-2/cloud-navigation.json).
- **30 production axe scans recorded zero violations.** These covered the homepage, film dialog, representative desktop and mobile product screens, expanded benchmark cards and optional fields. Automated contrast checks also reported items needing human judgment. Visual review covered both themes. The tests included keyboard disclosure, focus movement, motion controls, reduced motion, data saver and failed video fallback.
- The [local cross-engine run](evidence/phase26-2/isolated-home.json) covered 28 layouts across Chrome 158, Firefox 141 and WebKit 26 with three clips per engine, MP4 fallback, simulated rate changes and outage. The [page matrix](evidence/phase26-2/isolated-pages.json) and [supplemental checks](evidence/phase26-2/isolated-paths.json) also passed.

### Lighthouse on the public origin

Chrome 158 and Lighthouse 12.8.2, headless with GPU disabled, default mobile and desktop presets. Each homepage value is the median of three fresh loads under the same preset. [All measured runs](evidence/phase26-2/performance.json) include the slower samples.

| Homepage | Mobile before | Mobile after | Desktop before | Desktop after |
| --- | ---: | ---: | ---: | ---: |
| Performance | 98 | **96** | 100 | **100** |
| Accessibility / best practices / SEO | 100 / 100 / 100 | 100 / 100 / 100 | 100 / 100 / 100 | 100 / 100 / 100 |
| Largest contentful paint | 1.969 s | 2.265 s | 0.511 s | 0.512 s |
| Cumulative layout shift | 0 | 0 | 0.00797 | 0.00797 |
| Total blocking time | 91 ms | 90 ms | 0 ms | 0 ms |
| Transferred | 293,544 B | 295,753 B | 328,155 B | 330,345 B |

The previous published mobile baseline was 97. The [first Phase 26.2 pass](evidence/phase26-2/initial-homepage.json) also scored 97. Final mobile samples were 97, 86 and 96. The 86 run took 15.327 s for its HTML request. One desktop SEO run scored 92 when Lighthouse could not retrieve robots.txt. Subsequent audits scored 100 and an independent browser check retrieved HTTP 200 with the sitemap reference. The test host also saw intermittent DNS failures. The source of the slow request was not established.

[Single product audits](evidence/phase26-2/product-audits.json) scored 99/100 on GPU Cloud, 96/100 on Showcase and 99/100 on Early Access for mobile/desktop. All three other categories scored 100. Showcase and Early Access were measured on the first release. The final change targeted GPU Cloud font loading. Mobile GPU Cloud CLS fell from 0.19216 to 0.00473 and performance rose from 90 to 99. Holding back web fonts at 412 px produced zero vertical movement of the price table in the final build.

## Release coordination and recovery

The separate `phase26-2/public-refinement` worktree integrated into `origin/main` by fast-forward. Phase 27 kept its own checkout and release authority. A dry merge with `038d8c0` produced tree `f3585d3a672acb2df06c913e980018ce34f7592c`, identical to the tree of Phase 27 merge `604d14c`. Both frontends built from the isolated combined tree, with a byte-identical commercial index. **48 combined tests** passed in 18.607 s across discovery, Phase 27 fixture tests, gateway and workspace bridge. After Phase 27 advanced to `3ec156b`, the same 48 checks passed again in 18.957 s on combined tree `69640415b7a57f85b744e09a8b871ffae1aa1b09`. This establishes software compatibility at those revisions. Phase 27 received no production deployment or physical qualification from this work.

The [release operator](../scripts/phase26_2/release.py) took the existing commercial deployment lock, checked the exact predecessor and asset digest, verified backup restoration and replication, and required idle work and gateway checks. Initial preflight waited for on-demand service health. The [first static release](evidence/phase26-2/initial-release.json) followed `discovery-web-fed536fa0987`. The [final release receipt](evidence/phase26-2/release.json) records 21 checks, nine services, identical published gallery, unchanged protected-site and financial state, and zero service restarts. The [follow-up production probe](evidence/phase26-2/public-verification.json) reconfirmed all four public routes, robots.txt, the two protected sites, access boundaries and the deployed entry digest. No migration, payment, authentication, pricing, orchestration, hardware, thermal or power policy changed.

The [fleet comparison](evidence/phase26-2/fleet.json) verified the same 20 mining container identities and per-device power limits across the two releases. Per-host counts remained 4, 5, 6 and 5. The checks reconciled devices, PCIe, memory, temperature, limits, hashrate and accepted shares. Both release checks saw zero claims and zero active instances. Both protected websites served HTTP 200.

For a static rollback, hold the same lock, confirm the active release has not changed, verify backups, health and idle conditions, and use the existing documentation release helper to restore the retained `refinement-web-b63a3864cf80` directory. The earlier `discovery-web-fed536fa0987` is the pre-refinement target. Recheck the public asset, route and security boundaries, encrypted restore evidence, services, finances and mining identities. Reconcile any subsequent release before rollback. No live rollback drill was performed.
