# Coresome.ai Phase 2B.1 Report

Date: 2026-12-18 UTC

## Executive result

Phase 2B.1 fixed the customer SSH session failure, replaced duplicated
frontend pricing calculations with one versioned backend engine, implemented
the final standard GPU package, added stopped-reservation storage billing,
enforced host capacity qualification, and fixed the destructive-dialog focus
bug.

Implementation commit deployed to the controller, commercial service, and all
four agents: `303ffe0` (`feat: repair SSH sessions and standardize pricing`).

Public access remains disabled and all launch blockers remain active.

## SSH root cause

### Exact failure

The pinned PyTorch/CUDA image contains OpenSSH `8.9p1 Ubuntu-3ubuntu0.18`
linked against `libaudit.so.1`. Ubuntu compiles OpenSSH with Linux audit
support.

OpenSSH `audit-linux.c:audit_session_open()` calls
`linux_audit_record_event()`. That function calls `audit_open()` and
`audit_log_acct_message()`. When the container lacks `CAP_AUDIT_WRITE`, the
audit write fails; `audit_session_open()` calls:

```text
fatal("linux_audit_write_entry failed: %s", strerror(errno))
```

This occurs after public-key authentication, PTY allocation, and shell request
acceptance, during child session setup. It is independent of PAM: the hardened
entrypoint already uses `UsePAM=no`.

### Isolated reproduction

Two no-GPU containers were created on Rig 3 from the same image ID and with
the same read-only root, seccomp, AppArmor, no-new-privileges, mount, namespace,
and exact eight-capability policy.

- Production capability set, interactive PTY: exit `255`,
  `linux_audit_write_entry failed: Unknown error -1`.
- Same container plus only `CAP_AUDIT_WRITE`: exit `0`, interactive shell
  command succeeded.

This isolated `CAP_AUDIT_WRITE` as the missing capability and ruled out PAM,
key authentication, seccomp, AppArmor, shell startup, and GPU access.

## Permanent SSH fix

Adding `CAP_AUDIT_WRITE` to every tenant would let customer code write forged
records into the host-global kernel audit stream. That is broader than the
required function and was rejected.

SSH runtime profile `v3` instead mounts a checksum-pinned compatibility shim
that overrides only `audit_open()` and returns `EPROTONOSUPPORT`.

OpenSSH explicitly treats `EINVAL`, `EPROTONOSUPPORT`, and `EAFNOSUPPORT` from
`audit_open()` as “kernel audit support unavailable” and permits the session.
The customer process receives no additional capability:

```text
CapEff: 00000000000404eb
```

`CAP_AUDIT_WRITE` bit 29 remains absent.

Profile `v3` also:

- keeps the original capability allowlist unchanged:
  `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `KILL`, `SETGID`, `SETUID`, `SYS_CHROOT`,
  `NET_BIND_SERVICE`;
- keeps seccomp builtin, AppArmor `docker-default`, read-only root, private
  namespaces, resource limits, and no-new-privileges unchanged;
- reserves loader variables from customer environment;
- sets `DisableForwarding=yes`;
- explicitly disables TCP, stream-local, agent, X11, and tunnel forwarding;
- forces every shell, remote command, and SFTP session through
  `/run/coresome/ssh-session.sh`;
- removes `LD_PRELOAD` in that wrapper before executing customer commands;
- uses authenticated PTY readiness probing rather than TCP port probing.

### Readiness validation

Before an instance can become `READY`, the agent:

1. creates a temporary ED25519 probe key;
2. appends the probe public key to the host-owned, read-only runtime
   `authorized_keys`;
3. connects with `ssh -tt` and public-key authentication;
4. executes `/usr/bin/printf CORESOME_SSH_SESSION_OK`;
5. removes the probe key and restores the exact original bytes;
6. fails provisioning or start if authentication, PTY, or command execution
   fails.

The scheduler opens billable usage only after this successful session probe
and the remaining GPU/security checks.

### Existing instance transition

An already running pre-v3 container cannot acquire the new runtime without
restarting its `sshd` process. The supported transition is an explicit
start/restart:

- the agent rewrites only the runtime entrypoint, wrapper, shim, SSH key list,
  and user environment;
- the existing container ID is not recreated;
- encrypted `/workspace`, exact GPU claims, CPU, RAM, storage reservation, and
  SSH port are preserved;
- mining remains stopped only on the still-claimed GPUs;
- the authenticated PTY probe must pass before the instance returns to
  `READY`.

No running customer instance was terminated or automatically restarted during
this deployment.

During validation, the original owner instance was still `READY` on its v2
runtime and required an owner-approved Restart. The owner account later
terminated `coresome-first-test` externally at `2026-12-18T09:01:48Z`, before
that restart was requested. There is therefore no longer an active instance
requiring this transition.

For a new instance, the dashboard displays the generated command in this form:

```bash
ssh -p <allocated-port> -i ~/.ssh/<private-key-file> \
  root@<rig-tailscale-address>
