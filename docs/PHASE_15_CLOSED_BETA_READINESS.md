# Phase 15 Closed Beta Readiness

Date: 2026-12-24 UTC

## Decision

**CLOSED BETA BLOCKED BY SPECIFIC PREREQUISITES**

Coresome is operationally stable and the commercial supply chain and campaign
controls are implemented. The public site, PostgreSQL, Revolut checkout,
SmartBill CORE invoicing, Purelymail delivery, public SSH, support workflow,
encrypted backups and 20 independent mining GPUs are healthy. External customer
compute access remains restricted:

- `platform_state=private-internal-testing`;
- `public_access=false`;
- `public_launch_blocked=true`;
- campaign `founding-beta-001` is `DISABLED` with zero issued invitations.

The owner authenticated interactively with MFA and the supported commercial path
was exercised through 20 concurrently `READY` single-GPU instances. The complete
30-minute occupancy and full-fleet lifecycle acceptance did not finish. This
report does not claim that gate passed and does not claim independent security
certification.

## Concrete remaining prerequisites

| Prerequisite | Status | Exact affected functionality |
| --- | --- | --- |
| Complete the 30-minute 20-instance acceptance | **Blocked by budget.** All 20 became `READY` with unique GPUs at $5.50/hour; the synthetic workload launcher then exhausted its SSH concurrency. The harness is fixed, but current cumulative spend is $0.91685482 and the remaining $4.00 ceiling headroom cannot fund another measured ramp plus 30 minutes and lifecycle checks. | Full commercial occupancy, stop/start/restart persistence and final live billing/security sign-off |
| Independent security review | **Not completed.** An external reviewer must assess rootful Docker, shared host kernel, NVIDIA driver/CDI, public SSH broker, workspace gateway, File Manager, Jupyter origin isolation and tenant egress. | External customer compute and browser tools |
| Explicit owner residual-risk acceptance | **Not recorded.** After review, the owner must accept the shared-kernel/Docker/NVIDIA TCB and state the permitted sensitivity of initial cohort workloads. | Closed-beta customer access |
| GPU sanitization-sensitive workloads | **Not qualified.** All 20 GPUs remain `qualified_unsanitized`; supported reset/sanitization evidence and safe sequential-reuse qualification are absent. | Untrusted sequential-reuse or memory-sanitization-sensitive workloads |
| Purelymail credential rotation | **Owner action pending.** Current credentials deliver mail, but the five previously shared app passwords have not been replaced and old ones have not been revoked. | Final credential-hygiene gate; normal support and alerts continue working |
| Independent paging and named on-call ownership | **Not configured.** Email alert delivery to the owner works; no separate external paging destination or named on-call rotation exists. | Claim of complete production paging/on-call coverage |

These are the concrete blockers. The platform does not require a billing rebuild,
Kubernetes, a new runtime, additional infrastructure or a speculative feature.

## Additional test authorization required

The production test balance is $4.08314518. The $4.00 cumulative test-consumption
ceiling leaves only $3.08314518 above the mandatory $1.00 reserve.

The last measured 20-instance setup ramp cost $0.42016547. A fresh ramp plus a
30-minute $5.50/hour window costs $3.17016547, already $0.08702029 above the
remaining headroom before stop/start, restart and cleanup charges. Measured host
command durations place those lifecycle costs near $0.23.

Therefore the minimum additional authorization is **$0.32**. Raising the Phase 14
ceiling by **$0.40**—from $4.00 to $4.40 cumulative—is the recommended owner
action. After grant, the corrected two-connection SSH harness can run without a
new payment or a balance bypass.

## What is ready

- 12/12 active templates are `production-qualified` and commercially
  supply-chain qualified; 55/55 active rules require signatures and SBOMs with
  zero digest mismatches. The inactive experimental template remains unqualified.
- The commercial application, PostgreSQL migrations, append-only paid and
  promotional ledgers, Revolut checkout and SmartBill CORE invoicing remain
  configured and healthy.
- The public SSH gateway, browser workspace, Jupyter origin, File Manager and
  v3 native-container controls are deployed. The live single-instance canary and
  partial single-GPU allocations passed.
