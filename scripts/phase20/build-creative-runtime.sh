#!/usr/bin/env bash
set -euo pipefail

# Preserve Git LFS and the developer entry points while replacing the
# older distro copies found in the initial candidate's SPDX inventory.
base='coresome/comfyui:phase20-headers-163'
expected='sha256:58b30920496d12009702e48d0b64d8acff11fc33a869161cf263d6a634f051e6'
test "$(docker image inspect --format '{{.Id}}' "$base")" = "$expected"

context=$(mktemp -d)
trap 'rm -rf -- "$context"' EXIT
version=3.8.1
archive="git-lfs-linux-amd64-v${version}.tar.gz"
curl --fail --silent --show-error --location --max-time 90 --retry 2 \
  "https://github.com/git-lfs/git-lfs/releases/download/v${version}/${archive}" \
  --output "$context/$archive"
curl --fail --silent --show-error --location --max-time 90 --retry 2 \
  "https://raw.githubusercontent.com/git-lfs/git-lfs/v${version}/LICENSE.md" \
  --output "$context/git-lfs-LICENSE.md"
(
  cd "$context"
  sha256sum --check <<SUMS
e72cf723a4a660438862282e8aecf3885fc8123e88bfcad534cf6b941a354b75  $archive
4fae9062ab5cdd5fb15486b728534d8aded8b4ae9d84b6d66a956f5162c366b6  git-lfs-LICENSE.md
SUMS
  tar -xOzf "$archive" "git-lfs-${version}/git-lfs" >git-lfs
  chmod 0755 git-lfs
  rm -- "$archive"
)

docker build --platform linux/amd64 --provenance=false --sbom=false --network none \
  --tag coresome/comfyui:phase20-runtime-candidate -f - "$context" <<'DOCKERFILE'
FROM coresome/comfyui:phase20-headers-163
USER root
RUN dpkg --purge git-lfs python3-pip python3-setuptools python3-wheel
COPY --chmod=0755 git-lfs /usr/local/bin/git-lfs
COPY --chmod=0644 git-lfs-LICENSE.md /usr/share/doc/git-lfs-upstream/LICENSE.md
RUN git lfs version | grep -q '^git-lfs/3\.8\.1 ' \
 && python --version && python3 --version && pip --version && pip3 --version \
 && python3 -m pip check \
 && python3 -c 'import torch, safetensors, setuptools, wheel; print(torch.__version__)' \
 && python3 -m venv --system-site-packages /tmp/verify-venv \
 && /tmp/verify-venv/bin/python -m pip --version \
 && rm -rf /tmp/verify-venv
LABEL org.opencontainers.image.base.digest="sha256:58b30920496d12009702e48d0b64d8acff11fc33a869161cf263d6a634f051e6"
DOCKERFILE
