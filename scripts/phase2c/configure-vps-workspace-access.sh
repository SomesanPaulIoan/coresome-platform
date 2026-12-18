#!/usr/bin/env bash
set -Eeuo pipefail

# Update only the Coresome control-plane and commercial bearer integrations
# for the isolated access gateway. Each Coresome service is snapshotted,
# stopped, restarted, and health-checked independently. Docker, Tailscale,
# zecelaexamene.ro, and unrelated VPS services are never modified.

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

tailnet_ip=${CORESOME_TAILNET_IP:-100.119.169.43}
timestamp=$(date -u +%Y%m%dT%H%M%SZ)
backup_root=${CORESOME_WORKSPACE_CONFIG_BACKUP_ROOT:-/var/backups/coresome-gateway-config}
install -d -m 0700 "${backup_root}"

[[ -s /etc/coresome-gateway/control-access.token &&
   -s /etc/coresome/gateway.token &&
   -s /etc/coresome-commercial/gateway-client.token &&
   -s /etc/coresome-gateway/inbound-service.token &&
   -s /etc/coresome-commercial/gateway-inbound.token &&
   -s /etc/coresome-gateway/commercial-call.token ]] || {
  echo "paired gateway integration tokens are incomplete" >&2; exit 1
}

before_docker=$(docker ps -q | sort)
control_stopped=false
commercial_stopped=false

restore_sqlite() {
  local backup=$1 database=$2
  python3 - "${backup}" "${database}" <<'PY'
import os
import sqlite3
import sys
source_path, target_path = sys.argv[1:]
source = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
target = sqlite3.connect(target_path)
try:
    source.backup(target)
    target.execute("PRAGMA wal_checkpoint(TRUNCATE)")
finally:
    target.close()
    source.close()
os.chmod(target_path, 0o600)
PY
}

rollback_services() {
  local status=$?
  trap - ERR
  if [[ ${commercial_stopped} == true ]]; then
    if [[ -f ${commercial_config_backup:-} ]]; then
      install -m 0600 -o coresome-commercial -g coresome-commercial \
        "${commercial_config_backup}" "${commercial_config}"
    fi
    if [[ -f ${commercial_backup:-} ]]; then
      restore_sqlite "${commercial_backup}" \
        /var/lib/coresome-commercial/commercial.db
      chown coresome-commercial:coresome-commercial \
        /var/lib/coresome-commercial/commercial.db
    fi
    systemctl start coresome-commercial.service >/dev/null 2>&1 || true
  fi
  if [[ ${control_stopped} == true ]]; then
    if [[ -f ${control_config_backup:-} ]]; then
      install -m 0600 -o coresome -g coresome \
        "${control_config_backup}" "${control_config}"
    fi
    if [[ -f ${control_backup:-} ]]; then
      restore_sqlite "${control_backup}" /var/lib/coresome/control.db
      chown coresome:coresome /var/lib/coresome/control.db
    fi
    systemctl start coresome-control-plane.service >/dev/null 2>&1 || true
  fi
  exit "${status}"
}
trap rollback_services ERR

snapshot_service() {
  local service=$1 database=$2 backup=$3
  systemctl stop "${service}"
  python3 - "${database}" "${backup}" <<'PY'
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
  chown root:root "${backup}"
  chmod 0600 "${backup}"
}

health_https_loopback() {
  local url=$1 ca=$2 attempt
  for attempt in $(seq 1 30); do
    if python3 - "${url}" "${ca}" <<'PY'
import ssl
import sys
import urllib.request
url = sys.argv[1]
context = ssl.create_default_context(cafile=sys.argv[2])
context.check_hostname = False
try:
    with urllib.request.urlopen(url, context=context, timeout=2) as response:
        raise SystemExit(0 if response.status == 200 else 1)
except Exception:
    raise SystemExit(1)
PY
    then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

health_http_loopback() {
  local url=$1 attempt
  for attempt in $(seq 1 30); do
    if python3 - "${url}" <<'PY'
import sys
import urllib.request
try:
    with urllib.request.urlopen(sys.argv[1], timeout=2) as response:
        raise SystemExit(0 if response.status == 200 else 1)
except Exception:
    raise SystemExit(1)
PY
    then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

control_config=/etc/coresome/config.json
control_backup=${backup_root}/control-${timestamp}.db
control_config_backup=${backup_root}/control-${timestamp}.json
cp -a "${control_config}" "${control_config_backup}"
control_stopped=true
snapshot_service coresome-control-plane.service \
  /var/lib/coresome/control.db "${control_backup}"
python3 - "${control_config}" "${tailnet_ip}" <<'PY'
import json
import os
import pwd
import sys
from pathlib import Path
path = Path(sys.argv[1])
config = json.loads(path.read_text(encoding="utf-8"))
config["gateway_token_file"] = "/etc/coresome/gateway.token"
config["workspace_access_source_ips"] = [sys.argv[2]]
config["workspace_access_max_per_instance"] = 32
temporary = path.with_suffix(".json.phase2c")
temporary.write_text(
    json.dumps(config, indent=2, sort_keys=True) + "\n",
    encoding="utf-8",
)
owner = pwd.getpwnam("coresome")
os.chown(temporary, owner.pw_uid, owner.pw_gid)
os.chmod(temporary, 0o600)
temporary.replace(path)
PY
if ! systemctl start coresome-control-plane.service ||
   ! systemctl is-active --quiet coresome-control-plane.service ||
   ! health_https_loopback https://127.0.0.2:29444/healthz /etc/coresome/pki/ca.crt; then
  false
fi
control_stopped=false

commercial_config=/etc/coresome-commercial/config.json
commercial_backup=${backup_root}/commercial-${timestamp}.db
commercial_config_backup=${backup_root}/commercial-${timestamp}.json
cp -a "${commercial_config}" "${commercial_config_backup}"
commercial_stopped=true
snapshot_service coresome-commercial.service \
  /var/lib/coresome-commercial/commercial.db "${commercial_backup}"
python3 - "${commercial_config}" <<'PY'
import json
import os
import pwd
import sys
from pathlib import Path
path = Path(sys.argv[1])
config = json.loads(path.read_text(encoding="utf-8"))
config["gateway"] = {
    "base_url": "http://127.0.0.11:29483",
    "client_token_file": "/etc/coresome-commercial/gateway-client.token",
    "inbound_token_file": "/etc/coresome-commercial/gateway-inbound.token",
    "timeout_s": 8,
}
blocker = (
    "Independent review and explicit approval of the browser workspace ingress"
)
if blocker not in config.setdefault("launch_blockers", []):
    config["launch_blockers"].append(blocker)
temporary = path.with_suffix(".json.phase2c")
temporary.write_text(
    json.dumps(config, indent=2, sort_keys=True) + "\n",
    encoding="utf-8",
)
owner = pwd.getpwnam("coresome-commercial")
os.chown(temporary, owner.pw_uid, owner.pw_gid)
os.chmod(temporary, 0o600)
temporary.replace(path)
PY
if ! systemctl start coresome-commercial.service ||
   ! systemctl is-active --quiet coresome-commercial.service ||
   ! health_http_loopback http://127.0.0.3:29480/healthz
then
  false
fi
commercial_stopped=false
trap - ERR

after_docker=$(docker ps -q | sort)
[[ ${before_docker} == "${after_docker}" ]] || {
  echo "unrelated Docker container identity changed unexpectedly" >&2
  exit 1
}
printf 'WORKSPACE_ACCESS_CONFIG_ACTIVE control=%s commercial=%s docker_unchanged=true\n' \
  "${timestamp}" "${timestamp}"