- The independent monitor exits successfully with zero incidents and delivers to
  `paul.somesan02@gmail.com`. The false ledger alert caused by tied historical
  import timestamps was fixed and resolved.
- The final encrypted backup passed PostgreSQL restore, controller start, local
  ledger reconciliation and Rig 4 ciphertext verification.

## Residual trust boundaries

The current commercial runtime is native Docker on host-operated Linux:

1. **Shared host kernel.** A kernel or host compromise can cross container
   boundaries. Seccomp, AppArmor, capability dropping, read-only root and private
   namespaces reduce reachable surface but do not replace a VM/security boundary.
2. **Rootful Docker daemon.** The daemon remains a high-value host component.
   Customer containers do not receive its socket or host-management paths, but a
   daemon or container-runtime compromise would affect the physical host.
3. **NVIDIA driver and CDI.** Exact UUID CDI isolation passed the canary, but the
   kernel driver and GPU firmware remain in the shared trusted computing base.
   PCIe/IOMMU topology is recorded as scheduling and security context.
4. **No VRAM-erasure claim.** Container termination does not prove secure GPU
   memory erase. All 20 GPUs remain `qualified_unsanitized`.

An internal automated assessment cannot certify this boundary. The prepared
external-review scope and evidence are in `docs/SECURITY_AUDIT_PACKAGE.md`,
`docs/TENANT_ISOLATION_MATRIX.md`, `docs/THREAT_MODEL.md`, and the Phase 14
sanitized evidence directory. Customer access remains invite-only and restricted
to trusted internal use until independent review and explicit owner risk
acceptance are recorded.

## Invitation campaign configuration

The production `founding-beta-001` campaign has been created through the
authenticated administration interface with these immutable terms:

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
| Maximum face value | USD 200.00 |
| Remaining face value | USD 200.00 |

No user-facing URL is valid until the campaign is activated and a link is issued.
The campaign cannot issue a batch while disabled.

### Database-enforced limits

PostgreSQL row locks and migration `023_phase14_promotion_campaign_limits.sql`
enforce invitation count, redemption count and total promotional face value in
the same transaction as issuance/redemption. Triggers keep campaign grant terms,
issuance rows and grant rows from being deleted or retargeted to bypass limits.
The promotional ledger remains append-only and separate from paid credits.
Concurrent PostgreSQL tests passed, including competing redemption and budget
boundary cases.

### Secure owner procedure to issue the 20 invitations

Do not perform these steps until independent review, owner risk acceptance, the
full 30-minute acceptance and credential/paging decisions are recorded.

1. Record the owner's activation decision and the permitted cohort sensitivity
   without recording credentials or individual invitation tokens.
2. Open the authenticated Coresome administration interface through the private
   production path and complete the normal MFA challenge.
3. Review `founding-beta-001`: exact name, $10.00 grant, 30-day invitation/credit
   expiry, maximum 20 invitations, 20 redemptions and $200 face value. Do not
   edit immutable financial terms.
4. Activate the campaign with the explicit confirmation control.
5. Generate **one** batch of exactly 20 invitations. For named distribution,
   supply 20 unique customer email addresses so each link is email-bound. It is
   not necessary to provide all addresses to prepare the disabled campaign; this
   step happens only when the owner is ready to distribute.
6. Copy each link directly from the authenticated owner session and send it via
   the owner's chosen private channel. Codes are shown once and are stored only
   as hashes by the server. Never put a raw link in Git, chat, logs, screenshots,
   ticket text or reports.
7. Confirm the administration page shows 20 issued, at most 20 redeemed, grants
   created only after successful redemption, and promotional face value never
   above $200.00.
8. Disable the campaign after the first cohort is complete. Do not create an
   additional batch without a new recorded decision.

## Promotional abuse prevention and ledger behavior

- Invitation tokens are cryptographically random and stored as hashes; raw
  tokens are revealed once to the authenticated administrator.
- Single-use and one-grant-per-account constraints prevent duplicate grants.
- Invitation, campaign and face-value ceilings are locked and checked in the
  database transaction, including concurrent redemption attempts.
