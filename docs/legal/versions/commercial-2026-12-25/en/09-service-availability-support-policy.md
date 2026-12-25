---
document_id: COR-AVAIL
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/service-availability-support-policy
---

# Coresome Service Availability and Support Policy

## 1. Service objectives and contractual status

Coresome aims to operate the website, authenticated control experience,
scheduler, private administrative path and qualified GPU infrastructure in a
reliable, secure and transparent manner. These are service objectives. They do
not create a numerical uptime, availability, response-time or recovery-time
guarantee.

No `99.99%`, `99.9%` or other numerical service-level commitment is offered
unless a separately approved written agreement expressly states the measured
scope, calculation, exclusions, service-credit remedy and claim process.
Coresome does not currently advertise such a commitment. Published hardware
capacity is an offer pool, not a promise that the requested combination will
be available at every instant.

Coresome does not promise guaranteed 24/7 human support. The public website,
dashboard and status tools may remain available outside staffed hours, and
automated monitoring may detect incidents, but immediate human response is not
guaranteed. Emergency security work can be required at any time.

## 2. Availability scope

Availability depends on the actual accepted Service, including the selected
host, GPU model, count, topology, driver, image, CPU, RAM, storage and network
qualification. A compatible GPU count alone does not guarantee a deployment
when the required memory, local storage, NUMA or template constraints are
unavailable.

Restart availability is limited to compatible resources on the original
storage host. Coresome does not promise cross-host migration, capacity outside
a qualified host or aggregate VRAM where a workload requires a single GPU
address space.

Availability of a customer application, an external model host, the public
Internet, a package registry, a model download or a third-party API is outside
Coresome's direct control. Coresome's network policy can also restrict a
protocol or destination by design.

## 3. Planned maintenance

Coresome may schedule maintenance for physical hosts, storage, network,
control-plane software, security updates, drivers, runtime images and capacity
rebalancing. Planned maintenance should be announced through the status page,
dashboard or registered email when reasonably possible, with the expected
affected capability and window. The customer remains responsible for saving
important work and maintaining external backups.

Planned maintenance does not authorize silent upgrades of production drivers,
kernels, Docker, NVIDIA Container Toolkit, mining images or customer runtime
images during ordinary instance lifecycle actions. Validated versions remain
pinned and reviewed. Routine maintenance must preserve unrelated mining
containers and GPU power settings unless the approved operation specifically
requires temporary interruption.

## 4. Unplanned interruptions and hardware failure

An unplanned event may affect a GPU, host, storage volume, network, control
plane or provider. Coresome may isolate a failing GPU or host, prevent new
allocation, stop an affected Instance, fence uncertain resources and reconcile
cleanup before reuse.

For compute failures, Coresome uses the authoritative control-plane and billing
state to determine whether the affected interval was actually supplied. A GPU
or Instance is not declared healthy, clean or safe merely because a service
unit is enabled or a process is running. Restart is offered only after the
required resource and runtime checks succeed.

Repeated GPU Xid, memory, power, temperature, PCIe, storage or stability faults
may cause quarantine. A quarantined GPU returns to service only after the
documented measured qualification. A metric scan, driver reset experiment or
marker test does not establish hardware sanitization.

## 5. Incident communication

When Coresome confirms a material incident, it will communicate proportionately
through the status page, dashboard or account email where available. Messages
should state the affected capability, observed impact, current action and next
update when that information is reasonably known. Coresome will avoid
speculative technical claims, customer secrets and unverified estimated
recovery times.

Individual notices are not guaranteed for every transient or low-impact event.
A customer must report a suspected problem because Coresome may not yet know
that the customer's workload is affected. During a security incident,
Coresome may limit detail and preserve evidence to prevent additional harm.

## 6. Customer support

The public support addresses are:

- `support@coresome.eu` for access, deployment, GPU, SSH, browser tools,
  applications, storage and security reports;
- `billing@coresome.eu` for payments, credits, invoices, refunds, disputes and
  balance reconciliation; and
- `contact@coresome.eu` for general company and commercial enquiries.

Authenticated customers can also use the dashboard support workflow where it
is available. Coresome does not guarantee a response time. Support is handled
in a reasonable priority order based on security, data or service impact,
ongoing financial harm and available information.

Support may request the Account email, safely redacted Instance or Order
identifier, UTC timestamp, exact interface state, safe error text, affected
configuration and steps already attempted. Customers must not send passwords,
session cookies, private SSH keys, provider tokens, full card numbers, card
security codes or another person's data. Secure data transfer should be agreed
separately when a report requires more detail.

## 7. Troubleshooting responsibilities

The customer should first use the relevant published troubleshooting guidance
and distinguish the following states:

- an Instance still provisioning before `READY`;
- a failed provisioning request, for which compute is not billed;
- `READY` compute with a customer-application error;
- `STOPPING`, `STOPPED` or a failed Start with retained storage;
- permanent `TERMINATED` state; and
- an unavailable public page, authenticated path, gateway or host.

The customer is responsible for its application code, Python and CUDA
environment, model and dataset compatibility, third-party licences, SSH client,
own network, firewall and backups. Coresome is responsible for the implemented
host, scheduler, container, storage backend, platform network and access
control. Diagnostics may reveal that a customer or external component caused
the failure; that finding does not remove a separate Coresome obligation.

## 8. Service restoration

Coresome may restore a failed Instance by restarting the same container,
recreating only the affected container with the retained Workspace or
allocating a compatible qualified resource when this is consistent with the
accepted Service. It will not terminate the Instance to apply an ordinary
runtime update when a supported restart can preserve the Workspace, resource
requirements and access authorization.

If restoration requires an action that could affect data, the customer must be
informed and required to acknowledge material data loss before permanent
deletion. An urgent action required to stop cross-customer harm may occur
immediately, followed by notice and review.

## 9. Compensation assessment

The Refund and Service Compensation Policy governs compensation. In general,
Coresome reviews the affected resource and time, corrects charges for service
not supplied, restores eligible paid credit where appropriate and provides a
monetary refund where required by law or separately approved.

Compensation relates to the actual failed Service. It is not calculated from
unrelated successful usage, speculative lost profit, unrealized research,
forecast savings or the entire Account's historical spending. Promotional
credit is not used as the exclusive substitute for a mandatory monetary
remedy.

## 10. Changes and independent commitments

A future service-level agreement must have a unique version and be accepted for
the specific eligible Order. It must define measurement from authoritative
data, exclusions, maintenance treatment, service-credit calculation, monetary
remedy where required and claim handling. This general Policy does not turn a
status measurement, monitoring alert or internal objective into a contractual
guarantee.
