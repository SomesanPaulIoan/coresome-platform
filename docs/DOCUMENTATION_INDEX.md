# Coresome Documentation Index

Use this index to distinguish public product material, current engineering authority, operational procedures, security records, historical releases and measured evidence.

## Documentation boundaries

| Class | Location | Audience | Authority |
| --- | --- | --- | --- |
| Public product and customer documentation | `web/src/docs/content/` and `https://coresome.eu/docs` | Customers and prospective users | Current product behavior |
| Repository presentation | `README.md`, `ARCHITECTURE.md`, `SECURITY.md`, `CONTRIBUTING.md` | Engineers, reviewers and technical buyers | Concise current overview |
| Current engineering reference | Top-level docs linked below | Engineers and operators | Current implementation and architecture |
| Operations runbooks | `docs/internal/OPERATIONS_INDEX.md` and linked procedures | On-call operators | Current controlled procedures |
| Security records | `SECURITY_*.md`, `THREAT_MODEL.md`, `GPU_SANITIZATION_*.md` | Engineers and external reviewers | Controls, findings and residual risk |
| Historical release reports | `PHASE_*.md` and `PHASE_*_REPORT.md` | Engineers and reviewers | Evidence at that release; subordinate to newer acceptance |
| Sanitized measured evidence | `docs/evidence/` and `screenshots/` | Reviewers | Data supporting recorded claims |
| Active operational inventory | Controlled private records | Authorized operators | Live infrastructure state; never duplicated into public docs |

No secret, customer file, decrypted backup or customer credential belongs in any documentation class.

## Current authority

Read these first:

1. [Production acceptance](PRODUCTION_ACCEPTANCE.md) — verified four-host, 20-GPU production path, lifecycle, files, finance, backup and recovery.
2. [Production readiness](PRODUCTION_READINESS.md) — current operating state, external prerequisites and prohibited workloads.
3. [Architecture](ARCHITECTURE.md) — current services, authority, scheduler, runtime, storage, finance and scale.
4. [Security architecture](SECURITY_ARCHITECTURE.md) and [security controls](SECURITY.md) — implemented boundaries and assurance position.
5. [Threat model](THREAT_MODEL.md) and [risk register](SECURITY_RISK_REGISTER.md) — threats, mitigations and residual risk.
6. [Payment architecture](PAYMENT_ARCHITECTURE.md) — approved-account global checkout, ledger, invoices and provider verification.
7. [Engineering handbook](internal/ENGINEERING_HANDBOOK.md) and [operations index](internal/OPERATIONS_INDEX.md) — maintenance and deployment.
8. [Documentation modernization report](DOCUMENTATION_MODERNIZATION_REPORT_2026-12-25.md) — current repository rewrite, validation and static deployment evidence.

## Founding Beta releases

- [GPU Cloud, showcase and early access](PHASE_26_1_RELEASE.md) covers the commercial release, signed-out and owner acceptance, remaining media approvals and recovery.

- [Public homepage and installed fleet](PHASE_26_HOMEPAGE_RELEASE.md) covers the hardware audit, media provenance, browser checks, performance and static rollback.
- [Creator Studio continuation and export](PHASE_25_4_CREATOR_STUDIO_REPORT.md) records measured production workflows and model boundaries.
- [Commercial activation and limitations](PHASE_24_3_FINAL_COMMERCIAL_ACTIVATION_REPORT.md) records the approved customer scope and qualification results.

## Public documentation portal

