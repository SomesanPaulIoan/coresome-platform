#!/usr/bin/env bash
set -Eeuo pipefail

# VPS-only, loopback-only qualification harness for the Phase 3B application
# catalog. It never replaces the production units or public listener. Access
# from Rig 2 is through an explicitly requested SSH local port forward.
#
# Usage: start-vps-staging.sh <candidate-sql> <state-dir>

[[ ${EUID} -eq 0 ]] || { echo "run as root on the Coresome VPS" >&2; exit 1; }
candidate_sql=${1:?candidate application catalog SQL is required}
state_dir=${2:?state directory is required}
[[ -s ${candidate_sql} && ${state_dir} == /var/tmp/coresome-phase3b-staging.* ]] || {
  echo "invalid candidate or state path" >&2
  exit 2
}
for unit in coresome-phase3b-staging-commercial.service coresome-phase3b-staging-gateway.service; do
  ! systemctl is-active --quiet "${unit}" || {
    echo "staging unit is already active: ${unit}" >&2
    exit 1
  }
done
for port in 29501 29502 29504 29505; do
  if ss -ltnH | awk '{print $4}' | grep -Eq ":${port}$"; then
    echo "staging port already in use: ${port}" >&2
    exit 1
  fi
done
[[ -x /opt/coresome-commercial/current && -x /opt/coresome-gateway/current ]] || {
  echo "production releases are unavailable" >&2
  exit 1
}

install -d -m 0711 "${state_dir}"
install -d -m 0700 -o coresome-commercial -g coresome-commercial "${state_dir}/commercial"
install -d -m 0700 -o coresome-gateway -g coresome-gateway "${state_dir}/gateway"

python3 - "${state_dir}/commercial/commercial.db" /var/lib/coresome-commercial/commercial.db <<'PY'
import sqlite3
import sys

source = sqlite3.connect(f"file:{sys.argv[2]}?mode=ro", uri=True)
target = sqlite3.connect(sys.argv[1])
try:
    source.backup(target)
    target.execute("PRAGMA wal_checkpoint(FULL)")
finally:
    target.close()
    source.close()
PY
python3 - "${state_dir}/commercial/commercial.db" "${candidate_sql}" <<'PY'
import sqlite3
import sys

connection = sqlite3.connect(sys.argv[1])
try:
    connection.executescript(open(sys.argv[2], encoding="utf-8").read())
    connection.commit()
finally:
    connection.close()
PY

python3 - "${state_dir}/gateway/gateway.db" /var/lib/coresome-gateway/gateway.db <<'PY'
import sqlite3
import sys

source = sqlite3.connect(f"file:{sys.argv[2]}?mode=ro", uri=True)
target = sqlite3.connect(sys.argv[1])
try:
    source.backup(target)
    target.execute("PRAGMA wal_checkpoint(FULL)")
finally:
    target.close()
    source.close()
PY
chown coresome-commercial:coresome-commercial "${state_dir}/commercial/commercial.db"
chown coresome-gateway:coresome-gateway "${state_dir}/gateway/gateway.db"
chmod 0600 "${state_dir}/commercial/commercial.db" "${state_dir}/gateway/gateway.db"

