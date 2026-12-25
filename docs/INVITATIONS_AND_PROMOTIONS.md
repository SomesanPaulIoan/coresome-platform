# Invitations and Promotions

## Status

- **IMPLEMENTED AND VALIDATED** for the invitation-only Coresome Founding Beta.
- **DEPLOYED** on 2026-12-25 from commit `0135213` in migration
  `postgres:026_founding_beta_invitations`; campaign activation remains pending
  the owner's MFA-protected acknowledgement and credential-hygiene confirmation.
- **CAMPAIGN**: `founding-beta-001`, named **Coresome Founding Beta**.
- **PUBLIC REGISTRATION**: invitation-only.
- **UNRESTRICTED PUBLIC LAUNCH**: remains blocked.
- **INDEPENDENT SECURITY AUDIT**: scheduled before unrestricted public launch;
  not completed, certified or implied by internal testing.
- **GPU SANITIZATION**: all fleet GPUs remain unsanitized for hostile handoff;
  sanitization-sensitive workloads remain prohibited.

The administration interface is available at `https://coresome.eu/admin` and
does not require a Tailscale client. It uses the existing administrator session,
exact-Origin and CSRF controls, enrolled MFA, and fresh MFA step-up for every
sensitive write. Invitations are never sent or distributed automatically.

## Activation requirements

Activating external Founding Beta access requires one MFA-protected action that
records all of the following in the append-only
`beta_activation_acknowledgements` table:

- activation scope `RESTRICTED_BETA`;
- acknowledgement of the shared-kernel, rootful Docker, NVIDIA driver/CDI and
  GPU-handoff limitations;
- continued prohibition of sanitization-sensitive workloads;
- owner verification that previously exposed production credentials were
  rotated or appropriately revoked before external onboarding;
- independent audit status `SCHEDULED_NOT_COMPLETED`;
- unrestricted public launch state `false`.

Deployment prepares the campaign and migration but does not activate it or
create invitations. The owner completes the acknowledgement through the public
administration interface after MFA step-up.

## Data model

| Object | Purpose |
|---|---|
| `promotion_campaigns` | Fixed USD 10 credit, expiry terms, reusable message template, enabled/archived state and optional administrator-owned limits |
| `promotion_batches` | Unbounded non-secret generation metadata; per-request technical limit is 5,000 codes and does not cap campaign totals |
| `invitation_batches` | Preserved historical Phase 6 batch metadata; not used for new generation |
| `invitations` | Hashed single-use code, optional email binding, label/note, expiry, revocation and redemption history |
| `promotional_credit_grants` | One grant per account (`UNIQUE(user_id)`), referenced to one redeemed invitation and expiration |
| `promotional_credit_ledger` | Separate append-only grant, usage, reversal and expiry ledger in exact 1e-8 USD units |
| `promotion_access_controls` | Audited emergency controls for new redemptions and invited-account provisioning |
| `beta_activation_acknowledgements` | Append-only restricted-beta activation records |

Migration `commercial/migrations/049_founding_beta_invitations.sql`
(`postgres:026_founding_beta_invitations`) removes database enforcement of the
historic fixed 20-invitation, 20-redemption and USD 200 campaign values. The
legacy columns and all historical invitation, grant and ledger rows remain
unchanged for audit. New nullable columns provide optional administrator-owned
limits. No replacement hardcoded campaign cap exists.

The paid USD ledger is never used for promotional grants. Promotional credit
does not enter paid revenue, invoices or payment orders.

## Fixed grant and redemption rules

- Every campaign code grants exactly USD 10.00.
- Default invitation validity is 30 days. Each generation may choose a
  different 1–365 day expiration; the campaign stores its reusable default.
- Default promotional credit validity is 30 days after redemption, configurable
  per campaign within the existing policy range.
- Codes use 192 bits of cryptographic randomness, are unique, and are stored
  only as SHA-256 hashes.
- Codes may be generic or bound to an optional email address and include an
  internal recipient label or note.
- A code is single-use, revocable before use and unusable while expired or
  while its campaign is paused.
- Registration and existing-account redemption use one database transaction.
  PostgreSQL row locks and unique grant constraints preserve exactly-once
  behavior under concurrent attempts.
- A valid invitation is the approval decision for a new registration. The
  account, invitation-redemption record and promotional grant are committed or
  rolled back together; the new account is `APPROVED` but remains unable to
  deploy until email verification succeeds. Invalid, expired, revoked,
  email-mismatched or already redeemed invitations cannot authorize approval.
- Historical `PENDING` accounts are not rewritten. Only a new account created
  from a valid invitation receives automatic approval.
- Registration requires matching `password` and `confirm_password` values.
  Confirmation is validated on the browser and server and is never stored or
  logged.
- One account can receive only one Founding Beta promotional grant. A second
  unused code is not consumed by an account that already has a grant.
- Migration `051_invitation_reissue` and PostgreSQL mirror
  `028_invitation_reissue` retain every historical grant while enforcing at
  most one active (`revoked_at IS NULL`) grant per invitation. An owner-approved
  account reset pseudonymizes the old account, appends an `ADMIN_REVERSAL` to
  zero the old grant, revokes it, and releases the same unexpired invitation.
  The new registration then receives one clean active USD 10.00 grant. Ledger,
  deployment and audit history is never deleted or rewritten.
- Existing accounts must have a verified email, an eligible account state and
  any required current legal reacceptance before redeeming.
