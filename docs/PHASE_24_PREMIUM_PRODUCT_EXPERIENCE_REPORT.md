# Phase 24 · Premium product experience

## Executive summary

The new frontend shipped on 27 December 2026. A visitor can go from a measured example to a model and its qualified placements, or start with a GPU and environment. The console puts spendable credit, running costs and instance access first. Creator Studio keeps the preview and scene timeline together. Training Studio reveals run settings in stages. The public website, console, administrator tools and managed workspaces share a palette, spacing rules and interaction states.

**Release verified. Full customer acceptance remains open.** Public production reads, signed quotes, the release and rollback checks, isolated tests and fleet checks passed. There was no authorized funded customer pair for live private workflows. No customer authentication was simulated against production. The API access gate, independent review requirements, pricing, scheduler, billing and accepted legal documents are unchanged.

[Open the offline comparison gallery](../screenshots/phase24/index.html) from a checkout. Select a screen, width and theme. Select either image for full size. The gallery distinguishes live public GETs from isolated renders. [Production deployment evidence](evidence/phase24/release.json) and [browser checks](evidence/phase24/browser-suites.json) record the different scopes.

| Revision | Identifier |
|---|---|
| Baseline | `79b53d111bd66fe67941f42147faea24d3b45250` |
| Shipped code | `1950787c585a7f9bfe06995afa85d255c8dc1d65` |
| Comparison gallery, acceptance evidence and expanded model crawl | `c44e24f417857ed3671232f76624483b309706d7` |
| Commercial frontend | `phase24-web-1950787c585a` |
| Workspace gateway | `phase24-workspace-1950787c585a` |
| Previous commercial and gateway releases | `creator-training-docs-2893a52` and `inference-candidate-b46e8d6` |

## Inventory and pre-implementation checklist

Baseline `79b53d111bd66fe67941f42147faea24d3b45250`. The [handoff](PHASE_24_HANDOFF.md), [architecture](../ARCHITECTURE.md), Phase 22.3 renderer matrix and Phase 23.2 activation limits govern this review. The inventory includes query-driven panels. Features, infrastructure, security, support and Founding Beta use the destinations listed below. No separate marketing paths existed for them.

| Area | Routes and in-page views | Baseline findings and work to check |
| --- | --- | --- |
| Discover | `/`, `/about`, `/pricing`, `/faq`, `/contact`, `/status`, unmatched path | Long home, repeated feature cards, rate below promotion, capacity and policies far apart. Give Apps and hardware equal entry points. Cover missing inventory, outages, contact validation, 404 and mobile menu. |
| Compute | `/gpus`, `/deploy` hardware → environment → review | Compare selected group totals from the API, separate memory per GPU, support mixed pricing, occupied and incompatible quantities, changed quotes and optional keys. |
| Apps | `/apps`, `/apps/{image,video,llm,training,audio,development}`, category plus model or environment ID, `/apps/deploy`, legacy app/model/selection links | Eliminate uneven card rows and buried actions. Retain every placement and location, show unavailable choices, preserve qualification and avoid unsupported API claims. |
| Public reading | `/docs`, `/docs/<slug>`, unknown slug, `/sitemap.xml` | Check search, headings, code, diagrams, pagination, catalog, pricing, benchmarks and mobile navigation. |
| Contracts | `/legal`, `/legal-center`, `?lang=ro`, `/legal/{en,ro}/<slug>`, `/terms`, `/privacy`, `/acceptable-use`, `/payment-credit-policy`, `/refund-policy`, `/storage-retention-policy`, `/security-shared-responsibility`, `/withdraw` | Improve index, reading measure, version and language navigation. Preserve approved documents and acceptance. |
| Identity | `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email` | Verify invited registration, visibility, password confirmation, verification expiry, recovery codes, MFA challenge, access denial, session return and first visit. |
| Console | `/dashboard`, `/dashboard/instances`, `/dashboard/instances/<id>` | Generic header context, repeated spend and limited first-run Apps discovery. Check empty, pending, READY, interrupted, stopped and terminated views, metrics, access, logs, delete confirmation and gated API Access. |
| Account | `/dashboard/billing` including payment returns, `/dashboard/ssh-keys`, `/dashboard/security`, `/dashboard/legal`, `/dashboard/support`, feedback and ticket ID | Zero purchases display as non-zero bars. Make profiles, credit, history, receipts, pending charges, invoices, checkout, legal requests and support easier to reach. |
| Operations | `/admin` with tab fleet (locations, hosts, GPUs, capacity, monitoring), models, accounts, instances, pricing, templates, financial, promotions, events, notifications (security alias), support. `/admin/legal-operations` | Long tab bar, repeated fleet stats on unrelated panels and outdated customer terms. Preserve step-up, invitation secrecy, founder notifications, reconciliation, incident and support controls. |
| Access | Gateway `/connect#<one-time-code>`, `/w/<deployment>/terminal`, `/w/<deployment>/files`, embedded tools and separate Jupyter origin | Check disconnect, tabs, storage, transfers, expired grants, focus and narrow screens. Third-party notebook internals are outside the frontend. |
| Applications | `/workspace/<opaque-id>/` for Creator Studio Simple, Studio, guided image/video, audio transcription, Playground, Training Studio and their libraries | Separate CSS system, tall project form, lost preview, buried audio/export, plain chat and sparse training results. Preserve five voice profiles, model-specific canvas and continuation, history, review, queue, adaptation, resume and outputs. Inference models and chat completions are gated service endpoints. |

