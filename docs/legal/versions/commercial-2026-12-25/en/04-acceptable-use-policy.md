---
document_id: COR-AUP
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: en
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/en/acceptable-use
---

# Coresome Acceptable Use Policy

## 1. Purpose and application

This Acceptable Use Policy (“AUP”) protects Coresome infrastructure, customers,
third parties and the lawful operation of the Service. It applies to every
Account user, authenticated tool, workload, application and network connection
associated with Coresome.

This AUP targets concrete abuse and unlawful conduct. It does not prohibit
legitimate artificial-intelligence research, machine learning, model training,
fine-tuning, scientific computation, open-source development, media generation,
benchmarking or authorised security research merely because those activities
need substantial GPU, storage or network capacity.

## 2. Prohibited conduct

A customer must not:

- access or attempt to access an Account, credential, container, process,
  filesystem, service, host, virtual network or customer environment without
  authorisation;
- interfere with another customer's Instance, measurement, network, storage,
  power setting, mining recovery or ability to use the Service;
- escape or attempt to escape the customer isolation boundary, gain host
  privileges, alter the host kernel, NVIDIA driver, Docker daemon, control
  plane, scheduler, gateway, registry, database or security instrumentation;
- consume resources deliberately without authorisation, bypass quotas, port
  limits, power controls, rate enforcement or billing, manipulate metering or
  cause a false balance or lifecycle state;
- create, distribute, command or operate malware, ransomware, botnets,
  credential-stealers, phishing pages, spam infrastructure or destructive
  payloads;
- initiate distributed denial-of-service attacks, abusive scanning, password
  guessing, cryptanalytic attacks or denial-of-service against a third party;
- use the Service to commit or facilitate fraud, theft, extortion, trafficking,
  illegal gambling, child sexual abuse material, non-consensual intimate
  material, harassment, threats or other unlawful activity;
- exploit personal data or communications without a valid legal basis, or
  process data in a way that unlawfully harms data subjects;
- infringe copyright, trademark, database, patent, trade-secret or other
  intellectual-property rights, including by distributing unlicensed models,
  weights, datasets or software;
- generate or distribute illegal content or use automated systems for spam,
  deceptive impersonation or unlawful influence operations;
- use the Service in breach of applicable sanctions, export-control,
  anti-terrorism or proliferation restrictions;
- evade a suspension, revocation, capacity control, security gate or legal
  restriction, or create duplicate Accounts to do so; or
- induce another person to perform any prohibited act.

The customer is also responsible for configuring its own applications so that
they do not expose an administrative, database, model-serving, Jupyter or
personal-data interface to an unauthorised network. Exposing an application
through an unauthorised listener is not an approved form of public ingress.

## 3. Resource, network and workload conduct

CPU, memory, GPU, storage and PID limits are part of the accepted resource
contract. A customer must not attempt to exceed, disable or defeat those
limits, alter GPU power settings, interfere with the host's mining fallback on
unallocated GPUs or create persistent conditions that affect other tenants.

Internet egress is restricted to the approved network policy. The current
baseline permits approved Docker-DNS-routed TCP/UDP 80 and 443 traffic where
the implementation allows it and blocks direct access to loopback, private
and carrier-grade NAT networks, Tailscale, link-local metadata, host services,
multicast and other instances. The customer must not try to route around those
controls. This network policy is not a guarantee that every Internet protocol
or destination is available.

The customer may use Internet-resolvable, lawful services required by its
workload. It remains responsible for credentials, API quotas, licence terms and
costs of those external services.

## 4. Security research and vulnerability reports

Authorised security research is welcome when it:

- uses only the researcher's own Accounts, deployments and data;
- respects the published testing boundary;
- does not degrade availability, access another tenant, train or operate an
  attack against a third party, or evade billing;
- uses the minimum test necessary to establish a vulnerability;
- stops immediately after observing a possible harmful exposure; and
- reports the issue privately through the Vulnerability Disclosure Policy.

A customer may not test Coresome's physical hosts, host console, control-plane
administrative services, monitoring network, other customers or third-party
providers as part of a report. The customer must not retain or disclose another
person's data found during testing. Good-faith compliance with this section is
important, but it does not create a blanket legal safe harbour, immunity or
reward promise beyond what applicable law provides.

## 5. Investigation and escalation

Coresome uses graduated responses where the circumstances permit:

1. **Observe and validate.** Automated warnings, customer reports, provider
   notices and operator observations are checked against the affected Account,
   resource and time.
2. **Notify or advise.** For a low-risk or ambiguous issue, Coresome may warn
   the customer, request a safe explanation or require a corrective change.
3. **Temporary restriction.** Coresome may stop the affected Instance, block
   a suspicious connection, revoke a session, delay new deployment or restrict
   an unverified feature while preserving billing and resource evidence.
4. **Suspend.** For continuing risk, repeated violation or an unresolved
   material breach, Coresome may suspend the Account after notice or immediately
   where necessary.
5. **Terminate.** Coresome may terminate the Account for serious or repeated
   misconduct, a legal prohibition, fraud or an unmitigated security threat.

Immediate intervention is permitted where there is an ongoing attack,
credential compromise, child-abuse material, malware command activity,
sanctions risk, data breach, physical risk or a threat to platform integrity.
Coresome will avoid destroying unrelated customer resources and will retain
only records necessary to investigate, comply with law or protect the Service.

## 6. Evidence and privacy

Abuse review should use the minimum necessary operational evidence. Coresome
does not routinely inspect Customer Content or record browser-terminal input and
output. Where an investigation requires access, the operator will use an
audited role and limit access to the affected data, period and purpose. A
regulated or confidential workload must not be used for abuse.

Abuse detection may create audited warning events. It does not itself release
paid credit, resource ownership or port ownership. A suspension affects access
and operation under the Account Suspension and Termination Policy.

## 7. Review and appeals

A customer may ask for review through `support@coresome.eu`, identify the
affected Account and Instance and provide a concise safe explanation. Coresome
will review the reason, evidence, proportionality and any corrective action.
Review does not stay a lawful restriction imposed to prevent ongoing harm and
does not waive any mandatory right or external complaint mechanism.
