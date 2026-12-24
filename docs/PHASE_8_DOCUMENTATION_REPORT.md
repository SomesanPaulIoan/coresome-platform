# Phase 8 Documentation Report

Date: 2026-12-24 UTC  
Release commit: `c8655b6`  
Production release: `/opt/coresome-commercial/releases/phase8-docs-c8655b6-20261224`  
Public URL: [https://coresome.eu/docs](https://coresome.eu/docs)  
Deep-link example: [https://coresome.eu/docs/quickstart](https://coresome.eu/docs/quickstart)

## Outcome

Phase 8 replaces the previous single static `/docs` article with a routed, searchable documentation portal integrated into the Coresome production frontend. The portal has 38 original public articles in nine categories, responsive navigation, keyboard search, per-page contents, anchored headings, syntax-highlighted and copyable examples, language tabs, callouts, pricing and model data from authoritative public APIs, a cost calculator, previous/next navigation, metadata, sitemap coverage and a custom documentation 404.

Internal architecture, deployment, provider, recovery, security and ownership guidance is organized separately in `docs/internal/`. No internal handbook content is imported by the public frontend or included in the documentation bundle.

The release was deployed as a static frontend change. It did not restart PostgreSQL, Caddy, Tailscale, Docker, a rig, the commercial service, or any protected website container.

## Documentation architecture

| Component | Location | Responsibility |
| --- | --- | --- |
| Navigation metadata | `web/src/docs/manifest.json` | Nine categories, 38 articles, descriptions, reading time and search keywords |
| Public source | `web/src/docs/content/*.md` | Versioned technical content |
| Build/validation | `scripts/docs/build_docs.py` | Boundary scan, heading anchors, link validation, search records and sitemap generation |
| Inventory check | `scripts/docs/validate_docs.py` | Article count, search, assets, heading uniqueness and sitemap coverage |
| Example check | `scripts/docs/validate_examples.py` | Syntax validation for Python, JSON, Bash and JavaScript blocks |
| Portal UI | `web/src/docs/DocsPortal.tsx` | Public routing, collapsible navigation, search dialog, breadcrumbs, TOC, metadata, 404 and keyboard controls |
| Markdown renderer | `web/src/docs/DocsMarkdown.tsx` | Safe React rendering, code highlighting, copy buttons, tabs and callouts |
| Live data components | `web/src/docs/DocsDynamic.tsx` | Pricing table, calculator, model catalog, public fleet snapshot and architecture diagram |
| Public assets | `web/public/docs/` | Four sanitized interface screenshots and two original SVG diagrams |
| Browser acceptance | `web/e2e/phase8-docs.mjs` | Deterministic production-bundle tests with mocked public APIs |
| Live acceptance | `web/e2e/phase8-docs-live.mjs` | Read-only tests against `https://coresome.eu` |
| Evidence | `docs/evidence/phase8/` | Local browser, live browser, content audit, test summary and deployment records |

The renderer does not use `dangerouslySetInnerHTML`. Documents are parsed into React elements, code blocks are tokenized into React spans, and links are routed through the existing safe router. Search runs entirely in the browser against a generated 38-record index and requires no paid service or external search provider.

## Public documentation inventory

There are **38 public articles** plus 10 standalone legal/company pages linked from the portal footer.

| Category | Articles |
| --- | --- |
| Getting started (5) | Introduction to Coresome; Quickstart; Account access and security; Credits and hourly pricing; Launch your first GPU instance |
| GPU compute (5) | Platform architecture; Supported GPU families; Scheduling and GPU allocation; Instance lifecycle and billing states; Storage and data persistence |
| Connect and work (4) | Public SSH access; SSH tools on Linux, macOS and Windows; Browser workspace; File Manager and transfers |
| AI and ML guides (8) | PyTorch and CUDA; vLLM inference; Ollama inference; ComfyUI and image generation; Video generation with Wan; Fine-tuning with LoRA and QLoRA; Audio transcription with Whisper; JupyterLab |
| Models and benchmarks (2) | Qualified model catalog; Benchmark methodology |
| Billing (4) | Billing and payments; Invoices and billing profiles; Invitations and promotional credits; Cost planning and calculator |
| Developer reference (3) | Public catalog API; API authentication and limits; Technical glossary |
| Security and trust (3) | Security model and isolation boundaries; Responsible vulnerability disclosure; Shared responsibility and data handling |
| Troubleshooting and support (4) | SSH troubleshooting; CUDA and GPU troubleshooting; Billing troubleshooting; Contacting support |

The public inventory totals 27,495 source words and 280 H2/H3 headed sections. The AI and ML section contains eight structured task guides, each with objective, prerequisites, recommended configuration, supported GPU requirements, steps, runnable examples, expected result, troubleshooting, cleanup and cost guidance. Together with Quickstart and First GPU instance, ten customer workflows have dedicated step-by-step tutorials.

## Internal handbook inventory

The repository-only handbook is available to engineers without becoming part of the public frontend:

- [ENGINEERING_HANDBOOK.md](internal/ENGINEERING_HANDBOOK.md) — service dependencies, deployment, PostgreSQL, migrations, backup/restore, host onboarding, GPU qualification, runtime/network/storage, provider operations, email, security review, incident handling, monitoring, capacity, fleet expansion and change procedure.
- [OPERATIONS_INDEX.md](internal/OPERATIONS_INDEX.md) — daily checks, deployment/rollback, financial operations, customer access, incidents, credential/MFA procedure, maintenance and escalation.
- [OWNERSHIP_AND_MAINTENANCE.md](internal/OWNERSHIP_AND_MAINTENANCE.md) — accountable owners, review cadence, update triggers, source-of-truth rules and release gate.

Supporting standards are [DOCUMENTATION_STYLE_GUIDE.md](DOCUMENTATION_STYLE_GUIDE.md) and [DOCUMENTATION_CONTRIBUTING.md](DOCUMENTATION_CONTRIBUTING.md). The commercial and public launch checklists now include the documentation, confidentiality, build and live-smoke gate.

## Tutorial and example verification

The following distinctions are intentional:

| Verification class | Result |
| --- | --- |
| Public article inventory and metadata | 38/38 validated |
| Code block syntax | 57 blocks checked: Bash 45, Python 4, JSON 2, JavaScript 1 and 5 display-only configuration/text blocks |
| Commands and interactive workflows re-executed in Phase 8 | 0 new live GPU or payment transactions |
| Existing qualified runtime evidence mapped to guides | PyTorch/CUDA, vLLM, Ollama, ComfyUI, Wan, Whisper, LoRA/QLoRA and JupyterLab all have prior qualified runtime evidence in the repository |
| Required workflow sections | All 8 AI/ML guides contain objective, prerequisites, configuration, GPU requirements, steps, examples, expected output, troubleshooting, cleanup and cost |

Phase 8 changed documentation and frontend presentation, not GPU runtime images, model manifests, billing rules or host configuration. Existing production rigs, miners and customer workloads were preserved; no GPU tutorial was replayed on a commercial rig solely to produce a documentation screenshot. The report does not label those existing qualification records as new Phase 8 live tests.

## Screenshots and diagrams

Four sanitized production-interface captures are bundled for public use:

- `platform-overview-light.png` — home, GPU availability and product entry points;
- `billing-dashboard-light.png` — wallet, pending usage and credit summary;
- `add-credits-dark.png` — amount-selection step in the credit purchase flow;
- `billing-profile-light.png` — independent billing-profile dialog.

The billing-profile screenshot uses synthetic example fields and does not contain a real customer email or payment data. The screenshots are cropped to the relevant workflow and stored under `web/public/docs/screenshots/`.

Two self-contained original diagrams are under `web/public/docs/diagrams/`:

- `platform-architecture.svg` — browser, commercial service, scheduler, exact-GPU host, encrypted workspace, miners and external providers;
- `instance-lifecycle.svg` — preparing, ready, stopped, terminated and billing boundaries.

Phase 8 browser evidence contains six local screenshots in `docs/evidence/phase8/screenshots/` and three live production screenshots in `docs/evidence/phase8/live-screenshots/`, covering desktop light/dark, mobile navigation, search, model catalog and the custom 404.

## Search and browser acceptance

Local production-bundle acceptance, executed by `npm --prefix web run test:phase8-docs`, passed **15 checks**:

- all nine sidebar categories and 38 article links;
- breadcrumbs, per-page TOC and anchored headings;
- metadata, canonical URL, robots value and `TechArticle` JSON-LD;
- copy-to-clipboard behavior;
- cURL/Python/JavaScript language tabs;
- `Ctrl/Cmd+K` search, result selection and navigation;
- live API-backed pricing table and calculator;
- live API-backed model catalog search and internal-label sanitization;
- architecture diagram and public fleet snapshot;
- custom documentation 404 with `noindex,nofollow`;
- all 38 routes rendered and scanned;
- desktop/mobile and light/dark layouts without horizontal overflow;
- zero console errors, page errors or failed HTTP requests.

The generated search index has 38 records. Search matches titles, descriptions, keywords, headings and article text, returns up to 12 ranked results and is available with `/` or `Ctrl/Cmd+K`. No remote search service, account or secret is required.

## Live production acceptance

Live acceptance, executed by `npm --prefix web run test:phase8-docs-live` after deployment, passed **10 checks**:

- sitemap contains 54 unique URLs and every URL returns HTTP 200;
- `robots.txt` advertises the production sitemap;
- all 38 documentation URLs return HTML HTTP 200;
- Quickstart renders with 38 sidebar links, TOC, canonical metadata, robots metadata and a working copy action;
- the pricing table renders four GPU classes from the live public endpoint and the calculator returns a live estimate;
- the model catalog renders 26 model cards from the live endpoint and sanitizes internal labels;
- architecture status renders 4/4 online hosts and 20 qualified GPUs;
- search and navigation work against the production bundle;
- the custom 404 returns the correct page with `noindex,nofollow`;
- the mobile layout and drawer fit a 390 px viewport without horizontal overflow;
- no browser console error, page error or unexpected failed HTTP response.

Evidence: `docs/evidence/phase8/live-acceptance.json`.

## Automated test and quality results

| Check | Result | Evidence |
| --- | --- | --- |
| Python backend suite | **PASSED** — 425 tests, 8 optional PostgreSQL tests skipped in the base run | `docs/evidence/phase8/test-summary.json` |
| PostgreSQL runtime integration | **PASSED** — 8/8 in a disposable local PostgreSQL 17 container with `psycopg 3.2.13` | `docs/evidence/phase8/test-summary.json` |
| Documentation build | **PASSED** — 38 articles, nine categories, 280 sections, 38 search records | `npm --prefix web run docs:validate` |
| Code example syntax | **PASSED** — 57 blocks; 52 executable-language blocks parsed, five display-only | `scripts/docs/validate_examples.py` |
| External markdown links | **PASSED** — no external Markdown link targets currently present | `scripts/docs/build_docs.py --check-external` |
| TypeScript and production builds | **PASSED** — commercial and workspace bundles built | `npm --prefix web run build` |
| Local browser acceptance | **PASSED** — 15 checks | `docs/evidence/phase8/browser-acceptance.json` |
| Live production browser acceptance | **PASSED** — 10 checks | `docs/evidence/phase8/live-acceptance.json` |
| Dependency advisory scan | **BLOCKED — external network access** — registry DNS returned `EAI_AGAIN`; no dependency versions or lockfile packages changed | `docs/evidence/phase8/test-summary.json` |

The production build emits the existing Vite advisory for a JavaScript chunk over 500 kB (about 298 kB gzip for the main commercial bundle). This is a performance optimization item, not a build error; the portal's public data calls are small JSON requests, images are lazy-loaded and no third-party font or search service is added.

## Security and confidentiality audit

The documentation boundary scan checked public Markdown, generated article data, search data, public screenshots/diagrams, sitemap, robots and production JavaScript for retired funding terms and prohibited public material. Results recorded in `docs/evidence/phase8/content-audit.json`:

- public articles: 38;
- search records: 38;
- scanned public documentation sources/artifacts: 44;
- forbidden public-pattern matches: **0**;
- retired funding terms in production JavaScript: **0**;
- occurrences of `dangerouslySetInnerHTML` in the documentation renderer: **0**.

The build validator blocks simulated/demo funding terms, internal phase identifiers, private IP ranges, `Tailscale`, private API paths, the owner email, unrelated service names and secret-like tokens in public article sources. The browser scanners independently checked rendered text from both the local production bundle and the live site.

Public security documentation accurately states that native Docker shares the host kernel and NVIDIA driver, does not provide VM-level isolation, and does not claim verified hardware GPU memory sanitization, independent certification, SOC 2, ISO 27001 or an uptime SLA. No private operational addresses, host credentials, customer information or administrative procedures are included in the public portal.

## Production deployment evidence

| Item | Observed value |
| --- | --- |
| Deployed release | `/opt/coresome-commercial/releases/phase8-docs-c8655b6-20261224` |
| Deployment type | Static frontend/documentation bundle only |
| Services restarted | none |
| Commercial health before/after | active and HTTP 200 |
| Protected containers | `27f3c9f251b1`, `331dcc667b24`, `66e392389e1f`, `d9ae6154d8f2`; identical before/after |
| Active work before/after | 0 GPU claims, 0 active instances |
| Financial snapshot before/after | unchanged: 1 payment order, 1 invoice, 6 webhook events, 843 ledger rows, 500,000,000 purchased-credit units |
| Served frontend asset | `/assets/index-B17uP5CF.js`, SHA-256 `6e6aac3c267af9753c87a9b74a74c8eed5bfc5ce28683893bf78fbc0df4d925e`, matched local build |
| Public routes checked | `/`, `/docs`, quickstart, pricing calculator, model catalog, sitemap, robots, public status/pricing/models APIs all HTTP 200 |
| Protected websites | `zecelaexamene.ro` HTTP 200; `zecelainfo.ro` HTTP 200 |

The last encrypted control-plane/commercial PostgreSQL backup (`control-plane-20261224T081927Z.tar.gz.gpg`) was checksum-verified against its recorded deployment evidence. Phase 8 made no PostgreSQL schema or data change. The deploy verifier compared the current financial snapshot with the recorded pre-deployment snapshot before and after the static switch and found it unchanged. Rollback is the previous symlink target `/opt/coresome-commercial/releases/phase7_3-57c13bd-20261224`, requiring no service restart.

Deployment record: `docs/evidence/phase8/deployment.json`.

## Release classification

| Area | Classification | Detail |
| --- | --- | --- |
| Public documentation portal and routes | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED / LIVE VERIFIED** | 38 routes, search, metadata, sitemap, mobile and themes |
| Live pricing, calculator, model catalog and status | **IMPLEMENTED / AUTOMATED TESTS PASSED / DEPLOYED / LIVE VERIFIED** | Reads public production APIs; 26 live model cards |
| Customer tutorials | **IMPLEMENTED / CODE EXAMPLES SYNTAX VERIFIED / EXISTING QUALIFICATION EVIDENCE MAPPED** | No new GPU workload was launched during Phase 8 |
| Internal engineering and operations handbook | **IMPLEMENTED** | Repository-only; not present in public bundle |
| Documentation maintenance and contribution system | **IMPLEMENTED / AUTOMATED TESTS PASSED** | Build, search, link, example, sitemap and browser checks |
| Static production deployment | **DEPLOYED / LIVE VERIFIED** | No service or container restart; protected sites and finance unchanged |
| Independent security audit | **BLOCKED — EXTERNAL REVIEW REQUIRED** | Existing launch gate remains unchanged |
| Customer deployment API, SDK, CLI and webhooks | **NOT IMPLEMENTED — FUTURE PRODUCT RECOMMENDATION** | Clearly documented as unavailable; no placeholder API invented |
| External npm advisory lookup | **BLOCKED — NETWORK TOOLING** | Registry DNS unavailable; no dependencies changed |

## Documentation maintenance instructions

The maintained commands are documented in `docs/DOCUMENTATION_CONTRIBUTING.md`:

```bash
npm --prefix web run docs:validate
npm --prefix web run build
npm --prefix web run test:phase8-docs
npm --prefix web run test:phase8-docs-live
```

Any feature change that alters a route, price source, model, lifecycle, connection method, billing rule, security boundary or known limit must update the corresponding public article and, where appropriate, the private handbook. Screenshots are refreshed only from sanitized current interfaces; model and price tables remain API-derived rather than hardcoded.

## Remaining limitations

- No public customer deployment/api-token/SDK/CLI/webhook product exists; the docs state this and describe only the supported public catalog reads.
- The Phase 8 commands were syntax-checked and the rendering was browser-tested, but no new GPU tutorial was executed on production hardware during this phase. Prior qualified runtime evidence remains the basis for those guides.
- The npm advisory endpoint was unreachable because registry DNS resolution failed. `npm ls` and the unchanged dependency set were verified, but this is not reported as a completed vulnerability scan.
- The main frontend JavaScript chunk remains above Vite's advisory threshold. The documentation feature was added without new runtime dependencies or external services; a future bundle split can reduce initial commercial-app payload.
- Independent security review, hardware GPU sanitization qualification and the remaining commercial/legal launch gates are unchanged and are not represented as closed by this documentation release.
