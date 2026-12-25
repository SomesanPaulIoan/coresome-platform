# Documentation and System Ownership

Documentation is part of the production control surface. A behavior change is incomplete when customer instructions, limits, architecture, security evidence or operator procedure no longer match the system.

## Documentation classes

| Class | Owner | Location | Review requirement |
| --- | --- | --- | --- |
| Public product and customer guides | Technical writing + product | `web/src/docs/` | Feature owner; security for trust claims |
| Public architecture/security overview | Architecture + security | Top-level `ARCHITECTURE.md`, `SECURITY.md` and public portal | Service owners and security |
| Current internal engineering references | Engineering | `docs/` and `docs/internal/` | Owning service |
| Operations runbooks | Operations | Indexed from `docs/internal/OPERATIONS_INDEX.md` | On-call and affected service |
| Security findings/evidence | Security + service owner | `docs/SECURITY_*`, `docs/evidence/` | Security; preserve failed evidence |
| Historical phase reports | Release owner | `docs/PHASE_*_REPORT.md` and `PHASE_*.md` | Read-only history; superseded notes when needed |
| Restricted operational inventory | Operations | Private controlled records; Git only when sanitized | No credentials or private access details |
| Legal review drafts | Legal owner + counsel | `docs/legal/` | Staged only; not effective public terms until approved and versioned |

The authoritative map is [DOCUMENTATION_INDEX.md](../DOCUMENTATION_INDEX.md).

## System ownership matrix

| Area | Accountable owner | Required reviewers | Primary evidence |
| --- | --- | --- | --- |
| Public website and docs | Product/frontend owner | Engineering, security for claims | Documentation tests and release evidence |
| Scheduler and API | Infrastructure/backend owner | Security, GPU operations | Scheduler transactions and acceptance |
| Host agents, Docker/CDI, miners | GPU infrastructure owner | Security, backend | Qualification and fleet evidence |
| Local storage and workspace | Backend/storage owner | Operations, security | Quota, backup and lifecycle tests |
| PostgreSQL and recovery | Backend/data owner | Operations, finance for ledger | Restore and migration evidence |
| Payments and ledger | Backend/finance engineering | Accounting owner, security | Provider reconciliation and concurrency tests |
| Invoices and tax policy | Finance engineering | Accounting owner, backend | Provider and tax-policy evidence |
| Public SSH and workspace gateway | Security/platform owner | Backend, independent reviewer | Live access, isolation and revocation tests |
| Monitoring and incident response | Operations owner | Service owners | Delivered alert and incident evidence |
| Public claims | Product + technical writing | Security, engineering | Implementation and measured evidence |

An accountable owner makes the final risk, tax, legal or product decision. Automated implementation cannot invent those approvals.

## Review cadence

- **Every pull request:** affected public/internal docs; no secrets or customer data.
- **Every production release:** exact behavior, pricing/model sources, known limits, rollback and validation.
- **Monthly:** external links, sitemap, screenshot freshness, broken links, credential inventory and backup evidence.
- **Quarterly:** threat model, risk register, topology, profile, dependencies, capacity assumptions, provider versions and legal alignment.
- **After incident/failure:** add the corrective procedure and regression; preserve the failed result.

## Update triggers

Update public documentation when changing:

- routes, templates, applications, models or qualified GPU counts;
- price, package, storage billing or lifecycle;
- payment, invoice, tax, promotion or refund behavior;
- connection method, file operation or browser tool;
- isolation boundary, limitation or supported-use rule;
- public API, authentication or rate-limit behavior;
- legal or customer-visible security wording.

Update the internal handbook and runbooks when changing:

- service dependency or deployment topology;
- schema, migration, backup or restore;
- host onboarding, GPU qualification or mining;
- provider, notification, credential or access policy;
- ownership, monitoring or escalation.

## Source-of-truth rules

1. **Prices and capacity:** derive from authoritative application data; do not duplicate constants.
2. **Models/templates:** derive from exact qualification; an entry is not deployable because prose named it.
3. **Lifecycle/storage:** use accepted policy and ledger behavior; distinguish estimate from measurement.
4. **Security:** use measured controls and current decisions; never claim hardware sanitization, VM isolation, certification or external audit without evidence.
5. **Operations:** one current procedure per function; the index points to it.
6. **History:** Phase-labelled reports preserve prior decisions and failures. When superseded, add a banner or index entry rather than rewriting history to appear cleaner.

## Public-content boundary

The public portal must not contain private addresses, hostnames, GPU UUIDs, internal access steps, phase labels, credentials, customer data or retired funding language. Generated files under `web/src/docs/generated.json` and `search-index.json` must be regenerated, not edited by hand.
