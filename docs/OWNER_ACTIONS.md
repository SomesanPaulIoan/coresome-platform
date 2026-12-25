# Current Owner and Prerequisite Actions

Reviewed: 2026-12-25 UTC

Internal operational acceptance is complete. The remaining actions below are external review, governance or operational choices. They do not require another development phase.

## Required before unrestricted access

1. **Commission and record an independent security review** covering the shared kernel, rootful Docker, NVIDIA driver/CDI, public SSH, workspace gateway, File Manager, Jupyter origin, tenant egress and service-host boundary.
2. **Record explicit residual-risk acceptance** for the permitted first-cohort workload sensitivity and shared-kernel/NVIDIA trust boundary.
3. **Complete Purelymail verify-before-revoke rotation** for the five identities using the protected installers. Do not revoke a working credential until its replacement delivers and inbound verification passes.
4. **Decide on paging coverage:** either accept the documented single email on-call model for the controlled cohort or add an independent pager and secondary rotation.
5. **Keep sanitization-sensitive workloads prohibited** until a supported reset/sanitization procedure is qualified and evaluated.

## Governance choices before larger scale

- Approve redundant service, database and monitoring failure domains before making availability claims.
- Approve a dedicated authenticated data gateway before bulk transfer outgrows the shared service host.
- Define privacy retention periods and recovery objectives applicable to the chosen commercial scope.
- Keep public registration disabled until the owner explicitly approves that change and its abuse controls.

## Invitation program

The `founding-beta-001` campaign is currently `DISABLED` with zero issued invitations and zero grants. Its configured limits are:

- 20 unique invitations and 20 redemptions;
- USD 10.00 credit per redemption;
- 30-day invitation and credit validity;
- USD 200.00 maximum cumulative face value.

Do not activate or distribute invitations until the security and residual-risk actions above are recorded. Invitation links are single-use secrets and must never enter Git, reports or screenshots.

## Explicitly complete or deferred

- Internal production acceptance: **complete**.
- Full automated, live lifecycle, billing and backup acceptance: **complete**.
- Active template supply-chain qualification: **complete for the recorded production set**.
- Payment checkout and invoice operation for approved accounts: **active**.
- Public registration: **disabled**.
- Hostile multi-tenancy: **not approved**.
- High availability: **not implemented and not claimed**.

The exact evidence and remaining limitations are in [PHASE_15_CLOSED_BETA_READINESS.md](PHASE_15_CLOSED_BETA_READINESS.md).
