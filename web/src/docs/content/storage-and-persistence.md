# Storage and data persistence

Each instance has a local encrypted SSD workspace on the same physical host as its GPUs. Storage is designed for durable customer files during an instance lifecycle, not as a shared cloud drive or automated backup product.

## Filesystem layout

The environment exposes a read-only container root, `/etc` and `/root`. Durable customer files belong under `/workspace`, which is mounted from a per-instance encrypted local volume with a hard size quota. The root filesystem reset on container recreation does not erase `/workspace`.

Use `/workspace` for source code, notebooks, downloaded models, datasets, checkpoints and generated outputs. Do not depend on writing under `/usr`, `/opt`, `/root` or `/etc`; those locations are read-only or non-persistent by design.

For new included-resources deployments, the encrypted SSD quota is assigned from measured storage on the selected host. Coresome reserves at least 20% of the filesystem, then accounts for existing usage, outstanding reservations and infrastructure. The actual quota is shown in the deployment quote and in the workspace storage display.

## Encryption and quota

The volume is created separately for each deployment and encrypted at rest with a per-instance key. Container access is confined to the mounted `/workspace`, and file operations reject path traversal and symlink escapes. The storage quota is enforced by the filesystem, including partial uploads.

Encryption protects data at rest on the storage device. It does not make a running customer process privileged or replace host-level access controls. Coresome keeps workspace keys outside the customer container and removes them during permanent termination.

## What happens to files

| Event | Workspace behavior | What to expect |
| --- | --- | --- |
| Running | Read/write under quota | Use `/workspace` for durable work |
| Stop | Preserved on the original host | GPU is released; File Manager can access supported files without a GPU |
| Start | Same workspace preserved | Compatible GPUs are reacquired on the same host |
| Restart | Preserved | Container processes restart; files remain |
| Credits exhausted | Storage policy is applied; files are not silently converted into credit | Follow the instance and billing notices; save data before the service is no longer usable |
| Terminate | Permanently destroyed | No customer recovery path remains |
| Host unavailable | Temporarily inaccessible | Coresome reports the host state; no automatic cross-host copy is promised |

Stop retains the encrypted quota. Included-resources deployments accrue no ongoing charge while stopped, subject to the retention policy. Earlier accepted quotes retain their storage billing terms.

## Uploads and downloads

File Manager streams uploads and downloads through the authenticated workspace connection. Large uploads use bounded resumable chunks; a completed file consumes the same quota as any other file. Downloads are streamed, and multiple selected files can be delivered as a ZIP without creating a duplicate copy on the Coresome web server.

When a workspace is close to quota, remove temporary files or increase the reserved capacity before starting a large upload. A failed transfer may leave no final file but should not be treated as a reason to exceed the quota.

## Model files and caches

Qualified model workflows can use reviewed shared model caches on the host, exposed read-only according to the approved manifest. Customer-downloaded models, adapters and generated files normally live under `/workspace` and count against that instance's quota. A shared cache is separate from customer data and never contains private customer models or credentials.

The model catalog tells you whether a configuration uses a pre-downloaded cache or requires a customer download. Plan storage for model weights, temporary files, checkpoints and output images or videos. Model licenses remain your responsibility; Coresome does not grant additional rights to a third-party model.

## Backups and recovery

Coresome does not provide an automated backup, snapshot or cross-host restore service for `/workspace`. Local encryption is not a backup. Download important files before Terminate, and keep versioned copies in storage you control. If you need recoverability across hardware failure, design your workflow around periodic exports rather than assuming the encrypted local SSD will survive.

For file transfer steps, see [File Manager and transfers](/docs/file-manager). For lifecycle billing, see [Instance lifecycle and billing states](/docs/instance-lifecycle).
