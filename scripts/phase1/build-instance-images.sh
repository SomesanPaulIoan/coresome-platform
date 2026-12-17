#!/usr/bin/env bash
set -Eeuo pipefail

source_dir=${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}
targets=("${@:2}")
if [[ ${#targets[@]} -eq 0 ]]; then
  targets=(base pytorch jupyter)
fi

for target in "${targets[@]}"; do
  case "${target}" in
    base)
      docker build --pull \
        --file "${source_dir}/containers/base/Dockerfile" \
        --tag coresome/cuda-ubuntu:phase1 \
        "${source_dir}"
      ;;
    pytorch)
      docker build \
        --file "${source_dir}/containers/pytorch/Dockerfile" \
        --tag coresome/pytorch-cuda:phase1 \
        "${source_dir}"
      ;;
    jupyter)
      docker build \
        --file "${source_dir}/containers/jupyter/Dockerfile" \
        --tag coresome/jupyterlab:phase1 \
        "${source_dir}"
      ;;
    vllm)
      docker build --pull \
        --file "${source_dir}/containers/vllm/Dockerfile" \
        --tag coresome/vllm-cuda:phase1 \
        "${source_dir}"
      ;;
    *)
      echo "unknown target: ${target}" >&2
      exit 2
      ;;
  esac
done
docker images --format '{{.Repository}}:{{.Tag}} {{.ID}} {{.Size}}' |
  grep '^coresome/' || true

