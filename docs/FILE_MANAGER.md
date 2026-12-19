# Coresome File Manager

The File Manager is a graphical, instance-scoped browser view of the
customer's encrypted `/workspace`. It never mounts customer volumes on the
VPS, never accepts a host path and never starts a stopped instance.

## Functional surface

The browser UI provides:

- folder navigation with breadcrumbs, Up, Refresh and bounded search;
- folder creation;
- single-file and multi-file upload;
- drag-and-drop upload into the current folder;
- download, rename, move, copy and delete;
- multi-file selection and destructive confirmation;
- sorting by name, size and modification time;
- file size and modification timestamp;
- encrypted-filesystem used, remaining and total storage;
- per-file upload/download progress and clear error state;
- cancellation of active uploads and cleanup of their partial data.

Filename and file content are treated as untrusted data. Downloads are always
sent as `application/octet-stream` attachments with a sandboxed content policy;
HTML, JavaScript, SVG and other active files are not rendered inline in the
privileged dashboard origin.

The File Manager is available while the deployment is `READY` and the template
supports Python. For storage-only instances it is also available while
`STOPPED` through the bounded GPU-less storage-access service. It is
unavailable while provisioning, restarting or terminated. Opening it never
reserves a GPU, starts compute or alters billing.

## Architecture

```text
browser File Manager
  |
  | HTTPS, instance/tool cookie, CSRF, exact Origin
  v
gateway
  |
  | forced OpenSSH command, no PTY, fixed deployment
  v
container-side workspace bridge
  |
  | fd-relative operations with O_NOFOLLOW
  v
encrypted ext4 /workspace on the GPU host
```

The gateway does not construct shell commands from browser paths or filenames.
It sends a JSON operation to a fixed server-owned helper through a forced SSH
command. The helper performs all filesystem work inside the workload
container. Customer filenames are passed as data, never shell syntax.

The encrypted volume remains the only durable store. The gateway has no
permanent customer staging directory. Upload bodies are bounded in memory to
one 8 MiB chunk, streamed over SSH to a hidden temporary file inside the
customer's encrypted filesystem and renamed atomically after validation.
Downloads are streamed in the other direction. An uploaded file is never
buffered whole in VPS memory.

## File-operation security

The container bridge opens `/workspace` once with `O_DIRECTORY | O_NOFOLLOW`,
checks ownership, and performs every operation relative to directory file
descriptors one component at a time. This prevents validation/use races and
directory traversal.

The bridge enforces:

- absolute path length of 4096 bytes and at most 128 components;
- rejection of NUL bytes and every `..` component;
- `O_NOFOLLOW` on root, directories, files, copy targets and temporary files;
- rejection of symlink and special-file copy;
- no modification of the `/workspace` root itself;
- list and search limits of 5,000 entries;
- search depth of eight and a ten-second search deadline;
- recursive copy/delete limits of 50,000 entries;
- locked upload temporary files to prevent offset races.

The hidden `.coresome-transfers` directory is omitted from listings, opened
through the same no-follow checks and rejected as a reserved path by every
user-addressable bridge operation. A browser operation therefore cannot list,
rename, delete, copy into or upload into the internal transfer area.

The helper does not expose environment variables, credentials, runtime
configuration, `/run/coresome`, the container root or any path outside the
rooted `/workspace` descriptor. Cross-instance access is prevented by the
deployment-scoped ephemeral SSH key and the container boundary.

## Streaming and resumable upload

The UI splits a file into chunks no larger than 8 MiB. Each request carries:

- a random 32-character hexadecimal upload ID;
- the root-relative destination;
- an offset, expected total size and final-chunk flag;
- a SHA-256 value when the browser can calculate it without unbounded memory.

The container bridge:

1. checks the current temporary-file length and rejects an offset ahead of it;
2. truncates safely to a retried offset when a prior response was lost;
3. appends at that offset, flushes with `fsync`, and keeps the partial file
   inside the quota-controlled encrypted filesystem;
4. enforces the declared size;
5. computes SHA-256 over the complete file;
6. rejects a provided-checksum mismatch;
7. atomically renames the temporary file into the destination;
8. writes a bounded completion receipt and returns the verified checksum,
   size and current storage usage.

The browser retries a failed chunk, asks the server for the stored offset and
continues from the exact confirmed position. The 24 MiB live acceptance test
injects a transport failure into a middle chunk and verifies that the resumed
file and a subsequent download have the correct SHA-256.

The UI computes a SHA-256 for files up to 64 MiB. The server computes and
returns the full-file SHA-256 on every finalized upload, including larger
files, without loading the whole file into VPS memory.

Two upload workers operate concurrently for a selected batch. The gateway's
global upload semaphore bounds aggregate chunk processing. Cancellation aborts
the browser request and deletes the hidden partial file and receipt. A
maintenance operation removes abandoned `u-*` transfer files older than
24 hours, and permanent termination destroys the whole encrypted volume.

## Download and progress

Downloads use an HTTP streaming response with `Accept-Ranges: bytes`. Browsers
using the File System Access API write 8 MiB ranges positionally and retry an
interrupted range; browsers without that API receive a normal attachment
download. The gateway streams 64 KiB chunks and terminates the child process
on a broken connection.

The live suite downloads with the normal browser download manager, compares
the result byte-for-byte and records measured time and MiB/s in the Phase 2C
report.

## Storage quota and lifecycle

The per-instance LUKS2 ext4 volume is the hard quota boundary. Partially
uploaded hidden files consume the same filesystem as completed files, so an
upload can never borrow space reserved for another customer. Disk-full errors
become a clear `STORAGE_FULL` response. There is no unreserved staging volume
outside this quota.

The live quota test allocated a 20 GiB encrypted workspace and attempted a
21 GiB allocation. The kernel returned `ENOSPC` (`EXIT:1`); available bytes
changed only from `20,898,590,720` to `20,898,586,624`, and no partial
allocation remained.

- **Stop** preserves all completed workspace files and keeps browsing,
  uploads, downloads and ZIP archives available without a GPU. **Start** and
  **Restart** preserve the same encrypted workspace.
- **Terminate** destroys the encrypted volume and all hidden transfer files.
- File Manager never starts a stopped instance or changes compute billing.
- Workspace storage is local-compute state, not an independent backup.

## Current scalability limitation

The private Phase 2C path is functionally complete for approved accounts and
keeps memory and filesystem use bounded, but all bytes currently pass through
the VPS gateway. The control-plane VPS must not become the permanent public
bulk-data bottleneck. A separate data gateway or per-rig authenticated ingress
is required before public launch; the evaluated design constraints are in
[`ACCESS_GATEWAY.md`](ACCESS_GATEWAY.md).
