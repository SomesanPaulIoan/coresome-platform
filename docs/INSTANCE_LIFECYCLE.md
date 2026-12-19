# Compute Instance Lifecycle

## Current runtime profile

New instances use `CONTAINER_SECURITY_PROFILE=v3`. It retains the Phase 2A.1
hardened native-container policy and adds checksum-pinned SSH audit
compatibility files, a forced session wrapper, and explicit forwarding denial.
Provisioning resolves the requested cached image to its local SHA-256 ID,
injects exact CDI GPU UUIDs, and verifies the inspected container plus an
authenticated PTY session before marking `READY`. Stop/start also rechecks the
stored v3 profile so a manually weakened container is not restarted as valid.

Durable model/framework caches are directed into encrypted `/workspace`.
Fallback caches under read-only `/root` use hard-bounded tmpfs mounts;
`/root/.cache` and `/root/.triton` permit mapped compiled objects while `/tmp`
remains non-executable. The full policy and benchmark evidence are in
[`CONTAINER_SECURITY.md`](CONTAINER_SECURITY.md).

## States

An instance moves through:

```text
PROVISIONING -> READY -> STOPPING -> STOPPED -> STARTING -> READY
                     \-> TERMINATING -> TERMINATED
                     \-> FAILED or INTERRUPTED
```

A GPU moves independently through:

```text
AVAILABLE <-> MINING -> RESERVED -> PROVISIONING -> RENTED
                                  \-> CLEANING -> MINING/AVAILABLE

Any healthy/unclaimed state -> OFFLINE / UNHEALTHY / MAINTENANCE
```

All GPU transitions pass through `state_machine.transition_gpu`, which rejects
illegal moves and writes an attributed audit event.

## Create and provision

1. The scheduler validates the request and commits the allocation, instance,
   exact GPU claims, mining-desired changes, state transitions, and
   `prepare_gpus` command in one transaction.
2. The host agent persists the local claim and fence token before stopping any
   mining container. It snapshots unrelated containers and power limits, stops
   only each selected UUID's miner, and waits until its container is absent,
   no compute process remains, and VRAM falls below the release threshold. Each
   selected systemd miner unit is runtime-masked.
3. The control plane confirms release and enqueues provisioning.
4. The agent validates the accepted template qualification against actual GPU
   model, driver range and resolved image ID, pulls an uncached image through
   the approved path or uses the cached image, allocates
   and formats the LUKS2 volume, opens it, builds ext4, mounts it at the
   instance workspace, and prepares read-only SSH runtime files, including the
   pinned audit compatibility shim and forced session wrapper.
5. Docker starts one container with an explicit `device=<UUID>` list for one
   GPU or a comma-separated explicit UUID list for multiple GPUs. CPU, memory,
   PIDs, shared memory, and local storage limits are applied.
6. The agent verifies the exact UUID set inside the container, authenticates
   with a temporary probe key, allocates a PTY, executes a bounded marker
   command, restores the exact customer `authorized_keys`, and verifies
   unrelated container IDs and power limits.
7. Only after those checks does the control plane mark the instance `READY` and
   open a usage interval.

## Customer access

- SSH uses one generated ED25519 host key per deployment and one authorized
  public key. The key survives Stop/Start and Restart, is never shared with
  another deployment, and is overwritten/unlinked during permanent cleanup
  after the encrypted workspace is closed.
- The agent reports the public host-key SHA-256 fingerprint through the
  authenticated control plane and the owning customer's dashboard displays it.
- Authentication is public-key only; password and keyboard-interactive login
  are disabled.
- The container runs OpenSSH without `CAP_AUDIT_WRITE`. Profile v3 supplies a
  checksum-pinned shim that makes only `audit_open()` report an unsupported
  kernel audit interface, avoiding the fatal post-authentication session-open
  failure without granting a host audit capability.
- The forced session wrapper removes loader variables before executing the
  customer shell, remote command, or SFTP process.
- `DisableForwarding=yes` and explicit TCP, stream-local, agent, X11, and
  tunnel denials prohibit customer port forwarding.
- SCP and SFTP work over the same SSH endpoint.
- HTTPS downloads and customer-managed object storage are outbound network
  operations from the instance.
- Each container is attached to a non-ICC Docker bridge. Instances cannot
  directly connect to another instance's bridge address, and each instance
  mounts only its own storage.

The SSH listener is published on the host's Tailscale address and a
per-allocation port. The platform is not publicly exposed in Phase 2B.1.

## Local ephemeral storage

Each instance has one preallocated encrypted backing file:

```text
/var/lib/coresome-agent/instances/<instance-id>/workspace.img
/var/lib/coresome-agent/instances/<instance-id>/workspace.key
/var/lib/coresome-agent/instances/<instance-id>/workspace/
```

