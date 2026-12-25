# Optional Host-Local Public Model Cache

## Status

Phase 3C implemented the host-local, read-only shared cache, controlled
downloads, manifest publication, customer mounts, admin controls and
integrity checks. Phase 3D extends the same cache to pinned Ollama OCI model
stores and additional LLM, image, video, audio and training artifacts.
Operational details are in
[MODEL_CACHE_OPERATIONS.md](MODEL_CACHE_OPERATIONS.md). Commercial activation
of a model remains separate from cache publication and requires live
qualification for the exact runtime, precision, GPU, topology and workload.

Phase 2B.2 established the customer-workspace download and resume baseline.
Phase 3C adds the separate host cache so approved public base artifacts can be
prepared once per rig and mounted read-only without entering any customer
workspace quota.

## Goals

- reduce repeated public-model downloads on a physical host;
- keep cache traffic out of customer storage quotas without reducing the
  storage promised to deployable GPU packages;
- prevent private models, credentials and cross-customer data from entering
  the shared cache;
- provide deterministic manifests and safe eviction.

## Layout and ownership

The proposed host layout is:

```text
/var/lib/coresome-model-cache/
  <approved-cache-id>/
    <immutable-40-character-revision>/
      <validated model files>
```

The root is host-owned, mode `0711`. Model directories are root-owned and
read-only (`0555` for directories, `0444` for regular files). A future
container mount is read-only and unique per manifest, with no host shell,
write access, Docker socket or credential directory alongside it.

Mounts must not be introduced through an unreviewed runtime path. The current
customer security profile must remain read-only at the root and must not gain
capabilities or host mounts to support caching.

## Manifest contract

`tools/model_cache.py` validates:

- `schema_version: 1`;
- public, non-token-gated model identity in `owner/name` form;
- an immutable 40-character commit-style revision;
- explicit reviewed license and redistribution permission;
- normalized relative file paths, regular files and no symlinks;
- SHA-256 and exact byte size for every file;
- a total not exceeding an explicitly configured host byte budget.

The tool never downloads files and never accepts credentials.

Example shape:

```json
{
  "schema_version": 1,
  "model_id": "Qwen/Qwen2.5-7B-Instruct",
  "visibility": "public",
  "requires_token": false,
  "revision": "<40-character immutable commit>",
  "license": {
    "spdx": "<reviewed SPDX identifier>",
    "redistribution_allowed": true,
    "reviewed_by": "<operator>"
  },
  "total_bytes": 0,
  "files": [
    {
      "path": "model.safetensors",
      "size_bytes": 0,
      "sha256": "<64-character lowercase sha256>"
    }
  ]
}
```

Validate a staged manifest without exposing it:

```bash
python3 tools/model_cache.py \
  --manifest /path/to/manifest.json \
  --cache-root /var/lib/coresome-model-cache/candidate \
  --budget-gib 25
```

## Disk budgeting

The cache budget is separate from:

- every customer's reserved storage;
- materialized customer LUKS files;
- Docker images, containers and build cache;
- the scheduler's infrastructure reserve.

The cache may use only storage explicitly marked uncommitted after the host
can still guarantee every advertised standard package. If that condition
fails, eviction runs before any new model version is admitted. A deployment
must never reduce another customer's reserved capacity.

## Licenses and privacy

Only public models with reviewed redistribution rights may be cached.
Private repositories, gated downloads, customer uploads, API tokens, access
keys and organization-specific revisions are forbidden. The cache service
runs without customer credentials and logs no authorization headers or signed
URLs.

Customers receive a mount only for the exact model revision selected by the
platform. Directory listings must not reveal other tenants' activity. Shared
files are read-only.

## Eviction and versions

- A revision directory is immutable after publication.
- A new revision is staged and verified before an atomic rename.
- Version retention is explicit by manifest.
- Least-recently-used and unpinned-age eviction applies only to complete,
  verified revisions.
- Eviction never touches a revision currently mounted into an active
  container.
- A failed download or checksum mismatch stays outside the published root
  and is removed by exact path.

## Implemented controls

- approved manifests are version-controlled under `models/cache/` and bundled
  with immutable agent releases;
- agents publish complete verified revisions read-only and report state in
  heartbeats;
- containers receive only exact read-only mounts at
  `/opt/coresome/models/<cache-id>`;
- Ollama OCI manifests pin immutable manifest and blob SHA-256 values, embed
  the small local Ollama manifest JSON, and never fetch a mutable model tag at
  host-sync time;
- when one or more Ollama models are selected, the host creates a root-owned
  read-only symlink view under `/run/coresome/ollama-models`; the workloads
  read that view with `OLLAMA_MODELS`, and the customer workspace remains free
  of shared model copies;
- downloads are rate-limited, resumable and run only while no customer compute
  workload is active;
- cache use is reported separately from customer reserved storage;
- eviction is explicit and refuses artifacts used by active workloads;
- administrative sync, full SHA-256 verification and cleanup use a dedicated
  narrow token and audited API.

The cache writer now checks the larger of its configured minimum headroom and
20% of the filesystem size before admission and each write. Interrupted files
can resume under the same floor. An agent rollout and a live pressure canary
are required to apply this change across the fleet.