- **Getting started** `/docs/introduction`, `/docs/quickstart`, `/docs/account-security`, `/docs/credits-and-pricing`, `/docs/first-instance`
- **GPU compute** `/docs/platform-architecture`, `/docs/gpu-families`, `/docs/scheduling-and-allocation`, `/docs/instance-lifecycle`, `/docs/storage-and-persistence`
- **Connect and work** `/docs/public-ssh`, `/docs/desktop-ssh-tools`, `/docs/browser-workspace`, `/docs/file-manager`
- **AI and ML guides** `/docs/pytorch-cuda`, `/docs/vllm`, `/docs/ollama`, `/docs/comfyui`, `/docs/video-generation`, `/docs/creator-studio-projects`, `/docs/fine-tuning`, `/docs/training-datasets`, `/docs/audio-transcription`, `/docs/jupyterlab`
- **Models and benchmarks** `/docs/model-catalog`, `/docs/compute-benchmarks`, `/docs/benchmark-methodology`
- **Billing** `/docs/billing-payments`, `/docs/invoices`, `/docs/promotional-credits`, `/docs/pricing-calculator`
- **Developer reference** `/docs/public-api`, `/docs/api-authentication`, `/docs/glossary`
- **Security and trust** `/docs/security-model`, `/docs/responsible-disclosure`, `/docs/shared-responsibility`
- **Troubleshooting and support** `/docs/ssh-troubleshooting`, `/docs/cuda-troubleshooting`, `/docs/billing-troubleshooting`, `/docs/support`
- **Bilingual legal slugs** `terms`, `payment-billing-credit-policy`, `refund-service-compensation-policy`, `acceptable-use`, `privacy`, `cookie-browser-storage-policy`, `data-processing-agreement`, `storage-retention-deletion-policy`, `service-availability-support-policy`, `shared-responsibility-security-policy`, `intellectual-property-customer-data-policy`, `promotional-credit-invitation-terms`, `account-suspension-termination-policy`, `vulnerability-disclosure-policy`, `legal-notice-consumer-information`
- **/apps/image** `comfyui-image-sd15`, `comfyui-image-sdxl-base-1.0`, `comfyui-image-flux-schnell`, `comfyui-image-flux2-klein-4b`, `comfyui-image-qwen-image-2512-fp8`
- **/apps/video** `comfyui-video-wan21-1.3b`, `comfyui-video-wan22-ti2v-5b`, `comfyui-video-wan22-t2v-a14b-fp8`, `comfyui-video-wan22-i2v-a14b-fp8`
- **/apps/llm** `ollama-qwen2.5-0.5b`, `ollama-qwen2.5-coder-7b`, `ollama-qwen3-8b`, `ollama-deepseek-r1-7b`, `ollama-mistral-7b`, `vllm-qwen2.5-0.5b`, `vllm-qwen2.5-7b-instruct`, `vllm-qwen2.5-coder-7b`, `vllm-deepseek-r1-distill-qwen-7b`, `vllm-qwen2.5-14b-instruct`, `vllm-qwen3-14b-awq`, `vllm-qwen2.5-32b-instruct`, `vllm-qwen3-32b-awq`, `vllm-qwen2.5-72b-instruct`, `vllm-qwen2.5-72b-instruct-awq`, `vllm-mistral-small-3.2-24b`, `vllm-qwen3-coder-30b-a3b-fp8`
- **/apps/training** `finetune-qwen3-0.6b-pytorch`, `finetune-qwen3-0.6b-jupyter`, `finetune-qwen2.5-7b-instruct-pytorch`, `finetune-qwen3-4b-instruct-2507-pytorch`
- **/apps/audio** `audio-faster-whisper-large-v3`
- **/apps/development** `jupyterlab`, `pytorch-cuda`, `ubuntu-cuda`

