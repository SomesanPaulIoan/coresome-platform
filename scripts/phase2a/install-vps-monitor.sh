#!/usr/bin/env bash
set -Eeuo pipefail

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo_dir=$(cd "${script_dir}/../.." && pwd)
[[ -s /etc/coresome/config.json ]] || { echo "control plane is not installed" >&2; exit 1; }
[[ -r /opt/coresome/current/scripts/phase2a/monitor-control-plane.py ]] || {
  echo "monitor script is absent from the active release" >&2
  exit 1
}
install -d -m 0700 -o coresome -g coresome /var/lib/coresome/monitoring
install -m 0644 "${repo_dir}/systemd/coresome-monitor.service" /etc/systemd/system/coresome-monitor.service
install -m 0644 "${repo_dir}/systemd/coresome-monitor.timer" /etc/systemd/system/coresome-monitor.timer
systemctl daemon-reload
systemctl enable --now coresome-monitor.timer
systemctl start coresome-monitor.service
printf 'VPS_MONITOR_ACTIVE\n'