The public inventory is defined by `web/src/docs/manifest.json` and built by `scripts/docs/build_docs.py`. Live routes are under [coresome.eu/docs](https://coresome.eu/docs).

| Category | Articles |
| --- | --- |
| Getting started | [Introduction](https://coresome.eu/docs/introduction), [Quickstart](https://coresome.eu/docs/quickstart), [Account security](https://coresome.eu/docs/account-security), [Credits and pricing](https://coresome.eu/docs/credits-and-pricing), [First instance](https://coresome.eu/docs/first-instance) |
| GPU compute | [Platform architecture](https://coresome.eu/docs/platform-architecture), [GPU families](https://coresome.eu/docs/gpu-families), [Scheduling and allocation](https://coresome.eu/docs/scheduling-and-allocation), [Instance lifecycle](https://coresome.eu/docs/instance-lifecycle), [Storage and persistence](https://coresome.eu/docs/storage-and-persistence) |
| Connect and work | [Public SSH](https://coresome.eu/docs/public-ssh), [Desktop SSH tools](https://coresome.eu/docs/desktop-ssh-tools), [Browser workspace](https://coresome.eu/docs/browser-workspace), [File Manager](https://coresome.eu/docs/file-manager) |
| AI and ML guides | [PyTorch and CUDA](https://coresome.eu/docs/pytorch-cuda), [vLLM](https://coresome.eu/docs/vllm), [Ollama](https://coresome.eu/docs/ollama), [ComfyUI](https://coresome.eu/docs/comfyui), [Video generation](https://coresome.eu/docs/video-generation), [Fine-tuning](https://coresome.eu/docs/fine-tuning), [Audio transcription](https://coresome.eu/docs/audio-transcription), [JupyterLab](https://coresome.eu/docs/jupyterlab) |
| Models and benchmarks | [Model catalog](https://coresome.eu/docs/model-catalog), [Benchmark methodology](https://coresome.eu/docs/benchmark-methodology) |
| Billing | [Billing and payments](https://coresome.eu/docs/billing-payments), [Invoices](https://coresome.eu/docs/invoices), [Promotional credits](https://coresome.eu/docs/promotional-credits), [Pricing calculator](https://coresome.eu/docs/pricing-calculator) |
| Developer reference | [Public API](https://coresome.eu/docs/public-api), [API authentication](https://coresome.eu/docs/api-authentication), [Glossary](https://coresome.eu/docs/glossary) |
| Security and trust | [Security model](https://coresome.eu/docs/security-model), [Responsible disclosure](https://coresome.eu/docs/responsible-disclosure), [Shared responsibility](https://coresome.eu/docs/shared-responsibility) |
| Troubleshooting and support | [SSH troubleshooting](https://coresome.eu/docs/ssh-troubleshooting), [CUDA troubleshooting](https://coresome.eu/docs/cuda-troubleshooting), [Billing troubleshooting](https://coresome.eu/docs/billing-troubleshooting), [Support](https://coresome.eu/docs/support) |

The site also publishes the [Legal Centre](https://coresome.eu/legal-center), individual legal and retention pages, service status and company information. The current effective legal version is implemented by the commercial frontend and legal records; it is separate from the counsel-review draft package in `docs/legal/`.

The legal draft package under `docs/legal/` is staged for owner and Romanian legal-counsel review. It is not effective public terms and must pass `scripts/legal/validate_legal_package.py` before publication.

These articles contain no host addresses, private management names, GPU UUIDs, phase labels or customer data. Public facts are checked by the documentation boundary scanner and rendered-page browser tests.

## Current architecture and engineering

| Document | Purpose |
| --- | --- |
| [Repository architecture](../ARCHITECTURE.md) | Concise system overview and provisioning flow |
| [Platform architecture](ARCHITECTURE.md) | Engineering topology, authority and service boundaries |
| [Infrastructure](INFRASTRUCTURE.md) | Sanitized fleet and service-host overview |
| [GPU scheduler](GPU_SCHEDULER.md) | Placement, atomicity, capacity and fairness |
| [Host agent](HOST_AGENT.md) | Enrollment, commands, reconciliation and mining |
| [Instance lifecycle](INSTANCE_LIFECYCLE.md) | Preparation, readiness, Stop, Start, Restart and Terminate |
| [Storage lifecycle](STORAGE_LIFECYCLE.md) | LUKS2, quota, persistence and cleanup |
| [Templates](TEMPLATE_QUALIFICATION_MATRIX.md) and [models](MODEL_QUALIFICATION_MATRIX.md) | Exact-scope functional qualification |
| [Fleet qualification](FLEET_QUALIFICATION_MATRIX.md) | Physical GPU and topology acceptance |
| [Public SSH architecture](PUBLIC_SSH_ARCHITECTURE.md) | Public ingress, broker and session boundary |
| [Workspace gateway](ACCESS_GATEWAY.md) | Terminal, files, applications and Jupyter access |
| [Commercial platform](COMMERCIAL_PLATFORM.md) | Customer authority, catalog, commerce and isolation |
| [Founding Beta activation](FOUNDING_BETA_ACTIVATION.md) and [invitations](INVITATIONS_AND_PROMOTIONS.md) | Restricted invitation beta, campaign controls, message generator and public-launch boundary |
| [Founder notifications](FOUNDER_NOTIFICATIONS_REPORT.md) | Business-activity notifications, daily digest, reliability controls and production delivery evidence |
| [Payment architecture](PAYMENT_ARCHITECTURE.md) | Checkout, webhooks, ledger, invoices and reconciliation |
| [Customer API](CUSTOMER_API.md) | Public and authenticated application contracts |
| [Frontend architecture](FRONTEND_ARCHITECTURE.md) | Application, routing, state and browser testing |
| [High availability](HIGH_AVAILABILITY_ARCHITECTURE.md) | Current single-domain limit and target architecture |
| [Data gateway](DATA_GATEWAY_ARCHITECTURE.md) | Current transfer path and future dedicated data plane |

## Security and assurance records

| Document | Purpose |
| --- | --- |
| [Repository security overview](../SECURITY.md) | Threat model, controls, supply chain, payments and limitations |
| [Security architecture](SECURITY_ARCHITECTURE.md) | Current engineering controls and evidence map |
| [Security controls](SECURITY.md) | Operational security boundary and residual work |
| [Threat model](THREAT_MODEL.md) | Assets, actors, threats and mitigations |
| [Risk register](SECURITY_RISK_REGISTER.md) | Severity, evidence and disposition |
| [Independent review package](SECURITY_AUDIT_PACKAGE.md) | Scope, routes, tests and decisions for an external reviewer |
| [Security audit checklist](INDEPENDENT_SECURITY_AUDIT_CHECKLIST.md) | Review questions and evidence expectations |
| [Container security](CONTAINER_SECURITY.md) | Measured native-runtime profile and rejected alternatives |
| [Tenant isolation matrix](TENANT_ISOLATION_MATRIX.md) | Controls and evidence by tenant boundary |
| [GPU sanitization](GPU_SANITIZATION_MATRIX.md) and [evidence](GPU_SANITIZATION_EVIDENCE.md) | Why GPUs remain unsanitized |
| [Image security assessment](IMAGE_SECURITY_ASSESSMENT.md) | Vulnerability policy and content verification |
| [Backup and disaster recovery](BACKUP_AND_DISASTER_RECOVERY.md) | Encryption, restore verification and failure domains |
| [Security validation evidence](evidence/phase14/security-validation.json) | Final live functional and negative security checks |

## Operations and customer experience

| Document | Purpose |
| --- | --- |
| [Engineering handbook](internal/ENGINEERING_HANDBOOK.md) | Engineer entry map and invariants |
| [Operations index](internal/OPERATIONS_INDEX.md) | Daily, deployment, finance and incident procedures |
| [Ownership and maintenance](internal/OWNERSHIP_AND_MAINTENANCE.md) | Accountability, cadence and source rules |
| [Incident response](INCIDENT_RESPONSE_RUNBOOK.md) | Containment, evidence and recovery |
| [Production configuration](PRODUCTION_CONFIGURATION_CHECKLIST.md) | Current deployed invariants |
| [Public readiness](PUBLIC_LAUNCH_CHECKLIST.md) | Current capability boundary and prerequisites |
| [Commercial readiness](COMMERCIAL_LAUNCH_CHECKLIST.md) | Commerce, catalog and onboarding boundary |
| [Owner actions](OWNER_ACTIONS.md) | Current external decisions |
| [Customer guide](CUSTOMER_GUIDE.md) and [quickstart](CUSTOMER_QUICKSTART.md) | Internal view of the approved-account workflow |
| [Revolut runbook](REVOLUT_PRODUCTION_RUNBOOK.md) and [SmartBill runbook](SMARTBILL_PRODUCTION_RUNBOOK.md) | Provider operations |

## Historical records

Files named `PHASE_*` or `PHASE_*_REPORT.md` preserve the implementation, failures, decisions and evidence of earlier releases. They remain valuable evidence, especially for security qualifications and rejected alternatives.

Important historical datasets include:

- [Operational architecture decision](PHASE_4_ARCHITECTURE_DECISION.md);
- [Container hardening and runtime comparison](PHASE_2A_1_REPORT.md);
- [Security qualification and sanitization attempts](PHASE_5_3_REPORT.md);
- [PostgreSQL cutover](POSTGRESQL_PRODUCTION_CUTOVER.md);
- [Removal of simulated funding](PHASE_7_SIMULATED_FUNDING_REMOVAL_REPORT.md);
- [Commercial launch](PHASE_11_FINAL_COMMERCIAL_LAUNCH_REPORT.md);
- [Global checkout](PHASE_13_UNRESTRICTED_GLOBAL_CHECKOUT.md).

Rules for historical material:

1. Preserve reports and failed evidence; do not rewrite history to appear cleaner.
2. Add a superseding note when a later architecture or deployment replaces a status statement.
3. Never use a historical summary as the current commercial, security or deployment authority.
4. Keep current procedure in an indexed runbook instead of appending new steps indefinitely to an old report.

## Measured evidence

`docs/evidence/` and `screenshots/` contain sanitized evidence tied to release records. The newest production baseline is summarized in [PRODUCTION_ACCEPTANCE.md](PRODUCTION_ACCEPTANCE.md) and backed by the sanitized evidence in `docs/evidence/phase14/`:

- `full-fleet-run-20261225.json` and `full-fleet-acceptance.json`;
- `lifecycle-acceptance.json`;
- `billing-reconciliation.json`;
- `backup-verification.json`;
- `fleet-health.json`;
- `regression-summary.json`;
- `security-validation.json`;
- `cross-account-status.json`;
- `support-acceptance.json`.

Evidence may include aggregate counts, public identifiers and test outcomes. It must not include credentials, session values, private keys, customer files or unredacted personal data.

## Phases 22 and 23 completion

- [Phase 22.2 creative closure](PHASE_22_2_FINAL_CREATIVE_CLOSURE.md)
- [Phase 23.2 inference and training closure](PHASE_23_2_FINAL_INFERENCE_AND_TRAINING_CLOSURE.md)
- [Complete requirements matrix](PHASE_22_23_COMPLETE_REQUIREMENTS_MATRIX.md)
- [Managed inference API release candidate guide](INSTANCE_INFERENCE_API.md)
- [Phase 24 engineering handoff](PHASE_24_HANDOFF.md)

## Documentation maintenance

- [Documentation contribution guide](DOCUMENTATION_CONTRIBUTING.md)
- [Documentation style guide](DOCUMENTATION_STYLE_GUIDE.md)
- [Documentation ownership](internal/OWNERSHIP_AND_MAINTENANCE.md)
- [Contributing](../CONTRIBUTING.md)

After changing public content, regenerate search and sitemap data, validate internal and external links, validate Mermaid diagrams in top-level documents, build both frontend bundles and run browser documentation checks.