## Design system and journey changes

Coresome blue marks actions and links. Neutral surfaces separate controls from data. Small parallel strokes identify section titles. Numeric comparisons use tabular figures. Green indicates successful or available states, amber a warning or transition, red an error or destructive action. Labels, icons and messages accompany state colors. Benchmark imagery comes from the existing documented runs. An example image represents model output, never a photograph of the fleet.

- **Foundations.** [Shared tokens](../web/src/tokens.css) define surfaces, text, rules, action colors, focus, motion, a 4 px grid and 6/8/10 px radii. The commercial frontend and browser tools use the local Inter, Plus Jakarta Sans and IBM Plex Mono files. The standalone gateway falls back to system fonts. The primary layouts reflow around 1200, 980, 720 and 500 px with additional workspace-specific breakpoints. [Product styles](../web/src/product.css) layer on existing feature styles. Reduced-motion mode suppresses transitions and scrolling effects.
- **Maintenance.** Run `python3 scripts/phase24/sync_tokens.py` after a palette edit, then run with `--check`. The two gateway documents receive the same CSS without adding a public asset endpoint. Start the development server from `web` and open `/design-system` for component states. The showcase is excluded from production. Continue using the existing theme preference key, account synchronization and scoped workspace handoff.
- **Shared components.** The redesign covers the header, breadcrumbs, menus, compact navigation, buttons, form fields, status labels, dialog focus, tabs, section navigation, loading skeletons, tables, code, progress and data summaries. Existing notices and overlays are reused. The legacy stylesheet remains in use for specialized controls.
- **Discovery.** The homepage pairs a current starting rate and availability with three selectable benchmark examples. Apps search covers models and environments. Setup comparisons retain every qualified location, group size, cost, measured runtime and availability reason returned by the catalog. Incompatibility details load on demand. GPU Cloud keeps its own filters and count-specific API prices. Distributed VRAM stays distinct from per-device memory. Launch uses the signed quote with the selected resource package and the existing automatic name reservation.
- **Operations.** First use shows both launch paths. The overview separates available credit and pending usage. Instance search, application shortcuts, current rates, terminal tabs, empty folders and persistent storage explanations bring common actions closer. The expired-link page fits a phone. Browser grants, SSH restrictions, lifecycle events, typed termination confirmation and polling fallback remain in force.
- **Creator and image work.** Simple mode has a prompt, reference and output canvas. Studio keeps the scene strip with the preview, shows planned scene durations and provides direct access to projects, storyboards, scene editing, captions, audio, export and queue. The workspace shows native clip settings and a billing reminder. Existing first/last frames, five voice presets, model-dependent continuation, loop, interpolation, upscaling and export controls remain scoped to supported renderers. Image generation prioritizes the preview, local reference thumbnail and essential inputs, with models and files reachable from the section bar. Unsupported generation modes remain unavailable.
- **Playground and training.** Conversation navigation jumps between turns in the current history. Safe text rendering supports emphasis, fenced code and copying. Model selection, stop, regeneration and advanced settings retain the existing transport. API Access separates endpoint, keys, usage and language examples, with no browser storage of raw keys. Training uses the configured LoRA or QLoRA method, dataset validation, a run review, actual loss samples and checkpoint, comparison and artifact controls. Manual terminal training is still distinct from a guided run.
- **Billing, identity and administration.** Billing links directly to profiles, search, payments, invoices, the credit ledger and usage. Exact daily values accompany charts. Zero purchases have no artificial bar. The same checkout, MFA, reset, consent and invitation flows remain in place. Operations uses fleet-specific counts, searchable paginated GPU, instance and customer lists, searchable event streams, account suspension with an audit reason and direct financial sections. Copy actions require the corresponding invitation material. Existing application authorization and server-side auditing still decide every action.
- **Reading.** The introduction now shows the released homepage and both starting paths. Articles retain search, code examples and previous/next navigation, with compact contents on narrower screens. Legal contents links have larger targets. No contractual text or prior agreement was altered.

