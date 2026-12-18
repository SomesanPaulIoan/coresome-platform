#!/usr/bin/env bash
set -Eeuo pipefail

# Install the immutable public-edge certificate and availability monitor.
# It checks the exact public certificates, renewals and zecelaexamene.ro.
#
# Usage: install-public-monitor.sh <source-dir> <release-id>

source_dir=${1:?source directory required}
release_id=${2:?release id required}

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ ${release_id} =~ ^[0-9A-Za-z][0-9A-Za-z._-]{0,63}$ ]] || {
  echo "invalid release id" >&2
  exit 1
}
[[ -f ${source_dir}/scripts/phase2c1/monitor-public-edge.py ]] || {
  echo "monitor source is missing" >&2
  exit 1
}

if ! id coresome-public-monitor >/dev/null 2>&1; then
  useradd --system --user-group --home-dir /nonexistent \
    --shell /usr/sbin/nologin coresome-public-monitor
fi
monitor_group=$(id -gn coresome-public-monitor)

install -d -m 0750 -o root -g "${monitor_group}" \
  /opt/coresome-public /opt/coresome-public/releases
release_dir=/opt/coresome-public/releases/${release_id}
if [[ -e ${release_dir} ]]; then
  cmp -s "${source_dir}/scripts/phase2c1/monitor-public-edge.py" \
    "${release_dir}/monitor-public-edge.py" || {
    echo "monitor release already exists with different content" >&2
    exit 1
  }
else
  install -d -m 0750 -o root -g "${monitor_group}" "${release_dir}"
  install -m 0750 -o root -g "${monitor_group}" \
    "${source_dir}/scripts/phase2c1/monitor-public-edge.py" \
    "${release_dir}/monitor-public-edge.py"
fi
chown -R "root:${monitor_group}" "${release_dir}"
chmod 0750 "${release_dir}" "${release_dir}/monitor-public-edge.py"
ln -sfn "releases/${release_id}" /opt/coresome-public/current

install -m 0644 "${source_dir}/systemd/coresome-public-monitor.service" \
  /etc/systemd/system/coresome-public-monitor.service
install -m 0644 "${source_dir}/systemd/coresome-public-monitor.timer" \
  /etc/systemd/system/coresome-public-monitor.timer
systemctl daemon-reload
systemctl enable --now coresome-public-monitor.timer
systemctl start coresome-public-monitor.service
systemctl is-active --quiet coresome-public-monitor.timer
printf 'PUBLIC_MONITOR_READY release=%s interval=5min\n' "${release_id}"
