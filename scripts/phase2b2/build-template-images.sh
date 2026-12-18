#!/usr/bin/env bash
set -Eeuo pipefail

# Build the pinned Phase 2B.2 developer images without changing any running
# container, tag, Docker daemon setting, or host driver.
#
# Usage: build-template-images.sh <source-dir> [base|pytorch|jupyter|vllm ...]

source_dir=${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}
shift || true
targets=("$@")
if [[ ${#targets[@]} -eq 0 ]]; then
  targets=(base pytorch jupyter vllm)
fi

version=phase2b2
cuda_base='nvidia/cuda:12.4.1-devel-ubuntu22.04@sha256:da6791294b0b04d7e65d87b7451d6f2390b4d36225ab0701ee7dfec5769829f5'
cuda_pytorch_base='nvidia/cuda:12.8.1-devel-ubuntu22.04@sha256:a99a1860ba8e2916e5c3e73b72ec4c4301653a84586e05bfc9a2aa2d58027e97'

build_base() {
  docker build --pull \
    --build-arg "CUDA_IMAGE=${cuda_base}" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${source_dir}/containers/base/Dockerfile" \
    --tag "coresome/cuda-ubuntu:${version}" \
    "${source_dir}"
}

build_pytorch_base() {
  docker build --pull \
    --build-arg "CUDA_IMAGE=${cuda_pytorch_base}" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${source_dir}/containers/base/Dockerfile" \
    --tag "coresome/developer-base-cuda128:${version}" \
    "${source_dir}"
}

for target in "${targets[@]}"; do
  case "${target}" in
    base)
      build_base
      ;;
    pytorch)
      build_pytorch_base
      docker build \
        --build-arg "TEMPLATE_VERSION=${version}" \
        --file "${source_dir}/containers/pytorch/Dockerfile" \
        --tag "coresome/pytorch-cuda:${version}" \
        "${source_dir}"
      ;;
    jupyter)
      docker build \
        --build-arg "TEMPLATE_VERSION=${version}" \
        --file "${source_dir}/containers/jupyter/Dockerfile" \
        --tag "coresome/jupyterlab:${version}" \
        "${source_dir}"
      ;;
    vllm)
      docker build --pull \
        --build-arg "TEMPLATE_VERSION=${version}" \
        --file "${source_dir}/containers/vllm/Dockerfile" \
        --tag "coresome/vllm-cuda:${version}" \
        "${source_dir}"
      ;;
    *)
      echo "unknown target: ${target}" >&2
      exit 2
      ;;
  esac
done

docker images --no-trunc --format \
  '{{.Repository}}:{{.Tag}} {{.ID}} {{.Size}}' |
  grep -E '^coresome/(cuda-ubuntu|developer-base-cuda128|pytorch-cuda|jupyterlab|vllm-cuda):phase2b2 ' |
  sort
