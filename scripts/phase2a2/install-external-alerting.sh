#!/usr/bin/env bash
set -Eeuo pipefail

source_dir=${1:?source directory required}
release_id=${2:?release id required}
[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ -s ${source_dir}/scripts/phase2a2/external-monitor.py ]] || {
  echo "external monitor source is missing" >&2
  exit 1
}
[[ -s ${source_dir}/coresome/alerting.py ]] || {
  echo "shared email alerting engine is missing" >&2
  exit 1
}

install -d -m 0755 /opt/coresome-external /opt/coresome-external/releases
release=/opt/coresome-external/releases/${release_id}
[[ ! -e ${release} ]] || {
  echo "external monitor release already exists" >&2
  exit 1
}
install -d -m 0755 "${release}"
install -m 0755 "${source_dir}/scripts/phase2a2/external-monitor.py" \
  "${release}/external-monitor.py"
install -d -m 0755 "${release}/coresome"
install -m 0644 "${source_dir}/coresome/__init__.py" \
  "${release}/coresome/__init__.py"
install -m 0644 "${source_dir}/coresome/alerting.py" \
  "${release}/coresome/alerting.py"
replacement=/opt/coresome-external/.current-new
ln -sfn "releases/${release_id}" "${replacement}"
mv -Tf "${replacement}" /opt/coresome-external/current
install -d -m 0700 /etc/coresome-alerting /var/lib/coresome-alerts
install -m 0644 "${source_dir}/systemd/coresome-external-monitor.service" \
  /etc/systemd/system/coresome-external-monitor.service
install -m 0644 "${source_dir}/systemd/coresome-external-monitor.timer" \
  /etc/systemd/system/coresome-external-monitor.timer
systemctl daemon-reload
systemctl enable --now coresome-external-monitor.timer
systemctl start coresome-external-monitor.service
printf 'EXTERNAL_MONITOR_INSTALLED release=%s\n' "${release_id}"
