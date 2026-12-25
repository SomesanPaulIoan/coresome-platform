# Contributing to Coresome

Coresome is production infrastructure. Contributions must preserve resource ownership, customer isolation, financial integrity, mining independence and the separation between public and private systems.

## Before changing code

Read the applicable guidance first:

- [Architecture](ARCHITECTURE.md) for authority boundaries and lifecycle invariants.
- [Security](SECURITY.md) for the threat model and implemented controls.
- [AGENTS.md](AGENTS.md) for permanent infrastructure, GPU, storage and release rules.
- [Documentation index](docs/DOCUMENTATION_INDEX.md) for current and historical material.
- [Operations index](docs/internal/OPERATIONS_INDEX.md) before preparing a production change.

Do not change unrelated production services, shared edge configuration, database infrastructure, GPU power settings, kernel parameters or container runtime settings as part of a focused contribution.

## Core invariants

Changes must preserve:

- one authoritative scheduler and one write-capable deployment per fleet;
- exact NVIDIA UUID claims protected by database constraints and transactions;
- atomic reservation of GPU, CPU, RAM, storage and compute port;
- independent one-container-per-GPU mining for idle GPUs;
- no restart of Docker, NVIDIA, the host or unrelated workloads during normal customer lifecycle actions;
- exact native CDI device names and immutable local image identities;
- the v3 container profile, capability allowlist, seccomp, AppArmor, no-new-privileges, read-only roots and resource limits;
- encrypted local storage with hard quotas and instance-scoped cleanup;
- account ownership checks and not-found behavior for cross-account resources;
- provider-verified, append-only, idempotent payment and usage accounting;
- no secrets, customer data or decrypted backups in Git, logs, reports, screenshots or frontend bundles.

Security findings and measured evidence must remain accurate. Do not remove a known limitation, quarantine, review prerequisite or launch constraint without the evidence and approval required by the owning procedure.

## Development setup

### Python services

Coresome's services target Python 3. The control plane and most tests use the standard library. PostgreSQL integration uses the pinned dependency in [requirements-postgres.txt](requirements-postgres.txt).

Run the backend suite from the repository root:

~~~bash
python3 -m unittest discover -s tests
~~~

An isolated PostgreSQL 17 environment is required for the PostgreSQL-only integration cases. The base suite reports those cases as optional skips when the environment is absent; a PostgreSQL-affecting change must run them in an isolated database before deployment.

### Frontend

Install the pinned Node dependencies and run validation:

~~~bash
npm --prefix web ci
npm --prefix web run docs:validate
npm --prefix web run build
npm --prefix web run test:phase8-docs
~~~

The production build covers the commercial frontend and browser workspace. Documentation changes must also pass the browser route, search, theme and responsive checks.

### Public SSH

The public SSH broker is a Go module under `public_ssh/`:

~~~bash
cd public_ssh
go mod verify
go test ./...
go vet ./...
~~~

Do not deploy a Go source change when the toolchain required by that module is unavailable and the existing binary has not otherwise been rebuilt and verified.

## Change process

1. **Define the behavior.** State the problem, affected users or operators, accepted evidence and rollback boundary.
2. **Keep the change focused.** Put reusable automation in `scripts/` and non-secret configuration templates in version control.
3. **Implement with invariants.** Preserve atomicity, idempotency, ownership and cleanup. Do not add host-specific constants to customer logic.
4. **Test the failure paths.** Cover concurrency, retries, cancellation, reconciliation, authorization and cleanup where they apply.
5. **Update documentation.** Matching public, architecture, security and operations documents move with behavior changes.
6. **Validate the release.** Run the relevant backend, PostgreSQL, frontend, browser and documentation checks. Report unexecuted tests as unexecuted.
7. **Prepare recovery.** Record the current release, backup status, rollback target and services that must remain untouched.
8. **Deploy narrowly.** Restart only the changed service or replace only the affected immutable release. Verify customer, financial, fleet and protected-service invariants afterward.
9. **Record evidence.** Store sanitized measured results in `docs/evidence/` and update the owning report or runbook.

A deployment must never include a broad cleanup, global firewall rewrite, unplanned kernel/driver update or unrelated service restart.

## Documentation contributions

The public documentation portal is source-controlled under `web/src/docs/`. Internal engineering documents, security evidence, operations runbooks and historical reports stay under `docs/` and are not bundled into the public portal.

Use these standards:

- [Documentation style guide](docs/DOCUMENTATION_STYLE_GUIDE.md)
- [Documentation contribution guide](docs/DOCUMENTATION_CONTRIBUTING.md)
- [Documentation index](docs/DOCUMENTATION_INDEX.md)

Public content must not include:

- private IP addresses, hostnames, GPU UUIDs or internal access steps;
- internal phase labels or launch-gate implementation labels;
- credentials, secret names that reveal a workable path or session values;
- customer identities, billing data, invoice contents or workspace files;
- retired funding language or unsupported security, availability or certification claims.

Run:

~~~bash
npm --prefix web run docs:validate
npm --prefix web run build
npm --prefix web run test:phase8-docs
python3 scripts/docs/validate_repository_docs.py
python3 scripts/legal/validate_legal_package.py
~~~

With Mermaid CLI and network access available, run the repository validator with `--check-mermaid --check-external` before a repository-presentation release. Documentation is not approved solely because Markdown renders.

## Security contributions

Never include real credentials or customer data in an issue, pull request, test fixture, screenshot or log. Use synthetic values and remove sensitive paths.

Report a vulnerability privately to `support@coresome.eu` with:

- affected component and potential impact;
- UTC time and minimal reproduction;
- sanitized request or response;
- whether customer or infrastructure data could be affected;
- a safe contact method.

Do not publish exploit details, test another account, disrupt a workload or continue testing after confirming harmful access.

Security-relevant changes may require a deeper review than ordinary feature changes. Internal automated tests, live acceptance and vulnerability scans do not replace an independent assessment.

## Pull request expectations

A reviewable change should explain:

- the concrete problem and affected behavior;
- the implemented outcome and preserved invariants;
- risks and rollback;
- public or internal documentation changed;
- validation commands and measured results;
- checks that were unavailable or intentionally not executed.

Keep commits atomic and messages direct. Do not rewrite Git history or change repository visibility as part of routine work. Commit only after the relevant verification succeeds, then push to the configured `main` branch.

## Model qualification evidence

Record the immutable model revision, redistribution license, signed image digest and host-resolved image ID before using the internal qualification path. Save post-cleanup measurements for inference or generation, including precision, GPU count, placement mode, memory, output validity and dropped unauthenticated requests where applicable. A startup check cannot qualify a workload. Record which miner IDs stayed unchanged and confirm that test claims and usage intervals closed.

For code that changes the catalog or wizard, run the signed quote and lifecycle browser fixture and check the public catalog in both themes. Keep test prompts, screenshots and artifacts synthetic. See the [qualification matrix](docs/MODEL_QUALIFICATION_MATRIX.md) and [frontend architecture](docs/FRONTEND_ARCHITECTURE.md).

## Licensing and ownership

Repository ownership notices and any license terms already in force must be preserved. Do not add a new license or transfer ownership permissions as part of an ordinary contribution.
