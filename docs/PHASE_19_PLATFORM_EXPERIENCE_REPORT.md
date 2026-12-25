# Phase 19 · Platform experience

## Customer changes

| Route or component | Change |
| --- | --- |
| Applications | Links to the model catalog. Configure opens the lowest-priced currently available configuration for that application, with the matched hardware and count selected. |
| Model catalog | Live availability filters, ready configurations first, tested hardware alternatives, readable parallelism labels, explicit CPU/RAM/SSD minimums, current rates and a direct path to the exact deployment configuration. The smallest suitable available GPU count is the default recommendation. |
| Deploy | Preserves Hardware, Environment and Review. Catalog links carry the exact offer and model configuration, and the wizard selects the environment only after checking current availability. The signed quote and scheduler still govern resources, pricing and submission. |
| Dashboard and instances | SSE reconnect and navigation cleanup remain in effect. Fallback polling adapts when a pending or provisioning instance arrives after the stream has already failed. Requests superseded by navigation or refresh are canceled. |
| Documentation, billing guidance and legal | Guides distinguish current zero ongoing stopped charges from older quote terms and give measured steps for FLUX, Wan and vLLM. Route-level chunks load docs, account, admin and legal code on demand. The legal package and routes preserve their published versions. |

The compatibility endpoint now evaluates one scheduler snapshot and one model. Catalog pricing comes from the same authoritative policy as before. Commercial deployment uses an immutable release, retains the previous hashed frontend assets for already open tabs, and rolls back if post-start checks fail.

Catalog, quote and deployment now agree when an exact recorded qualification supersedes older pending metadata. An explicitly disabled model still fails closed, and an exact model quote is withheld when the host cache is missing.

## Validation

- Python backend and isolated PostgreSQL 17 integration suite: **555 passed**.
- TypeScript and both production bundles built. Go module verification, tests and vet passed.
- npm audit reported zero advisories. Trivy repository scan reported zero HIGH/CRITICAL dependency findings and zero detected secrets.
- The documentation validator checked 38 articles, 78 sitemap URLs and executable examples. The legal validator checked 15 document pairs and 30 active language versions.
- The public route matrix ran at 375, 390, 768, 1024, 1440 and 1920 pixels in light and dark themes. It used the archived production frontend and the new build with the same read-only public API snapshot. Public browsing, model filters, overflow, modal entry points and keyboard activation were checked separately from simulated account flows.
- The local authenticated fixtures exercised exact model-to-wizard handoff, automatic naming, signed quote submission, SSE reconnect and fallback, invitation redemption, registration, verification, login, password controls, mobile billing and legal browsing. No production customer session, real payment or invoice was used for browser testing.

The initial commercial JavaScript entry fell from **1,476,597 to 293,433 bytes**, an **80.13%** reduction. gzip size fell from 434,818 to 85,585 bytes. The docs, legal, workspace and authenticated routes load their own modules on demand. These are entry-module measurements. [Bundle sizes](evidence/phase19/frontend-size.json)

## Scope of the browser and accessibility audit

The public matrix covers home, GPU Cloud, pricing, applications, model catalog, docs, status, registration, login, password recovery, Legal Center, privacy and contact. Screenshots compare the model and application pages at mobile and desktop widths. The design reuses the Coresome components and theme colors and replaces a configuration table with expandable rows. Controls expose accessible names and use native checkboxes, search inputs and disclosure elements. The model's primary action passed a 4.5:1 contrast threshold and opened the exact selection through keyboard activation.

WCAG conformance and full live browser acceptance for authenticated tools, billing, support and administrator actions remain outstanding. The existing public-admin fixture reached the fresh-MFA and navigation checks, then stopped at a retired invitation button. The current invitations and promotions fixture passed the campaign, MFA, issuance and mobile checks in isolation.

## Release and evidence

Release `phase19-catalog-f697892` went live at 23:40 UTC. The pre-release encrypted backup passed restore and second-replica verification. The commercial restart completed with all four agents online, 20 GPUs mining, zero claims and zero active instances. The protected Docker identities and the financial, invitation and legal-state checks matched the pre-release state. Both protected sites returned HTTP 200. [Release verification](evidence/phase19/deployment.json) · [Backup evidence](evidence/phase19/backup.json)

The deployed browser smoke verified 26 public route and viewport combinations. Three public signed quotes matched the current catalog for two and six Qwen3 14B replicas and four RTX 4090s serving the Qwen 72B pipeline. The unavailable FLUX and Wan entries displayed their exact resource minima. The live catalog reported 15 deployable models. [Public browser checks](evidence/phase19/public-browser-production.json) · [Signed quote checks](evidence/phase19/production-quotes.json)

[Phase 19 evidence](evidence/phase19/) · [Phase 18 report](PHASE_18_ADVANCED_AI_MODELS_REPORT.md)