## Visual review and accessibility

The baseline review included repository screenshots, public responses, the original frontend and matching gateway assets. Three rounds changed the product.

1. Establish shared type, color, spacing, navigation, the home composition and comparison layout. Review the initial desktop and phone captures.
2. Keep the Creator preview next to the scene strip, move essential controls forward and clarify billing, deployment and training states. Inspect the resized routes in both themes. Resolve benchmark links that relied on color, undersized legal links, keyboard access to scrollable tables, asset-tab semantics and light-theme draft contrast.
3. Check dialogs, API examples, role separation and tablet layouts. An additional phone review found crowded account controls and a horizontally scrolling recent-instance row. The compact logo and two-column record now fit the viewport. The old connection page exceeded the 360 and 390 px viewports by 10 px. The revised box sizing fixed it in both themes.

[Before](../screenshots/phase24/before/) and [after](../screenshots/phase24/after/) each contain 276 local viewport captures covering 46 views at 390, 768 and 1440 px in two themes, plus six live public captures. The [gallery](../screenshots/phase24/index.html) decoded all 282 pairs in Chromium. Seven additional workflow captures show video, storyboard, export, training and deployment. The live group includes home, Apps, a Wan comparison, quote review, the project guide and login. The private images use test identities, fixture balances and simulated workload states. They provide no evidence of a live login or payment.

| Check | Result and boundary |
|---|---|
| [Final viewport matrix](../screenshots/phase24/after/results.json) | 644 checks across 360, 390, 768, 1024, 1440, 1920 and 2560 px in both themes. No missing main heading, uncaught page error or document-level overflow over one pixel. Wide data regions retain contained scrolling. |
| [Reading and uncommon routes](evidence/phase24/reading-routes.json) | 135 views at 360 and 1440 px, 270 checks. Includes document slugs, aliases, unavailable routes and identity pages. |
| [Apps detail routes](evidence/phase24/model-routes.json) | All 31 catalog models and three development environments at 360 and 1440 px in both themes, 136 checks. Includes unavailable models. |
| axe-core | 184 main scans at 390 and 1440 px across the 46 views and two themes, using WCAG A and AA tags through 2.2. Zero reported violations on the tested states. The Creator and Training fixtures also passed their scoped accessibility checks. |
| Keyboard and accessibility tree | Reviewed focus and accessible names using browser key events and Playwright accessibility snapshots. Eleven paths covered theme persistence, password visibility, mobile navigation, tabs, chat history and code, API examples, checkout, feedback, suspension and destructive confirmation. Tested Tab confinement, Escape and focus return. No hands-on assistive-technology or physical-device certification was performed. |

