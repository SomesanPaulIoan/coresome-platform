# File Manager and transfers

File Manager is a browser view of the deployment's encrypted `/workspace`. It can browse, upload, download, rename and remove customer files without exposing a general host filesystem or forwarding arbitrary ports.

## Open File Manager

Open a READY instance and select **File Manager**. The file list is rooted at `/workspace`; the rest of the container and host are outside that root. Use the path breadcrumb to move between folders and the search field to filter the current view.

The storage summary reports used and available space from the instance quota. Files, partial uploads and generated outputs all consume that quota. If the quota is full, uploads and application writes fail until files are removed or storage is increased during a supported lifecycle operation.

## Upload files

1. Open the destination folder under `/workspace`.
2. Select **Upload** or drag files into the transfer area.
3. Keep the tab open while the transfer runs.
4. Use **Cancel** to stop a transfer and **Resume** or **Retry** to continue from the partition that the container has confirmed.

Uploads stream in bounded chunks. Coresome does not wait for the entire file to fit in the browser's memory. A multi-file upload is processed within the same quota and connection limits. Large datasets are often faster through SCP or SFTP when a direct network path is available.

If a file already exists, confirm the overwrite prompt. Do not use upload completion as a substitute for a workload-level integrity check; verify important artifacts with a checksum or by opening them.

## Download files and ZIP archives

Select a file and choose **Download** to stream the exact file from the instance. Select several files or folders and choose **Download ZIP** to receive one archive. ZIP creation is streamed and does not create a second permanent copy inside `/workspace`; the download still consumes browser bandwidth and time proportional to its size.

After a download completes, verify its size and, when available, its checksum before deleting the source. Some browsers report a completed request before the file has finished being written to disk; wait for the browser's own completion status.

## Safe file operations

The file manager rejects paths that escape `/workspace`, including traversal sequences and symlinks that point outside the root. It also reserves internal transfer paths so customer names cannot collide with temporary upload metadata.

- Rename and delete actions are scoped to the selected path.
- A delete confirmation names the target; review it before accepting.
- Never store private keys or long-lived provider tokens in a folder that will be synced to Git or shared as a dataset.
- Do not rely on hidden dotfiles as a security boundary.

## Files while stopped

For templates that expose GPU-less file access, File Manager can remain available after Stop. This lets you inspect or download the encrypted workspace without reserving a GPU. Opening File Manager never starts the instance or changes GPU billing; storage-only billing continues until Terminate.

Start reacquires compatible GPUs on the original host and restores normal compute access. Terminate permanently deletes the workspace and revokes File Manager access. A host outage can make a retained workspace temporarily unavailable; there is no automatic copy on another host.

## Transfer troubleshooting

If an upload fails, check the quota, the selected folder and the connection indicator before retrying. Resume performs a fresh offset check so a retry does not silently double-count bytes or leave a complete-looking truncated file. If a large download disconnects, retry the transfer and compare size or checksum with the instance-side file.

For very large or automated transfers, use SCP or SFTP as described in [Public SSH access](/docs/public-ssh). For workspace retention and billing rules, read [Storage and data persistence](/docs/storage-and-persistence).
