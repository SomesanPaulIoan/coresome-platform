#!/usr/bin/env bash
set -Eeuo pipefail

# Scan, SBOM-attest, publish and Cosign-sign every rebuilt customer image.
# Existing immutable registry tags and rollback images are never deleted.
#
# Usage: publish-customer-images.sh [version]

repo_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
version=${1:-phase5s}
[[ ${version} =~ ^[a-z0-9][a-z0-9._-]{1,40}$ ]] || {
  echo "invalid image version: ${version}" >&2
  exit 2
}

publish="${repo_dir}/scripts/phase2a2/publish-signed-image.sh"
[[ -x ${publish} ]] || {
  echo "signed image publication script is unavailable: ${publish}" >&2
  exit 1
}

images=(
  "coresome/cuda-ubuntu:${version}|phase5s/cuda-ubuntu"
  "coresome/pytorch-cuda:${version}|phase5s/pytorch-cuda"
  "coresome/jupyterlab:${version}|phase5s/jupyterlab"
  "coresome/vllm-cuda:${version}|phase5s/vllm-cuda"
  "coresome/comfyui:${version}|phase5s/comfyui"
  "coresome/ollama:${version}|phase5s/ollama"
  "coresome/audio:${version}|phase5s/audio"
  "coresome/pytorch-cuda:${version}-finetune|phase5s/pytorch-cuda-finetune"
  "coresome/jupyterlab:${version}-finetune|phase5s/jupyterlab-finetune"
)

for entry in "${images[@]}"; do
  source_image=${entry%%|*}
  repository=${entry#*|}
  sudo -n docker image inspect "${source_image}" >/dev/null
  sudo -n env \
    CORESOME_DOCKER_BIN=docker \
    "${publish}" "${source_image}" "${repository}"
done
