#!/usr/bin/env bash
set -Eeuo pipefail

# Rebuild every customer-deployable Coresome runtime image from pinned
# official base digests and current Ubuntu security repositories. This script
# does not stop containers, restart Docker, change NVIDIA configuration, or
# touch mining workloads.
#
# Usage: rebuild-customer-images.sh [version] [target ...]
# Targets: all base pytorch jupyter comfyui ollama audio vllm
#          pytorch-finetune jupyter-finetune

repo_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
version=${1:-phase5s}
if [[ $# -gt 0 ]]; then shift; fi
targets=("$@")
if [[ ${#targets[@]} -eq 0 || ${targets[0]} == "all" ]]; then
  targets=(
    base pytorch jupyter comfyui ollama audio vllm
    pytorch-finetune jupyter-finetune
  )
fi

[[ ${version} =~ ^[a-z0-9][a-z0-9._-]{1,40}$ ]] || {
  echo "invalid image version: ${version}" >&2
  exit 2
}

lock_file=${CORESOME_IMAGE_BUILD_LOCK:-/run/lock/coresome-customer-image-build.lock}
if [[ -w $(dirname "${lock_file}") ]]; then
  exec 9>"${lock_file}"
  flock -w 7200 9
else
  mkdir -p /tmp/coresome-image-build
  exec 9>"/tmp/coresome-image-build/$(id -u).lock"
  flock -w 7200 9
fi

cuda_image=nvidia/cuda:12.8.1-devel-ubuntu24.04@sha256:520292dbb4f755fd360766059e62956e9379485d9e073bbd2f6e3c20c270ed66
vllm_image=vllm/vllm-openai@sha256:d825baf9ce4b1b6bfc5ecc7b79880c7e6748c65a72d697ce3d47607aafa84c6e
log_dir=${CORESOME_IMAGE_BUILD_LOG_DIR:-/tmp/coresome-image-build}
mkdir -p "${log_dir}"

log() {
  printf '[%s] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"
}

build_image() {
  local name=$1
  shift
  local log_file="${log_dir}/${version}-${name}.log"
  log "building ${name}"
  if ! docker build \
      --platform linux/amd64 \
      --progress plain \
      --provenance=false \
      --sbom=false \
      --no-cache \
      "$@" \
      "${repo_dir}" >"${log_file}" 2>&1; then
    tail -n 80 "${log_file}" >&2
    echo "image build failed: ${name}; log=${log_file}" >&2
    return 1
  fi
}

build_base() {
  build_image "developer-base" \
    --pull \
    --build-arg "CUDA_IMAGE=${cuda_image}" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${repo_dir}/containers/base/Dockerfile" \
    --tag "coresome/developer-base-cuda128:${version}"
  docker tag "coresome/developer-base-cuda128:${version}" \
    "coresome/cuda-ubuntu:${version}"
}

build_pytorch() {
  build_image "pytorch" \
    --build-arg "BASE_IMAGE=coresome/developer-base-cuda128:${version}" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${repo_dir}/containers/pytorch/Dockerfile" \
    --tag "coresome/pytorch-cuda:${version}"
}

build_jupyter() {
  build_image "jupyterlab" \
    --build-arg "BASE_IMAGE=coresome/pytorch-cuda:${version}" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${repo_dir}/containers/jupyter/Dockerfile" \
    --tag "coresome/jupyterlab:${version}"
}

build_comfyui() {
  build_image "comfyui" \
    --build-arg "BASE_IMAGE=coresome/pytorch-cuda:${version}" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${repo_dir}/containers/comfyui/Dockerfile" \
    --tag "coresome/comfyui:${version}"
}

build_ollama() {
  build_image "ollama" \
    --build-arg "BASE_IMAGE=coresome/cuda-ubuntu:${version}" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${repo_dir}/containers/ollama/Dockerfile" \
    --tag "coresome/ollama:${version}"
}

build_audio() {
  build_image "audio" \
    --build-arg "BASE_IMAGE=coresome/pytorch-cuda:${version}" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${repo_dir}/containers/audio/Dockerfile" \
    --tag "coresome/audio:${version}"
}

build_vllm() {
  build_image "vllm" \
    --pull \
    --build-arg "UPSTREAM_IMAGE=${vllm_image}" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${repo_dir}/containers/vllm/Dockerfile" \
    --tag "coresome/vllm-cuda:${version}"
}

build_pytorch_finetune() {
  build_image "pytorch-finetune" \
    --build-arg "BASE_IMAGE=coresome/pytorch-cuda:${version}" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${repo_dir}/containers/pytorch/Dockerfile.phase3d" \
    --tag "coresome/pytorch-cuda:${version}-finetune"
}

build_jupyter_finetune() {
  build_image "jupyterlab-finetune" \
    --build-arg "BASE_IMAGE=coresome/pytorch-cuda:${version}-finetune" \
    --build-arg "TEMPLATE_VERSION=${version}" \
    --file "${repo_dir}/containers/jupyter/Dockerfile" \
    --tag "coresome/jupyterlab:${version}-finetune"
}

for target in "${targets[@]}"; do
  case "${target}" in
    base) build_base ;;
    pytorch) build_pytorch ;;
    jupyter) build_jupyter ;;
    comfyui) build_comfyui ;;
    ollama) build_ollama ;;
    audio) build_audio ;;
    vllm) build_vllm ;;
    pytorch-finetune) build_pytorch_finetune ;;
    jupyter-finetune) build_jupyter_finetune ;;
    *)
      echo "unknown target: ${target}" >&2
      exit 2
      ;;
  esac
done

printf 'CUSTOMER_IMAGE_BUILD_COMPLETE version=%s\n' "${version}"
docker images --no-trunc --format '{{.Repository}}:{{.Tag}} {{.ID}} {{.Size}}' |
  grep -E "^coresome/(cuda-ubuntu|developer-base-cuda128|pytorch-cuda|jupyterlab|comfyui|ollama|audio|vllm-cuda):${version}(-finetune)? " |
  sort
