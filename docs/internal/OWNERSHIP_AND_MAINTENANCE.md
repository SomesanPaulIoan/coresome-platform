# Documentation and System Ownership

Documentation is part of the product and the operational control plane. A feature is incomplete when its public behavior, restrictions or operator procedure has changed without an accompanying documentation update.

## Ownership matrix

| Area | Accountable owner | Required reviewers | Primary evidence |
| --- | --- | --- | --- |
| Public site and marketing pages | Product/frontend owner | Engineering, security for claims | Browser acceptance, release report |
| Public documentation portal | Technical writing + frontend owner | Feature owner, security for trust claims | `docs/evidence/phase8/browser-acceptance.json` |
| Internal engineering handbook | Engineering owner | Service owners, security | This directory and linked runbooks |
| Compute scheduler and APIs | Backend/infrastructure owner | Security, GPU operations | Scheduler and concurrency tests |
| Host agents, Docker/CDI, mining | GPU infrastructure owner | Security, backend | Host qualification and fleet evidence |
| PostgreSQL and backups | Backend/data owner | Operations, finance for ledger | Backup/restore and integration tests |
| Payments and ledger | Backend/finance engineering owner | Accounting owner, security | Provider reconciliation and concurrency tests |
| SmartBill and e-Factura | Finance engineering owner | Accounting owner, backend | Provider evidence and accounting approval |
| Customer email and alerts | Operations + backend owner | Security for credential handling | SMTP/IMAP evidence, outbox tests |
| Access gateway, SSH, admin MFA | Security + platform owner | Backend, external reviewer when required | Security tests, independent review outcome |
| Legal terms and privacy | Company/legal owner | Accounting and product | Approved legal version |

An accountable owner makes the final decision in their area. An engineer can prepare and verify a proposal, but must not invent fiscal, legal, risk-acceptance or audit approval.

## Review cadence

- **Per pull request:** public docs affected by the change; internal runbook updates; no secrets or customer data.
- **Per production release:** route inventory, pricing/model source, known limits, rollback and release evidence.
- **Monthly:** external links, sitemap/robots, screenshot freshness, broken-link report, access/credential inventory and backup evidence.
- **Quarterly:** threat model/risk register, topology and container profile, dependency/image review, capacity assumptions, provider API versions and legal version alignment.
- **After an incident or failed test:** add or correct the procedure and regression that would have detected it. Do not rewrite history to hide the failed result.

## Documentation change triggers

Update public docs when any of these change:

- a route, application, model configuration or qualified GPU count;
- a price, included resource, storage billing or lifecycle boundary;
- a payment, invoice, tax, promotion or refund workflow;
- a supported connection method, file operation or browser tool;
- a security boundary, isolation limitation or supported-use rule;
- an API path, schema, error code, authentication or rate-limit behavior;
- a screenshot or UI label that teaches a customer workflow;
- a known limitation or launch gate that affects what a customer can do.

Update this private handbook when any of these change:

- service dependency or deployment topology;
- database schema or migration/rollback process;
- backup/restore or incident procedure;
- host onboarding, GPU qualification or mining-preservation rule;
- provider, notification, credential rotation or access policy;
- ownership, monitoring or escalation path.

## Source-of-truth rules

1. **Pricing and capacity:** generated from the public commercial APIs or authoritative configuration. Do not duplicate a price table in a second hardcoded location.
2. **Models and templates:** derive from the live public catalog and qualification tables. An entry is not deployable because someone wrote a tutorial; it must pass exact scope qualification.
3. **Lifecycle and billing:** use the accepted policy and ledger behavior. Do not make a customer-friendly estimate sound like a guarantee.
4. **Security:** use measured behavior and current architecture decisions. Do not claim hardware sanitization, VM isolation, certification or external audit without evidence.
5. **Operations:** one authoritative runbook per procedure. The handbook links to it and records only ownership and invariants.

## Release documentation gate

Before a release is marked complete:

- [ ] The affected public or internal document changed, or the release records why no documentation change was needed.
- [ ] `python3 scripts/docs/build_docs.py` generated navigation, search and sitemap without error.
- [ ] `python3 scripts/docs/validate_docs.py` passed the article, heading and link checks.
- [ ] The public content boundary scan found no retired funding language, internal phase identifiers, private addresses, credentials or customer PII.
- [ ] Frontend typecheck and production builds passed.
- [ ] Browser acceptance covered desktop/mobile, light/dark, search, keyboard and custom 404 when the portal changed.
- [ ] Screenshots were refreshed when the visible flow changed; their date and source state were recorded.
- [ ] Private runbook/ownership changes were reviewed by the accountable owner.
- [ ] No failed or unexecuted check is described as passed.

The checklist is maintained in [DOCUMENTATION_CONTRIBUTING.md](../DOCUMENTATION_CONTRIBUTING.md) and referenced by the release checklist.
