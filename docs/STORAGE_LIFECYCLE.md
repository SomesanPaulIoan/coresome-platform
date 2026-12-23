# Phase 3C Storage Lifecycle

## Contract

Compute and persistent local storage now have separate lifecycle records in
the authoritative control-plane SQLite database:

- `allocations` remains the fenced compute allocation and is reused with a new
  `compute_generation` and fence token when a retained instance starts again;
- `storage_allocations` owns the retained encrypted volume on the original
  host, its byte capacity, and its `ACTIVE`, `RETAINED`, `TERMINATING`,
  `RELEASED`, or `FAILED` state;
- `compute_releases` records every confirmed compute release, generation, GPU
  UUID set, mining recovery result, and timestamp;
- `instances.stop_mode` distinguishes Phase 3C `storage_only` instances from
  grandfathered `retained_compute` instances created under earlier pricing
  terms.

Existing instances are not silently converted. They retain their original
stop semantics and pricing snapshot until permanent termination.

## Stop transaction

1. The commercial layer authorizes the customer and sends Stop.
2. The control plane fences the instance as `STOPPING`, revokes browser
   sessions, and queues one idempotent `stop_instance` command with the
   allocation fence token.
3. The host agent confirms the token, stops the application, removes only that
   instance container, removes its per-instance network rate table, detaches
   the LUKS2 mapper without deleting it, restarts mining only where prior
   mining intent allows, and verifies unrelated containers and GPU power
   limits are unchanged.
4. The control plane accepts the result only after GPU release is confirmed.
   It deletes the GPU claims and allocation port, moves the GPUs through
   `CLEANING` to `MINING` or `AVAILABLE`, marks the compute allocation
   `RELEASED`, and leaves the storage allocation `RETAINED` on the original
   host.
5. If an agent or control-plane failure leaves the result uncertain, the
   instance remains `STOPPING` with `stop_recovery_required`; its GPU claims are
   not made available to another customer.

The GPU rental interval closes only at the confirmed stop timestamp. CPU,
RAM, GPU and compute-port reservation end at that point.

## Stopped file access

File Manager remains available while compute is stopped. A file grant causes
the host agent to mount only that instance's encrypted workspace and start a
bounded, GPU-less storage-access container using the already pinned runtime
image ID.

The storage container has no GPU device, a read-only root, no external route,
no shell, no PTY, no forwarding, a 64-PID limit, 256 MiB hard memory limit,
0.25 CPU default, dropped capabilities, only `CHOWN`, `DAC_OVERRIDE`, `SETGID`,
`SETUID` and `SYS_CHROOT` (required by OpenSSH privilege separation), Docker's
built-in seccomp profile, `docker-default` AppArmor and
`no-new-privileges`. OpenSSH is forced to execute only the fd-relative,
no-follow `workspace_bridge.py` service. It accepts no arbitrary command.

The service is created lazily on the first files grant and removed after the
last access key is revoked or expires. Revocation also detaches the mapper.
The same `workspace_bridge.py` enforces traversal, symlink, reserved-path,
quota, archive and upload limits as the running File Manager.

If the rig is offline or the volume cannot be opened, the request fails with
an honest availability error. GPU availability is never required for file
operations.

## Start

Start is valid only from `STOPPED` with `storage_state = RETAINED` on a
storage-only instance. In one database transaction the scheduler:

- rechecks exact template, model, host, GPU model, count, driver, topology,
  CPU, RAM, and storage rules;
- selects currently available qualified GPU UUIDs on the **original host**;
- updates the compute allocation generation and fence token;
- reserves the compute port and GPU claims and marks the storage allocation
  active;
- queues GPU preparation with the same retained LUKS image.

No cross-host migration or aggregate-memory assumption is introduced. If no
compatible GPU set exists, no reservation or charge is created and the
instance remains stopped with files accessible.

Restart availability evaluates both physical GPU availability and the
retained vCPU/RAM package. A stopped instance reports the exact missing GPU,
CPU or RAM constraint instead of claiming capacity is available when only the
GPU count would fit.

A failed restart releases only the attempted compute generation and returns
the instance to `STOPPED` with storage retained. It never destroys the volume.

## Permanent termination

Termination revokes every browser session, removes the compute or
storage-access container, unmounts and closes LUKS, destroys the 64-byte key,
removes the encrypted backing image and exact instance directory, releases
storage records, and restores mining only on GPUs still fenced to that
instance. It never touches a GPU currently owned by another customer.

## Retention and credit exhaustion

Stopped storage is not deleted automatically. If spendable service credit is
exhausted, warnings and a visible storage-only estimate are shown, but this
phase does not enable an undisclosed destructive grace-period policy. A
proposed owner approval item is a configurable grace period with an explicit
download-only recovery window before any future deletion. Real payments remain
controlled by their launch gates.

## Phase 3C live lifecycle evidence

The controlled commercial fleet matrix exercised each complete host in
sequence through a real authenticated account:

| Host configuration | Running resources | Running rate | Reserved SSD | Stopped rate | Storage-only file round trip | Restart and cleanup |
|---|---:|---:|---:|---:|---|---|
| Rig 1, 4 mixed RTX 4080 / 4080 SUPER | 28 vCPU, 64 GiB RAM | $0.78/h | 80 GiB | $0.003333/h | Passed upload + download | Passed, offer returned |
| Rig 2, 5 × RTX 4090 | 40 vCPU, 105 GiB RAM | $1.75/h | 100 GiB | $0.004167/h | Passed upload + download | Passed, offer returned |
| Rig 3, 6 × RTX 5080 | 42 vCPU, 96 GiB RAM | $1.62/h | 120 GiB | $0.005000/h | Passed upload + download | Passed, offer returned |
| Rig 4, 5 × RTX 5080 | 40 vCPU, 80 GiB RAM | $1.35/h | 100 GiB | $0.004167/h | Passed upload + download | Passed, offer returned |

Each scenario confirmed that the public offer became fully reserved while
running, returned to all GPUs available after Stop, exposed only
`STOPPED_STORAGE` billing while stopped, preserved the file SHA-256 through
Stop and Start, returned to the exact running rate after restart, terminated,
and restored every GPU to the commercial pool. The raw evidence is in
[`evidence/phase3c-commercial-fleet.json`](evidence/phase3c-commercial-fleet.json).

The separate two-account test in
[`evidence/phase3c-storage-two-account.json`](evidence/phase3c-storage-two-account.json)
verifies cross-account not-found behavior, stopped upload/download and ZIP
access while another customer occupies compute GPUs, failed Start at full
occupancy, successful restart after release, and final termination cleanup.
