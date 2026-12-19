#!/usr/bin/env bash
set -Eeuo pipefail

# Build Coresome Apps images on the controlled Rig 2 build host. This script
# never stops a miner, restarts Docker, or changes NVIDIA configuration.
source_dir=${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}
shift || true
targets=("$@")
if [[ ${#targets[@]} -eq 0 ]]; then
  targets=(comfyui ollama)
fi

version=phase3b
expected_pytorch_base=7da3a5426adccea0607f0b8f360e066cab44aa18cfc7b25047b64cd3ba46fd70
expected_ubuntu_base=460aa13f0c7a0d0f45b5dcfc16f60cea8f2a41e626ec94d743a3f01c522a1e66

test "$(sudo -n docker image inspect coresome/pytorch-cuda:phase2b2 --format '{{.Id}}')" = "sha256:${expected_pytorch_base}"
test "$(sudo -n docker image inspect coresome/cuda-ubuntu:phase2b2 --format '{{.Id}}')" = "sha256:${expected_ubuntu_base}"

for target in "${targets[@]}"; do
  case "${target}" in
    comfyui)
      sudo -n docker build \
        --build-arg "TEMPLATE_VERSION=${version}" \
        --file "${source_dir}/containers/comfyui/Dockerfile" \
        --tag "coresome/comfyui:${version}" \
        "${source_dir}"
      ;;
    ollama)
      sudo -n docker build \
        --build-arg "TEMPLATE_VERSION=${version}" \
        --file "${source_dir}/containers/ollama/Dockerfile" \
        --tag "coresome/ollama:${version}" \
        "${source_dir}"
      ;;
    *)
      echo "unknown target: ${target}" >&2
      exit 2
      ;;
  esac
done

sudo -n docker images --no-trunc --format '{{.Repository}}:{{.Tag}} {{.ID}} {{.Size}}' \
  | grep -E '^coresome/(comfyui|ollama):phase3b ' | sort
