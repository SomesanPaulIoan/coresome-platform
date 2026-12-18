# Optional Host-Local Public Model Cache

## Status

Design and manifest verification are implemented. No model cache is mounted
into customer containers and no large models are being downloaded
automatically. Enabling a cache requires a runtime/security change and a
measured rig-by-rig disk budget.

In Phase 2B.2, clean per-customer downloads were validated without a shared
cache: Qwen2.5-7B-Instruct downloaded and ran in BF16 on two RTX 5080 GPUs,
and an interrupted Qwen2.5-0.5B-Instruct download resumed successfully from
23,013,855 partial bytes. Those files remained inside that customer's
encrypted workspace and were destroyed at termination.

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
  <owner>/
    <model>/
      <immutable-40-character-revision>/
        manifest.json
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

## Limited proof of concept

A safe first proof of concept is one architecture-independent metadata/token
fixture or a public model no larger than the explicitly reserved budget. A
full 15 GB model should not be introduced on all rigs merely to demonstrate
the scheme. The current phase intentionally does not download Qwen, DeepSeek,
Llama, Mistral, Gemma, FLUX or Stable Diffusion into a shared cache.
