#!/usr/bin/env bash
set -Eeuo pipefail

# Build a deterministic agent release archive for the existing authenticated
# stage_agent_update path. This script does not install or restart an agent.
#
# Usage: build-agent-release.sh <source-dir> <output-dir>

source_dir=${1:?source directory required}
output_dir=${2:?output directory required}

version=$(PYTHONPATH="${source_dir}" python3 -c 'import coresome; print(coresome.__version__)')
[[ ${version} =~ ^[0-9A-Za-z][0-9A-Za-z._-]+$ ]] || {
  echo "invalid agent version" >&2
  exit 1
}
install -d -m 0750 "${output_dir}"
temporary=$(mktemp -d)
trap 'rm -rf -- "${temporary}"' EXIT
cp -a "${source_dir}/coresome" "${temporary}/coresome"
if [[ -f ${source_dir}/examples/training_dataset.py ]]; then
  install -d -m 0755 "${temporary}/coresome/training_helpers"
  install -m 0644 "${source_dir}/examples/finetune_lora.py" "${source_dir}/examples/training_dataset.py" \
    "${temporary}/coresome/training_helpers/"
fi
if [[ -d ${source_dir}/models/cache ]]; then
  install -d -m 0755 "${temporary}/coresome/model_cache_manifests"
  install -m 0644 "${source_dir}"/models/cache/*.json \
    "${temporary}/coresome/model_cache_manifests/"
fi
if [[ -d ${source_dir}/containers/jupyter/examples ]]; then
  cp -a "${source_dir}/containers/jupyter/examples" \
    "${temporary}/coresome/jupyter_examples"
fi
if [[ -f ${source_dir}/examples/finetune_lora.ipynb ]]; then
  install -d -m 0755 "${temporary}/coresome/jupyter_examples"
  install -m 0644 "${source_dir}/examples/finetune_lora.ipynb" \
    "${temporary}/coresome/jupyter_examples/finetune_lora.ipynb"
fi
install -m 0755 "${source_dir}/packaging/agent-entrypoint.py" \
  "${temporary}/agent-entrypoint.py"
find "${temporary}" -type d -exec chmod 0755 {} +
find "${temporary}" -type f -exec chmod 0644 {} +
chmod 0755 "${temporary}/agent-entrypoint.py"

archive="${output_dir}/coresome-agent-${version}.tar.gz"
tar \
  --sort=name \
  --mtime='UTC 1970-01-01' \
  --owner=0 \
  --group=0 \
  --numeric-owner \
  --exclude='*/__pycache__' \
  --exclude='*.pyc' \
  -czf "${archive}" \
  -C "${temporary}" \
  .
sha256sum "${archive}" | awk '{print $1}' > "${archive}.sha256"
chmod 0640 "${archive}" "${archive}.sha256"
printf 'AGENT_RELEASE_BUILT version=%s archive=%s sha256=%s\n' \
  "${version}" "${archive}" "$(cat "${archive}.sha256")"
