# Invitations and Promotions

## Status

- **IMPLEMENTED**
- **AUTOMATED TESTS PASSED**
- **DEPLOYED** in PostgreSQL migration `postgres:008_phase6_invitations_promotions`
- **UI VERIFIED** with a mocked desktop/mobile browser suite
- No production campaign, batch, invitation, grant or promotional ledger entry has been created.

The module is private and requires an administrator account with enrolled TOTP
MFA. It does not distribute invitations automatically and does not create a
public registration path.

## Data model

| Object | Purpose |
|---|---|
| `promotion_campaigns` | Immutable credit amount, invitation expiry, credit expiry, internal name/notes and enabled/archived state |
| `invitation_batches` | Non-secret batch metadata and counts |
| `invitations` | Existing one-time registration table extended with campaign, batch, promotional grant snapshot, note and revocation fields; stores only SHA-256 code hashes |
| `promotional_credit_grants` | One grant per account (`UNIQUE(user_id)`), referenced to one redeemed invitation and campaign, with an explicit expiry |
| `promotional_credit_ledger` | Separate append-only grant, usage, usage-reversal and expiry ledger in exact 1e-8 USD units |

The paid USD ledger (`real_credit_ledger`) and the isolated immutable legacy
funding archive are not reused for promotional grants. New manual
`PROMOTIONAL_CREDIT` entries in the paid ledger are rejected, and the retired
operational balance tables are absent.

## Commercial rules

- New campaigns are always created disabled, including when a create request
  supplies `enabled=true`.
- Activation is a separate MFA-authenticated request with
  `confirm_activation=true`; it creates an audit event.
- Disabling or archiving a campaign prevents new batches and blocks redemption
  of existing unclaimed links. Existing grants and ledger rows are preserved.
- An invitation code is single-use, expires, can be email-bound and can be
  revoked before use. Only its hash is stored.
- Codes and share links are returned once. Share links use
  `/register#invite=<code>` so the browser keeps the secret in the URL fragment,
  the server and reverse proxy never receive it, and the registration page
  removes it from browser history after copying it into form state.
- One account can receive only one initial promotional grant. Duplicate
  redemption requests and concurrent registrations are serialized by the
  database transaction and unique constraints.
- Promotional credit is not withdrawable, transferable, cash-refundable or
  convertible into paid credit.
- Usage consumes active promotional grants first, ordered by expiry. Remaining
  cost is appended to the paid USD ledger. A later usage correction restores
  paid usage before restoring promotional usage.
- Active promotional credit excludes expired or revoked grants. The background
  reconciler writes one `PROMO_EXPIRY` entry for each expired grant.
- Campaign statistics show issued, unused, expired, revoked, redeemed and
  approved-redemption counts plus granted, consumed, remaining and expired
  credit.

## Administration workflow

Open **Administration → Invitations & promotions** over the private origin.

1. Create a campaign. The suggested initial amount is `$10.00`; the campaign is
   created `DISABLED`.
2. Review expiry and campaign notes and explicitly activate the approved
   cohort campaign.
3. Generate a batch with generic links or one email restriction per line.
4. Copy the one-time links and share them through the approved private outreach
   channel. Coresome does not send or publish them automatically.
5. Use the campaign's **Invitations** action to inspect status and revoke
   unused links.
6. Use **CSV** to export campaign conversion and credit statistics. Exports are
   administrator-audited and never contain invitation codes.

## Private API

| Method and path | Purpose |
|---|---|
| `GET /api/v1/admin/promotions` | Campaign list, totals and policy |
| `POST /api/v1/admin/promotions/campaigns` | Create disabled campaign |
| `PUT /api/v1/admin/promotions/campaigns/{id}` | Enable/disable/archive with confirmation and audit |
| `POST /api/v1/admin/promotions/batches` | Generate up to 200 one-time links |
| `GET /api/v1/admin/promotions/invitations?campaign_id={id}` | Non-secret invitation status |
| `POST /api/v1/admin/promotions/invitations/{id}/revoke` | Revoke an unused invitation |
| `GET /api/v1/admin/promotions/export?campaign_id={id}` | Audited campaign CSV |

All routes use the existing administrator session, exact-Origin and CSRF
controls for writes, and the financial-admin MFA gate.

## Customer view

The wallet displays paid credit and active promotional credit separately,
shows promotional consumption in its own append-only history and includes both
ledgers in usage totals and runway. Promotional grants do not appear as cash,
paid credit, transferable credit or a payment transaction.

## Validation

- `tests/test_phase6_promotions.py` covers disabled defaults, explicit
  activation, hashed storage, fragment links, revocation, email binding,
  duplicate and concurrent redemption, one-grant-per-account, expiry,
  promotional-before-paid usage, correction and real-mode blocking of simulated
  funding.
- `tests/test_phase6_release_tooling.py` covers migration pairing and release
  safety.
- `web/e2e/phase6-promotions-ui.mjs` covers campaign rendering, activation
  confirmation, one-time link display, mobile overflow and browser errors.
- Production `postgres:008_phase6_invitations_promotions` exists with 16/16
  expected privileges for `coresome_commercial_app`. No campaign exists.
