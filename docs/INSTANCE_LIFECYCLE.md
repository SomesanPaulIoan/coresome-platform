# Compute Instance Lifecycle

## Phase 2A.1 runtime profile

New instances use `CONTAINER_SECURITY_PROFILE=v2`. Provisioning resolves the
requested cached image to its local SHA-256 ID, injects exact CDI GPU UUIDs,
and verifies the inspected container before marking `READY`. Stop/start also
rechecks the stored v2 profile so a manually weakened container is not
restarted as valid.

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
4. The agent pulls an uncached public image or uses the cached image, allocates
   and formats the LUKS2 volume, opens it, builds ext4, mounts it at the
   instance workspace, and prepares read-only SSH runtime files.
5. Docker starts one container with an explicit `device=<UUID>` list for one
   GPU or a comma-separated explicit UUID list for multiple GPUs. CPU, memory,
   PIDs, shared memory, and local storage limits are applied.
6. The agent verifies the exact UUID set inside the container, waits for SSH,
   and verifies unrelated container IDs and power limits.
7. Only after those checks does the control plane mark the instance `READY` and
   open a usage interval.

## Customer access

- SSH uses one generated host key and one authorized public key.
- Authentication is public-key only; password and keyboard-interactive login
  are disabled.
- SCP and SFTP work over the same SSH endpoint.
- HTTPS downloads and customer-managed object storage are outbound network
  operations from the instance.
- Each container is attached to a non-ICC Docker bridge. Instances cannot
  directly connect to another instance's bridge address, and each instance
  mounts only its own storage.

The SSH listener is published on the host's Tailscale address and a
per-allocation port. The platform is not publicly exposed in Phase 1.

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

The key is 64 ASCII hexadecimal bytes generated locally. Format and open both
pass `--keyfile-size 64` so binary parsing cannot vary. Formatting explicitly
uses PBKDF2; default Argon2id intermittently created an unusable header on
multi-GiB preallocated images on Rig 1, while repeated PBKDF2 trials passed.

## Stop and start

Stop sends `docker stop` only for that instance. It preserves the container,
encrypted image, mount, SSH key, and workspace. The usage interval closes.
Start runs `docker start`, verifies the exact GPU set and SSH readiness, and
opens a new usage interval. Files in `/workspace` remain intact.

The allocated GPUs remain claimed and their miners remain disabled throughout
stop/start.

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

## Phase 1 limitations

- Containers are for trusted internal testing, not hostile public tenants.
- The single SQLite control plane is not highly available.
- Public image pulls require no private registry credentials.
- Local storage is ephemeral; there are no backups or snapshots.
- SSH ports and container networking need public-facing hardening before
  customer launch.
