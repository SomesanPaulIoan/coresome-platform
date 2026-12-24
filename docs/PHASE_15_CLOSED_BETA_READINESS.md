# Phase 15 Closed Beta Readiness

Date: 2026-12-24 UTC

## Decision

**CLOSED BETA BLOCKED BY SPECIFIC PREREQUISITES**

Coresome is operationally healthy and its public website, documentation,
payments, invoicing, support delivery, backups and 20 mining GPUs are working.
External customer GPU access is intentionally disabled:
`platform_state=private-internal-testing`, `public_access=false` and
`public_launch_blocked=true`.

No production invitation campaign exists. No invitation link was generated,
printed, committed or distributed.

## Remaining mandatory prerequisites

1. **Independent security review.** A qualified external reviewer must assess
   the native Docker/rootful daemon, shared host kernel, NVIDIA driver and CDI
   boundary, public SSH broker, browser workspace gateway, file bridge,
   Jupyter origin isolation and tenant network policy. Internal tests, this
   report and `docs/SECURITY_AUDIT_PACKAGE.md` are inputs, not approval.
   This blocks all external customer compute and browser workloads.

2. **Owner residual-risk decision.** After reviewing the actual findings, the
   owner must record an informed decision for the shared-kernel, Docker daemon
   and NVIDIA driver trust boundary and the first cohort's permitted workload
   sensitivity. All 20 GPUs remain `qualified_unsanitized`. Sanitization-
   sensitive or untrusted sequential-reuse workloads must stay prohibited
   until supported per-GPU sanitization is qualified. This blocks the
   commercial Coresome Compute sensitivity tier.

3. **Successful live 20-instance acceptance.** An owner-authenticated
   production session with current password and live TOTP MFA is required to
   exercise the supported commercial allocation path. The current session
   could not authenticate, and no credential or MFA secret was accessed or
   reset. The missing run covers unique GPU allocation, exact CDI isolation,
   public SSH, terminal, File Manager, Jupyter, CUDA/PyTorch, stop/restart
   persistence, billing reconciliation, cross-account isolation and the
   required 30-minute occupancy window. This blocks the launch gate in
   `docs/COMMERCIAL_LAUNCH_GATES.json` and the full-fleet acceptance claim.

4. **Commercial template supply-chain qualification.** All 12 active
   templates are `internal-qualified`; none is marked
   `commercial_supply_chain_qualified`. The intended cohort must have at least
   the approved catalog entries backed by immutable signed registry digests,
   signed SPDX SBOMs, vulnerability-policy results and exact host/GPU/template
   requalification. This blocks commercial GPU Cloud and AI application
   selection even after account authentication exists.

5. **Invitation campaign creation and activation.** The production API
   correctly requires the MFA-authenticated administrator interface. The
   `founding-beta-001` campaign must remain uncreated until prerequisites 1–4
   close. This blocks external onboarding and promotional grants.

6. **Credential rotation and paging ownership.** The previously shared
   Purelymail application passwords still require owner-coordinated
   replacement and protected installation before the old working credentials
   are revoked. Current delivery works and no working credential was revoked.
   Operational email to `paul.somesan02@gmail.com` works, but a configured
   external paging destination and named on-call coverage do not yet exist.
   This does not block normal support email, but it blocks a claim of complete
   production paging and on-call coverage.

The browser site, docs, PostgreSQL, Revolut, SmartBill, Purelymail, public SSH
and legal-policy versions do not need to be rebuilt to close these gates.

## Campaign configuration prepared for owner activation

| Setting | Required value |
| --- | --- |
| Campaign name | `Coresome Early Access` |
| Campaign identifier | `founding-beta-001` in campaign notes/batch metadata |
| Initial invitations | 20 |
| Promotion per successful redemption | USD 10.00 |
| Promotional credit expiry | 30 days after redemption |
| Invitation validity | 30 days after issuance |
| Redemptions per invitation | 1 |
| Maximum campaign redemptions | 20 |
| Maximum promotional face value | USD 200.00 |
| Initial state | Disabled until reviewed and explicitly activated |