The full inventory describes the routes reviewed through source, screenshots and browser checks. Query-dependent admin controls, payment returns, external checkout, third-party notebooks, SSH clients and every combination of errors and customer data have different coverage. These results do not establish WCAG conformance.

## Performance

Production entry assets, in bytes. Gzip uses level 6 on each file. Workspace baseline sizes use the previous gateway release. The table excludes route chunks, fonts and images.

| Asset | Before | After | Gzip before | Gzip after |
|---|---:|---:|---:|---:|
| Commercial JavaScript | 314,303 | 276,645 | 92,405 | 81,722 |
| Commercial CSS | 177,884 | 189,881 | 32,507 | 35,420 |
| Terminal / Files JavaScript | 476,594 | 478,869 | 130,318 | 131,015 |
| Terminal / Files CSS | 126,604 | 194,104 | 24,372 | 37,065 |

Commercial entry JavaScript fell by 12% before compression with Apps split out. The combined initial JS and CSS fell by 7,770 compressed bytes. The browser tools now carry 13,390 more compressed bytes across these two assets. Further separating commercial-only styles and splitting the large documentation chunk would reduce the remaining load. No real-user latency or uptime claim is made. Local lifecycle events propagated in 18 ms, with transitional and stable fallback observations at 14,671 and 12,017 ms. Those are single-run fixture timings.

## Functional and security acceptance

- Two complete backend runs passed, each with 601 tests and isolated PostgreSQL 17.12. The final run took 281.263 seconds. The role and imported schema check also passed separately. The test database used private Unix sockets with no container network or published ports and was stopped after testing.
- TypeScript, commercial and workspace production builds, gateway syntax, token synchronization, UTC formatting and documentation validation passed. Validation covered 15 bilingual documents, 41 articles, 320 sections, 41 search entries, 86 sitemap URLs and 59 example blocks.
- [Eleven local suites](evidence/phase24/browser-suites.json) passed against built files. They cover invitations, verified first visit, promo credit, existing-account exclusions, feedback, deployment and name selection, SSE reconnect and polling, profile changes, checkout consent, invoice visibility, legal operations, founder notifications, promotions, administrative navigation and docs. The deployment test follows the current exact Apps selection and checks rate, resources and name. The benchmark test verifies all five existing images.
- [Creator Studio](evidence/phase24/creator-browser.json) passed with recorded media and an isolated queue, including project edits, narration, export, playback, download and all five renderer/hardware profiles. Chrome and WebKit used emulated phone viewports. [Training Studio](evidence/phase24/training-browser.json) replayed previously measured samples in an isolated validation, stop, resume, compare and artifact flow. No new GPU benchmark or hardware training was run.
- [Production signed quotes](evidence/phase24/production-quotes.json) passed for five and six RTX 5080 Wan setups, guided training on RTX 4080 SUPER and RTX 5080, 4B and 7B training, and two RTX 4080 SUPER for 32B inference. The test asserted exact totals and counts, a signature, zero stopped cost for those quotes and no selected GPU UUIDs. The optional Blackwell TP2 probe was not requested by the enabled profile. Browser reads used a local GET-only relay to public HTTPS on the VPS because the direct network was intermittent. The initial five-second element deadline expired. The rerun allowed 35 seconds with the same assertions.
- [Dependency and image findings](evidence/phase24/scans.json) record zero npm advisories and zero High or Critical findings on the web lockfile and staged static release. The bundled files had no High or Critical secret hits. The existing PostgreSQL test image had 32 High and one Critical finding. The Playwright test image had 109 High and four Critical findings. Both were already local, isolated from the network and used only for tests. Qualify replacement test images separately. No container image was built, pushed or upgraded on production.

## Deployment and recovery

