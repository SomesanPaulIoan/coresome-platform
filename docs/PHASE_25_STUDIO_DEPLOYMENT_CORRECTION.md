# Creator Studio hardware selection on /apps/video

Production release `studio-hardware-90d576061f16` went live on 28 December 2026. The customer flow is **choose hardware → Launch Creator Studio → confirm the quoted package and rate**. Model selection happens in the project.

## What customers see

| Tier | Hardware | Starting hourly charge for this selection | Included vCPU | RAM |
|---|---|---:|---:|---:|
| Essential | 1 × RTX 4080 SUPER | $0.20 | 7 | 16 GiB |
| Essential | 1 × RTX 5080 | $0.27 | 7 | 16 GiB |
| Essential | 1 × RTX 4090 | $0.35 | 8 | 20 GiB |
| Pro | 5 × RTX 5080 | $1.35 | 35 | 80 GiB |
| Pro | 4 × RTX 4090 | $1.40 | 32 | 80 GiB |

Both tiers include the multitrack editor, Wan 2.2 TI2V 5B, ACE-Step instrumental music, environmental sound synthesis, five-language narration, captions and MP4 export. Each Pro offer adds Wan 2.2 T2V-A14B FP8 and I2V-A14B FP8 on the same rental. The editor loads generation models sequentially. Native durations depend on the specific renderer. Environmental sound uses synthesis. The price shown beside launch follows the selection. The minimum listed price includes occupied packages. Performance labels require comparable measured workloads. The signed quote and scheduler remain authoritative.

[Authenticated production desktop](evidence/phase25-3/studio-1440.png) · [Mobile viewport](evidence/phase25-3/studio-390.png) · [Pro review](evidence/phase25-3/summary-1440-1.png) · [Earlier production cards](evidence/phase25-3/studio-before.png)

## Why the report and the founder experience diverged

The installed commercial service, HTTP handlers, capability registry and index matched the installed release manifest and working baseline. The running site had the Phase 25.3 Operations build over the previous Phase 25.2 release. The editor release and bundle both named `studio-25.1`, with exactly five promoted profiles. The version string alone did not identify a stale installation.

The verified account supplied by the founder was an approved administrator using the customer application. It had general deployment access. The production editor gate covered exactly two approved campaign customers and excluded this account. The personalized catalog omitted the two compact profiles without that entitlement. The UI also treated standalone model entries as tier packages and grouped by model ID. That allowed the same hardware to appear twice and admitted a six-card legacy configuration. A signed-in, unentitled test account reproduced one Essential and four Pro entries against production. The old acceptance script tested selected entries for presence without asserting the complete set or its cardinality. A browser cache issue was unnecessary to reproduce this behavior.

## Correction and evidence

- The catalog uses a Studio-only view of the existing public and authenticated model APIs. It requires the five released profiles, exact inventory, signed image identities, driver policy, SBOM, cache revisions and pricing. A separate live decision controls availability. A hardware hold can still be displayed without admitting the device. Existing standalone routes and rentals retain their behavior.
- Public and unapproved callers can compare hardware. Only a scoped editor grant enables a launch. The corrected owner membership was restricted to the exact approved, verified identity supplied by the owner. The two campaign grants, other roles, payments, MFA, transfer and inference policies are unchanged. The production script uses an out-of-band account fingerprint. No personal identifiers or credentials are kept in this report.
- The selected offer, rates, package and renderer set are bound to the displayed choice. A changed option requires re-selection. Review checks the exact GPU, count, offer and configuration against the signed quote. Studio submissions require the full bundle at admission. A stale grant or missing pin cannot silently downgrade the request to a standalone rental.
- [Release and restoration checks](evidence/phase25-3/studio-activate.json) include a verified encrypted backup, restoration and replica. During the first attempt four socket-activated proxy units idled between checks. Health verification rolled back the web release and the membership change. A public monitor probe encountered connection refusal during the restart and subsequently passed. The release now exercises the HTTPS monitor before verifying every service. The second release preserved the protected application and financial snapshot.
- [Production browser checks](evidence/phase25-3/studio-browser.json) signed in through the normal customer flow using two designated test identities in a bounded Studio verification window. Chrome checked the exact ordered set, rates, models, summary and enabled final confirmation for all five options at 1440 and 390 CSS pixels. Ten signed quotes matched, zero orders were submitted, and the customer instance lists were unchanged. The test allowed name reservations and blocked instance POSTs. [After removal](evidence/phase25-3/after-restricted.json), the same two identities could compare hardware and could no longer launch. [Restricted view](evidence/phase25-3/restricted-studio-1440.png).
- The [read-only account verification](evidence/phase25-3/owner-actual.json) ran after the verification window against production PostgreSQL, the live fleet and the deployed policy. It verified the founder's actual role, membership and five complete packages without opening an account session. The screenshots are from designated authenticated customers. Direct visual evidence from the founder’s own MFA-authenticated browser remains outstanding. The shortest check is to reload [Video Generation](https://coresome.eu/apps/video), verify three Essential and two Pro rows, and capture only the cards. No rental or disclosure of credentials is needed.
- The [test record](evidence/phase25-3/regression.txt) covers the full regression run, web and workspace builds and documentation validation. Additional candidate layout checks at 360, 390, 768, 1024, 1280 and 1440 CSS pixels found no horizontal overflow. These are viewport checks. Physical-device testing, independent security review and the other external acceptance conditions in the [closure report](PHASE_25_FINAL_CLOSURE_REPORT.md) remain separate.
