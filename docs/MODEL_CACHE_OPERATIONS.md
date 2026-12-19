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

The configured default budget is 200 GiB per rig. Before a download, the
agent checks both the configured cache budget and a minimum 250 GiB physical
free-space headroom. Customer reservations, infrastructure reserve and
materialized LUKS files remain accounted separately.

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

Explicit sync commands start one background worker and return immediately, so
the agent command loop can continue acknowledging heartbeats and customer
lifecycle commands during a long download. A second sync is rejected while
one is active, automatic sync is skipped when customer compute is active, and
only one cache entry is downloaded at a time per host.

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

The agent's background sync loop downloads at most one missing manifest per
controlled interval, only when no customer compute workload is active. It is
rate-limited and defers if disk headroom is insufficient. Explicit operator
sync can target one or more approved IDs.

Model loading, kernel compilation and VRAM initialization remain separate
post-start states and are never represented as a completed download.

## Administration

The commercial administration **Model cache** page shows per-host budget,
usage, entries, revision, license, progress and integrity status. Operators
can request:

- **Verify SHA-256** — full artifact hashing on the host;
- **Sync approved** — populate missing approved manifests;
- **Cleanup** — evict explicit cache IDs.

Administrative requests use a separate `model_cache` control-plane bearer
token whose only permitted routes are `/api/v1/model-cache/hosts/*`. The
customer commercial token cannot request cache maintenance, and this token
cannot enroll hosts, change agent configuration, request upgrades, create
instances or read administrative resources.

## Eviction

Eviction is explicit by cache ID. It refuses any revision referenced by a
running, provisioning or stopping compute workload. Unallocated revisions
may be removed. Customer files are never considered cache artifacts and are
never removed by cache cleanup.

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

## Phase 3C rollout state

| Host | Verified ready artifacts | Used cache bytes | Budget |
|---|---|---:|---:|
| Rig 1 | SDXL Base 1.0, Qwen 2.5 7B Instruct, DeepSeek R1 Distill Qwen 7B | at least 37.4 GB | 200 GiB |
| Rig 2 | SDXL Base 1.0, DeepSeek R1 Distill Qwen 7B | about 22.2 GB | 200 GiB |
| Rig 3 | SDXL Base 1.0 | 6.94 GB | 200 GiB |
| Rig 4 | SDXL Base 1.0 | 6.94 GB | 200 GiB |

The transfers used the host agents' background workers, preserved interrupted
partial files, avoided active customer compute, and published only after exact
size and SHA-256 verification. Rig 1 also retained the optional Qwen 2.5 Coder
7B partial download for a later controlled sync; a partial artifact is never
mounted or advertised as ready.

Qualified shared-cache uses in the current release are:

- SDXL Base 1.0 on every marketed single-GPU scope;
- Qwen 2.5 7B Instruct with vLLM TP2 on two Rig 1 RTX 4080 SUPER GPUs;
- DeepSeek R1 Distill Qwen 7B with single-GPU vLLM on Rig 2 RTX 4090.

The live checks proved the mounted weights were not writable, no base weights
were copied into `/workspace`, and customer model storage remained zero for
SDXL and for vLLM `.safetensors` files. Active-use eviction protection is
covered by the model-cache unit/integration suite.
