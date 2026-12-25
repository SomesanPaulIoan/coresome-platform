---
document_id: COR-SEC
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/shared-responsibility-security-policy
---

# Coresome Shared Responsibility and Security Policy

## 1. Purpose

Security is divided between the infrastructure and controls Coresome operates
and the credentials, applications, data and configurations the customer
controls. This Policy describes the current native-container architecture and
its known trust boundary in plain language. It does not claim independent
certification, absolute isolation, verified GPU hardware sanitization or
suitability for sensitive regulated workloads.

## 2. Coresome responsibilities

Coresome is responsible for:

- physical GPU rig ownership and host operating-system administration;
- scheduler, allocation, provisioning, Stop, Start, Restart and Terminate
  correctness;
- exact NVIDIA GPU assignment by stable UUID and rejection of an unexpected
  device set;
- the implemented container, seccomp, AppArmor, capability, mount, namespace,
  resource and no-new-privileges controls;
- network policy that separates customers and blocks access to host services,
  private networks, link-local metadata and other Instances;
- encrypted local Workspace storage, quota enforcement and controlled deletion;
- authenticated account, administrative and workhorse access paths;
- hashing of secrets, CSRF protection, revocation, audit and abuse detection;
- controlled catalog image identity, qualification, signed-artifact checks and
  supply-chain gates where enabled;
- host, platform and provider incident monitoring, response and recovery;
- protection of backups, encryption keys and service credentials; and
- communication and compensation assessment for confirmed Coresome failures.

Ordinary customer lifecycle actions must not restart the host or NVIDIA driver,
interrupt mining on unallocated GPUs or change unrelated customer containers
and GPU power settings. Security emergencies may require proportionate action
under incident response.

## 3. Customer responsibilities

The customer is responsible for:

- protecting its password, browser session, SSH private keys, API credentials,
  model tokens and application secrets;
- managing authorised users and revoking access when a person or key should no
  longer have it;
- selecting lawful, properly licensed and compatible software, datasets,
  models and packages;
- patching, configuring and testing the applications and libraries it installs
  inside its environment;
- configuring its own authentication, encryption, access control and backups;
- controlling any service it exposes inside its environment and not creating
  unauthorised public ingress;
- independently backing up code, models, checkpoints and datasets;
- determining whether regulated, confidential or special-category data may be
  processed under the implemented shared-kernel boundary; and
- reporting suspected isolation failures, compromise or abuse promptly.

The customer must not rely on container isolation as a substitute for legal,
regulatory or contractual duties that require a stronger architecture.

## 4. Native-container architecture

Each customer compute workload runs in a native Linux Docker container on a
physical GPU host. Customer GPUs are injected by explicit `nvidia.com/gpu` CDI
device names using the exact qualified UUID. A customer container is not given
the `all` GPU selector and does not share a mining container. At most one
independent mining container runs for each unallocated physical GPU.

The customer container receives only the accepted CPU, memory, swap, PID and
storage limits. The root and platform paths are read-only; durable writable
files belong under quota-controlled `/workspace`. The runtime uses the
documented minimum capability allowlist, Docker's built-in seccomp profile,
`docker-default` AppArmor and `no-new-privileges`. Mounts, namespaces, OOM
priority, tmpfs, network, SSH compatibility shim, forced session wrapper and
forwarding denials are inspected before an Instance is declared `READY` or
started again.

The browser gateway, public SSH gateway, Jupyter bridge and File Manager use
deployment- and tool-scoped authorization. One-time connection grants are
short-lived and consumed once. Sessions are revoked on logout, suspension,
Stop, Restart, Terminate, expiry and service failure. Jupyter runs inside the
workload on loopback with authentication and a distinct origin; its secret is
not put in browser JavaScript, a reusable URL, logs or screenshots.

## 5. Shared kernel and NVIDIA trust boundary

The container engine uses the host Linux kernel and NVIDIA host driver. All
containers on a host therefore depend on the kernel, container runtime, GPU
driver, CUDA/NVIDIA runtime and host management security. A container escape,
kernel vulnerability, driver vulnerability or privilege-escalation defect
could break tenant isolation despite the configured controls.

