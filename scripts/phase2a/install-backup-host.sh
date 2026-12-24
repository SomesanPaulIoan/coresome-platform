#!/usr/bin/env bash
set -Eeuo pipefail

# Install the durable offsite backup host configuration on Rig 2.
# Usage: install-backup-host.sh <immutable-source-directory> <release-id>

source_dir=${1:?source directory required}
release_id=${2:?release id required}
vendor_dir=${CORESOME_BACKUP_VENDOR_DIR:-${source_dir}/vendor}
[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ -d ${source_dir}/coresome && -d ${source_dir}/scripts/phase2a ]] || {
  echo "invalid source directory" >&2
  exit 1
}
[[ ${release_id} =~ ^[0-9A-Za-z][0-9A-Za-z._-]{0,63}$ ]] || {
  echo "invalid release id" >&2
  exit 1
}
[[ -s /etc/coresome-backup/vps-config.key ]] || {
  echo "backup encryption key must be provisioned before installation" >&2
  exit 1
}
[[ -r ${vendor_dir}/psycopg/__init__.py ]] || {
  echo "pinned psycopg runtime must be provided in ${vendor_dir}" >&2
  echo "set CORESOME_BACKUP_VENDOR_DIR to the reviewed vendored runtime" >&2
  exit 1
}

install -d -m 0755 /opt/coresome-backup /opt/coresome-backup/releases
release=/opt/coresome-backup/releases/${release_id}
if [[ -e ${release} ]]; then
  echo "backup release already exists" >&2
  exit 1
fi
install -d -m 0755 "${release}"
cp -a "${source_dir}/coresome" "${release}/coresome"
cp -a "${source_dir}/migrations" "${release}/migrations"
cp -a "${vendor_dir}" "${release}/vendor"
cp -a "${source_dir}/scripts/phase2a" "${release}/scripts-phase2a"
install -d -m 0755 "${release}/scripts"
mv "${release}/scripts-phase2a" "${release}/scripts/phase2a"
install -d -m 0755 "${release}/scripts/phase5"
install -m 0644 "${source_dir}/scripts/phase5/verify_postgres_backup.py" \
  "${release}/scripts/phase5/verify_postgres_backup.py"
find "${release}" -type d -exec chmod 0755 {} +
find "${release}" -type f -exec chmod 0644 {} +
[[ -r ${release}/vendor/psycopg/__init__.py ]] || {
  echo "installed backup release is missing its vendored psycopg runtime" >&2
  exit 1
}
chmod 0755 \
  "${release}/scripts/phase2a/backup-control-plane.sh" \
  "${release}/scripts/phase2a/export-control-plane-backup.py" \
  "${release}/scripts/phase2a/verify-control-plane-backup.py" \
  "${release}/scripts/phase5/verify_postgres_backup.py"

replacement=/opt/coresome-backup/.current-new
ln -sfn "releases/${release_id}" "${replacement}"
mv -Tf "${replacement}" /opt/coresome-backup/current
install -m 0644 "${source_dir}/systemd/coresome-control-plane-backup.service" \
  /etc/systemd/system/coresome-control-plane-backup.service
install -m 0644 "${source_dir}/systemd/coresome-control-plane-backup.timer" \
  /etc/systemd/system/coresome-control-plane-backup.timer
systemctl daemon-reload
systemctl enable --now coresome-control-plane-backup.timer
printf 'BACKUP_HOST_INSTALLED release=%s\n' "${release_id}"
