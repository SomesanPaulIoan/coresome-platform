#!/bin/sh
set -eu

target=${1:-/workspace/ai-env}
case "${target}" in
  /workspace/*) ;;
  *)
    echo "Create virtual environments under /workspace so they remain quota-controlled." >&2
    exit 2
    ;;
esac

python3 -m venv --system-site-packages "${target}"
"${target}/bin/python" -m pip --version
printf 'Created %s using system-site-packages for the preinstalled CUDA libraries.\n' "${target}"
printf 'Activate with: . %s/bin/activate\n' "${target}"