The current baseline is therefore a shared-kernel, rootful-Docker trust model.
It is not a virtual machine boundary and has not passed an independent public
multi-tenant security review. Rootless Docker was tested as a separate
alternative but is not the fleet baseline because the observed configuration
exposed an unconfined component and lacked block-I/O controls. gVisor/nvproxy
was rejected for customer GPUs after an exact-device test exposed all host
GPUs. Neither alternative is offered as a hidden security layer.

This limitation means Coresome does not promise that a compromised in-container
kernel or driver exploit can never reach host memory, another workload or a
device outside the requested UUID set. The product's controls reduce risk and
are tested, but they do not remove the trust boundary. The public multi-tenant
launch remains subject to independent review and explicit owner risk acceptance.

## 6. Shared PCIe and IOMMU topology

Physical GPUs may share an IOMMU group or a bifurcated PCIe slot. A native
Linux container can receive exact GPU nodes while the host retains the PCIe
topology. Sharing an IOMMU group or slot does not, by itself, disqualify a
native Linux workload from scheduler use; topology is recorded for placement,
reset analysis and future virtual-machine isolation decisions.

PCIe reset capability, including `FLReset+` or a Linux reset method, is
evidence about a device capability and not a safety guarantee. Resetting one
GPU can affect an adjacent device in the same bus/reset dependency. Coresome
does not run `nvidia-smi --gpu-reset`, bus resets, sysfs PCI resets or driver
unload on production mining rigs.

## 7. GPU memory and hardware sanitization

Container deletion, successful CUDA allocation, power-cycle of an application,
a clean `nvidia-smi` result or a failed memory-marker recovery scan is not
proof that GPU memory, device state or an adjacent device has been sanitized.
NVIDIA requires a supported reset or sanitization procedure before reassignment
in a sanitization-sensitive environment.

Until a supported procedure is implemented, validated on isolated canary
hardware and independently evaluated, Coresome prohibits workloads needing
verified hardware erase or sanitization. The prohibition applies even when
the standard container and LUKS storage controls are active. Coresome does not
represent that encrypted Workspace storage sanitizes GPU memory, model state or
host caches.

## 8. Network and browser-workspace security

Customer Internet egress is restricted to approved TCP/UDP 80 and 443 paths
through Docker DNS. Direct public DNS, loopback, RFC1918, Tailscale/CGNAT,
link-local metadata, multicast, host services and other Instances are blocked;
established responses are allowed. Per-Instance network rate enforcement is
removed on Stop or Terminate. Abuse events do not by themselves release GPU,
storage, CPU, memory or port ownership.

Browser workspace access uses a one-time fragment grant, an explicit
deployment-and-tool path, a scoped HttpOnly cookie and CSRF protection. No
reusable credential is intentionally placed in a URL or access log. The
gateway does not record terminal input/output, Jupyter traffic or customer file
contents. Customers remain responsible for data they intentionally expose
through their own applications or download to their own devices.

## 9. Account and administrative security

Customer passwords are stored as non-reversible hashes. Session, CSRF,
invitation, reset and verification secrets are protected by scope, expiry,
revocation and server-side validation where applicable. Administrative access
is separate from customer access and uses role checks, audit events and TOTP
multi-factor authentication for privileged operations.

Customers must use unique passwords, keep recovery email secure, remove
unused SSH keys and report suspicious events. Coresome may revoke sessions,
keys and grants or restrict an Account when compromise is suspected.

## 10. Backups, retention and recovery

Coresome protects database, configuration and recovery evidence with encrypted
backups kept outside the public VPS where designed. The backup key has a
separate control boundary and does not enter Git or the public control plane.
The restoration drill verifies the encrypted snapshot, database integrity and
controller start before reporting success.

Platform recovery backups are not a customer Workspace backup service.
Customers must retain and test independent copies of important files and
know that Terminate destroys the selected Workspace and its encryption key.

## 11. Incident reporting and no certification claim

Report suspected cross-account access or platform compromise immediately to
`support@coresome.eu` using the Vulnerability Disclosure Policy. Include safe
metadata and never attach secrets or another person's data. Coresome may take
immediate containment action, preserve minimal evidence and coordinate notice
with the customer and any authority. Response times are not guaranteed.

Automated tests, browser acceptance, a penetration attempt, internal reviews
or operational monitoring are not an independent security audit or
certification. Coresome does not claim ISO 27001, SOC 2, PCI DSS, HIPAA, a
government approval or equivalent status. A future certification will be
described only after its accurate scope, issuer, date and current validity
have been independently verified.