- Promotional credit is consumed before paid credit where applicable. It cannot
  be transferred, withdrawn, converted to paid credit or refunded as cash.

The production reset helper is
`scripts/phase15/reset_invited_account.py`. It requires an approved
MFA-enrolled operator, the exact invitation hash prefix and an explicit reason,
and refuses to continue with active deployments, open usage, active legal holds
or unresolved support tickets. It outputs only opaque account and invitation
identifiers, never the raw invitation code or account email.

## Message generator and token security

Each campaign stores a reusable plain-text message template containing the
literal placeholder `[Invitation Link]`. The browser substitutes the unique
fragment link locally for each generated invitation. The server does not store
or return a fully rendered message containing a live token.

Templates reject values that omit `[Invitation Link]` or appear to contain live
`cor_` or `inv_` invitation tokens. Generation responses include only an
ephemeral raw code, fragment link and the placeholder template snapshot. The
administration screen supports code copy, link copy, complete-message copy,
rendered preview and one-time CSV export. Closing the generation dialog
discards raw values.

Share links use `/register#invite=<code>`. Browsers do not send URL fragments to
the server, reverse proxy or access logs. The registration and signed-in
redemption pages remove the fragment from browser history after moving the
value into component memory. Raw codes never appear in audit records, analytics,
the database or rendered-message persistence.

## Administration workflow

Open `https://coresome.eu/admin` and choose **Invitations & promotions**.

1. Review **Coresome Founding Beta**, its `$10.00` fixed grant, 30-day defaults,
   optional limits and reusable message template.
2. Edit the template or preview it with paragraph spacing preserved. Use
   **Reset to default** to restore the owner-approved text.
3. Reactivate the campaign with MFA step-up, both limitation and credential
   acknowledgements, and explicit restricted-beta scope.
4. Use **Generate invitation** or **Generate multiple**. Recipient email is
   optional for generic codes; add an internal label and choose expiration.
5. Review the calculated face value before submission. Copy each code, link or
   complete personalized message, preview the rendered message, or download the
   newly generated codes as CSV. Coresome never sends or posts messages.
6. Use **Invitations & history** to search by recipient, label, note or batch,
   filter by status, inspect redemption/grant/expiry history and revoke unused
   codes.
7. Use **Pause campaign** to stop both generation and redemption. Use emergency
   controls to suspend only new redemptions or new invited-account provisioning
   while preserving existing workloads and balances.
8. Export campaign-level analytics as audited CSV. Campaign exports never
   contain raw invitation codes.

## Analytics

The dashboard reports generated, available, redeemed, expired and revoked
invitations; redemption rate; issued face value; outstanding promotional
exposure; total promotional credit granted, consumed, expired and remaining;
paying customers acquired through invitations; and real net paid sales from
invited customers. Real paid sales use provider-confirmed paid service-credit
purchases net of refunds and chargebacks and never include promotional credit.

Batch generation shows the informational total face value before confirmation.
This is not a campaign ceiling.

## API

| Method and path | Purpose |
|---|---|
| `GET /api/v1/admin/promotions` | Campaigns, analytics, readiness and emergency controls |
| `POST /api/v1/admin/promotions/campaigns` | Create a disabled campaign |
| `PUT /api/v1/admin/promotions/campaigns/{id}` | Settings, optional limits, template, activation and pause |
| `POST /api/v1/admin/promotions/batches` | Generate single or bulk invitation codes |
| `GET /api/v1/admin/promotions/invitations` | Search, filter and paginate non-secret invitation history |
| `POST /api/v1/admin/promotions/invitations/{id}/revoke` | Revoke an unused invitation |
| `PUT /api/v1/admin/promotions/controls` | Audited emergency controls |
| `GET /api/v1/admin/promotions/export` | Audited campaign analytics CSV |
| `POST /api/v1/promotions/redeem` | Authenticated existing-account code redemption |

The legacy `/api/v1/admin/invites` route returns HTTP 410 so administration
cannot bypass the fixed `$10.00` campaign workflow.

## Customer experience

The registration page and signed-in direct-link flow accept `/register#invite=`
without a Tailscale client. The billing page also provides manual code entry for
eligible signed-in accounts. Promotional balance, grant expiration and usage
are displayed separately from purchased credit. Invitation redemption creates
no payment order, paid-ledger entry, invoice or cash-refundable balance.

## Validation

- `tests/test_phase6_promotions.py`: fixed grant, large batches over the old 200
  limit, optional limits, activation acknowledgements, MFA, hashed storage,
  fragment links, template persistence, rendered-message separation,
  existing-account redemption, email binding, expiry, revocation, concurrent
  redemption, one-grant farming prevention, paid-credit preservation,
  promotional consumption/expiry, emergency controls, history filtering and
  analytics.
- `tests/test_phase5_postgres_runtime.py`: PostgreSQL migration, removed legacy
  trigger names, optional-limit concurrency and unrestricted generation above
  the historic fixed ceiling.
- `web/e2e/phase6-promotions-ui.mjs`: activation, template edit/preview/save/
  reset, 250-code batch, CSV uniqueness, code/link/message copy, per-invitation
  message preview, history search, pause, emergency controls, desktop/mobile
  and light/dark themes.
- `web/e2e/founding-beta-customer-ui.mjs`: signed-in fragment redemption,
  manual billing redemption, promotional balance/expiry display, registration
  with current legal acceptance, mobile layout and token-free request URLs.
