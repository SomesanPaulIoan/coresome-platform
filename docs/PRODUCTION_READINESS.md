# Coresome Production Readiness

Date: 2026-12-25 UTC

Internal production acceptance passed. Approved-account compute, workspace access and commerce are operational under the documented boundaries. Unrestricted multi-tenant operation and hardware-sanitization-sensitive workloads are not approved.

The detailed release boundary is [PHASE_15_CLOSED_BETA_READINESS.md](PHASE_15_CLOSED_BETA_READINESS.md). The measured results are summarized in [PRODUCTION_ACCEPTANCE.md](PRODUCTION_ACCEPTANCE.md).

## Current operating state

| Capability | State |
| --- | --- |
| Public website and documentation | Live |
| Invitation-only approved accounts | Operational |
| Four-host, 20-GPU compute fleet | Online and accepted |
| Exact CDI and hardened native containers | Accepted |
| Browser terminal, File Manager, Jupyter and guided apps | Accepted |
| Public SSH, SCP and SFTP | Accepted |
| Approved-account global checkout and SmartBill invoicing | Active |
| Public same-origin administrator UI/API | Active with server-side role, MFA, fresh step-up and private recovery path |
| Encrypted backup and restore | Verified |
| Internal production acceptance | Passed |
| Public registration | Disabled |
| Sanitization-sensitive workloads | Prohibited |
| Independent security assessment | Not completed |
| High availability | Not implemented or claimed |

## Required external steps

### Independent assurance

Commission and record a review of:

- shared Linux kernel, rootful container daemon and NVIDIA driver;
- native CDI and exact UUID isolation;
- public SSH, workspace gateway, File Manager and separate Jupyter origin;
- customer network/egress isolation;
- shared service-host and PostgreSQL failure domain;
- registry and signing-key separation;
- public-scale transfer and abuse controls.

The reviewer must record scope, findings, severity, remediation and retest evidence. Automated tests and this acceptance do not substitute for that review.

### Risk and workload acceptance

The owner must explicitly decide:

- whether the documented shared-kernel/NVIDIA boundary is acceptable for the first customer cohort;
- the maximum workload sensitivity permitted in that cohort;
- whether email alerting is sufficient or independent paging and secondary coverage are required.

### Credential hygiene

Purelymail replacement app passwords have not yet been installed and verified. Use the protected installers and verify outbound and inbound behavior before revoking any working old credential.

## Non-negotiable current limits

### GPU reuse

All 20 GPUs remain `qualified_unsanitized`. Container termination does not prove hardware erasure. Workloads requiring verified GPU memory sanitization are prohibited until a supported reset/sanitization procedure is qualified on isolated hardware and independently evaluated.

### Shared host trust boundary

Native containers share the host kernel, rootful daemon and NVIDIA driver. Authorized and normal-operation isolation does not eliminate kernel, runtime or driver compromise. The platform is not advertised as VM-isolated.

### Availability

The scheduler, application services and PostgreSQL share one service-host failure domain. Backups support recovery, not automatic failover. Customer workspaces are local and have no automatic cross-host recovery.

### Monitoring

Email delivery is verified. No independent pager or secondary on-call rotation exists.

### Data plane

Browser and SSH transfer sessions share the current service host. A dedicated authenticated data gateway is required before bulk-transfer capacity becomes a public-scale bottleneck.

## Readiness decision

The next step is external review and owner risk acceptance, not another development phase or infrastructure purchase. Keep public registration, sanitization-sensitive workloads and claims of certification, high availability or hardware sanitization disabled until the corresponding evidence exists.
