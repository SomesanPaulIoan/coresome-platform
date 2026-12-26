# Shared Host-Local Model Cache Operations

## Scope

Phase 3C implements an owner-managed cache on each physical rig. There is no
NAS, cross-rig shared filesystem, customer upload cache, or cross-host move.
Each rig keeps one verified local copy of an approved public artifact set.
Phase 3D adds content-addressed Ollama OCI model stores while keeping the
same host-local, read-only, no-NAS design.

Layout:

```text
/var/lib/coresome-model-cache/
  <cache-id>/
    <immutable-40-character-revision>/
      <pinned model files>
  .staging/
```

The configured default budget is 200 GiB per rig. An import uses the greater
of configured headroom and the 20% available filesystem floor. The scheduler
accounts for customer workspace commitments and keeps the minimum included
workspace capacity available for the other eligible GPUs.

The Phase 20 agent patch also counts retained revisions, interrupted staging
and quarantined files toward the cache budget. It enforces the greater of the
configured free-space floor and 20% of the cache filesystem before download
and during writes. The pressure test uses a disposable ext4 filesystem in a
private mount namespace and a deterministic artifact transport.

```bash
sudo unshare --mount --propagation private python3 scripts/phase20/qualify_cache_filesystem.py
```

The test covers the local filesystem guard. The PostgreSQL reservation suite
also exercises competing workspace and cache commitments.
[Filesystem evidence](evidence/phase20/cache-filesystem.json)

## Manifest contract

Version-controlled manifests live in `models/cache/`. Every manifest pins:

- a normalized `cache_id` and public `owner/name` model ID;
- a 40-character immutable upstream Git revision;
- reviewed upstream SPDX license and redistribution permission;
- exact bytes and SHA-256 for every file;
- total bytes and no credentials or token-gated sources.

The checked-in manifests are verified against each upstream repository at the
pinned commit before release:

```bash
python3 scripts/phase3c/verify_model_cache_manifests.py \
  --output docs/evidence/phase3c-cache-manifest-verification.json
```

The verification reads Hugging Face's authoritative LFS SHA-256 metadata for
large tensor files and downloads/hashes ordinary small configuration and
tokenizer files. A release is blocked when a size or hash differs.

The cache downloader accepts no arbitrary URL, customer-supplied repository,
credential or private model. It constructs the Hugging Face URL only from an
approved manifest's public `model_id` and immutable revision.

## Publication and integrity

1. Artifacts download into a root-only staging directory with a configurable
   20 MiB/s default rate limit.
2. Interrupted HTTP transfers resume only after the server confirms the exact
   requested `Content-Range` offset.
   The incomplete `.part` file remains inside root-only staging after a
   network interruption so the next controlled sync can resume it. A
   completed file whose recorded SHA-256 matches is skipped without another
   download; a completed file with a wrong checksum is deleted and never
   published.
3. Every file is checked for exact size and SHA-256 before publication.
   Hugging Face artifacts use the pinned commit revision in the repository
   URL. Ollama OCI blobs use their immutable
   `registry.ollama.ai/v2/library/.../blobs/sha256:...` content address; the
   local Ollama manifest JSON is embedded and checksum-verified in the cache
   manifest, so there is no mutable tag fetch during host sync.
4. The complete revision is made read-only (`0555` directories, `0444` files)
   and atomically renamed to its immutable revision path.
5. An existing dirty revision is detected by metadata checks during routine
   reports and by full SHA-256 checks during operator verification. Failed
   publication never replaces a prior verified copy.

An import is bound to the host, filesystem device, model ID, immutable
revision, manifest SHA-256 and exact artifact size. The reservation includes
metadata headroom for staging. The downloader writes directly into staging
and publishes by renaming it on the same filesystem, so it needs no second
complete copy or archive extraction directory.

The agent runs the import in a background worker while it continues sending
heartbeats and processing workload commands. An identical request returns
the existing command. Other imports wait until the active reservation clears.
An unclaimed command can expire after five minutes. Once claimed, it stays
reserved across transport failures and process restarts. The worker has a
bounded deadline and retries transient network failures. Terminal failures
discard only the exact managed staging directory. The scheduler releases the
commitment after the terminal result is paired with a fresh filesystem sample.

Containers receive only an exact per-revision read-only bind mount at
`/opt/coresome/models/<cache-id>`. The runtime security verifier rejects any
unexpected source, destination, writable flag or capability. Shared weights
do not enter `/workspace` and do not consume the customer's SSD quota.

## Availability and scheduling

The agent advertises cache budget, used bytes, free budget, integrity state,
per-manifest progress and errors in its authenticated heartbeat. The control
plane stores this as `hosts.model_cache_json`; the commercial catalog shows a
model as pre-downloaded only when that exact cache ID is `ready` on the
selected host.

