# Phase 15 Closed Beta Readiness

Date: 2026-12-25 UTC

## Decision

**CLOSED BETA BLOCKED BY SPECIFIC PREREQUISITES**

The internal operational acceptance is complete. All 20 GPUs ran concurrently
for 1,834.2 seconds, the full lifecycle and file-persistence suite passed, live
financial reconciliation is exact, the fleet is restored, and the final backup
passed restore and replica checks. Every active commercial template is
production-qualified with signed digests and SBOM evidence.

External customer access remains restricted until the independent security
review and the owner's residual-risk decision are recorded:

- `platform_state=private-internal-testing`;
- `public_access=false`;
- `public_launch_blocked=true`;
- campaign `founding-beta-001` is `DISABLED` with zero issued invitations.

The invitation program does not authorize unrestricted hostile multi-tenancy.
It remains a proposal for a small, trusted, manually distributed first cohort
after the prerequisites below are closed.

## Concrete remaining prerequisites

| Prerequisite | Status | Exact affected functionality |
| --- | --- | --- |
| Independent security review | **Not completed.** Review the shared-kernel, rootful Docker daemon, NVIDIA driver/CDI, public SSH, workspace gateway, File Manager, Jupyter origin, tenant egress and single-VPS boundaries. | External customer compute and browser tools |
| Explicit owner residual-risk acceptance | **Not recorded.** The owner must accept the shared kernel/Docker/NVIDIA TCB and define permitted sensitivity for the first cohort. | Activation of customer compute access |
| Purelymail app-password rotation | **Owner action pending.** Existing credentials deliver mail, but replacement passwords have not been supplied through the protected installers. No working credential was revoked. | Final credential-hygiene gate; support and alerts remain operational |
| Independent paging | **Not configured.** Paul Somesan is the named primary on-call owner and email alerts deliver to `paul.somesan02@gmail.com`; there is no independent pager or rotation. | Continuous off-email paging coverage |
| GPU sanitization-sensitive workloads | **Not qualified.** All 20 GPUs remain `qualified_unsanitized`. | Workloads requiring verified VRAM erasure or hostile sequential reuse |

There is no remaining budget blocker. The owner authorized and applied a
`$10.00` paid-ledger adjustment; the final paid balance is `$9.86126044` after
all Phase 14 acceptance consumption and unrelated existing usage. No payment,
invoice, refund or revenue record was created by that adjustment.

## What is operationally accepted

- **Full fleet:** four hosts, 20 commercially qualified GPUs, 20 independent
  Pearl miners, 320 W limits, zero Xid, zero claims and zero active instances.
- **Concurrent production path:** 20 independent single-GPU instances in the
  required 4/5/6/5 split reached `READY` with 20 unique UUIDs and remained
  concurrently operational for 1,834.2 seconds at the exact `$5.50/hour` rate.
- **GPU isolation:** all 20 containers exposed only their assigned NVIDIA CDI
  UUID and passed CUDA/PyTorch execution.
- **SSH:** the barrier-synchronized eight-session burst passed 8/8 with one
  attempt per session; all 20 instances passed strict public SSH host-key and
  exact-GPU verification.
- **Customer tools:** File Manager upload/download/ZIP, SCP, SFTP, browser
  terminal and JupyterLab CUDA kernel passed. A temporary second account received
  not-found/denied responses for the owner's instance, invoice, files and
  billing records.
- **Lifecycle:** Stop/Start and Restart preserved files, released exactly the
  selected compute claim, kept unrelated containers and miners unchanged, and
  resumed the exact GPU rate. Start safely reallocated to a free GPU on the same
  physical host when the scheduler selected one.
- **Termination:** stopping or terminating one of two Rig 2 tenants did not
  interrupt the peer. The released GPU returned to Pearl mining and the
  terminated File Manager route returned `401`.
- **Billing:** 42 full-run snapshots, 23 meters and 7,082 ledger entries
  reconciled exactly; 20 lifecycle snapshots also reconciled exactly. There is
  no open usage, duplicate charge, negative acceptance balance or changed
  completed payment/invoice record.
- **Recovery:** the 10-minute final observation recorded positive accepted-share
  increases on all 20 GPUs, 320 W limits, zero Xid and preserved IDs for all 12
  never-allocated GPUs. Eight touched GPUs received fresh mining containers.
- **Backup:** the final encrypted archive passed all three PostgreSQL restore
  drills, restored controller health and Rig 4 ciphertext verification.
- **Templates:** 12/12 active templates and 55/55 active production rules are
  commercially supply-chain qualified, signed, SBOM-attested and digest-matched.

Detailed evidence is in
[`PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md`](PHASE_14_FINAL_PRODUCTION_ACCEPTANCE.md)
and [`docs/evidence/phase14/`](evidence/phase14/).

## Residual trust boundaries

The runtime remains native Docker on host-operated Linux:

1. **Shared host kernel:** a kernel or host compromise can cross container
   boundaries. Capability dropping, seccomp, AppArmor, read-only roots and
   private namespaces reduce reachable surface but do not replace a VM boundary.