The LUKS2 mapping is named from the instance ID. The ext4 filesystem is mounted
at `workspace/` and bind-mounted to `/workspace` inside the container. The
filesystem's total size is the hard capacity: a customer cannot exceed it or
consume host disk beyond the reservation. The container root is read-only;
`/tmp` and `/run` are small tmpfs mounts, so those writes do not create an
unmetered host filesystem overflow.

The standard GPU package includes 20 GiB local SSD per GPU. The customer may
select total capacity above that included amount within the scheduler's
fair-share and uncommitted-capacity limits. The entire selected amount is
preallocated and accounted for; there is no storage overcommitment.

The key is 64 ASCII hexadecimal bytes generated locally. Format and open both
pass `--keyfile-size 64` so binary parsing cannot vary. Formatting explicitly
uses PBKDF2; default Argon2id intermittently created an unusable header on
multi-GiB preallocated images on Rig 1, while repeated PBKDF2 trials passed.

## Stop and start

For Phase 3C storage-only instances, Stop confirms workload shutdown,
removes only that compute container and port, restarts eligible mining units,
and detaches the LUKS mapper without deleting its image or key. GPU claims,
CPU/RAM and the compute port are released only after that confirmation. The
instance becomes `STOPPED` with storage state `RETAINED`; GPU rental stops and
the entire reserved SSD is billed at the storage-only rate.

File Manager and downloads remain available while stopped through a bounded,
GPU-less forced-command storage service. Start revalidates exact runtime,
model, topology, resource and compatibility rules on the original host,
atomically claims fresh qualified GPU UUIDs, reopens the same encrypted
volume and opens a new running usage interval. If no compatible set is free,
the instance stays stopped with files accessible.

Instances created under earlier pricing terms retain `retained_compute` stop
mode and their original container/GPU reservation behavior. They are never
silently converted. See [STORAGE_LIFECYCLE.md](STORAGE_LIFECYCLE.md).

A container provisioned under the older v2 profile is upgraded only through
an explicit, owner-approved Restart. The agent rewrites the runtime SSH files
and restarts `sshd` inside the same container without recreating it. The
container ID, encrypted workspace, GPU claims, CPU/RAM/storage reservation,
and SSH port remain intact.

For grandfathered retained-compute instances, the allocated GPUs remain
claimed across stop/start. Storage-only instances release those claims after
confirmed shutdown and reacquire compatible GPUs on Start.

## Permanent termination

1. The control plane marks the instance and GPU allocation as terminating and
   transitions each GPU to `CLEANING`.
2. The agent removes only the matching instance container.
3. It unmounts `/workspace`, closes the LUKS mapper, destroys the key, unlinks
   the encrypted image, and removes the exact instance directory.
4. It restarts mining separately for each released UUID.
5. It verifies all unrelated containers and power limits are unchanged.
6. The control plane releases claims, closes usage, returns healthy GPUs to
   `MINING`, and records the final timestamp.

The key destruction and encrypted backing removal make the old volume
cryptographically unusable. A subsequent instance receives a different key,
mapping, filesystem, and path; old data is not mounted into it.

## Failure and recovery

- A failed image pull/provision operation creates no billable usage interval.
- A failed authenticated PTY readiness probe prevents `READY`; a listening
  TCP port alone is never treated as usable SSH service.
- An unclaimed reservation whose deadline expires is cancelled with no host
  interaction. If the preparation command was ever claimed, the allocation
  stays fenced until the agent acknowledges cleanup.
- A provisioning deadline marks the attempt failed with zero billable usage,
  but CPU, RAM, storage, port, and GPU claims remain held until cleanup is
  acknowledged.
- A late prepare or provisioning result for a terminal allocation is ignored;
  it cannot recreate a workload or transition a GPU to `RENTED`.
- Maintenance retries failed cleanup/termination commands with a new
  idempotency suffix. Unknown agent-local claims are quarantined and cleaned
  after a configurable grace period.
- Cleanup retries are idempotent and verify that a GPU is still owned by the
  matching allocation.
- A stale fence token cannot modify an allocation.
- A crash before local state cleanup leaves `TERMINATED` desired state so
  startup reconciliation removes the workload and restarts mining.
- A crash during a running instance leaves its desired state `RUNNING`; local
  reconciliation reopens storage and restarts only that customer container.
- If the control plane is unreachable, claimed GPUs stay excluded from mining
  and the agent preserves existing workloads.
- Runtime masks make explicit mining starts fail while a GPU remains claimed,
  including between periodic enforcement checks.

## Current limitations

- Containers are for trusted internal testing, not hostile public tenants.
- The single SQLite control plane is not highly available.
- Public image pulls require no private registry credentials.
- Local storage is ephemeral; there are no backups or snapshots.
- SSH ports and container networking need public-facing hardening before
  customer launch.
- Customer SSH forwarding is disabled; enabling any forwarding mode requires a
  reviewed tenant network policy.
