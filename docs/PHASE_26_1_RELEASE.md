# Phase 26.1 production and founder review

29 December 2026 UTC · [Homepage](https://coresome.eu/) · [GPU Cloud](https://coresome.eu/gpu-cloud) · [Made on Coresome](https://coresome.eu/showcase) · [Request Early Access](https://coresome.eu/early-access)

Coresome now gives dedicated GPU rental and creative applications separate, prominent paths on one site. The commercial release is live. The public page and owner workflow have different verification scopes, recorded below. No new paid generation, live customer invitation, account, GPU grant, credit award or payment was initiated.

## Production record

| Component | Identifier | Evidence |
| --- | --- | --- |
| Prior release | `homepage-11cc5b9580f3` | [Previous production report](PHASE_26_HOMEPAGE_RELEASE.md) and [fresh baseline](evidence/phase26-1/baseline.json) |
| Commercial service and first UI | `discovery-0da87820c695` | [Release receipt](evidence/phase26-1/release.json) and [operator](../scripts/phase26_1/release.py) |
| PostgreSQL migration | `postgres:031_discovery` | [DDL](../commercial/migrations/postgres/031_discovery.sql) and [owner lock permissions](../scripts/phase26_1/owner_lock.sql), correction `dd2ba6568d10` |
| Stabilized UI | `discovery-web-a7037f4d4944` | [First static update](evidence/phase26-1/stabilization.json) |
| Active public release | `discovery-web-fed536fa0987` | [21 checks and entry digest](evidence/phase26-1/static-release.json) · [static-only operator](../scripts/phase26_1/refine_web.py) |

Production code revision `fed536fa098700d334f552e7f4c4f165a863a98b`. Subsequent evidence commits do not change the release. The service and web distribution use the existing release symlink, with prior hashed assets retained. Only the commercial process restarted, once. Two probes of the new gallery API saw HTTP 502 during transition at 13:52 UTC. The service recovered, and all final checks passed. There was no gateway, controller, database, Docker, host or protected-site restart. Both later frontend switches used the static workflow.

Encrypted backups passed integrity, restoration and replica checks at 13:50:02 and [14:06:41 UTC](evidence/phase26-1/post-backup.json). Both protected sites responded, nine services were active, and workload and financial checks matched. The four hosts retained the exact same 20 mining container IDs before and after deployment, with zero GPU claims and zero active instances. Device and controller IDs, power, temperature, PCIe, reported memory, hashrate and share counters were checked privately. The [sanitized record](evidence/phase26-1/acceptance.json) omits sensitive identifiers. No hardware configuration changed.

## Installed capacity and prices

The [sanitized manifest](../web/src/home/infrastructure.json) matched all four installed records in the [physical audit](evidence/phase26/audit.json). Per-node counts were 4, 5, 6 and 5. There are 20 installed GPUs, 360 GiB **distributed** memory, 512 GiB installed RAM, 8,097,614,364,672 bytes of nominal NVMe capacity (8.10 TB), 90 CPU cores and 180 threads in Romania. Memory is separate per device. The installed count includes a board outside the commercial pool. The homepage never reads the live offers endpoint.

[Signed-out comparisons](evidence/phase26-1/supplement.json) matched public pricing and qualified Studio model configurations. The hourly GPU rates in order were $0.18 for RTX 4080, $0.20 for RTX 4080 SUPER, $0.27 for RTX 5080 and $0.35 for RTX 4090. Essential started at $0.20 and Pro at $1.35. These values document a point in time. The UI reads the registries and shows a pricing link on failure. Signed deployment quotes remain authoritative. Four 4090s and five 5080s are examples from [qualified creative workloads](PHASE_25_4_CREATOR_STUDIO_REPORT.md). They do not imply arbitrary multi-GPU PyTorch or NCCL qualification. The application-specific constraints, including NUMA limits, stay in the existing configuration and deployment paths.

## Owner acceptance, privacy and security

The owner authenticated manually with MFA in a dedicated temporary browser. The browser, viewer and CDP listened only on loopback. A verified SSH tunnel delivered the viewer. No credentials were collected or exported. The live administrator covered the following operations on the commercial release.

- A signed-out mobile browser submitted a single request to a documented internal test mailbox. It received HTTP 202 and showed confirmation. The outbox reached SENT. Inbox receipt and a real verification-link click were not measured.
- Owner search, profile and GPU needs, note persistence after reload and the conversion overview passed. The test record was deleted through the owner UI and its mail recipient was verified redacted. A first note edit raced the pending search. The final UI locks the fieldset during refresh. The [isolated replay](../web/e2e/discovery-owner.mjs) deliberately delays that response and checks the note after reload.
- The initial draft save failed because PostgreSQL row locking requires update permission. A transaction with rollback first proved that the singleton key, constrained to 1, can carry this permission while the user ID remains immutable. After that change the owner saved and previewed the existing First Light draft. The public payload was byte-for-byte unchanged. No live project was unpublished. The unchanged private editing copy remains at revision 1.
- The application logout returned success. The session endpoint reported anonymous and the admin gallery returned 401. The temporary profile and all three temporary listeners were removed. The final static changes were exercised in isolation and through signed-out production checks, without reopening the owner session.

Requests use a short-lived signed form bound to the existing client IP digest, a minimum dwell time, a honeypot, bounded fields, JSON and Origin validation, CSRF for signed-in requests, and database rate limits. Search terms travel in a POST body. Normalized unique email and transactional conflict handling preserve the original submission. Per-address details and optional project content stay out of public responses, analytics and audit fields. A request never selects a price, user status, entitlement or GPU. The verification link is an expiring fragment removed on page load. Queue failure rolls back submission. Delivery failure follows the existing bounded mail retry workflow. Support can inspect delivery state. Duplicate submissions leave the original intact.

The existing [Privacy Policy](legal/versions/commercial-2026-12-25/en/05-privacy-policy.md) covers enquiries, precontractual account steps and verification. The form names the controller, explains purposes, gives a withdrawal path and links to the notice. New requests expire after 24 hours, verified requests after 90 days, and declined requests within 14 days or earlier expiry. Withdrawal clears the request details, revokes any unused associated invitation and retains a redacted tombstone for seven days. The cleanup job works in bounded batches. Independent security, account, invitation and backup retention still apply. No newsletter consent is required.

Only the original, unambiguous verified owner with admin status and MFA can review requests and publish. Changes use CSRF, fresh MFA, audit events and revision checks. Approval is separate from issuance. The owner must select an active campaign and explicitly authorize its existing $10 registration terms. A single seven-day email-bound code goes through the existing promotion system. Normal redemption, verification, eligibility and access checks remain in force. No campaign was activated in production. Test data and a capture-only mail transport were used for the complete lifecycle through enrollment, duplicate code rejection, cancellation and deletion.

The conversion view uses retained requests and optional self-reported referral source. Withdrawal and expiry reduce those counts. The optional interaction counter is off by default. The [Cookie Policy](legal/versions/commercial-2026-12-25/en/06-cookie-policy.md) requires review before analytics activation. Prepare versioned English and Romanian Privacy and Cookie notices and review consent before enabling `public_measurement`. There is no third-party tracker. The gated client recognizes only allowlisted source labels and counts opted-in interactions without a persistent visitor ID. No traffic or conversion figures are claimed.

## Acceptance matrix

| Requirement | Status | What was verified or remains |
| --- | --- | --- |
| 1–3 · baseline, brand and ownership | Live | Fresh desktop and mobile captures, both themes, prior release and installed manifest reconciled. The same logo, typography, headline and Romanian positioning remain. |
| 4 · cinematic hero | Live | Muted single pass, pause/resume, poster return, mobile, reduced motion, data saver and failed video fallback. Full soundtrack decoded after explicit interaction. |
| 5 · showreel | Live with media limitations | Approved footage, stills, original soundtrack and captions. Some subjects use stills. [Prompt and budget plan](PHASE_26_1_MEDIA.md) requires separate authorization for new takes. |
| 6 · infrastructure | Live, photos pending | Four aligned nodes, example workloads, CPU totals and no occupancy. Technical illustrations remain until real redacted photography is approved. |
| 7–9 · customer paths, Studio and cost | Live | Developer and creator paths, existing production edit recording, five guided stages, two qualified pricing tiers and visible measured film cost. The recording is an excerpt. See the [media register](PHASE_26_1_MEDIA.md). |
| 10 · public gallery | Live | Six public items across video, image and audio. All six share links, posters, project pages and products were checked. More categories are supported when approved entries exist. |
| 10 · gallery administration | Live and isolated | Live private save and preview. Create, publish, remove and unauthorized mutation checks used disposable fixtures. Only a reviewed media library is selectable. No arbitrary URL import or workspace upload. |
| 11 · application demonstrations | Partial | Genuine FLUX, Qwen, Wan, audio and Studio assets. Playground, notebooks, terminal, monitoring and Training Studio use guides, code and verified results. Private QA screens, transcription and narration samples await publication approval. |
| 12 and 15 · why Coresome and About | Live | Ownership, hardware, pricing and product relationship. No unsupported expansion, compliance or uptime statements. |
| 13 · access and email | Live plus isolated tests | One live submission, outbox, search, note and delete. Verification, approval, decline, issuance, withdrawal, redemption and failure cases were tested in isolation. No real invitation or new production account. |
| 14 · navigation | Live | 41 public destinations, invitation redemption entry, sign-in, keyboard and menu focus, protected redirect. |
| 16 · analytics | Partial, policy gate | Aggregate operational funnel available to owner. Interaction and automatic campaign event collection disabled pending notice and consent review. |
| 17–18 · interaction and SEO | Live | Keyboard, motion, social cards, canonical tags, public sitemap, 404 and noindex, approved metadata and copy links. No third-party sharing action was sent. |
| 19–20 · responsive and performance | Lab verified | Eight widths and both themes. Browser emulation only. No physical phone, assistive-technology user study or field percentile claim. |
| 21–22 · security and integration | Live plus regression | Owner MFA, anonymous denials, isolation, commercial tests and service checks. Existing workspaces and billing were preserved. No new live deployment, API workload or payment exercise. Independent platform launch gates remain. |
| 23 · founder review | Delivered | PDF, prior and current screenshots, recordings, email previews, isolated admin captures, published media and reports. |
| 24 · release | Live | Commercial overlay, owner privilege correction, two static releases, restore checks and rollback targets retained. No production rollback drill. |
| Professional GPU extension | Live, recordings pending | Dedicated page, rate comparison, two multi-GPU examples, five developer panels and five quickstart links. All six professional profiles, optional GPU requirements and workload details are integrated. Private developer screen recordings remain restricted. |

## Browser and performance evidence

The full backend run passed 735 tests in 316.848 seconds including SQLite and disposable PostgreSQL. There are ten [discovery tests](../tests/test_discovery.py) plus PostgreSQL concurrency coverage. Four simultaneous requests produced one record. Two competing invitation actions produced one issue. Frontend and workspace builds, timestamp tests, brand tests, documentation validation, 15 documentation browser checks and Legal Center tests passed. The existing bundle-size warning remains. No editor or gateway rollout was required.

[Public homepage](evidence/phase26-1/public-home.json) and [public page matrix](evidence/phase26-1/public-pages.json) cover 96 Chrome layouts, 41 destinations and 25 axe scans including the film dialog. No automated violations were recorded. [Local tests](evidence/phase26-1/isolated-home.json) include 28 layouts across Chrome, Firefox and WebKit, forced MP4 playback, price changes, unavailable pricing and stable installed capacity. The [additional page tests](evidence/phase26-1/isolated-pages.json) cover 80 more layouts. Manual review included both themes and mobile stacking. Contrast over media needed a separate review. Sampling the background of poster text boxes at all eight widths found a minimum of 4.91 to 1. This covers the still, not every moving frame.

Reproduce with a built web distribution and the repository Python environment. Run `python3 scripts/phase26_1/verify_owner.py` with Playwright Chrome and its recorder installed. Set `OWNER_EVIDENCE` to a private output directory to retain isolated screenshots. Use `CORESOME_E2E_URL=https://coresome.eu/` and `AXE_SOURCE` pointing to the local axe distribution with `node web/e2e/homepage.mjs` and `node web/e2e/discovery.mjs` for signed-out, read-only production checks. The production scripts do not issue invitations.

[All laboratory runs](evidence/phase26-1/performance.json) use Lighthouse 12.8.2 and Chrome 158, default mobile and desktop preset, headless with GPU disabled. Medians use three runs per revision and form factor.

| Measure | Baseline mobile | Final mobile | Baseline desktop | Final desktop |
| --- | ---: | ---: | ---: | ---: |
| Performance scores | 97, 97, 91 | 97, 97, 97 | 90, 91, 100 | 100, 100, 100 |
| Median LCP | 2.115 s | 2.262 s | 0.480 s | 0.492 s |
| Median FCP | 1.965 s | 1.962 s | 0.427 s | 0.457 s |
| Median CLS | 0 | 0.00595 | 0.01479 | 0.00769 |
| Median blocking time | 83 ms | 53 ms | 0 ms | 0 ms |
| Median audited transfer | 318,730 B | 293,567 B | 485,790 B | 328,150 B |

Accessibility, best practices and SEO were 100 on all six final runs. The Phase 26 report had desktop 100. The fresh baseline median was 91 with variable Speed Index. Mobile LCP rose 146 ms from the fresh baseline and desktop LCP rose 12 ms. Initial mobile CLS reached 0.13186 in one run. The matching fallback font and reserved price area brought the final range to 0–0.00752. Separate [unthrottled interaction samples](evidence/phase26-1/production-vitals.json) showed INP of 40 ms at 390 px and 80 ms at 1440 px during theme changes. These are lab observations. Real-world Core Web Vitals require field data. Deferred media can add transfer after the audited window.

## Rollback and recovery

1. Take the existing commercial deployment lock. Verify the installed target, protected sites, active work, gateway connections, encrypted backup freshness, restore result and replica. Preserve later changes and stop on unexpected drift.
2. For the last static change, restore the retained `discovery-web-a7037f4d4944` via `scripts.phase8.deploy_documentation_release.restore_release`. To undo both static updates restore `discovery-0da87820c695`. Neither requires a service restart. Recheck the served asset digest, public routes, anonymous admin denials and both protected sites.
3. For full rollback, first stop new access submissions through the deployment maintenance procedure and drain or explicitly hold only new early-access outbox work. The previous binary does not implement these templates. Keep the additive schema and privacy records. Record an operator retention task for any requests while the old service is active. Under the same lock switch to `homepage-11cc5b9580f3` via the commercial release helper, restart only the commercial unit and call its health check. Retain the new release for forward recovery. Do not downgrade other services or restore a stale financial database.
4. Verify the expected public asset, authentication, protected-site responses, purchase and promotion invariants, GPU claims and miner identities again. The verified backup restore rehearsal and retained releases establish recovery readiness. An actual production rollback was not performed.