tailscale_bin=${CORESOME_TAILSCALE_BIN:-/opt/cloudgaming-tailscale/tailscale}
tailscale_socket=${CORESOME_TAILSCALE_SOCKET:-/run/cloudgaming-tailscale/tailscaled.sock}
tailscale_status=$(
  "${tailscale_bin}" --socket="${tailscale_socket}" status --json
)
tailnet_dns=$(
  python3 -c 'import json,sys; print(str(json.load(sys.stdin).get("Self",{}).get("DNSName") or "").rstrip("."))' \
    <<<"${tailscale_status}"
)
tailnet_ip=$(
  python3 -c 'import json,sys; a=json.load(sys.stdin).get("Self",{}).get("TailscaleIPs") or []; print(a[0] if a else "")' \
    <<<"${tailscale_status}"
)
[[ ${tailnet_dns} =~ ^[A-Za-z0-9.-]+\.ts\.net$ ]] || {
  echo "Tailscale MagicDNS name is unavailable" >&2
  exit 1
}
[[ ${tailnet_ip} =~ ^100\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || {
  echo "Tailscale IPv4 address is unavailable" >&2
  exit 1
}

python3 - "${state_dir}" "${tailnet_dns}" "${tailnet_ip}" <<'PY'
import json
import sys
from pathlib import Path

state = Path(sys.argv[1])
tailnet_dns = sys.argv[2]
tailnet_ip = sys.argv[3]
commercial_origin = f"http://{tailnet_ip}:29501"
commercial = json.loads(Path("/etc/coresome-commercial/config.json").read_text())
commercial.update(
    {
        "bind": "127.0.0.1",
        "port": 29501,
        "database": str(state / "commercial" / "commercial.db"),
        "public_origin": commercial_origin,
        "allowed_origins": [],
        "secure_origins": [],
        "trusted_forwarded_hosts": [f"{tailnet_ip}:29501"],
        "cookie_secure": False,
        "workspace_origin_map": {
            commercial_origin: {
                "terminal": f"https://{tailnet_dns}:29504",
                "files": f"https://{tailnet_dns}:29504",
                "jupyter": f"https://{tailnet_dns}:29505",
            }
        },
        "gateway": {
            **commercial["gateway"],
            "base_url": "http://127.0.0.1:29502",
        },
    }
)
Path(state / "commercial" / "config.json").write_text(
    json.dumps(commercial, indent=2, sort_keys=True) + "\n"
)

gateway = json.loads(Path("/etc/coresome-gateway/config.json").read_text())
gateway.update(
    {
        "database": str(state / "gateway" / "gateway.db"),
        "workspace_bind": "127.0.0.1",
        "workspace_port": 29504,
        "jupyter_bind": "127.0.0.1",
        "jupyter_port": 29505,
        "internal_bind": "127.0.0.1",
        "internal_port": 29502,
        "workspace_origin": f"https://{tailnet_dns}:29504",
        "workspace_origins": [f"https://{tailnet_dns}:29504"],
        "jupyter_origin": f"https://{tailnet_dns}:29505",
        "jupyter_origins": [f"https://{tailnet_dns}:29505"],
        "commercial_origin": "https://31.97.46.227:8443",
        "tls_cert_file": "/etc/coresome-gateway/tls/access.crt",
        "tls_key_file": "/etc/coresome-gateway/tls/access.key",
        "private_only": False,
        "allow_insecure_loopback": False,
        "cookie_secure": True,
        "commercial": {
            **gateway["commercial"],
            "base_url": "http://127.0.0.1:29501",
        },
    }
)
Path(state / "gateway" / "config.json").write_text(
    json.dumps(gateway, indent=2, sort_keys=True) + "\n"
)
PY
chown root:coresome-commercial "${state_dir}/commercial/config.json"
chown root:coresome-gateway "${state_dir}/gateway/config.json"
chmod 0640 "${state_dir}/commercial/config.json" "${state_dir}/gateway/config.json"

systemd-run --unit=coresome-phase3b-staging-commercial --collect --quiet \
  --uid=coresome-commercial --gid=coresome-commercial \
  --working-directory=/opt/coresome-commercial/current \
  --setenv=PYTHONPATH=/opt/coresome-commercial/current \
  --setenv=CORESOME_COMMERCIAL_CONFIG="${state_dir}/commercial/config.json" \
  /usr/bin/python3 -m commercial.server
systemd-run --unit=coresome-phase3b-staging-gateway --collect --quiet \
  --uid=coresome-gateway --gid=coresome-gateway \
  --working-directory=/opt/coresome-gateway/current \
  --setenv=PYTHONPATH=/opt/coresome-gateway/current \
  --setenv=CORESOME_GATEWAY_CONFIG="${state_dir}/gateway/config.json" \
  /usr/bin/python3 -m gateway.server

for attempt in $(seq 1 40); do
  if curl -fsS --max-time 2 http://127.0.0.1:29501/healthz >/dev/null 2>&1 &&
     curl -kfsS --max-time 2 https://127.0.0.1:29504/healthz >/dev/null 2>&1 &&
     curl -kfsS --max-time 2 https://127.0.0.1:29505/healthz >/dev/null 2>&1; then
    echo "PHASE3B_STAGING_READY state=${state_dir}"
    exit 0
  fi
  sleep 0.5
done
echo "staging services did not become healthy" >&2
exit 1