2. **Rootful Docker daemon:** the daemon is a privileged host component.
   Customer containers receive neither its socket nor host-management paths,
   but a daemon or runtime compromise affects the physical host.
3. **NVIDIA driver and CDI:** exact single-UUID CDI exposure is live-proven, but
   the kernel driver and GPU firmware remain in the shared TCB. NUMA, PCIe and
   IOMMU topology are recorded as scheduling and security context.
4. **Unsanitized GPU handoff:** container termination does not prove secure VRAM
   erasure. All 20 GPUs remain `qualified_unsanitized`. No reset or sanitization
   experiment was repeated in Phase 14.
5. **Single VPS and monitor:** PostgreSQL/controller share one VPS failure domain.
   Rig 2 provides an independent email monitor, but a complete Rig 2 outage has
   no independent off-email paging path.

The review inputs are in [`SECURITY_AUDIT_PACKAGE.md`](SECURITY_AUDIT_PACKAGE.md),
[`THREAT_MODEL.md`](THREAT_MODEL.md),
[`TENANT_ISOLATION_MATRIX.md`](TENANT_ISOLATION_MATRIX.md),
[`SECURITY_ARCHITECTURE.md`](SECURITY_ARCHITECTURE.md) and
[`security-validation.json`](evidence/phase14/security-validation.json).
Internal testing is not an independent certification.

## External review and owner decision record

Before customer activation, record a review statement covering:

- reviewer identity and scope;
- findings and remediation status for the shared kernel, rootful Docker daemon,
  NVIDIA driver/CDI, public SSH, gateway, File Manager, Jupyter and egress rules;
- acceptance or rejection of the native-Docker TCB for the first cohort;
- the maximum workload sensitivity and customer types permitted in the cohort;
- the prohibition on workloads requiring hardware-verified GPU erasure;
- whether email alerting is sufficient during the controlled cohort or an
  independent pager is required.

The review must not rely on the automated tests or this handover as an approval.

## Invitation campaign configuration

The production `founding-beta-001` campaign exists in the authenticated
administration system with disabled state:

| Field | Value |
| --- | --- |
| Name | Coresome Early Access |
| Identifier | `founding-beta-001` |
| State | `DISABLED` |
| Invitations issued | 0 |
| Successful redemptions / grants | 0 / 0 |
| Credit per redemption | USD 10.00 |
| Invitation validity | 30 days |
| Credit expiry | 30 days after redemption |
| Maximum invitations | 20 |
| Maximum redemptions | 20 |
| Maximum campaign face value | USD 200.00 |

The `$200.00` maximum is a cumulative cap, not a balance assigned to any
account. Credit is granted only after successful redemption of a valid unique
invitation.

### Database-enforced limits

PostgreSQL migration
`023_phase14_promotion_campaign_limits.sql` enforces in the issue/redemption
transaction:

- at most 20 unique invitations in this campaign;
- at most 20 successful redemptions;
- at most USD 10.00 per redemption;
- at most USD 200.00 cumulative face value.

Row locks cover concurrent creation, redemption and policy changes. Triggers
keep grant terms and issuance rows immutable and preserve audit rows. Isolated
PostgreSQL tests passed, including simultaneous redemption and budget-boundary
races. A disabled campaign rejects invitation issuance through the authenticated
administration path.

### Secure owner procedure to issue the 20 invitations

Do not perform these steps until the independent review and residual-risk
decision are recorded.

1. Record the activation decision, permitted cohort sensitivity and the exact
   recipient list mapping without storing passwords, MFA data or invitation
   tokens in chat, Git, reports or screenshots.
2. Open the authenticated production administration interface over the approved
   private path and complete MFA.
3. Review `founding-beta-001`: exact name, $10.00 grant, 30-day invitation and
   credit validity, 20 invitation/redemption ceilings and $200.00 maximum face
   value. Do not edit immutable financial terms.
4. Activate the campaign with the explicit confirmation control.
5. Generate **one** batch of exactly 20 invitations. Supply a named email for each
   invitation when the owner is ready to distribute them. Partial preparation
   does not require all 20 addresses to be known in advance.
6. Copy each one-time link directly from the authenticated administration screen
   and send it manually through an owner-selected private channel. The server
   stores only a cryptographic hash. Never publish a link, screenshot it or commit
   it to Git.
7. Confirm the administration screen reports at most 20 issued, at most 20
   redeemed and never more than $200.00 granted. Do not issue a second batch.
8. Disable the campaign when the first cohort is complete. A new batch requires a
   new recorded owner decision.

The redemption flow uses the normal invitation route, requires registration or
sign-in and email verification, and grants USD 10.00 only after successful
single-use redemption. It never requires a payment merely to redeem a valid
grant. Promotional balance and expiry are shown separately from purchased credits.

## Promotional abuse prevention

- Invitation tokens are cryptographically random and stored as hashes.
- A single invitation cannot redeem twice and an account cannot receive a second
  grant under concurrent requests.
- Expired, revoked, disabled, already-used and email-mismatched invitations fail
  closed.
