# Legal operations production deployment — 25 December 2026

> **Historical deployment record:** this report describes the operations
> infrastructure rollout that preserved the then-active
> `commercial-2026-12-24` pages. The owner subsequently approved and authorized
> publication of `commercial-2026-12-25`; the current activation record is
> `LEGAL_PUBLICATION_ACTIVATION_2026-12-25.md`. The earlier measurements and
> limitations below remain preserved.

This record contains deployment and validation evidence only. It contains no
credentials, private keys, customer records, server addresses or decrypted
backup contents.

## Release

- Source commit: `4f45744`
- Installed release: `/opt/coresome-commercial/releases/legal-ops-4f45744-20261225`
- Previous managed release: `/opt/coresome-commercial/releases/docs-modernization-ac392fb-20261225`
- Service changed: `coresome-commercial.service` only
- PostgreSQL migration applied: `postgres:024_legal_operations`
- Existing migrations `022` and `023`: already applied
- Verified production schema: 14 legal-operations tables and 11 append-only
  triggers
- Backup evidence: verified encrypted `control-plane-20261225T162143Z.tar.gz.gpg`
  snapshot with integrity, restore drill and second-replica verification

## Before and after invariants

The commercial deployment gate compared the controlled snapshot before and after
the migration and service restart:

| Measurement | Before | After migration/service start |
| --- | ---: | ---: |
| Hosts online | 4 | 4 |
| Physical GPUs | 20 | 20 |
| GPUs mining | 20 | 20 |
| GPU claims | 0 | 0 |
| Active instances | 0 | 0 |
| Payment orders | 2 | 2 |
| Payment webhook events | 9 | 9 |
| Paid credit purchase units | 1,000,000,000 | 1,000,000,000 |
| Real-credit ledger rows | 29,383 | 29,383 |
| Promotion campaigns | 1 | 1 |
| Promotional grants / ledger rows | 0 / 0 |
| Invoice records / collections | 2 / 2 |
| Open / unbilled usage snapshots | 0 / 0 |

The four protected `zle-prod-` and PostgreSQL container identities were present
before and after and their container IDs were unchanged. No GPU host,
agent, Docker daemon, Caddy process, protected website or mining unit was part of
the deployment target.

## Live public checks

- `GET https://coresome.eu/api/v1/public/legal-documents` returned HTTP 200.
- The catalog contains the seven active suite documents at the still-binding
  version `commercial-2026-12-24`; no counsel draft was activated.
- Registration requirements are Terms and Privacy at that version.
- `GET https://coresome.eu/legal-center` and `/withdraw` serve the production
  bundle with HTTP 200.
- A live mobile production browser check confirmed both registration consent
  boxes initially unchecked, the withdrawal route rendered, and no horizontal
  overflow.
- `GET /api/v1/account/legal` without a session returned HTTP 401.
- The public admin surface did not expose `/api/v1/admin/legal/overview` and
  returned HTTP 404.
- Production seeded all 8 vendor rows, all 7 active document metadata rows and
  the 5 conservative enabled retention handlers.
- Production contains zero legal acceptance, withdrawal, privacy request or
  compensation-case rows. No historical acceptance or customer action was
  fabricated by migration or deployment.

## Activation boundaries

- The production billing configuration remains `commercial-2026-12-24` for
  Terms and Privacy.
- `retention_apply_enabled` remains at its safe default of `false`; an operator
  can still run explicit dry-run or approved apply operations. Automatic
  disposal of email, billing-notification and operational-audit classes remains
  disabled pending owner approval.
- No real payment, refund, withdrawal, privacy deletion, legal hold or
  compensation action was created during deployment.
- Publishing the new binding counsel-review versions, executing real vendor
  contract evidence, approving the remaining retention days and completing tax,
  e-Factura, DSA, liability and independent security review remain separate
  owner/external legal actions.
