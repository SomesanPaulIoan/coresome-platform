# Public Launch Checklist

Status: **public website and approved-account platform operational; unrestricted hostile multi-tenancy and sanitization-sensitive workloads not approved**

Reviewed: 2026-12-25 UTC
Authority: [PHASE_15_CLOSED_BETA_READINESS.md](PHASE_15_CLOSED_BETA_READINESS.md)

## Scope

Coresome publishes its website, documentation, read-only public catalog and approved-account application at `coresome.eu`. Account activation remains invitation-only and requires approval. The internal production acceptance confirms the approved-account operating path; it does not grant unrestricted customer access or replace independent assurance.

## Verified operating controls

- Public HTTPS and customer SSH routes are fixed and tested on desktop and mobile.
- Public documentation is generated from version-controlled Markdown and validated for routes, links, search, sitemap, examples and responsive themes.
- Registration is invitation-only and creates only a pending, unverified account.
- Compute requires verified email, explicit approval and usable credit.
- Unauthenticated account, billing and deployment APIs fail closed.
- The commercial administrator UI/API is reachable only through the public HTTPS application with server-side administrator, MFA and fresh-MFA checks; infrastructure administration and internal routes remain private.
- Administrator MFA is enrolled; dormant test administrators without MFA were suspended.
- Ordinary customers are denied administrator APIs, and unauthenticated administrator requests fail closed.
- Sensitive administrator writes require a recent MFA confirmation that reuses the current session.
- Browser tools use one-time grants, scoped cookies, exact origin and revocation.
- Public SSH uses exact deployment lookup, per-deployment identity and disabled forwarding.
- Jupyter uses a separate origin and container-private bridge credential.
- Customer workspaces are encrypted, quota-controlled and rooted at `/workspace`.
- Exact GPU allocation, container profile v3, network denial and mining preservation are live-tested.
- Checkout, signed webhooks, provider verification, paid/promotional separation, exact ledger entries and SmartBill `CORE` invoicing are active for approved accounts.
- Public source, generated documentation and production bundles are scanned for private addresses, internal terminology, retired funding terms, customer data and secrets.

## Current accepted capacity

- Four self-managed hosts online.
- 20 physical GPUs commercially qualified.
- 20 simultaneous single-GPU customer instances accepted on the real production path.
- Twenty unique allocations for 1,834.2 seconds with zero duplicate claims.
- Eight simultaneous SSH sessions passed.
- CUDA/PyTorch, File Manager, SCP, SFTP, Web Terminal, JupyterLab, lifecycle, billing, backup and mining restoration passed.
- Final fleet state after acceptance: zero active instances, zero GPU claims and 20/20 independent mining.

## Prerequisites before unrestricted access

### Isolation and assurance

- [ ] Independent security review of the shared-kernel, rootful-Docker, NVIDIA driver/CDI, public SSH, workspace gateway, File Manager, Jupyter and network boundary.
- [ ] Explicit owner acceptance of residual risk and permitted workload sensitivity.
- [ ] Independent evaluation of the browser ingress and customer file data path.
- [ ] Public-scale WAF, DDoS and aggregate abuse response.
- [ ] Verified profile and ingress review appropriate to the selected customer cohort.

### GPU reuse

- [ ] Supported reset/sanitization procedure qualified on isolated hardware.
- [ ] Per-GPU hardware-erase evidence for workloads that require it.
- [ ] Continue prohibiting sanitization-sensitive workloads while GPUs remain `qualified_unsanitized`.

### Monitoring and recovery

- [ ] Independent pager and secondary on-call rotation.
- [ ] A second monitoring failure domain for loss of the external monitor host.
- [ ] Defined availability/recovery objectives and tested failover before any HA claim.
- [ ] Complete Purelymail verify-before-revoke credential replacement.

### Scale and data plane

- [ ] Reviewed authenticated data gateway that removes bulk customer transfer from the shared control host.
- [ ] Measured connection, bandwidth, quota and denial-of-service behavior at target load.
- [ ] Controlled registry/signing-key separation and continuous image rescanning.

## Approval record

| Capability | Current decision |
| --- | --- |
| Public website and documentation | Approved for public access |
| Approved-account compute, SSH, browser workspace and commerce | Operational under invitation/approval policy and documented security boundaries |
| Unrestricted registration | Not approved |
| Hostile multi-tenant or sanitization-sensitive workloads | Not approved |
| Coresome Secure or VM-isolated tier | Not implemented or approved |

Never describe this checklist as an independent security certification.