- Database row locks and unique constraints enforce the 20-invitation,
  20-redemption and $200.00 face-value ceilings.
- Rate limiting and evidence-based verification tools already present in the
  application provide proportionate guessing and duplicate-account protection,
  without adding invasive tracking or unnecessary personal-data collection.
- Promotional credits are non-withdrawable, non-transferable, non-refundable as
  cash and never become paid credits. The paid and promotional ledgers remain
  append-only and separate.
- Promotional consumption follows the existing earliest-expiry order and
  expiration rules. Paid revenue and promotional consumption stay distinct in
  administration reporting.

No promotional grant or invitation was created during acceptance, so no live
promotional abuse experiment used real customer data.

## Purelymail rotation procedure

Current mail delivery to all five identities is working. Replacement credentials
must be supplied through the protected installer, never chat or command
arguments. Rotate verify-before-revoke:

1. Create five distinct replacement app passwords in Purelymail for
   `billing@coresome.eu`, `noreply@coresome.eu`, `support@coresome.eu`,
   `contact@coresome.eu` and `alerts@coresome.eu`.
2. On the commercial VPS run:

   ```bash
   sudo /opt/coresome-commercial/current/scripts/phase5/install_purelymail_credentials.py --scope commercial
   ```

   Enter the four commercial passwords with echo disabled when prompted.
3. On Rig 2 run the separate alerting installer:

   ```bash
   sudo /home/paul-ioan-somesan-rig-ai-2/coresome-platform/scripts/phase5/install_purelymail_credentials.py --scope alerting
   ```

   Enter only the new `alerts@coresome.eu` password there. Do not copy it to the
   VPS.
4. Verify one controlled message per identity, Support/Contact inbound sync and
   one alert to `paul.somesan02@gmail.com`. Check SPF, DKIM and aligned DMARC.
5. Only after all replacements pass, revoke the old app passwords in Purelymail
   one at a time and repeat delivery checks.
6. If a replacement fails, retain the working credential until the installer and
   delivery check succeed. Never rotate educational credentials belonging to
   `zecelainfo.ro` or `zecelaexamene.ro`.

The `alerts@` identity stays on Rig 2 only. No replacement was supplied during
this acceptance, so rotation remains open and no working credential was revoked.

## On-call ownership and email delivery

`config/operations-ownership.json` records:

- primary on-call owner: **Paul Somesan**;
- fixed recipient: `paul.somesan02@gmail.com`;
- notification channel: email only;
- Telegram: disabled;
- independent pager: not configured;
- coverage: single named owner, no rotation.

The final independent-monitor run passed all six endpoint checks with zero active
incidents, zero pending messages and zero failed deliveries. An actual delivery
to the owner's email address completed at `2026-12-25T14:08:04Z`.

Rig 2 uses persistent public resolvers `8.8.8.8`, `8.8.4.4` and
`208.67.222.222` on `eno1` with DHCP DNS disabled. This corrected intermittent
provider DNS failures that had briefly disrupted monitoring and one browser
lifecycle request. Tailscale remained online throughout the change. Evidence:
[`operational-dns.json`](evidence/phase14/operational-dns.json).

## Support readiness

[`CLOSED_BETA_SUPPORT_PLAYBOOK.md`](CLOSED_BETA_SUPPORT_PLAYBOOK.md) is the
private first-cohort guide. The controlled support round trip passed customer
creation, administrative reply, thread continuity, email queueing, resolution
and a no-loop check. The public contact form and inbound email integration remain
available through the configured Purelymail identities.

Support must never request passwords, MFA codes, recovery codes, private SSH
keys or live invitation tokens. Support must not copy customer files, terminal
content, Jupyter traffic or workspace data into tickets. A response may ask the
owner to stop only the affected instance while preserving uncertain GPU fences.

## Closed-beta owner checklist

- [x] Complete internal 20-GPU concurrent acceptance for more than 30 minutes.
- [x] Complete lifecycle, files, SSH, isolation, billing reconciliation and fleet
      restoration tests.
- [x] Confirm all 12 active templates are commercially qualified.
- [x] Verify PostgreSQL-enforced invitation and promotional campaign ceilings.
- [x] Configure Paul Somesan as primary on-call owner through email.
- [x] Verify actual operational email delivery.
- [ ] Receive and record the independent security review.
- [ ] Record explicit residual-risk acceptance for the native-Docker TCB and the
      permitted sensitivity of the initial cohort.
- [ ] Supply and install replacement Purelymail app passwords; verify, then revoke
      the old passwords.
- [ ] Decide whether the single email on-call model is sufficient or add an
      independent pager and secondary coverage.
- [ ] Only after the security gates close, activate `founding-beta-001`, issue one
      batch of 20 email-bound invitations, distribute links manually and monitor
      issuance, redemption, usage, billing, failed provisioning and support.
- [ ] Keep sanitization-sensitive workloads and unrestricted hostile multi-tenancy
      disabled.

The next step is the external review and owner risk decision. No additional
development phase or infrastructure purchase is required before that decision.
