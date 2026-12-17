#!/usr/bin/env bash
set -Eeuo pipefail

script_path=${BASH_SOURCE[0]:-}
if [[ -n ${script_path} ]]; then
  default_source=$(cd "$(dirname "${script_path}")/../.." && pwd)
else
  default_source=$(pwd)
fi
source_dir=${1:-${default_source}}
[[ ${EUID} -eq 0 ]] || {
  echo "run as root" >&2
  exit 1
}
[[ -r ${source_dir}/systemd/nvidia-cdi-refresh.service ]] || {
  echo "invalid source directory: ${source_dir}" >&2
  exit 1
}
command -v nvidia-ctk >/dev/null || {
  echo "nvidia-ctk is missing" >&2
  exit 1
}

install -m 0644 "${source_dir}/systemd/nvidia-cdi-refresh.service" \
  /etc/systemd/system/nvidia-cdi-refresh.service
install -m 0644 "${source_dir}/systemd/nvidia-cdi-refresh.path" \
  /etc/systemd/system/nvidia-cdi-refresh.path

# A persisted CDI file embeds /dev/nvidiaN minors. Those minors can change
# across reboots, so Docker must consume the spec generated for the current boot.
if [[ -e /etc/cdi/nvidia.yaml ]]; then
  backup_dir=/var/backups/coresome/cdi
  install -d -m 0755 "${backup_dir}"
  timestamp=$(date -u +%Y%m%dT%H%M%SZ)
  install -m 0644 /etc/cdi/nvidia.yaml \
    "${backup_dir}/nvidia-static-${timestamp}.yaml"
  unlink /etc/cdi/nvidia.yaml
  rmdir /etc/cdi 2>/dev/null || true
fi

systemctl daemon-reload
systemctl enable nvidia-cdi-refresh.service nvidia-cdi-refresh.path
systemctl restart nvidia-cdi-refresh.service
systemctl enable --now nvidia-cdi-refresh.path
systemctl is-active --quiet nvidia-cdi-refresh.path
test -s /var/run/cdi/nvidia.yaml
printf 'CDI_REFRESH_OK host=%s spec=/var/run/cdi/nvidia.yaml\n' \
  "$(hostname -s)"