The Rig 2 backup service exited successfully. The [release record](evidence/phase24/release.json) confirms a fresh encrypted backup completed at 21:58:36 UTC, integrity verification, a restore drill and a verified second replica. The [asset manifest](evidence/phase24/release.sha256) was checked before activation. The deployment lock, idle gateway, zero claims and zero active workloads were verified. The public release switched atomically with previous hashed assets retained. Only the idle Coresome workspace gateway restarted. The customer application, scheduler, PostgreSQL, Docker daemon, protected sites and rigs were left running.

The rollout completed around 22:04 UTC. All nine Coresome service checks passed, as did workspace, Jupyter and internal gateway health, SSH, the managed userspace Tailscale uplink and Docker. Seventeen public checks returned HTTP 200, two unauthenticated admin reads returned 401 and the private workspace authorization path returned 404. The served entry SHA-256 matched the build. The deployed managed HTML, both application scripts, connect page and workspace entry matched the candidate. Protected container identities, financial snapshots and workload placement passed the rollout guards. Both protected websites answered normally.

| Rig | Mining with accepted shares before and after | Peak reading before / after | Minimum per-card hash rate before / after |
|---|---:|---:|---:|
| 1 | 4 / 4 | 77 / 78 °C | 209.76 / 209.67 TH/s |
| 2 | 5 / 5 | 74 / 74 °C | 275.00 / 275.01 TH/s |
| 3 | 6 / 6 | 80 / 80 °C | 223.14 / 223.24 TH/s |
| 4 | 5 / 5 | 78 / 78 °C | 229.02 / 229.00 TH/s |

[Before](evidence/phase24/fleet1.json) and [after](evidence/phase24/fleet2.json) showed four online hosts, 20 mining GPUs, zero active instances, claims, orphan claims or new Xids. Accepted shares were observed in every current miner session. The [initial](evidence/phase24/identity1.json) and [final](evidence/phase24/identity2.json) measurements have identical miner ID sets and UUID-to-power-limit digests on each host. Every board retained its 320 W limit. No allocation required cleanup.

For rollback, verify the previous targets above, obtain the same release lock and confirm the gateway is idle. Use the existing managed release helpers to switch back to the recorded web and gateway releases, restart only the idle gateway, and repeat service, public, protected site and fleet checks. The rollout guards can restore a failed candidate. No production rollback was needed.

## Outstanding owner acceptance

1. Designate two separate verified Founding Beta test accounts with explicitly authorized test credit and confirm their scope. The [recorded prerequisites](evidence/commercial-activation/customer-acceptance-prerequisites.json) identify no eligible funded pair. Use the normal invitation and email flow, then test cross-account denials, both deployment paths, readiness, pinned SSH, file persistence, real app jobs, stop/start/restart and permanent deletion. Verify release and uninterrupted neighboring miners after those tests.
2. Complete the interactive administrator MFA and step-up review with the owner present. Use the isolated payment workflow and approved test records for provider returns and invoice delivery. No live payment, customer credit use, invitation issuance, account change or financial mutation was performed.
3. Keep commercial inference gated. Complete the authorized two-account verification and independent security review before widening any access. The disabled API panel and public model quotes establish no customer API entitlement.
4. Perform hands-on screen-reader and touch-device review, including long projects and a real terminal session. The automated checks and visual sample review leave those checks open.

## Reproduction

Build both frontends with `cd web && npm run build`. From the repository root, run `python3 scripts/phase24/sync_tokens.py --check`. Set `CORESOME_AXE_PATH` to an installed axe-core browser bundle and run `node web/e2e/phase24-visual.mjs review` for the responsive matrix. Use `CRAWL=1` for article and legal routes, or `CRAWL=1 ALL_MODELS=1 ONLY='^choice-'` for catalog details. For the keyboard suite set `KEYBOARD=1 THEMES=light ONLY='^(home|login|overview|instance|customers|feedback|api|admin|playground|image|checkout)$'`. These local scripts use public catalog reads and fixture service responses. Never point the fixture mutation handlers at production. Use a new output directory to preserve the recorded comparisons.
