# Phase 28.5 application branding and instance lifecycle

The dashboard uses the product accepted at deployment. An Image Studio rental and a standalone ComfyUI rental can both start with FLUX.2 Klein. Their saved qualification and model configuration distinguish them. Creator Studio uses the saved editor, portability or Studio capability. An earlier video format also requires a matching host, model, GPU type and count, signature requirements, runtime image and pinned cache revisions. These checks supply display text only. The gateway uses the capabilities returned by the running application.

Instance details, the overview, the instances list and its launch controls, confirmation pages, tab titles, stop controls, newly rendered deployment emails and metered usage now show the product. Technical IDs remain available. No account, project, message history or billing record needs rewriting.

## Lifecycle

Status changes clear transient confirmations and invalidate outstanding workspace launches. The browser waits for the full access projection to enable tools. An eligible stopped rental can still use File Manager. The launch card, progress indicator and actions use the current lifecycle state. A late Ready update cannot reverse a deletion. A synchronous action lock covers repeat submissions before React redraws the controls.

Live runtime uses the current Ready interval. Offline history shows recorded compute seconds, excluding storage intervals. The cost display uses the existing estimates and accepted quote. Stopped terms vary by rental. A missing measurement remains unavailable until confirmed.

## Reproduction and verification

The [previous release](evidence/phase28-5/before-image-terminating-light.png) reproduced the Ready notice, starting label and enabled Terminate button during removal. The [updated page](evidence/phase28-5/after-image-terminating-light.png) shows removal, recorded compute duration and disabled tools.

| Ready workspace | Previous | Updated |
| --- | --- | --- |
| Image Studio | [Before](evidence/phase28-5/before-image-ready-dark.png) | [After](evidence/phase28-5/after-image-ready-dark.png) |
| Creator Studio | [Before](evidence/phase28-5/before-video-ready-light.png) | [After](evidence/phase28-5/after-video-ready-light.png) |
| Standalone ComfyUI | [Before](evidence/phase28-5/before-standalone-ready-dark.png) | [After](evidence/phase28-5/after-standalone-ready-dark.png) |

These are browser captures of the prior production bundle and the verified build from `8c6671ad58bc04e3f97a491aaf6bf4aa1d679a3b`. Both ran with the same isolated deployment scenarios. The commercial fixture created rentals through the deployment API with fake infrastructure. No production GPU was rented for testing. The header tests ran the installed and patched gateway assets on loopback with isolated editor stores. No customer session or screenshot was used.

- The [read-only comparison](evidence/phase28-5/projections.json) projected 104 saved production deployments. All 23 Image Studio, 60 Creator Studio and 21 standalone ComfyUI records retained their identifiers, model snapshots, prices, cost estimates, storage, hardware, lifecycle state and tool access.
- [Chrome](evidence/phase28-5/after.json), [Firefox](evidence/phase28-5/firefox.json) and [WebKit](evidence/phase28-5/webkit.json) each passed 119 state checks across both themes. They covered requesting, provisioning, Ready, stop, stopped, start, restart, interruption, failure, removal and deletion. They also exercised repeated termination clicks, delayed Ready events, old stream snapshots, stop confirmations, launch availability, usage history and review pages. Each double-click issued one termination request.
- [Workspace checks](evidence/phase28-5/after-headers.txt) verified all three titles and headers in both themes. The [listing regression](evidence/phase28-5/listing-final.json) exercised all five Image Studio packages. [Export regression](evidence/phase28-5/exports-verified.json) covered 18 downloads, current-canvas identity, signed recovery and cross-owner rejection with CPU Resolve and recorded masters.
- The [test suite](evidence/phase28-5/tests.txt) passed 114 tests. TypeScript, the commercial build, 41 documentation articles and 62 example blocks passed validation. A clean archive rebuild matched the tested distribution byte for byte.

## Release procedure

The [staging script](../scripts/phase28_5/stage.sh) applies just the branding changes to the previously installed application shell, checking its SHA-256 before and after. This preserves independent gateway edits on main outside this release. The [installer](../scripts/phase28_5/release.py) retains prior frontend assets and overlays two commercial modules and two gateway scripts. It checks the release pointers, restored backup and replica, service health, protected state, configuration and public bundle. Deployment and rollback require an idle commercial workload and gateway. Rollback uses the same installer with the rollback action and the full release revision from the protected staging directory. It restores the prior release pointers and restarts only the Coresome commercial service and gateway.

The [initial preflight](evidence/phase28-5/check.json) found one live four-GPU workspace. No service was switched during that check.

## Production outcome

After the existing rental ended, the release check confirmed an idle gateway, zero reservations and 20 mining GPUs. Both services switched to `identity285-8c6671ad58bc` at 23:31 UTC on 30 December 2026. The [release receipt](evidence/phase28-5/deployment.json) records successful checks of the public bundle, all nine services, protected state and unchanged configuration. An anonymous request to the instances API returned HTTP 401. No scheduler, agent or customer instance was restarted. No migration ran.

A second [read-only comparison](evidence/phase28-5/production-projections.json) from the installed commercial release confirmed the same 104 results. [Before](evidence/phase28-5/before-fleet.json) and [after](evidence/phase28-5/after-fleet.json) measurements showed [20 unchanged mining containers and power limits](evidence/phase28-5/continuity.json), positive hashrates and accepted shares. All 16 unrelated miners also retained their identities from the earlier occupied observation. Eight boards reported thermal protection before and after the switch. Peak observed GPU temperature was 77 °C. These existing protections were left in place. The closing check found zero active instances, GPU claims or orphaned claims.

A [final Chrome replay](evidence/phase28-5/production-browser.json) fetched 30 public static files directly from coresome.eu and checked each against the release bytes. With the API still isolated to test data, all 119 checks passed, including disabled launch access when a Ready application is unavailable. The screenshot archive uses these production files for the updated dashboard views.
