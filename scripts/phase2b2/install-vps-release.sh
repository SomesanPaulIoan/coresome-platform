#!/usr/bin/env bash
set -Eeuo pipefail

# Install one immutable control-plane or commercial release on the Coresome VPS.
# The script snapshots the service database, restarts only that Coresome unit,
# verifies health and restores the database/previous symlink if health fails.
# It never restarts Docker, Tailscale, zle-prod, or another VPS service.
#
# Usage: install-vps-release.sh <source-dir> <release-id> <control|commercial>

source_dir=${1:?release source directory required}
release_id=${2:?release id required}
component=${3:?component must be control or commercial}

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ ${release_id} =~ ^[0-9A-Za-z][0-9A-Za-z._-]{0,63}$ ]] || {
  echo "invalid release id" >&2
  exit 1
}

case "${component}" in
  control)
    app_root=/opt/coresome
    config_root=/etc/coresome
    database=/var/lib/coresome/control.db
    service=coresome-control-plane.service
    service_user=coresome
    health_url=https://127.0.0.2:29444/healthz
    ;;
  commercial)
    app_root=/opt/coresome-commercial
    config_root=/etc/coresome-commercial
    database=/var/lib/coresome-commercial/commercial.db
    service=coresome-commercial.service
    service_user=coresome-commercial
    health_url=http://127.0.0.3:29480/healthz
    ;;
  *)
    echo "component must be control or commercial" >&2
    exit 2
    ;;
esac

[[ -d ${app_root}/current && -s ${database} ]] || {
  echo "existing ${component} deployment is incomplete" >&2
  exit 1
}
previous_release=$(readlink -f "${app_root}/current")
[[ -d ${previous_release} && ${previous_release} == "${app_root}/releases/"* ]] || {
  echo "current release symlink is not a managed release" >&2
  exit 1
}

backup_root=/var/backups/coresome-${component}
install -d -m 0700 "${backup_root}"
backup_db="${backup_root}/${release_id}-before.db"
[[ ! -e ${backup_db} ]] || {
  echo "database backup already exists for ${release_id}" >&2
  exit 1
}

before_docker=$(docker ps -q | sort)
group=$(id -gn "${service_user}")
systemctl stop "${service}"

python3 - "${database}" "${backup_db}" <<'PY'
import os
import sqlite3
import sys

source_path, backup_path = sys.argv[1:]
source = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
backup = sqlite3.connect(backup_path)
try:
    source.backup(backup)
    backup.execute("PRAGMA wal_checkpoint(FULL)")
finally:
    backup.close()
    source.close()
os.chmod(backup_path, 0o600)
PY

chown root:root "${backup_db}"
chmod 0600 "${backup_db}"

release="${app_root}/releases/${release_id}"
[[ ! -e ${release} ]] || {
  systemctl start "${service}"
  echo "release already exists: ${release}" >&2
  exit 1
}
temporary=$(mktemp -d "${app_root}/releases/.${release_id}.XXXXXX")
committed=false
cleanup_temporary() {
  local status=$?
  if [[ ${committed} != true && ${status} -ne 0 ]]; then
    systemctl start "${service}" >/dev/null 2>&1 || true
  fi
  rm -rf -- "${temporary}"
}
trap cleanup_temporary EXIT

if [[ ${component} == control ]]; then
  cp -a "${source_dir}/coresome" "${temporary}/coresome"
  cp -a "${source_dir}/migrations" "${temporary}/migrations"
  cp -a "${source_dir}/scripts" "${temporary}/scripts"
  cp -a "${source_dir}/docs" "${temporary}/docs"
  cp -a "${source_dir}/systemd" "${temporary}/systemd"
else
  cp -a "${source_dir}/commercial" "${temporary}/commercial"
  cp -a "${source_dir}/coresome" "${temporary}/coresome"
  cp -a "${source_dir}/migrations" "${temporary}/migrations"
  cp -a "${source_dir}/docs" "${temporary}/docs"
  install -d "${temporary}/web" "${temporary}/web/dist"
  cp -a "${source_dir}/web/dist/." "${temporary}/web/dist/"
fi
find "${temporary}" -type d -exec chmod 0750 {} +
find "${temporary}" -type f -exec chmod 0640 {} +
find "${temporary}/scripts" -type f -name '*.sh' -exec chmod 0750 {} + 2>/dev/null || true
chown -R "root:${group}" "${temporary}"
mv "${temporary}" "${release}"
committed=true
trap - EXIT

rollback() {
  local reason=$1
  echo "ROLLBACK reason=${reason}" >&2
  systemctl stop "${service}" || true
  python3 - "${backup_db}" "${database}" <<'PY'
import os
import sqlite3
import sys

backup_path, target_path = sys.argv[1:]
backup = sqlite3.connect(f"file:{backup_path}?mode=ro", uri=True)
target = sqlite3.connect(target_path)
try:
    backup.backup(target)
    target.execute("PRAGMA wal_checkpoint(TRUNCATE)")
finally:
    target.close()
    backup.close()
os.chmod(target_path, 0o600)
for suffix in ("-wal", "-shm"):
    try:
        os.unlink(target_path + suffix)
    except FileNotFoundError:
        pass
PY
  chown "${service_user}:${group}" "${database}"
  ln -sfn "${previous_release}" "${app_root}/current.rollback"
  mv -Tf "${app_root}/current.rollback" "${app_root}/current"
  systemctl start "${service}"
  systemctl is-active --quiet "${service}"
}

ln -sfn "${release}" "${app_root}/current.next"
mv -Tf "${app_root}/current.next" "${app_root}/current"

if ! systemctl start "${service}" ||
   ! systemctl is-active --quiet "${service}"; then
  rollback "service_start_failed"
  exit 1
fi

healthy=false
for _ in $(seq 1 30); do
  if python3 - "${health_url}" <<'PY'
import ssl
import sys
import urllib.request

url = sys.argv[1]
context = ssl._create_unverified_context()
try:
    with urllib.request.urlopen(url, context=context, timeout=2) as response:
        raise SystemExit(0 if response.status == 200 else 1)
except Exception:
    raise SystemExit(1)
PY
  then
    healthy=true
    break
  fi
  sleep 0.5
done
if [[ ${healthy} != true ]]; then
  rollback "health_check_failed"
  exit 1
fi

after_docker=$(docker ps -q | sort)
if [[ ${before_docker} != "${after_docker}" ]]; then
  rollback "docker_container_identity_changed"
  exit 1
fi

printf 'VPS_RELEASE_ACTIVE component=%s release=%s previous=%s database_backup=%s docker_unchanged=true\n' \
  "${component}" "${release_id}" "$(basename "${previous_release}")" "${backup_db}"