The controller can prefetch a missing model from its per-host allowlist when
the host reports support for coordinated imports, the cache and workspaces
share a filesystem, and there is sufficient reservable space. The controller
rate-limits automatic retries and stops retrying after three consecutive
failed or cancelled attempts for the same manifest. An operator can request
one approved model at a time through the same admission path.

Model loading, kernel compilation and VRAM initialization remain separate
post-start states and are never represented as a completed download.

## Administration

The commercial administration **Model cache** page shows per-host budget,
usage, import reservations, free filesystem bytes, revision, license,
download progress and integrity status. Operators
can request:

- **Verify SHA-256** — full artifact hashing on the host;
- **Download model** — populate the selected approved manifest;
- **Cleanup** — evict explicit cache IDs.

Administrative requests use a separate `model_cache` control-plane bearer
token whose only permitted routes are `/api/v1/model-cache/hosts/*`. The
customer commercial token cannot request cache maintenance, and this token
cannot enroll hosts, change agent configuration, request upgrades, create
instances or read administrative resources.

## Eviction

Eviction is explicit by cache ID. The Phase 20 agent patch retains references
for stopped workspaces as well as running and transitional allocations.
Unallocated revisions may be removed. Cache cleanup only touches approved
cache revision directories.

## Current manifests

The checked-in manifests cover:

- Qwen 2.5 7B Instruct, Qwen 2.5 Coder 7B Instruct and DeepSeek R1 Distill
  Qwen 7B;
- Qwen3 0.6B, Qwen3 14B AWQ, Qwen3 32B AWQ, Qwen2.5 72B Instruct AWQ and
  Qwen3 Coder 30B A3B Instruct FP8;
- Stable Diffusion XL Base 1.0, FLUX.2 Klein 4B FP8 and Wan 2.2 TI2V 5B;
- faster-whisper Large v3;
- content-addressed Ollama stores for Qwen 2.5 0.5B, Qwen3 8B, Qwen 2.5 Coder
  7B, DeepSeek R1 Distill 7B and Mistral 7B.

Commercial activation remains separate from manifest presence: a model is
deployable only after its exact runtime, GPU, topology, VRAM and output checks
pass live qualification. Ollama stores are merged into a read-only
`/run/coresome/ollama-models` view of host-cache symlinks; the customer
workspace receives no model weights.

Manifest verification against upstream LFS metadata is recorded in
[`evidence/phase3d-cache-manifest-verification.json`](evidence/phase3d-cache-manifest-verification.json)
(all 17 manifests). Ollama tag-to-digest and license-blob verification is
recorded in
[`evidence/phase3d-ollama-cache-manifest-verification.json`](evidence/phase3d-ollama-cache-manifest-verification.json).

## Phase 3D rollout state

| Host | Verified ready artifacts | Used cache bytes | Budget |
|---|---|---:|---:|
| Rig 1 | 14 ready (including SDXL, FLUX.2, five Ollama stores, Qwen3 0.6B/14B/32B, Qwen 2.5 7B, DeepSeek R1, Whisper) | 110.3 GiB | 200 GiB, 89.7 GiB budget free |
| Rig 2 | 14 ready (including SDXL, Wan 2.2, five Ollama stores, Qwen2.5 72B, Qwen3 0.6B/14B/32B, Qwen3 Coder 30B, Whisper) | 155.0 GiB | 200 GiB, 45.0 GiB budget free |
| Rig 3 | 10 ready (SDXL, FLUX.2, five Ollama stores, Qwen3 0.6B/14B, Whisper) | 49.7 GiB | 200 GiB, 150.3 GiB budget free |
| Rig 4 | 9 ready (SDXL, five Ollama stores, Qwen3 0.6B/14B, Whisper) | 38.1 GiB | 200 GiB, 161.9 GiB budget free |

At qualification time every host also retained at least 1.2 TB of usable
local disk after the cache, runtime images and customer/infrastructure
reserves. Partial or missing artifacts remain undisclosed in customer
recommendations; the UI reports `Cached and ready`, `Loading into GPU
memory`, `Preparing model` or `Temporarily unavailable` as separate states.

Qualified shared-cache uses in the current release are:

- SDXL Base 1.0 on every marketed single-GPU scope;
- FLUX.2 Klein 4B on Rig 3 RTX 5080;
- Wan 2.2 TI2V 5B on Rig 2 RTX 4090;
- Whisper Large v3 on every marketed GPU family;
- five Ollama stores on the hosts where their exact live scopes passed;
- Qwen 2.5 7B Instruct with vLLM TP2 on two Rig 1 RTX 4080 SUPER GPUs;
- Qwen3 14B/32B AWQ, Qwen 2.5 72B AWQ and Qwen3 Coder 30B FP8 on the exact
  measured multi-GPU scopes;
- Qwen3 0.6B as the read-only base for LoRA, QLoRA and the Jupyter notebook.

The live checks proved mounted weights were not writable, no base weights were
copied into `/workspace`, and customer model storage remained zero for every
qualified experiment. Active-use eviction protection is covered by the
model-cache unit/integration suite.
