# Coresome Capability Roadmap

This roadmap describes capability areas rather than development phases. Completed phase reports remain available as historical evidence in the [documentation index](DOCUMENTATION_INDEX.md).

## Operating now

### Core compute

- Four self-managed GPU hosts and 20 qualified NVIDIA GPUs.
- Exact single-GPU and same-host multi-GPU scheduling.
- PostgreSQL transaction, constraint and fence enforcement.
- Native CDI device allocation and hardened container profile v3.
- Independent per-GPU mining for idle capacity.

### Customer platform

- Public website and documentation.
- Invitation-only, approval-gated accounts.
- GPU and application catalogs generated from authoritative data.
- One backend pricing and standard-package policy.
- Deployment, Stop, Start, Restart and Terminate lifecycle.
- Browser terminal, File Manager, JupyterLab and guided AI applications.
- Public SSH, SCP and SFTP without forwarding tunnels.

### Data and finance

- LUKS2-encrypted local workspaces with hard quotas.
- Stop/Start file persistence and permanent deletion on Terminate.
- Verified paid and promotional ledgers with exact arithmetic.
- Revolut Hosted Checkout and signed webhook reconciliation.
- SmartBill `CORE` invoices with original PDF retrieval and email delivery.
- RON and USD currency policy with global checkout for approved accounts.

### Operations and assurance

- Administrator TOTP MFA, support, audit and operational controls.
- GPU, service, database, payment and backup monitoring.
- Encrypted off-host backup, verified restore and second ciphertext copy.
- Internal 20-instance production acceptance and lifecycle evidence.
- Automated regression, supply-chain and secret scans.

## Before unrestricted customer access

The following capabilities remain prerequisites or qualifications, not roadmap claims:

1. Independent security assessment of the shared-kernel, rootful-Docker, NVIDIA driver/CDI, public SSH, workspace gateway, file paths and network boundary.
2. Explicit owner decision on residual risk and permitted workload sensitivity.
3. Supported GPU reset/sanitization qualification for workloads that require verified hardware erasure.
4. Independent paging and a secondary on-call rotation.
5. Completion of the verify-before-revoke email credential rotation.
6. Independent review of public ingress, edge abuse controls and the current control-host data path.
7. Evaluation of the single-service-host failure domain.

These items are tracked in [PHASE_15_CLOSED_BETA_READINESS.md](PHASE_15_CLOSED_BETA_READINESS.md). They are not development phases and do not imply that the current platform is unready for its approved-account scope.

## Next engineering priorities

### Reliability

- Define recovery objectives for the service plane.
- Add redundant application/database deployment with tested failover before making HA claims.
- Add independent paging and second monitoring failure domain.
- Increase automated reconciliation coverage for service and provider failures.

### Scale

- Qualify additional hosts through the existing inventory and qualification pipeline.
- Move large customer transfers to an authenticated, deployment-scoped data service.
- Add aggregate bandwidth and abuse controls measured at target concurrency.
- Continue exact per-host topology qualification before widening GPU counts.

### Product completeness

- Design a scoped customer automation API, credential rotation and SDK if customer demand warrants it.
- Evaluate persistent or network storage without weakening current local-storage lifecycle guarantees.
- Qualify additional models and acceleration packages with measured, architecture-specific evidence.
- Support external hosts or locations only through the same scheduler, fencing and finance invariants.

## Deliberately deferred

- Public Docker, database, mining, scheduler or administrative APIs.
- Shared-kernel workloads that require verified GPU memory erase.
- Cross-host automatic migration of local workspaces.
- Centralized NAS dependency for local instance correctness.
- Kubernetes or a service mesh without a measured operational need.
- Public registration, geographical allowlists or an alternative funding mode.
- Claims of certification, hardware sanitization, high availability or uptime without separate evidence.

## Planning rule

A capability is current only when it is implemented, validated and documented as available. Direction may be discussed, but it is not included in the supported product, security claim or price until its acceptance evidence exists.
