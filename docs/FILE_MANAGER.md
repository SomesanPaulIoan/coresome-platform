# File Manager

## Scope

File Manager provides an authenticated browser view of an instance's encrypted `/workspace`. It does not expose the physical host, the container root or another customer's storage.

Supported operations are:

- directory listing and bounded search within the workspace;
- chunked/resumable upload;
- exact file download;
- streamed ZIP download of selected files;
- rename and confirmed delete;
- quota and transfer-status display;
- GPU-less access to supported retained workspaces.

## Architecture

The commercial service verifies account, deployment and lifecycle state, then creates a one-time deployment/tool grant. The gateway exchanges it for a scoped cookie and connects through a fixed server-side adapter.

The browser supplies only the authorized deployment/tool and a relative workspace path. It cannot supply a host, IP, port, container ID, remote command or upstream URL.

File operations execute through the workload's fixed workspace bridge. Customer files do not traverse or reside temporarily on the control service host.

~~~mermaid
flowchart LR
    browser["Browser"] --> gateway["Workspace gateway"]
    gateway --> auth["Commercial authorization"]
    gateway --> bridge["Fixed workspace bridge"]
    bridge --> workspace["Encrypted /workspace"]
~~~

## Filesystem security

- All paths are resolved relative to the authoritative workspace root.
- Descriptor-relative operations and no-follow semantics prevent symlink races.
- Traversal sequences and absolute escapes are rejected.
- The reserved transfer namespace cannot be addressed as customer content.
- The implementation refuses special files and unsupported file types.
- Errors do not reveal host paths.
- Access is rechecked during long operations and revoked on lifecycle or account transition.

The workspace's ext4 filesystem provides the hard quota. A successful-looking browser request is not accepted as proof that bytes fit; the final backend operation enforces the filesystem boundary.

## Resumable upload

Uploads use bounded chunks that do not require the whole file in service-host memory.

1. The backend validates destination, filename and declared metadata.
2. A temporary transfer record is created under the same workspace quota.
3. Each chunk is checked against the confirmed offset and length.
4. A retry rechecks the server-side offset rather than trusting the browser.
5. The final file is published atomically after all bytes are accepted.
6. Cancellation or expired authorization closes the process group and removes temporary state.

An interrupted upload may leave no final file. A completed file counts against the same quota as any other workspace data.

## Downloads and ZIP

Single-file downloads stream from the workload in bounded chunks. ZIP creation streams from a session-bound, single-use operation and does not buffer the archive in service-host memory or create a permanent duplicate under `/workspace`.

Download completion depends on both the server sending the stream and the customer's browser writing it. Customers should verify size or checksum for important output before deleting the source.

## Lifecycle

### Running

File Manager requires an authorized READY deployment and the tool capability from its template.

### Stopped

For supported storage-only instances, File Manager remains available through the GPU-less workspace path. Using it does not reacquire a GPU, resume compute or change the storage-only rate.

### Restart and Terminate

Restart revokes the active grant and requires a new connection after READY. Terminate revokes access, closes transfers and permanently removes the encrypted workspace.

A host outage can make a retained workspace temporarily inaccessible. No automatic cross-host copy exists.

## Resource and abuse controls

- request and chunk size limits;
- bounded concurrent transfers per account/deployment;
- bounded total and per-transfer rate;
- session expiry and revocation;
- traversal, symlink and reserved-path rejection;
- no arbitrary command execution;
- no content logging or customer-file analytics.

## Current limitation

The interactive transfer path still traverses the shared service host and is suitable for the current approved-account scope. Large-scale bulk transfer requires a dedicated authenticated data gateway with measured concurrency, bandwidth and isolation.

See [DATA_GATEWAY_ARCHITECTURE.md](DATA_GATEWAY_ARCHITECTURE.md), [ACCESS_GATEWAY.md](ACCESS_GATEWAY.md) and [STORAGE_LIFECYCLE.md](STORAGE_LIFECYCLE.md).
