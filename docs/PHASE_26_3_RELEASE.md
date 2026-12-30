# Phase 26.3 · Founding Beta welcome

30 December 2026 · [Early Access](https://coresome.eu/early-access)

## What is live

The request form asks for full name and email with one optional project field.
The homepage closing section and product links introduce the offer. The
infrastructure hero, GPU Cloud packages, Creator Studio media and pricing
are unchanged. Both themes include the offer terms, privacy policy and
retention details. No marketing subscription is created.

**Owner action required for credit issuance.** At release, the enabled
campaign had no approved lifetime dollar ceiling. New requests, verification,
owner alerts and personal replies work independently of the campaign. New
Early Access approvals and invitations remain unavailable until the owner
sets **Invitations & promotions → Settings → Face-value limit (USD)** with MFA.
Allow for historical grants, pending activations and outstanding invitations.
No budget, owner acknowledgements or pre-existing balances were changed.

A single verified request queues one owner message from the contact mailbox.
The owner can reply to the verified applicant directly. The delivery worker
rechecks the enabled founder inbox against the pinned, approved, verified
owner with MFA. The message includes the name and verified address. It omits
private notes, project details, codes and access links. The review button
opens the admin interface and requires authentication. A request withdrawal
redacts queued correspondence but cannot recall previously delivered mail.

The [operator guide](INVITATIONS_AND_PROMOTIONS.md) describes the two email
verification steps and separate owner decisions. New welcome invitations
reserve promotional capacity until account verification. The existing
promotional ledger posts a single USD 10 grant at activation. The grant
can pay eligible usage and has no cash withdrawal path. Previously issued
and separately generated manual batches retain their existing terms.

## Qualification

- All 800 backend tests passed across four isolated test groups, including
  18 PostgreSQL cases. No tests were skipped. Four concurrent verifications
  of one account produced one grant, one ledger row and 1,000,000,000 units.
  The tests cover duplicate claims, eligibility, pauses, rollback, protected
  budget slots and the paid ledger. In a separate usage test a USD 1 GPU
  charge left USD 9 of the welcome credit with paid balances unchanged.
- The captured browser run used disposable local accounts, an authenticated
  owner session, actual message rendering, a capture-only mail transport
  and a customer login. It covered a name-and-email submission, verification,
  the owner email and Reply-To header, review, approval, invitation issuance,
  registration, activation, billing, withdrawal and deletion. The mobile
  replay covered invalid optional text, correction, submission and deletion.
  The final database checks found zero requests, zero deployments and one
  grant. No live mailbox delivery was attempted for QA.
- Both production builds, the timestamp test, legal bundle and documentation
  checks passed. The browser regressions covered promotions, invited accounts,
  legal operations, brand and documentation. The local homepage passed 28
  layouts across Chrome, Firefox and WebKit. Signed-out production checks
  covered 39 routes, 16 homepage layouts, 80 other layouts, 11 product paths,
  two price examples and six share pages. The 31 automated accessibility
  scans on the public site reported no violations.
- Three Chrome Lighthouse 12.8.2 runs per device and release used the
  production homepage. These medians are lab measurements.

| Viewport | Performance before → after | LCP before → after | CLS before → after | Transfer before → after |
|---|---:|---:|---:|---:|
| Desktop | 100 → 100 | 515 → 498 ms | 0.008 → 0.008 | 330,382 → 329,714 bytes |
| Mobile | 96 → 97 | 2,265 → 2,259 ms | 0 → 0 | 295,753 → 295,094 bytes |

## Release and recovery

The operator verified a fresh encrypted offsite backup, its restore drill and
second replica. The initial release `070254d3e171` installed the commercial
overlay and web bundle. The owner email follow-up `3e5eb3b73ca3` changed
three commercial modules and verified the web files byte for byte.

During the first email rollout the service health check observed idle
socket-activated relay workers between their five-minute idle exit and
next activation. The operator automatically restored the welcome release.
The relay workers had exited successfully before the commercial restart.
All four listening sockets were active on inspection. The retry kept the
first candidate for diagnosis and ran the same health gates. No proxy,
socket, firewall, Docker daemon, GPU or mining settings were changed.

Only the commercial service was restarted by these releases. Both completed
with nine healthy services, two protected sites responding, anonymous admin
rejection, unchanged protected financial and customer checks, zero active
instances, zero GPU claims and no schema migrations. Four rigs reported
4, 5, 6 and 5 healthy miners. Hashes of the sorted GPU UUID, actual Docker
container ID and power limit tuples matched across all observations.

Keep earlier releases available. Once a welcome invitation is issued,
preserve its deferred activation handling. For an incident, pause new
redemptions with owner MFA and reconcile pending grants and queued messages
before reverting. Prefer a forward fix. Avoid running pre-26.3 registration
or mail code against pending welcome activations.

[Acceptance](evidence/phase26-3/acceptance.json) ·
[Homepage measurements](evidence/phase26-3/performance.json) ·
[Initial release](evidence/phase26-3/release.json) ·
[Owner email release](evidence/phase26-3/mail-release.json) ·
[Fleet observations](evidence/phase26-3/fleet.json)
