#!/usr/bin/env bash
set -euo pipefail

baseline=coresome/ollama:phase5s
baseline_id=sha256:d1c83847cc5a1a53ae616cb6cc1d106d590bdc9a30376780eab2132afcaf17bf
donor=coresome/comfyui:phase20-lfs-patched
donor_id=sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488
test "$(docker image inspect --format '{{.Id}}' "$baseline")" = "$baseline_id"
test "$(docker image inspect --format '{{.Id}}' "$donor")" = "$donor_id"

context=$(mktemp -d)
trap 'rmdir -- "$context"' EXIT
docker build --platform linux/amd64 --provenance=false --sbom=false \
  --tag coresome/ollama:phase21-2-remediation-candidate -f - "$context" <<'DOCKERFILE'
FROM coresome/comfyui:phase20-lfs-patched AS release-tools
FROM coresome/ollama:phase5s
RUN apt-get update \
 && apt-get install -y --no-install-recommends --only-upgrade linux-libc-dev=6.8.0-163.163 \
 && test "$(dpkg-query -W linux-libc-dev | cut -f2)" = 6.8.0-163.163 \
 && dpkg --purge git-lfs python3-pip python3-setuptools python3-wheel \
 && apt-get clean \
 && find /var/lib/apt/lists -maxdepth 1 -type f -delete
COPY --from=release-tools --chmod=0755 /usr/local/bin/git-lfs /usr/local/bin/git-lfs
COPY --from=release-tools --chmod=0644 /usr/share/doc/git-lfs-upstream/LICENSE.md /usr/share/doc/git-lfs-upstream/LICENSE.md
RUN git lfs version | grep -q '^git-lfs/3\.8\.1 .*go 1\.27\.5' \
 && python --version && python3 --version && pip --version && pip3 --version \
 && python3 -m pip check \
 && command -v ollama
LABEL org.opencontainers.image.base.digest="sha256:d1c83847cc5a1a53ae616cb6cc1d106d590bdc9a30376780eab2132afcaf17bf"
DOCKERFILE
