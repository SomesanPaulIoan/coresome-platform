# Coresome UI and UX release

> Historical visual-regression record. Public administration is now available
> on the coresome.eu application origin behind role, MFA and fresh step-up;
> its former public-404 observation is retained only as historical evidence.

## Brand release · 19 December 2026

[Public site](https://31.97.46.227:8443/) · [Logo variants and tokens](DESIGN_SYSTEM.md#brand-artwork) · Source `0ac3a43` · Live release `ui-0ac3a43`

Both frontend releases now use the owner-supplied identity. The six references determined the horizontal logos, stacked authentication logo, compact symbol, browser and touch icons, and palette. The lettering remains part of the artwork. Plus Jakarta Sans is the complementary display face. Inter and IBM Plex Mono remain in the interface. The original source PNGs were left intact.

| Live capture | Second view |
| --- | --- |
| [Homepage in dark mode](../screenshots/ui-redesign/brand/home-1440dark.webp) | [Homepage in light mode](../screenshots/ui-redesign/brand/home-1440light.webp) |
| [Mobile homepage at 390 px](../screenshots/ui-redesign/brand/home-390dark.webp) | [Compact symbol at 320 px](../screenshots/ui-redesign/brand/home-320light.webp) |
| [Marketplace](../screenshots/ui-redesign/brand/gpus-1440light.webp) | [Mobile navigation](../screenshots/ui-redesign/brand/menu-390dark.webp) |
| [Sign in](../screenshots/ui-redesign/brand/login-390dark.webp) | [Invitation](../screenshots/ui-redesign/brand/register-390light.webp) |
| [Deployment](../screenshots/ui-redesign/brand/deploy-390light.webp) | [Private operations header](../screenshots/ui-redesign/brand/admin-1440dark.webp) |

### Validation of the brand release

- The 115 backend tests, strict TypeScript build and both Vite bundles passed. The new `npm run test:brand` and existing confirmation focus test passed against the released frontend. Both browser icons decoded at their intended dimensions. No runtime package was added. The main JS and CSS measured 83.30 kB and 13.26 kB gzip. The local display font adds 27,348 bytes.
- Live Chrome checks covered 16 public routes at 13 widths from 320 to 1920 px in two themes, including both sides of the symbol and navigation breakpoints. All 416 public and 180 authenticated layout checks had zero document overflow. The headline retained two lines. Axe reported zero violations on seven public pages in each theme under the WCAG A/AA tags used below. These are browser checks, with no claim of certification.
- The private console loaded all six operator tabs through Tailscale. The initial local preview could not sign in when the browser intercepted the private document. Loading the real document and substituting only the built assets fixed the preview. The deployed console subsequently passed without interception. Public requests to the admin page and overview API returned 404.
- Terminal and File Manager branding were checked in the disconnected state using the built gateway UI at seven widths in both themes. All 28 cases fit the viewport. This visual update required no GPU allocations. The connected workload and JupyterLab results below belong to the initial redesign.
- Both releases switched from `ui-76c82e9` to `ui-0ac3a43` using the existing static release script. The commercial assets served over HTTPS and the staged gateway files matched the build. Both service PIDs stayed constant. For an immediate rollback use `target=ui-76c82e9` in the recovery procedure below.
- All 20 mining container IDs and 320 W power limits matched before and after the release. The controller showed zero GPU claims and the public inventory returned 17 available GPUs. The three zle-prod container IDs were unchanged and zecelaexamene.ro returned HTTP 200.

## Initial redesign · 18 December 2026

Historical release · [Public website](https://31.97.46.227:8443/) · [Design system](DESIGN_SYSTEM.md)

The public website, approved customer console, private administrator console and workspace gateway use the redesigned frontend. Source revisions `1cf99bf` and `76c82e9` follow baseline `7d81a5e`. Both static release trees ran `ui-76c82e9` at this stage. Billing is simulated. Customers still need an invitation and approval.

## What changed

- **Discover compute.** The previous six-line headline and sample shell pushed hardware and prices down the page. A two-line headline, an original SVG package illustration, a live starting rate when available, inventory and a guided product preview now connect discovery to deployment. Inventory is a snapshot. The initial check returned 17 rentable GPUs across 20 physical devices.
- **Compare offers.** The marketplace aligns price, memory, capacity and included resources by site. Filters cover model, site, quantity, compatible environment, VRAM, hourly ceiling and availability. On phones the same information reflows into rows with a filter disclosure. A matching model on another host cannot supply compatibility.
- **Configure a rental.** Four steps cover GPU quantity, environment, included resources and access. A persistent summary uses the server quote, including stopped costs and continuous use over 720 hours. Invalid SSD entries block progression. A configuration change invalidates the displayed quote. A changed price requires confirmation.
- **Operate an instance.** A compact summary replaces repeated dashboard cards. The instance view puts status, cost, lifecycle actions and authorized workspace links first. Monitoring separates per-device values from instance totals, shows sample times and leaves gaps in unavailable readings. Destructive confirmation keeps the typed name through polling.
- **Work in the browser.** Terminal tabs and connection controls surround the existing xterm session. The file browser keeps navigation, quota, selected items and transfer status together. JupyterLab opens on its separate authenticated origin. Browser access still follows each tool's authorization.
- **Manage an account.** The invitation path, paid and promotional credit, running and stopped reservations and usage history are explicit. The private operations view keeps health, mining, account, instance, pricing, template and event controls together. Launch restrictions remain visible.

## Browser evidence

Chrome captures use real inventory and isolated test accounts. The table links to lossless WebP screenshots. Some are viewport excerpts. The dashboard and billing crops exclude the account sidebar. The administrator comparison stops above private inventory. Terminal output is masked. Differences in balances, availability and uptime reflect the time of capture.

| View | Before | After | Alternative view |
| --- | --- | --- | --- |
| Homepage | [Dark · 1440](../screenshots/ui-redesign/before/home-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/home-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/home-1440light.webp) |
| Mobile homepage | [Dark · 390](../screenshots/ui-redesign/before/home-390dark.webp) | [Dark · 390](../screenshots/ui-redesign/after/home-390dark.webp) | [Light · 390](../screenshots/ui-redesign/after/home-390light.webp) |
| Marketplace | [Dark · 1440](../screenshots/ui-redesign/before/gpus-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/gpus-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/gpus-1440light.webp) |
| Mobile marketplace | [Dark · 390](../screenshots/ui-redesign/before/gpus-390dark.webp) | [Dark · 390](../screenshots/ui-redesign/after/gpus-390dark.webp) | [Light · 390](../screenshots/ui-redesign/after/gpus-390light.webp) |
| 1. GPU and quantity | [Dark · 1440](../screenshots/ui-redesign/before/deploy-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/deploy-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/deploy-1440light.webp) |
| 2. Environment | [Dark · 1440](../screenshots/ui-redesign/before/step2-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/step2-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/step2-1440light.webp) |
| 3. Resources | [Dark · 1440](../screenshots/ui-redesign/before/step3-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/step3-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/step3-1440light.webp) |
| 4. Access and review | [Dark · 1440](../screenshots/ui-redesign/before/step4-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/step4-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/step4-1440light.webp) |
| Dashboard | [Dark · 1440](../screenshots/ui-redesign/before/dashboard-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/dashboard-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/dashboard-1440light.webp) |
| Instance | — | [Dark · 1440](../screenshots/ui-redesign/after/instance-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/instance-1440light.webp) |
| Web Terminal | — | [Dark · 1440](../screenshots/ui-redesign/after/terminal-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/terminal-1440light.webp) |
| File Manager | — | [Dark · 1440](../screenshots/ui-redesign/after/files-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/files-1440light.webp) |
| JupyterLab access | — | [Dark · 1440](../screenshots/ui-redesign/after/jupyter-access-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/jupyter-access-1440light.webp) |
| Monitoring with samples | — | [Dark · 1440](../screenshots/ui-redesign/after/samples-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/samples-1440light.webp) |
| Termination confirmation | — | [Dark · 1440](../screenshots/ui-redesign/after/dialog-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/dialog-1440light.webp) |
| Pricing | [Dark · 1440](../screenshots/ui-redesign/before/pricing-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/pricing-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/pricing-1440light.webp) |
| Billing | [Dark · 1440](../screenshots/ui-redesign/before/billing-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/billing-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/billing-1440light.webp) |
| Sign in | [Dark · 1440](../screenshots/ui-redesign/before/login-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/login-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/login-1440light.webp) |
| Invitation | [Dark · 1440](../screenshots/ui-redesign/before/register-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/register-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/register-1440light.webp) |
| Administration | [Dark · 1440](../screenshots/ui-redesign/before/admin-1440dark.webp) | [Dark · 1440](../screenshots/ui-redesign/after/admin-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/admin-1440light.webp) |
| No matching GPU | — | [Dark · 1440](../screenshots/ui-redesign/after/empty-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/empty-1440light.webp) |
| Unknown route | — | [Dark · 1440](../screenshots/ui-redesign/after/missing-1440dark.webp) | [Light · 1440](../screenshots/ui-redesign/after/missing-1440light.webp) |

See also the [separate JupyterLab window](../screenshots/ui-redesign/after/jupyterlab.webp), the [mobile confirmation](../screenshots/ui-redesign/after/dialog-390dark.webp) and earlier Phase 2C.1 captures of [workspace actions](../screenshots/phase2c1-live/public-workspace-actions.png) and the [file browser](../screenshots/phase2c1-live/file-manager-uploaded.png). The earlier release supplied the baseline for tools that require a running deployment.

## Accessibility and responsive results

At 390 px the old pricing page exceeded the viewport by 36 px, documentation by 233 px, and the dashboard and billing pages by 165 px. The redesigned views wrap long content and contain wide operational tables in local scrolling regions. The keyboard focus ring, skip link, dialog focus return, keyboard tabs, form labels and reduced motion styles share the same tokens.

Chrome exercised 390, 768, 1024, 1280, 1440 and 1920 CSS px in dark and light mode. The check compared document scroll width with viewport width. Screenshots were inspected at representative widths and again after corrections. The matrix covered 168 public page cases, 180 customer and private console cases, 60 live instance and workspace cases and 24 further cases for populated monitoring and the open confirmation dialog. All 432 cases had zero document overflow.

The confirmation focus test preserved 25 typed characters across 25 polls. This existing test uses an intercepted polling fixture. Production journeys used the real APIs. Axe-core 4.10.3 reported zero violations for its WCAG 2.0 and 2.1 A/AA tags on the homepage, marketplace, pricing, login, registration, documentation and status in both themes. This is a limited automated check. Physical devices, screen readers and other browser engines were outside this run.

## Performance

| Measurement | Previous | Released |
| --- | ---: | ---: |
| Main JS, uncompressed bytes | 609,699 | 285,603 |
| Main CSS, uncompressed bytes | 63,671 | 63,115 |
| First homepage navigation, 1440 px dark, load event end | 415 ms | 353 ms |

The main JS entry is 53% smaller. The workspace chunk loads on demand. Vite reported 83.20 kB gzip for the main JS and 13.00 kB for its CSS. The two local WOFF2 assets total 63,016 bytes. The separately built gateway entry is 128.62 kB gzip. Browser timings are individual observations on the same Chrome host, sensitive to cache and network conditions. They exclude later API rendering and cannot establish a typical speedup.

## Regression and isolation

- `python3 -m unittest discover -v` passed all 115 tests in 25.638 seconds. This includes reservation concurrency, the four-GPU allocation with a fifth miner and disjoint same-host customers.
- In `web/`, `npm run build` passed strict TypeScript project checks and both production Vite builds. `npm run test:focus` passed. The live `phase2c1-public-acceptance.mjs` run completed from 21:03:33 to 21:10:00 UTC with layout inspection enabled. All 14 result groups passed.
- The public admin boundary, Secure HttpOnly Strict session cookie, cross-account denials, one-time grant origin and replay checks, Stop and logout revocation all passed. A private operator opened the six operational tabs read-only. No account approvals, prices, mining settings or template qualifications were changed for UI testing.
- Two RTX 5080s ran PyTorch 2.10.0+cu128 from the browser. Terminal tabs, Ctrl+C, fullscreen and resize passed. File checks covered a small round trip and a 24 MiB interrupted upload with resume and checksum verification. The measured upload took 5.870 s and download 1.815 s. Workspace files persisted through Stop, Start and Restart.
- A separate two-GPU JupyterLab deployment verified isolated origin and cookies, denial without authentication, CUDA through the kernel, a Jupyter terminal and persistence after restart. The browser test keeps notebook credentials and terminal contents out of the report.
- Four RTX 4090s on Rig 2 reached READY with Ubuntu + CUDA, 32 vCPU, 96 GiB RAM and 80 GiB included SSD at a simulated $1.4000 per hour. The fifth mining container retained ID `7339f8fef70c`. With 100 GiB total storage, the API quoted $1.4008 per hour and $1,008.60 per 720 hours. That larger configuration was quote-only. The form blocked a 7 GiB entry.
- Two distinct approved test customers concurrently reached READY on Rig 2 with one RTX 4090 each. Both cross-account reads returned 404. The three remaining mining containers retained IDs `58af4fb84de5`, `7339f8fef70c` and `4a26ee75cdad` through release.

### Findings and recovery

The live catalog could mark a four-GPU template compatible while its declared maximum was three and the configuration endpoint rejected it. The shared frontend now requires both compatibility and the declared quantity range for that offer. Live verification showed disabled PyTorch and JupyterLab options for four RTX 4090s and an enabled Ubuntu + CUDA option. The underlying catalog inconsistency remains a backend follow-up.

Chrome encountered network changes during early checks. A failed Jupyter status read exposed a cleanup bug in the test harness. The test now uses the owning page for both deployments and retries failed status reads within the original timeout. The original Jupyter run resumed against the existing allocation and a complete rerun passed. A separate interrupted concurrency probe resumed against its verified first allocation. No create request was blindly retried.

### Fleet after cleanup

At 21:10 UTC the controller reported zero active instances, zero GPU claims, all 297 allocation records released and all 177 workspace sessions revoked. The terminated instance count increased from 278 to 286 and the historic failed count stayed at 11. All 20 GPUs were mining across four hosts. The public API again offered 17 GPUs. Qualification and package limits still apply.

| Fleet observation | Before | After |
| --- | ---: | ---: |
| Mining GPUs by rig | 4 / 5 / 6 / 5 | 4 / 5 / 6 / 5 |
| Minimum reported hashrate per device | 209.80 TH/s | 209.68 TH/s |
| Sum of reported accepted shares | 21,477 | 21,637 |
| Temperature range | 59–79 °C | 59–79 °C |
| Measured board power range | 291.12–320.14 W | 288.58–320.39 W |
| Configured power limit per GPU | 320 W | 320 W |
| Minimum negotiated generation and width | Gen 2, ×8 | Gen 2, ×8 |
| Minimum reported VRAM | 16,303 MiB | 16,303 MiB |

Direct before and after comparisons found the same 14 container IDs for all devices never allocated during the tests. Only the four exercised GPUs on Rig 2 and two on Rig 4 had replacement miners. These are point-in-time operational measurements.

## Release and rollback

[The static release script](../scripts/phase2c1/release-web.sh) stages copies of the active commercial and gateway releases, overlays the new bundles and compares the files byte for byte. It keeps older hashed assets for existing tabs. Each current link switches atomically under one release lock. Failure of the post-switch loopback checks restores the previous pair.

The original target was `phase2c1-545bdc0` for both services. The first rollout was `ui-1cf99bf`, followed by `ui-76c82e9`. The public HTML, main CSS and JS matched the final local build. Commercial and gateway retained PIDs 2834106 and 2834315. The three zle-prod container IDs stayed unchanged and zecelaexamene.ro returned HTTP 200. No Caddy, database, scheduler, agent, firewall or service configuration was replaced.

For a frontend rollback on the VPS, take the same lock, verify both target directories and switch both links back to the original release. The intermediate target is also retained. The following commands describe the recovery procedure and were not executed during rollout.

```bash
set -euo pipefail
exec 9>/run/coresome-web-release.lock
flock -n 9
target=phase2c1-545bdc0
for service in coresome-gateway coresome-commercial; do
  test -s "/opt/$service/releases/$target/web/dist/index.html"
done
test -s "/opt/coresome-gateway/releases/$target/web/workspace-dist/index.html"
for service in coresome-gateway coresome-commercial; do
  root=/opt/$service
  ln -s "releases/$target" "$root/rollback-$$"
  mv -Tf "$root/rollback-$$" "$root/current"
done
curl -fsS http://127.0.0.3:29480/healthz >/dev/null
curl -fsS https://31.97.46.227:8443/ | cmp - /opt/coresome-commercial/current/web/dist/index.html
```

After a rollback verify both resolved links, public offers, sign-in and the gateway on an approved test workspace. Recheck the public admin denial and the unrelated site's health. The run did not exercise a production rollback. Frontend validation does not close independent security review, shared-kernel isolation, hardware sanitization, external SSH, public-scale transfer, payment or unrestricted onboarding gates.