- Expired, revoked, disabled and email-mismatched invitations fail closed.
- Promotional credit expires according to the grant terms, is non-withdrawable,
  non-transferable and non-refundable as cash, and never becomes paid credit.
- Promotional consumption uses its separate append-only ledger and existing
  approved consumption order. Paid revenue and promotional consumption remain
  distinct in administration reporting.
- The invitation flow does not require a payment. A grant is optional for a
  paid-capable customer but a payment is never required to redeem a valid free
  grant.

## Purelymail rotation procedure

Current mail delivery to all five identities is working. Rotate replacement
before revocation and never put credentials in chat, command arguments, Git,
logs or reports.

1. In Purelymail, create five distinct new app passwords for:
   `billing@coresome.eu`, `noreply@coresome.eu`, `support@coresome.eu`,
   `contact@coresome.eu`, and `alerts@coresome.eu`.
2. On the Hostinger commercial VPS run the protected interactive installer:
   `sudo /opt/coresome-commercial/current/scripts/phase5/install_purelymail_credentials.py --scope commercial`.
   Enter the four commercial passwords without echo when prompted.
3. On Rig 2 run the separate alerting installer:
   `sudo /home/paul-ioan-somesan-rig-ai-2/coresome-platform/scripts/phase5/install_purelymail_credentials.py --scope alerting`.
   Enter only the new `alerts@` password. Do not copy it to the VPS.
4. Verify one controlled message per identity, Support/Contact inbound sync, one
   alert to `paul.somesan02@gmail.com`, and SPF/DKIM/DMARC delivery.
5. Only after all replacements pass, revoke each old app password in Purelymail
   one at a time and recheck delivery.
6. If verification fails, keep the old working credential until the replacement
   succeeds. Never rotate credentials belonging to `zecelainfo.ro` or
   `zecelaexamene.ro` as part of Coresome work.

The alerting identity stays on Rig 2 only; it is not installed on the commercial
VPS. Operational notifications remain email-based to
`paul.somesan02@gmail.com`. Telegram is not configured or required.

## Support readiness

`docs/CLOSED_BETA_SUPPORT_PLAYBOOK.md` is the private first-cohort playbook. The
latest controlled ticket round trip passed: customer creation, administrator
reply, thread continuity, email queueing, resolution and no automatic reply
loop. Public contact and inbound mail delivery remain covered by the verified
Purelymail integration.

Support operators must never request passwords, MFA codes, recovery codes,
private SSH keys or live invitation links. They must not copy customer files,
terminal input/output or Jupyter content into tickets. Stop only the owned
instance and preserve uncertain GPU fences until the agent acknowledges cleanup.

## Closed-beta owner checklist

- [ ] Authorize an additional **$0.40** cumulative test consumption, raising the
      Phase 14 limit from $4.00 to $4.40.
- [ ] Run the corrected two-connection harness through the complete 30-minute
      20-instance window, stop/start/restart checks, billing reconciliation and
      ten-minute mining restoration.
- [ ] Deliver `docs/SECURITY_AUDIT_PACKAGE.md` and the sanitized Phase 14 evidence
      to an independent reviewer; record findings and required remediation.
- [ ] Record the owner's explicit residual-risk decision for the shared kernel,
      rootful Docker daemon and NVIDIA driver/CDI boundary.
- [ ] Keep `founding-beta-001` disabled until the independent review and owner
      risk decision close.
- [ ] Perform the verify-before-revoke rotation of the five Purelymail app
      passwords without placing any secret in chat or the repository.
- [ ] Name the on-call owner and configure an external paging destination if
      production paging/on-call coverage is required.
- [ ] Activate the campaign, issue exactly one batch of 20 email-bound
      invitations, distribute links manually, and monitor issuance/redemption and
      the $200 face-value ceiling.
- [ ] Keep all 20 GPUs `qualified_unsanitized`; continue prohibiting workloads
      that require verified VRAM erasure or hostile multi-tenant security.

Do not remove a gate merely because the interface has an enable control. Do not
start another development phase as a substitute for the remaining acceptance and
external review.
