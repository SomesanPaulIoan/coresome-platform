#!/usr/bin/env bash
set -euo pipefail

# Local candidate only. Publication requires a fresh scan, signed SPDX SBOM
# and exact runtime qualification on the replacement digest.
base=100.106.202.56:9500/phase5s/pytorch-cuda-finetune:sha-a355091411da
base_id=sha256:a355091411dacb45f1ada84689be0fdd9efb97f852199c1e194d5b696ac70040
donor=coresome/comfyui:phase20-lfs-patched
donor_id=sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488
test "$(docker image inspect --format '{{.Id}}' "$base")" = "$base_id"
test "$(docker image inspect --format '{{.Id}}' "$donor")" = "$donor_id"

context=$(mktemp -d)
trap 'rmdir -- "$context"' EXIT
docker build --platform linux/amd64 --provenance=false --sbom=false \
  --build-arg "BASE=$base" --build-arg "DONOR=$donor" \
  --tag coresome/pytorch-cuda:phase23-remediation-candidate -f - "$context" <<'DOCKERFILE'
ARG BASE
ARG DONOR
FROM ${DONOR} AS patched-tools
FROM ${BASE}
RUN apt-get update \
 && apt-get install -y --no-install-recommends --only-upgrade linux-libc-dev=6.8.0-163.163 \
 && test "$(dpkg-query -W linux-libc-dev | cut -f2)" = 6.8.0-163.163 \
 && dpkg --purge git-lfs python3-pip python3-setuptools python3-wheel \
 && apt-get clean \
 && find /var/lib/apt/lists -maxdepth 1 -type f -delete
COPY --from=patched-tools --chmod=0755 /usr/local/bin/git-lfs /usr/local/bin/git-lfs
COPY --from=patched-tools --chmod=0644 /usr/share/doc/git-lfs-upstream/LICENSE.md /usr/share/doc/git-lfs-upstream/LICENSE.md
RUN git lfs version | grep -q '^git-lfs/3\.8\.1 .*go 1\.27\.5' \
 && python3 -m pip check \
 && python3 -c 'import torch, transformers, peft, trl, bitsandbytes, datasets; assert torch.version.cuda'
LABEL org.opencontainers.image.base.digest="sha256:a355091411dacb45f1ada84689be0fdd9efb97f852199c1e194d5b696ac70040"
DOCKERFILE
