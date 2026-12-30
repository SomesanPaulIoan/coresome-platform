# Phase 28.3 · Image Studio product listing

The [Image Studio page](https://coresome.eu/apps/image) switched to `image283-web-21bccbeccc02` at 21:03:52 UTC on 30 December 2026. **An entitled production browser session remains unverified.** The signed-in QA account could see the single product and the access restriction. Its existing permissions exclude Image Studio. The operator checked the real founder and beta catalog results read-only. The selector and confirmation captures use a separate browser replay.

## What customers see

The card uses the approved [Alpine image](evidence/phase28-2/preview-sources.json) generated in Image Studio. The header, description and tool list appear once. Hardware is a labeled native select. A second package field appears for the two RTX 5080 offers. Choosing an offer changes the rate, location, VRAM, CPU, RAM, SSD and model list together. A lost selection cannot silently switch to another placement. The action requires a matching unexpired signed quote. **Launch Image Studio** opens the existing review, which retains the license, billing and final signed recheck.

The main listing no longer contains specialist promotions. All five existing model URLs reached **Choose a setup** in [authenticated production](evidence/phase28-3/route.json). The existing application search and technical guides are still available. No specialist was added to an Image Studio bundle.

## Why the screenshots differed

The old release was serving its intended design. The [28.2 acceptance test](../web/e2e/phase282-journey.mjs) required four cards and a specialist catalog. Using the same catalog input and viewport, an [isolated comparison of retained assets](evidence/phase28-3/history.json) reproduced the earlier layout as well.

| Web release | Apps JavaScript | GPU cards at 1366 px | Model section |
| --- | --- | --- | --- |
| 28.1 | AppsPages-j7yKpfoE.js | Three, then one | Individual model workspaces |
| 28.2 | AppsPages-DDm6P87d.js | Four on one row | Specialist model workspaces |
| 28.3 | AppsPages-Dj1GCwu9.js | Zero, one selector | None |

The pre-release [browser responses](evidence/phase28-3/cache.json) matched the 28.2 receipt byte for byte. Caddy forwarded the route to the commercial application. Signed-in and public requests used the same entry and Apps chunk. HTML carried `no-store`, content-hashed scripts and styles were immutable, and the tested browser registered no service worker. The application reads account-specific packages from the workspace catalog. The gateway serves the editor separately.

A tab opened under the old single-page application can keep its loaded modules across internal navigation. Historical files remain available for those tabs. This explains how the earlier layout can persist. The founder's original tab, asset URLs and cache history were unavailable, so its precise cause is unknown. A normal document reload in the warm browser fetched the new entry `index-DnSi-4Go.js` and stylesheet `AppsPages-CrSzg6K3.css`. The workspace contract still says `image-28.2` because the editor and qualification were intentionally preserved.

## Verification boundaries

- **Production** — The [deployment receipt](evidence/phase28-3/deployment.json) records the source revision, exact public asset hashes, unchanged protected state, nine healthy services, verified backup and unchanged gateway. Direct anonymous and signed-in QA visits both rendered a single card without specialist listings. The [full public page](evidence/phase28-3/public-views.json) was captured in both themes at 1440 and 390 pixels with no horizontal overflow. Three QA sessions created during the checks were closed. No grants were added.
- **Account policy** — The [read-only audit](evidence/phase28-3/access.json) found the same five eligible packages for the MFA-enrolled founder and both approved beta customers in one inventory snapshot. Both QA identities and anonymous access were excluded. The public catalog exposed only three placements for the primary model and no Image Studio grants. Both the verified founder and approved customers pass the application’s deployment eligibility check, which selects the personalized catalog. No founder or beta session, customer workspace or billing record was used to create the screenshots.
- **Browser replay** — The [customer](evidence/phase28-3/replay.json) and [admin](evidence/phase28-3/replay-admin.json) Chrome replays loaded the deployed browser assets and public app metadata. Both used the same field projection of 31 models and 79 configurations from the production audit. Both selected the same five qualified packages and opened the matching reviews with live signed public quotes. The replays simulated the signed-in shell and instance name and omitted wallet data. The credit estimate therefore appears unavailable. These images demonstrate rendering and review behavior. They cannot establish delivery inside a founder or beta session. Both replays blocked provisioning. All ten product screenshots matched across roles. Three of the four review screenshots were also identical. The remaining light desktop review differed by at most two RGB levels at the checkbox and button edges.
- **Regression** — [Candidate checks](evidence/phase28-3/regression.json) covered all five reviews in Chrome, Firefox and WebKit. Each engine passed 36 combinations of viewport, theme and page. The 24 automated accessibility scans found no violations under the selected WCAG 2.0 and 2.1 A/AA tags. Chrome also exercised keyboard opening, option selection and Escape. Phone screenshots use emulated viewport sizes. Faults were injected only in isolated browsers. Unsigned, expired, wrong-placement, out-of-order, withdrawn and unavailable offers did not authorize launch. A price change or HTTP 409 during the final recheck stopped submission and cleared license acceptance.
- **Editor** — All 32 Image Studio Python tests passed. The local Phase 28.2 Chrome regression matched the canvas to all 20 sources and exercised 67 rapid activations, delayed mask writes, layers, reload and downloads. The production gateway module hashes stayed unchanged. No GPU job, paid launch or project mutation was required.

### Observed signed packages

These measurements can change with host capacity. The 4080 family temporarily became unavailable with zero listed storage during preflight. It returned with 7 vCPUs and 245 GiB. A separate 4090 quote also changed its CPU and storage allowance between observations. The tests compare the UI with the signed resources returned for each selection and review.

| GPU | Location | USD/hour | VRAM GiB | vCPU | RAM GiB | SSD GiB | Included models |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| RTX 4080 | Bistrița | 0.18 | 16 | 7 | 16 | 245 | Klein 4B, SDXL Base 1.0 |
| RTX 4080 SUPER | Bistrița | 0.20 | 16 | 7 | 16 | 245 | Klein 4B, SDXL Base 1.0 |
| RTX 5080 | Năsăud | 0.27 | 15.9 | 8 | 16 | 217 | Both plus Z-Image Turbo and Klein Base 4B |
| RTX 5080 | Bistrița | 0.27 | 15.9 | 7 | 16 | 173 | All four |
| RTX 4090 | Bistrița | 0.35 | 24 | 8 | 20 | 137 | All four |

## Operations and repeatability

The [fleet observations](evidence/phase28-3/fleet.json) started with 19 active miners. The twentieth started before the static switch, independently of this work. All 20 container IDs were identical immediately before and after the release, with nonzero hashrate and accepted shares. No active instances, claims or orphan claims were observed at close. This change issued no mining or thermal commands.

The clean rebuild from `21bccbeccc02473f25a4cbf55155b5314bc3feaf` matched the verified commercial bundle byte for byte. The static installer retained older hashed assets. It changed no backend, gateway, service configuration, entitlements, pricing, schema or runtime. No service restarted. For rollback, first reconcile any newer release and verify the current pointers and backup. The staged [release helper](../scripts/phase28_3/release.py) supports `rollback` with that full revision from the reviewed operator directory `/root/image283-21bccbeccc02`. It locks the commercial deployment and checks the prior files and public response. A deliberate production rollback was not exercised.

For a repeatable isolated check, build the web application and run the [listing test](../web/e2e/phase283-listing.mjs) from the repository root with `AXE_CORE` pointing to the reviewed local axe script. The [fixture](evidence/phase28-3/fixture.json) contains synthetic selection identifiers. The candidate run needs no production login.

~~~bash
npm --prefix web run build
node web/e2e/phase283-listing.mjs candidate chrome docs/evidence/phase28-3/fixture.json /tmp/coresome-283-check
~~~

For the isolated role checks, the catalog audit’s `--models` option supplies the model hierarchy. Run the listing test in `replay` mode with the resulting restricted local file, a new output directory and either `admin` or `customer` as the final argument. Only the deployed web assets, public app catalog and pricing quotes are fetched from the site.

The remaining acceptance check requires an authorized Image Studio browser session. Keep founder MFA and account permissions intact. The [catalog audit](../scripts/phase28_3/catalog.py) uses production read-only queries and does not create sessions.
