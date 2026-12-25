# Documentation and Repository Modernization Report

Date: 2026-12-25 UTC  
Primary documentation release commit: `ac392fb`  
Status: **deployed and live-verified**

This release aligned Coresome's public documentation, engineering reference, security records, repository presentation and deployment validation with the current production platform and the 2026-12-25 internal production-acceptance evidence.

## Outcome

The repository now presents Coresome as a complete, owner-operated GPU cloud platform. The main README is no longer a phase-by-phase development log. Current product behavior is separated from future direction, historical release reports and measured evidence.

The deployed public documentation remains available at:

- [coresome.eu](https://coresome.eu)
- [Documentation](https://coresome.eu/docs)
- [Security model](https://coresome.eu/docs/security-model)
- [Legal Centre](https://coresome.eu/legal-center)

## Documents rewritten or created

### Repository presentation

- [README.md](../README.md) was rewritten around mission, product capabilities, architecture, orchestration, workspace access, isolation, security, payments, APIs, supported environments, observability, reliability, scale, validation and documentation standards.
- [ARCHITECTURE.md](../ARCHITECTURE.md) now describes the current service topology, allocation sequence, resource model, storage, mining independence, workspace access, finance, recovery, trust boundaries and scale model.
- [SECURITY.md](../SECURITY.md) now provides a cohesive threat model, defense-in-depth description, implemented controls, payment and supply-chain security, data recovery and assurance status.
- [CONTRIBUTING.md](../CONTRIBUTING.md) defines the permanent engineering invariants, validation commands, documentation boundaries, security reporting and release expectations.
- [Documentation index](DOCUMENTATION_INDEX.md) separates public, current engineering, operations, security, historical and evidence records.

### Current engineering references

The following authoritative references were rewritten to match PostgreSQL, current container profile v3, current workspace/SSH behavior, approved-account commerce, exact CDI allocation and current readiness:

- architecture, control plane and orchestrator;
- scheduler-adjacent infrastructure, host agent and service-host deployment;
- instance, storage and mining lifecycle;
- container, tenant and network security;
- public SSH-adjacent gateway, browser workspace, File Manager and Jupyter access;
- commercial platform, customer API, authentication and customer experience;
- pricing, billing lifecycle, payment architecture, financial ledger and invoicing;
- monitoring, backup/recovery, infrastructure inventory and frontend architecture;
- production configuration, public readiness, commercial readiness and owner actions;
- internal engineering handbook, operations index and ownership guide.

Current status is summarized in [PRODUCTION_ACCEPTANCE.md](PRODUCTION_ACCEPTANCE.md) and [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md). Historical phase reports remain intact as evidence and are not treated as current authority.

### Public documentation

The public documentation portal retains its 38-article, nine-category inventory. All articles were reviewed against current behavior and the public-content boundary. Changes include:

- a comprehensive [Security model and isolation boundaries](https://coresome.eu/docs/security-model) covering container, GPU, infrastructure, application, payment, supply-chain, data and recovery controls;
- up-to-date global billing and tax-policy wording;
- updated architecture, platform, storage and shared-responsibility descriptions;
- removal of internal phase, readiness-gate, private-network and implementation terminology from rendered product pages;
- removal of internal-only capacity presentation from the public GPU marketplace and status page;
- replacement of internal access wording in the private admin entry experience;
- public pricing, model and calculator views derived from live backend endpoints;
- regenerated article data, search records and sitemap including the Legal Centre route.

## Outdated content replaced

The change removes or marks historical:

- Phase-by-phase primary product presentation and Phase 3D feature framing;
- SQLite WAL descriptions that no longer describe the production authority;
- obsolete simulated-funding language and pre-activation payment status;
- statements that native Docker is the only internal boundary for all phases of product development;
- optional or pending payment/invoicing descriptions superseded by the active approved-account workflow;
- stale private addresses and exact internal access details in current architecture and deployment references;
- outdated capacity and qualification summaries superseded by 20-GPU acceptance;
- stale launch language in public marketing, status and legal-shell copy;
- obsolete sitemap counts in local and live documentation browser tests.

## Architecture diagrams

Six Mermaid diagrams were added or redesigned in repository-facing documentation:

1. platform infrastructure flow;
2. service system context;
3. allocation and provisioning sequence;
4. financial verification path;
5. trust-boundary layers;
6. workload and scheduler trust boundary.

All six rendered successfully with Mermaid CLI 11.12.0. The public portal continues to use its original accessible SVG architecture and lifecycle diagrams, which render without a client-side Mermaid dependency.

## Validation

| Check | Result |
| --- | --- |
| Public documentation build | 38 articles, 9 categories, 300 headed sections |
| Search index | 38 generated records |
| Sitemap | 55 unique live URLs |
| Code examples | 57 blocks syntax-validated |
| Repository Markdown | 247 files, 709 relative links |
| Public-boundary documents | 42 scanned |
| Mermaid | 6 diagrams rendered with Mermaid CLI |
| External links | Current public/repository links returned success |
| Legal package | 15 document pairs and 30 staged language versions passed |
| Frontend build | TypeScript, commercial and workspace production bundles passed |
| Documentation browser suite | 15/15 checks passed; desktop/mobile and light/dark |
| Legal-centre browser suite | Passed |
| Live documentation suite | 10/10 checks passed across all live routes |
| Targeted live content check | Security, architecture, pricing, status and Legal Centre passed |
| Python suite | 464 run: 454 passed, 10 optional PostgreSQL skips, 0 failed |
| Isolated PostgreSQL 17 | 10/10 passed |
| npm audit | 0 vulnerabilities |
| Trivy repository scan | 0 HIGH/CRITICAL vulnerabilities, 0 secrets |
| Built-bundle confidentiality scan | 34 files scanned, 0 findings |

The 10 Python PostgreSQL skips in the base run were separately executed against a disposable PostgreSQL 17 container with psycopg 3.2.13 and all 10 passed. The disposable container was stopped after the run.

## Deployment

Release identity: `docs-modernization-ac392fb-20261225`  
Completed: 2026-12-25T17:01:45Z

Deployment was static-only:

- only the commercial frontend release symlink changed;
- no systemd service was restarted;
- the workspace gateway and public SSH release identities were preserved;
- protected co-hosted container identities were unchanged;
- active instance and GPU-claim state was unchanged;
- the financial snapshot was unchanged;
- a verified encrypted all-service backup was checked before the switch;
- the served frontend entry asset matched the local production build;
- public homepage, documentation, security model, Legal Centre, sitemap, public APIs and protected websites remained HTTP 200.

Post-deployment production status reported four of four hosts online, 20 GPUs installed, zero reserved or rented GPUs and healthy control, API and agent services.

## Repository metadata note

The repository's tracked presentation is current. A GitHub repository description/topic change requires a GitHub API token or interactive account settings access, which was not available in the execution environment. The recommended metadata is:

- Description: "Owner-operated GPU cloud for dedicated NVIDIA compute, encrypted workspaces and production AI workloads."
- Homepage: `https://coresome.eu`
- Topics: `gpu-cloud`, `nvidia`, `cuda`, `ai-infrastructure`, `pytorch`, `vllm`, `gpu-computing`, `cloud-infrastructure`, `jupyterlab`, `python`.

The existing software license and ownership notices were preserved. Repository visibility and Git history were not changed.