The current campaign API generates an immutable internal `camp-<UUID>` and has
no caller-supplied identifier column. `founding-beta-001` must therefore be
recorded in the campaign notes and batch label; it must not be used as a URL,
secret or authorization value.

The system has a database-enforced one-use invitation and one-grant-per-account
constraint. It does not have a separate campaign-level redemption counter or
hard 20-row ceiling. For this controlled campaign, budget safety depends on a
single MFA-confirmed activation decision, issuing exactly one batch of 20
email-bound invitations, issuing no extra batch without a new review, and
disabling the campaign when the cohort is complete. This limitation must be
accepted operationally or closed by a separately reviewed schema change
before using generic links at scale.

## Secure invitation generation procedure

Run this only after the prerequisites above are closed:

1. The owner opens the authenticated Coresome administration interface over
   the private production path and completes the normal MFA challenge.
2. Create `Coresome Early Access` disabled, with $10.00 credit, 30-day
   invitation expiry, 30-day credit expiry, campaign notes containing
   `founding-beta-001`, and a note suitable for the trusted cohort.
3. Review the immutable settings and the empty invitation list before
   activation. Do not enable checkout or public registration as part of this
   step.
4. Prepare the exact list of 20 intended recipients and ensure there are no
   duplicates. Prefer email-bound invitations.
5. Activate the campaign using the explicit confirmation control. The action
   is administrator-audited.
6. Generate one batch of 20 invitations. Codes and `/register#invite=`
   fragment links are shown once; only SHA-256 hashes are stored.
7. Copy each link directly from the authenticated screen into the approved
   private outreach channel. Never put links in Git, ordinary email logs,
   chat transcripts, ticket text, screenshots or reports.
8. Distribute manually and do not use automated bulk messaging. The customer
   must be able to redeem without paying first.
9. Monitor unused, revoked, expired and redeemed counts, the $200 face-value
   budget, grant expiry and the separate paid/promotional ledgers. Revoke an
   unused link immediately when it is misdirected; do not reuse a redeemed
   link.
10. Disable or archive the campaign after the cohort is complete. Existing
    grants and append-only ledger history remain intact.

## Promotional abuse controls verified

- invitation tokens are cryptographically random and stored only as hashes;
- a transaction and `used_at` check make one invitation redeemable once;
- concurrent redemption tests pass;
- duplicate accounts receive at most one promotional grant;
- disabled, archived, expired, revoked and email-mismatched invitations fail
  closed;
- failed guessing is rate-limited and identifiers have sufficient entropy;
- paid and promotional ledgers are separate and append-only;
- promotional credit cannot be withdrawn, transferred, converted or refunded
  as cash;
- promotional consumption is ordered by expiry and usage corrections restore
  paid usage before promotional usage;
- campaign budget and unused/redeemed/revoked counts are visible in private
  administration without exposing raw links.

The only remaining budget-overrun limitation is the absence of the hard
campaign redemption ceiling described above. No production promotional
balance or ledger entry exists today, so no abuse exposure is active.

## Commercial monitoring reuse

Existing administration views already expose the requested indicators; no
second analytics platform was built:

- registered, invited, redeemed, approved and suspended users;
- paying customers, payment orders, failures and webhook status;
- paid and promotional balances and consumption, kept distinct;
- GPU-hours, current rented and mining GPUs, occupancy and capacity
  shortfall;
- provisioning failures, service health, support tickets and incidents.

The operational recipient is verified as
`paul.somesan02@gmail.com`. Telegram is not configured. A controlled alert was
delivered successfully through the Rig 2 monitor. The view can distinguish
promotional consumption from purchased revenue; it does not count promotional
grants as payment revenue.

## Support readiness

All five sender identities remain configured:
`support@coresome.eu`, `billing@coresome.eu`, `contact@coresome.eu`,
`alerts@coresome.eu` and `noreply@coresome.eu`.

