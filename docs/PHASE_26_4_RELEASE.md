# Phase 26.4 · One-click Early Access onboarding

30 December 2026 · [Early Access administration](https://coresome.eu/admin?tab=early-access)

## Production status

The release `onboarding-9d4b38e2529b` replaces the manual review, approval and
invitation steps with **Approve & send invitation**. Verified applications
appear first. The pinned owner still receives a notification after verification
and can reply directly to the applicant. Personal replies do not grant access.

**New invitations are blocked until the owner sets a budget.**
[Campaign settings](https://coresome.eu/admin?tab=promotions&settings=founding-beta-001)
opens the MFA-protected form. **Face-value limit (USD)** is a lifetime ceiling.
At release the campaign had $30 in historical grants, two open $10 invitations
and no pending activations. These account for $50 before any new invitations.
No budget was chosen, no real request was approved and no production credit
was issued during testing or rollout.

## Approval, delivery and activation

- The service checks ownership, fresh MFA, application revision, verification,
  existing accounts, live invitations and funded capacity. The request lock,
  campaign lock, email-bound invitation, reservation, audit records and outbox
  entry share the transaction. Repeating approval returns the prior decision.
- Outbound server acceptance is shown as sent. Inbox delivery is unconfirmed.
  Failed delivery retains the reservation. Retry uses the same signed link
  and expiry. Preview omits tokens. Copy is restricted to the authenticated
  owner and audited. See the [operator guide](INVITATIONS_AND_PROMOTIONS.md).
- Application verification links last 24 hours. Successful resend replaces
  the link and restarts the validity period. A queue outage rolls back the
  replacement. Throttling and a common response protect request privacy.
- The seven-day invitation opens registration with the verified email locked.
  Account verification and one $10 noncash grant commit together. The credit
  confirmation appears only after posting. A matching password-authenticated
  session continues to the workspace. A different browser requires sign-in.
  Existing paid balances and previously issued batches keep their terms.

## Qualification

The backend suite passed 805 tests across four isolated groups with no skips,
including 18 PostgreSQL cases. Two concurrent approvals created one invitation.
Four concurrent activation attempts produced one grant, one ledger entry and
1,000,000,000 units. Tests covered revoked and expired links, duplicate use,
administrators, existing customers, finite budgets, withdrawal, deletion,
verification rotation, transport failures and unchanged paid balances.

The browser workflow used disposable local accounts, a real commercial
service and capture-only email. It covered a minimal application, verification,
owner notification, one-click approval, the rendered invitation, registration,
activation, automatic workspace entry, billing and the final redeemed status.
The isolated campaign used a $100 ceiling. The recording uses a signed-in
owner session and omits bearer links. No QA email was sent externally.

A second application exercised fresh MFA, automatic replay after the challenge,
a simulated mail failure, copy, retry and revocation. Search, account navigation,
notes, preview, status filtering, campaign settings, exhausted and unset limits,
optional project text, mobile resend and confirmed deletion passed. The two
test invitations left exactly one grant and no deployments. Admin checks at
320, 390, 768 and 1440 pixels passed in both themes. Four automated accessibility
scans of the Early Access panel reported zero violations.

Both web builds, timestamp tests, 15 legal documents in two languages, 41
documentation articles and 62 example blocks passed. Browser regressions covered
invited customers, promotion controls, documentation, legal operations and
branding. Brand checks also passed on production at 11 widths across four
routes in both themes.

## Deployment and recovery

The locked release operator checked the previous build, an encrypted replicated
backup with a successful restore drill, idle workloads, owner configuration,
nine services and protected customer and financial snapshots. It replaced six
commercial modules and the commercial web bundle. Only the commercial service
restarted. No migrations, fleet changes or unrelated site operations were needed.

Production returned 401 to anonymous application searches and mutations.
A resend without Origin returned 403. An empty invitation returned no customer
details. All four responses used `no-store`. The installed Python files and
index matched the release bundle. Seven onboarding assets matched over HTTPS.
The two protected sites responded normally. Request counts, reservations,
grants and owner notification settings matched their preflight values.

Live Chrome checks passed 16 homepage layouts, three videos, 80 other layouts,
11 product paths, two package examples, six share pages and six product
accessibility scans. Four rigs had 4, 5, 6 and 5 healthy miners. All 20 GPU
UUID, Docker container ID and power limit combinations matched before and
after rollout. The [release evidence](evidence/phase26-4/) contains aggregate
measurements and no customer identifiers.

Retain the previous release for recovery. If a rollback is needed after a
verification resend, preserve the current link-generation checks. Restoring
older verification code alone could make a superseded link valid again.
Pause approvals or redemptions through the audited controls for an incident.
Never restore a database snapshot over newer customer or ledger records.

## Homepage follow-up, 30 December 2026

The shared header now says **Request early access** and links to
`/early-access`. The static release `refinement-web-638323b503e9` retained
`onboarding-9d4b38e2529b` for rollback. All 21 publication checks passed
with nine healthy services, no restarts and no change to protected sites
or financial records.

The public link opened the form in Chrome, Firefox and WebKit at desktop
and mobile widths. No application was submitted. The live refinement suite
passed for 12 paths, two GPU packages and six gallery pages. Local runs
can see different storage values between catalog requests, and a plain
Vite preview lacks the server-rendered gallery metadata.

## Homepage navigation, 30 December 2026

All six primary navigation links on the [homepage](https://coresome.eu/)
now scroll to sections in the current document. The mobile menu closes
after selection. Guides and support are under [Docs](https://coresome.eu/#docs).
Account actions still open their dedicated forms. Other pages retain their
existing navigation.

Static release `refinement-web-74f6593cc296` used `cpu-982d8d838a94` as its
baseline and rollback target. The rollout waited for zero active instances
and GPU claims. All 21 publication checks passed with nine healthy services,
no restarts and unchanged protected sites, financial state and public gallery.

The live Chrome suite passed 16 layouts and three playback checks. Chrome,
Firefox and WebKit kept the homepage mounted while following anchors and
navigating browser history at 1440 and 390 px. WebKit can shift the initial
scroll position as fonts and prices load. All six directly opened sections
had visible content below the sticky header after loading at both widths.

## Theme synchronization, 30 December 2026

With two Coresome tabs open in Chrome, a theme change could immediately
reverse across the site. The receiving tab read the previous preference
while the two storage keys were being updated and wrote it back. In
Chrome, Firefox and WebKit, a second failure occurred when an existing
preference could be read but new writes failed. The page changed once,
then the icon and subsequent clicks continued using the stale value.

The [theme handler](../web/src/theme.ts) now renders incoming changes
without writing them back. It saves the primary preference before the
legacy value. The switch follows the theme displayed in the document.
A late session response respects a newer selection from either tab.
Guest preferences survive reload when storage is writable.

The [regression suite](../web/e2e/phase20-theme.mjs) covers both failure
modes, keyboard input, reload, navigation and delayed session responses.
Account writes were tested with local fixtures. An isolated build passed
TypeScript checks and the homepage suite across 16 layouts and three
videos. Chrome and Firefox also ran six switches with a mix of old and
new tabs. The existing homepage artwork and colors were preserved.

Static release `refinement-web-8c01dd56fea3` retained
`refinement-web-0b8cbd54f865` for rollback. The 124 baseline files matched
the live release before activation. All 21 publication checks passed with
nine healthy services, zero active instances or GPU claims, no service
restarts and unchanged protected sites, finances and public gallery.

On production, Chrome, Firefox and WebKit each passed at 1440 and 390 px.
Five switches per run synchronized the homepage, Pricing and Docs tabs.
Checks covered menu and page colors, accessible labels, favicon, browser
color scheme and reload. The keyboard and two-tab guest tests also passed
on the live site. The same two-tab test timed out on the prior build.
