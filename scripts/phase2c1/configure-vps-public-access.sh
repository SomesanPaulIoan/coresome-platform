#!/usr/bin/env bash
set -Eeuo pipefail

# Add the authorized public origins to the isolated commercial and workspace
# services while preserving the private Tailscale origins. This script never
# touches Docker, Caddy, Tailscale Serve, zle-prod or the controller.

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

public_origin=https://31.97.46.227:8443
public_jupyter_origin=https://srv1988733.hstgr.cloud:9445
commercial_config=/etc/coresome-commercial/config.json
gateway_config=/etc/coresome-gateway/config.json
timestamp=$(date -u +%Y%m%dT%H%M%SZ)
backup_root=/var/backups/coresome-public-access
backup_dir=${backup_root}/${timestamp}

[[ -s ${commercial_config} && -s ${gateway_config} ]] || {
  echo "existing Coresome configuration is incomplete" >&2
  exit 1
}
install -d -m 0700 "${backup_root}" "${backup_dir}"
cp -a "${commercial_config}" "${backup_dir}/commercial.json"
cp -a "${gateway_config}" "${backup_dir}/gateway.json"

restore_and_exit() {
  local status=$?
  trap - ERR
  if [[ ${status} -ne 0 ]]; then
    systemctl stop coresome-gateway.service \
      coresome-commercial.service >/dev/null 2>&1 || true
    install -m 0600 -o coresome-commercial -g coresome-commercial \
      "${backup_dir}/commercial.json" "${commercial_config}"
    install -m 0640 -o root -g coresome-gateway \
      "${backup_dir}/gateway.json" "${gateway_config}"
    systemctl start coresome-commercial.service \
      coresome-gateway.service >/dev/null 2>&1 || true
  fi
  exit "${status}"
}
trap restore_and_exit ERR

systemctl stop coresome-gateway.service coresome-commercial.service

python3 - "${commercial_config}" "${gateway_config}" \
  "${public_origin}" "${public_jupyter_origin}" <<'PY'
import json
import os
import sys
from pathlib import Path

commercial_path = Path(sys.argv[1])
gateway_path = Path(sys.argv[2])
public_origin = sys.argv[3].rstrip("/")
public_jupyter_origin = sys.argv[4].rstrip("/")

commercial = json.loads(commercial_path.read_text(encoding="utf-8"))
gateway = json.loads(gateway_path.read_text(encoding="utf-8"))

private_commercial_origin = str(commercial["public_origin"]).rstrip("/")
private_workspace_origin = str(gateway["workspace_origin"]).rstrip("/")
private_jupyter_origin = str(gateway["jupyter_origin"]).rstrip("/")

allowed = [
    str(item).rstrip("/")
    for item in commercial.get("allowed_origins", [])
]
for origin in (private_commercial_origin, public_origin):
    if origin not in allowed:
        allowed.append(origin)
secure = [
    str(item).rstrip("/")
    for item in commercial.get("secure_origins", [])
]
if public_origin not in secure:
    secure.append(public_origin)
trusted_hosts = [
    str(item)
    for item in commercial.get("trusted_forwarded_hosts", [])
]
if "31.97.46.227:8443" not in trusted_hosts:
    trusted_hosts.append("31.97.46.227:8443")

origin_map = {
    private_commercial_origin: {
        "terminal": private_workspace_origin,
        "files": private_workspace_origin,
        "jupyter": private_jupyter_origin,
    },
    public_origin: {
        "terminal": public_origin,
        "files": public_origin,
        "jupyter": public_jupyter_origin,
    },
}
commercial.update(
    {
        "allowed_origins": allowed,
        "secure_origins": secure,
        "trusted_forwarded_hosts": trusted_hosts,
        "workspace_origin_map": origin_map,
        "cookie_secure": False,
    }
)

workspace_origins = [
    str(item).rstrip("/")
    for item in gateway.get("workspace_origins", [])
]
if public_origin not in workspace_origins:
    workspace_origins.append(public_origin)
jupyter_origins = [
    str(item).rstrip("/")
    for item in gateway.get("jupyter_origins", [])
]
if public_jupyter_origin not in jupyter_origins:
    jupyter_origins.append(public_jupyter_origin)
gateway.update(
    {
        "static_dir": "/opt/coresome-gateway/current/web/workspace-dist",
        "workspace_origins": workspace_origins,
        "jupyter_origins": jupyter_origins,
        "allow_public_origins": True,
    }
)

for path, value in (
    (commercial_path, commercial),
    (gateway_path, gateway),
):
    temporary = path.with_name(path.name + ".phase2c1")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)
PY

chown coresome-commercial:coresome-commercial "${commercial_config}"
chmod 0600 "${commercial_config}"
chown root:coresome-gateway "${gateway_config}"
chmod 0640 "${gateway_config}"

PYTHONPATH=/opt/coresome-commercial/current python3 - <<'PY'
from commercial.config import load_config
load_config("/etc/coresome-commercial/config.json")
PY
PYTHONPATH=/opt/coresome-gateway/current python3 - <<'PY'
from gateway.config import load_config
load_config("/etc/coresome-gateway/config.json")
PY

systemctl start coresome-commercial.service
systemctl start coresome-gateway.service
systemctl is-active --quiet coresome-commercial.service
systemctl is-active --quiet coresome-gateway.service

commercial_ready=false
for _ in $(seq 1 30); do
  if curl -fsS --max-time 5 http://127.0.0.3:29480/healthz >/dev/null 2>&1; then
    commercial_ready=true
    break
  fi
  sleep 1
done
[[ ${commercial_ready} == true ]]
tailscale_dns=$(python3 - <<'PY'
import json
from pathlib import Path
from urllib.parse import urlsplit
config = json.loads(Path("/etc/coresome-gateway/config.json").read_text())
print(urlsplit(config["workspace_origin"]).hostname)
PY
)
for port_address in 29481:127.0.0.7 29482:127.0.0.8; do
  port=${port_address%%:*}
  address=${port_address#*:}
  ready=false
  for _ in $(seq 1 30); do
    if curl -fsS --max-time 5 \
      --resolve "${tailscale_dns}:${port}:${address}" \
      --cacert /etc/ssl/certs/ca-certificates.crt \
      "https://${tailscale_dns}:${port}/healthz" >/dev/null 2>&1; then
      ready=true
      break
    fi
    sleep 1
  done
  [[ ${ready} == true ]]
done

trap - ERR
printf 'PUBLIC_CONFIG_READY public_origin=%s jupyter_origin=%s private_origins_preserved=true backup=%s\n' \
  "${public_origin}" "${public_jupyter_origin}" "${backup_dir}"