Live validation completed for the public contact path: one synthetic enquiry
was accepted, one acknowledgement was sent, the inbound message synchronized
to the contact mailbox, and no automatic reply loop occurred. Provider probes
also authenticated billing, contact, noreply and support; the alerts identity
delivered the controlled operational test.

The authenticated customer ticket, administrator reply and live thread
continuity were not executed because the owner-authenticated session was
unavailable. Their automated coverage passed. The private first-cohort
operating guide is
[`CLOSED_BETA_SUPPORT_PLAYBOOK.md`](CLOSED_BETA_SUPPORT_PLAYBOOK.md).

## Credential and secret status

| Credential area | Status |
| --- | --- |
| Revolut production API and webhook | Active; provider authenticated; one matching 13-event webhook |
| SmartBill CORE | Active; provider authenticated; `CORE-0001` paid status reconciled |
| Purelymail | Five identities installed; current delivery works |
| Previously shared Purelymail passwords | Not rotated; replacement and protected cutover remain open |
| PostgreSQL | Private service DSNs; healthy; no secret found in bundle or journal scan |
| Agent authentication | mTLS agents online; keys and certificates outside Git |
| SSH gateway | Active; strict host-key verification and pinned public ED25519 host key |
| Backup encryption | Key outside VPS; Rig 4 holds ciphertext only; final restore drill passed |
| Administrator credentials | One approved administrator with MFA; two dormant no-MFA test admins suspended and audited |

No secret values, private keys, database credentials, wallet keys, TOTP seeds,
session tokens or invitation codes are present in the Phase 14 and Phase 15
reports or evidence files.

## Final production health

| Area | Final measured state |
| --- | --- |
| Hosts and agents | 4/4 online; heartbeats current |
| GPUs | 20/20 accounted for; 20 `MINING`; 0 claims |
| Active customer instances | 0 |
| Mining | 20 Pearl containers; 20 units; accepted shares increased on every GPU; 184-share 15-minute delta |
| GPU errors and power | 0 Xid; all 320 W limits preserved |
| Control/commercial/gateway services | Active and healthy |
| PostgreSQL | Accepting connections |
| Monitoring | VPS, public and independent Rig 2 checks successful |
| Protected infrastructure | Container IDs unchanged; `zecelaexamene.ro` and `zecelainfo.ro` HTTP 200 |
| Public application | `https://coresome.eu` HTTP 200; public access remains disabled |
| Final encrypted backup | `control-plane-20261224T133000Z.tar.gz.gpg`; restore and Rig 4 replica verified |
| Public unrestricted/hostile multi-tenancy | Not approved and remains disabled |

## Owner checklist

- [ ] Appoint and complete the independent security review; record findings
      and closure evidence.
- [ ] Record the informed owner risk decision for the Docker/NVIDIA trust
      boundary and confirm the prohibition on sanitization-sensitive workloads.
- [ ] Authenticate to production personally with live MFA, without placing the
      password or TOTP secret in chat or a report.
- [ ] Run the approved 20-instance live acceptance within the $4.00 budget,
      using the exact per-host package allocation in Phase 14, then terminate
      all workloads and verify 20/20 mining restoration.
- [ ] Publish, sign, scan and requalify at least the commercial templates
      selected for the cohort.
- [ ] Coordinate replacement Purelymail credentials and verify the protected
      cutover before revoking the old working credentials.
- [ ] Configure an external paging destination and name the on-call owner.
- [ ] Create and review the disabled `Coresome Early Access` campaign; issue
      one batch of 20 email-bound invitations only after the launch gates are
      recorded as closed.
- [ ] Manually distribute links through the approved private channel and never
      publish or commit them.
- [ ] Take and verify a final encrypted backup after the last production
      change, and retain this blocked classification until every item above is
      evidenced.

The launch remains **blocked by the concrete prerequisites above**. None of
the unexecuted live tests or pending external approvals is represented as
passed.
