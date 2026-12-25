# Coresome Founding Beta Activation

Date: 2026-12-25 UTC

## Owner decision

The owner approved the invitation-only **Coresome Founding Beta** on the
existing `founding-beta-001` campaign. Public registration remains
invitation-only. The owner distributes invitation codes and personalized
messages manually through `https://coresome.eu/admin`; Coresome does not send
or publish invitations automatically.

Independent external security review is scheduled before unrestricted public
launch and is **not completed**. Activation of this restricted beta is not
security certification, public-launch approval or acceptance of hostile
multi-tenant workloads.

## Separate readiness states

| State | Status |
|---|---|
| Restricted invitation-only Founding Beta | Active; campaign `founding-beta-001` enabled and 27 invitations issued |
| Independent external security review | **Scheduled; not completed** |
| Unrestricted public registration and hostile multi-tenancy | **Not ready; blocked** |
| Sanitization-sensitive workloads | **Prohibited** |

The owner activation action requires:

1. an authenticated administrator session with enrolled TOTP MFA and fresh
   MFA step-up;
2. explicit `RESTRICTED_BETA` scope;
3. acknowledgement of the remaining shared-kernel, rootful Docker, NVIDIA
   driver/CDI and unsanitized GPU-handoff limitations;
4. confirmation that the prohibited sanitization-sensitive workload boundary
   remains in force;
5. confirmation that previously exposed production credentials have been
   rotated or appropriately revoked before external onboarding; and
6. an append-only acknowledgement record that independent security review is
   still `SCHEDULED_NOT_COMPLETED` and unrestricted public launch is not ready.

The repository and deployment automation do not contain evidence that a
specific credential rotation occurred. They never claim that it did. The owner
completed the MFA-protected restricted-beta acknowledgement before activating
the campaign for external invitations.

## Invitation controls

- Migration `049_founding_beta_invitations` and PostgreSQL mirror
  `026_founding_beta_invitations` remove enforcement of the prior 20
  invitations, 20 redemptions and USD 200 campaign ceilings.
- Historical campaign limit columns, invitations, grants and ledger entries
  remain unchanged as audit history. Optional nullable limits are owned by the
  administrator and are not a replacement fixed cap.
- Every code grants exactly USD 10.00, is cryptographically random, is stored
  only as a SHA-256 hash and is single-use.
- One Founding Beta promotional grant is allowed per eligible account.
- A valid invitation is the approval decision for a new registration. Invitation
  redemption, `APPROVED` account activation and the promotional grant are one
  transaction. Email verification remains a separate gate before compute can
  launch. Invalid, expired, revoked, email-mismatched or already redeemed codes
  cannot create or approve an account.
- Historical `PENDING` accounts are never rewritten by registration deployment
  or by another customer's successful invitation.
- Registration requires `password` and `confirm_password`; the browser and
  server both reject mismatches, and the confirmation value is never stored or
  logged.
- An owner-approved reset can pseudonymize an invited account and release the
  same unexpired code for another complete registration. The previous grant is
  revoked with an append-only `ADMIN_REVERSAL`, and partial uniqueness permits
  one new active USD 10.00 grant without deleting financial or deployment
  history.
- Redemption and provisioning emergency controls can suspend new activity
  without interrupting existing workloads, purchased credit or promotional
  balances.
- The reusable message template stores only `[Invitation Link]` as a
  placeholder. The browser substitutes each unique fragment link locally.
  Coresome never persists rendered token-containing messages and never sends
  them automatically.

## Deployment boundary

The initial deployment applied the additive migration and left
`founding-beta-001` disabled. The later registration-approval release is
code-only: it replaces only the commercial release and static frontend and
restarts only `coresome-commercial.service`. It does not apply a database
migration or restart Docker, PostgreSQL, Caddy, Tailscale, a GPU rig, NVIDIA
drivers or any mining container. It creates no invitation, redemption or
promotional grant and preserves the owner-controlled active campaign state.

## Deployed releases

The initial release was deployed on 2026-12-25 from commit `0135213` as
`founding-beta-0135213-20261225T1857Z`. PostgreSQL migration
`postgres:026_founding_beta_invitations` applied, the campaign was renamed to
**Coresome Founding Beta**, its legacy fixed-limit triggers were removed and
the owner-approved message template was installed.

The registration-approval release was deployed on 2026-12-25 from commit
`7a1a62e` as `registration-approval-7a1a62e-20261225T2024Z`. It added automatic
activation for new validly invited accounts, strict backend password
confirmation, and accessible password-visibility controls without changing
the schema. At deployment time the active campaign had 27 invitations, one
promotional grant, 50 promotional-ledger rows, 11 approved users and zero
pending users. All 20 GPUs remained mining with zero claims or active
instances, the four protected Docker identities were unchanged, and
`zecelaexamene.ro` returned HTTP 200.

The invitation-reissue release was deployed on 2026-12-25 from commit `e4a56d9`
as `invitation-reissue-e4a56d9-20261225T2042Z`. It applied
`postgres:028_invitation_reissue`, which retains revoked grants in the
append-only history while allowing one new active grant for a reissued code.
An owner-approved reset pseudonymized the previous account, zeroed and revoked
its previous grant through `ADMIN_REVERSAL`, and released the same unexpired
invitation without consuming it. At verification all 20 GPUs were mining with
zero claims, the four protected Docker identities were unchanged, and
`zecelaexamene.ro` returned HTTP 200.

Evidence:
[`deployment.json`](evidence/founding-beta/deployment.json),
[`live-public.json`](evidence/founding-beta/live-public.json) and
[`validation.json`](evidence/founding-beta/validation.json) for the initial
activation; and
[`deployment.json`](evidence/registration-approval/deployment.json) and
[`validation.json`](evidence/registration-approval/validation.json) for the
registration-approval release; and
[`deployment.json`](evidence/invitation-reissue/deployment.json) and
[`reset.json`](evidence/invitation-reissue/reset.json) for the invitation
reissue and owner-approved reset.