```

An interactive `ssh` invocation requests a PTY by default. The acceptance
probe explicitly used `ssh -tt` so a PTY was guaranteed even for its marker
command; customers can add `-tt` when they want to force PTY allocation for a
remote command.

## SSH forwarding policy

Tenant SSH forwarding is disabled. Customers cannot use `-L`, `-R`, agent
forwarding, X11 forwarding, stream-local forwarding, or tunnel devices to
bypass the container egress policy, reach host/Docker services, or expose a
listener through the rig.

SCP and SFTP remain enabled because they use normal exec/subsystem channels and
do not require port forwarding.

## Pricing and standard GPU package

### Included package

Every rented GPU includes:

- 8 vCPU;
- system RAM equal to nominal GPU VRAM;
- 20 GiB of local encrypted SSD.

The package scales linearly with GPU count:

| Configuration | Included CPU | Included RAM | Included SSD |
|---|---:|---:|---:|
| 1 × RTX 5080 | 8 vCPU | 16 GiB | 20 GiB |
| 3 × RTX 5080 | 24 vCPU | 48 GiB | 60 GiB |
| 2 × RTX 4090 | 16 vCPU | 48 GiB | 40 GiB |
| 4 × RTX 4090 | 32 vCPU | 96 GiB | 80 GiB |

CPU and RAM selection controls were removed from the customer wizard. The
customer configures GPU model/count, template, total local SSD capacity, SSH
key, instance name, and optional non-secret environment.

### Additional storage

The initial configurable additional-storage rate is:

```text
$0.03 per GiB per 30-day month (720 hours)
```

It is prorated by actual reservation duration and remains billable while
reserved, including while stopped.

### Authoritative quote engine

`commercial/pricing.py` is the only pricing engine. It produces:

- GPU rental cost;
- included CPU, RAM, and SSD entries marked `Included`;
- additional SSD quantity, unit rate, and cost;
- per-minute, hourly, 24-hour, and 30-day totals;
- active and stopped reservation totals;
- priced quote ID and pricing/policy versions.

The frontend renders backend values and does not recalculate independent
prices.

The deployment request includes the accepted pricing version, standard-policy
version, and quoted hourly total. If either version or the rate changes before
the atomic reservation transaction, the backend returns `409 PRICE_CHANGED`
with the updated quote. The customer must review and explicitly confirm the
new quote.

Every new rental stores a versioned pricing and standard-package snapshot.
Later price or policy changes do not modify an existing rental.

### Stopped-instance policy

For new rentals:

- the workload is stopped;
- GPU package, included CPU/RAM/SSD, additional SSD, and SSH port remain
  reserved;
- GPU rent and additional SSD continue to accrue at configured rates;
- included CPU/RAM/SSD have no separate charge because they are already part
  of the GPU price;
- provisioning before `READY` is not charged;
- permanent termination releases the resources and stops accrual.

Grandfathered v1 rentals retain their original snapshot and original
stop/start terms.

## Infrastructure capacity qualification

The scheduler and commercial service now compute guaranteed concurrent package
capacity from usable CPU, usable memory, uncommitted local SSD, and actual
active reservations.

Live result:

| Host | Hardware-qualified GPUs | Standard-package rentable | Capacity shortfall |
|---|---:|---:|---:|
| Rig 1 | 4 | 3 | 1 |
| Rig 2 | 4 | 4 | 0 |
| Rig 3 | 6 | 5 | 1 |
| Rig 4 | 5 | 5 | 0 |
| **Fleet** | **19** | **17** | **2** |

Rig 1 cannot guarantee four concurrent 8-vCPU packages with 31 usable vCPU.
Rig 3 cannot guarantee six with 43 usable vCPU. Their offers and scheduler
capacity are reduced until commercially allocatable CPU/memory is expanded;
host reserves are not weakened.

The previous Rig 3 two-GPU limit was 14 vCPU because proportional fair share
divided 43 usable vCPU across six raw GPUs. With the guaranteed five-package
capacity, the live quote for 2 × RTX 5080 now correctly returns:

```text
16 vCPU, 32 GiB RAM, 40 GiB included SSD
```

The scheduler transaction atomically validates those exact standard resources
for customer-owned requests.

## Confirmation dialog focus fix

Root cause: the reusable modal effect depended on `onClose`. The instance page
passed a fresh inline callback on every telemetry poll, so each poll reran the
effect, restored focus to the trigger, and moved it to the dialog's first
control.

The fix keeps `onClose` in a ref and runs focus setup only when the dialog
opens. The instance-name input is explicitly marked as the initial focus
target. Polling, cost updates, and dialog children re-render without remounting
the dialog or moving focus.

Automated browser regression with polling accelerated to 80 ms:

```text
CONFIRMATION_FOCUS_OK polls=25 typed=25
```

It verified:

- focus after every typed character;
- cursor position preserved across 25 background polls;
- paste-style insertion of the full name;
- exact final value;
- destructive-action confirmation safeguards unchanged.

## Validation

### Automated backend

```text
Ran 72 tests
OK
```

New/covered regression areas:

- exact audit failure mitigation with no `CAP_AUDIT_WRITE`;
- shim symbol behavior;
- runtime profile v3 checksum/files;
- authenticated PTY probe and exact key-list restoration;
- standard package derivation from nominal VRAM;
- itemized quote consistency;
- price/policy change confirmation;
- immutable snapshots;
- additional SSD billing during stop/start;
- host capacity shortfall and 16-vCPU two-GPU admission;
- clean commercial-service shutdown on SIGTERM without waiting for systemd's
  forced-kill timeout.

### Live browser suite

The full clean-state suite passed:

- negative/unauthorized requests;
- concurrent capacity conflict;
- duplicate idempotency;
- single-GPU deployment: **26.595 seconds** to `READY`;
- four-GPU deployment: **61.113 seconds** to `READY`;
- real interactive PTY;
- remote command execution;
- SCP upload;
- SFTP upload;
- environment variable propagation;
- CUDA/PyTorch single- and four-GPU execution;
- no `CAP_AUDIT_WRITE` in the customer session;
- SSH forwarding denied;
- quote ID and hourly price matched the deployed snapshot;
- four-GPU quote used 32 vCPU, 96 GiB RAM, 80 GiB included SSD, and 40 GiB
  additional SSD;
- workspace preserved across stop/start and restart;
- stopped GPU reservation and additional SSD charges;
- telemetry and simulated billing;
- mining restoration with all unrelated container IDs preserved.

Final live state:

- 4/4 hosts online on agent `0.2.7`;
- 20/20 GPUs mining;
- zero active instances;
- zero GPU claims;
- zero rented GPUs;
- Rig 2 GPU 81 still excluded;
- `zecelaexamene.ro` unaffected.

## Screenshots

Updated visual evidence remains outside Git under `screenshots/`:

- `deploy-pricing-desktop.png`;
- `deploy-pricing-mobile.png`;
- `admin-pricing-policy.png`;
- `admin-capacity-audit-desktop.png`;
- `admin-capacity-audit-mobile.png`;
- `scenario-a-monitoring.png`;
- `scenario-b-four-gpu.png`;
- `billing-usage.png`;
- existing Phase 2B marketing/status/account screenshots.

Visual review confirmed the itemized standard package, additional SSD unit
price, minute/hour/day/month totals, mobile stacking, the administration
policy editor, and the per-host standard-package capacity audit. Review also
found and corrected a mobile grid overflow caused by wide admin tables; cards
and responsive table wrappers now constrain their minimum width and scroll
inside their own container. The multi-tab navigation also scrolls inside its
own width instead of widening the document. The live browser suite asserts
that `/admin` document width does not exceed a 390-pixel viewport.

## Remaining limitations and launch blockers

All previous public launch blockers remain:

- no independent review/owner approval for native shared-kernel Docker;
- no verified GPU reset/sanitization;
- no production VM/microVM runtime;
- no commercial signature/SBOM registry enforcement for the production image
  catalog;
- no public egress proxy/abuse response;
- no PostgreSQL/HA or real payment integration;
- no second off-site backup archive or configured external paging;
- no public customer ingress.

Additional operational notes:

- the Linux audit compatibility shim intentionally causes OpenSSH to skip
  kernel audit login records inside the trusted-internal container; container
  lifecycle, command, and application events remain in the control-plane
  audit trail;
- Rig 1 and Rig 3 need additional commercially allocatable CPU/memory before
  all hardware-qualified GPUs can be advertised under the standard package;
- stopped reservations remain chargeable in simulated billing until permanent
  termination, so customers must terminate to release scarce GPU capacity.
