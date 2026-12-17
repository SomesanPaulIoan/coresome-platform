#!/usr/bin/env bash
set -Eeuo pipefail

# Change only the control-plane URL used by one enrolled Coresome agent.
# This never restarts Docker, NVIDIA, Tailscale, a miner, or the host.
#
# Usage:
#   migrate-agent-control-plane.sh https://100.119.169.43:9443
#   migrate-agent-control-plane.sh --restore /var/lib/coresome-agent/control-url-backup.json

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

config_path=${CORESOME_AGENT_CONFIG:-/etc/coresome-agent/config.json}
backup_path=${CORESOME_AGENT_CONTROL_BACKUP:-/var/lib/coresome-agent/control-url-backup.json}
[[ -s ${config_path} ]] || { echo "agent config not found" >&2; exit 1; }

mode=${1:?new control URL or --restore required}
if [[ ${mode} == "--restore" ]]; then
  restore_source=${2:?backup path required}
  [[ -s ${restore_source} ]] || { echo "backup not found" >&2; exit 1; }
  python3 - "${config_path}" "${restore_source}" <<'PY'
import json
import os
import stat
import sys
from pathlib import Path

config_path = Path(sys.argv[1])
source = Path(sys.argv[2])
data = json.loads(source.read_text(encoding="utf-8"))
if not isinstance(data, dict) or data.get("host_id") != json.loads(
    config_path.read_text(encoding="utf-8")
).get("host_id"):
    raise SystemExit("backup host identity does not match the installed agent")
temporary = config_path.with_name(f".{config_path.name}.restore")
fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as stream:
    json.dump(data, stream, indent=2, sort_keys=True)
    stream.write("\n")
os.chmod(temporary, stat.S_IRUSR | stat.S_IWUSR)
os.replace(temporary, config_path)
PY
else
  new_url=${mode}
  [[ ${new_url} =~ ^https://(100\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}|127\.0\.0\.1):[0-9]{4,5}$ ]] || {
    echo "control URL must be HTTPS on a Tailscale IPv4 address or loopback" >&2
    exit 1
  }
  install -d -m 0700 -o root -g root "$(dirname "${backup_path}")"
  python3 - "${config_path}" "${backup_path}" "${new_url}" <<'PY'
import json
import os
import shutil
import stat
import sys
from pathlib import Path

config_path = Path(sys.argv[1])
backup_path = Path(sys.argv[2])
new_url = sys.argv[3]
original = config_path.read_bytes()
data = json.loads(original.decode("utf-8"))
if not isinstance(data, dict) or not str(data.get("host_id") or ""):
    raise SystemExit("invalid agent config")
if not backup_path.exists():
    fd = os.open(backup_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(original)
data["previous_control_url"] = str(data.get("control_url") or "")
data["control_url"] = new_url
temporary = config_path.with_name(f".{config_path.name}.migrate")
fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as stream:
    json.dump(data, stream, indent=2, sort_keys=True)
    stream.write("\n")
os.chmod(temporary, stat.S_IRUSR | stat.S_IWUSR)
os.replace(temporary, config_path)
PY
fi

if ! systemctl is-enabled coresome-agent.service >/dev/null 2>&1; then
  echo "coresome-agent.service is not enabled; refusing partial migration" >&2
  exit 1
fi
systemctl restart coresome-agent.service
systemctl is-active --quiet coresome-agent.service
sleep 3
systemctl is-active --quiet coresome-agent.service

if [[ ${mode} == "--restore" ]]; then
  printf 'AGENT_CONTROL_RESTORED service=active docker_restarted=false mining_restarted=false\n'
else
  printf 'AGENT_CONTROL_MIGRATED control_url=%s service=active docker_restarted=false mining_restarted=false\n' "${mode}"
fi
