#!/usr/bin/env bash
set -Eeuo pipefail

# Install/migrate the Coresome controller into its own systemd sandbox.
# Usage: install-vps-control-plane.sh <release-source> <bundle-dir> <release-id>
#
# <bundle-dir> must contain root-owned, mode-0600 control.db plus ca.key and
# mode-0644 ca.crt. The bundle is staged over the authenticated Tailscale SSH
# path and is removed by the operator after this script reports success.

source_dir=${1:?release source directory required}
bundle_dir=${2:?bootstrap bundle directory required}
release_id=${3:-$(date -u +%Y%m%dT%H%M%SZ)}
script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo_dir=$(cd "${script_dir}/../.." && pwd)

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ ${release_id} =~ ^[0-9A-Za-z][0-9A-Za-z._-]{0,63}$ ]] || {
  echo "invalid release id" >&2
  exit 1
}
[[ -d ${source_dir}/coresome && -d ${source_dir}/migrations ]] || {
  echo "invalid release source" >&2
  exit 1
}
[[ -s ${bundle_dir}/control.db && -s ${bundle_dir}/ca.crt && -s ${bundle_dir}/ca.key ]] || {
  echo "bootstrap bundle is incomplete" >&2
  exit 1
}

service_user=${CORESOME_SERVICE_USER:-coresome}
service_group=${CORESOME_SERVICE_GROUP:-coresome}
app_root=${CORESOME_APP_ROOT:-/opt/coresome}
config_root=${CORESOME_CONFIG_ROOT:-/etc/coresome}
state_root=${CORESOME_STATE_ROOT:-/var/lib/coresome}
database=${CORESOME_DATABASE:-${state_root}/control.db}
agent_bind=${CORESOME_AGENT_BIND:-127.0.0.2}
agent_local_port=${CORESOME_AGENT_LOCAL_PORT:-29443}
agent_tailnet_port=${CORESOME_AGENT_TAILNET_PORT:-9443}
admin_bind=${CORESOME_ADMIN_BIND:-127.0.0.2}
admin_port=${CORESOME_ADMIN_PORT:-29444}
tailnet_ip=${CORESOME_TAILNET_IP:-100.119.169.43}
external_url=${CORESOME_EXTERNAL_URL:-https://${tailnet_ip}:${agent_tailnet_port}}
future_domain=${CORESOME_FUTURE_DOMAIN:-}

[[ ${service_user} =~ ^[a-z_][a-z0-9_-]*$ ]] || { echo "invalid service user" >&2; exit 1; }
[[ ${service_group} =~ ^[a-z_][a-z0-9_-]*$ ]] || { echo "invalid service group" >&2; exit 1; }
[[ ${database} == "${state_root}/"* ]] || {
  echo "database must stay inside ${state_root}" >&2
  exit 1
}
[[ ${agent_bind} =~ ^127\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$ ]] || {
  echo "agent listener must bind explicit loopback; Tailscale Serve provides tailnet ingress" >&2
  exit 1
}
[[ ${admin_bind} =~ ^127\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$ ]] || {
  echo "admin listener must bind explicit loopback" >&2
  exit 1
}
for port in "${agent_local_port}" "${agent_tailnet_port}" "${admin_port}"; do
  [[ ${port} =~ ^[0-9]+$ && ${port} -ge 1024 && ${port} -le 65535 ]] || {
    echo "invalid port: ${port}" >&2
    exit 1
  }
done

if ss -ltnH | awk '{print $4}' | grep -Eq "^(\\[::1\\]|127\\.0\\.0\\.1):(${agent_local_port}|${admin_port})$"; then
  echo "a configured loopback port is already in use" >&2
  exit 1
fi
if [[ -e ${config_root}/config.json || -e ${database} ]]; then
  echo "existing Coresome configuration/database found; use an explicit upgrade path" >&2
  exit 1
fi
if id "${service_user}" >/dev/null 2>&1; then
  [[ $(id -un "${service_user}") == "${service_user}" ]] || exit 1
else
  useradd --system --user-group --home-dir /nonexistent \
    --shell /usr/sbin/nologin "${service_user}"
fi
group_name=$(id -gn "${service_user}")
[[ ${group_name} == "${service_group}" ]] || {
  echo "service user primary group does not match ${service_group}" >&2
  exit 1
}

install -d -m 0750 -o root -g "${service_group}" "${app_root}" "${app_root}/releases"
release_dir="${app_root}/releases/${release_id}"
install -d -m 0750 -o root -g "${service_group}" "${release_dir}"
cp -a "${source_dir}/coresome" "${release_dir}/coresome"
cp -a "${source_dir}/migrations" "${release_dir}/migrations"
cp -a "${source_dir}/docs" "${release_dir}/docs"
cp -a "${source_dir}/systemd" "${release_dir}/systemd"
find "${release_dir}" -type d -exec chmod 0750 {} +
find "${release_dir}" -type f -exec chmod 0640 {} +
chown -R root:"${service_group}" "${release_dir}"
ln -sfn "releases/${release_id}" "${app_root}/current"

install -d -m 0700 -o "${service_user}" -g "${service_group}" "${config_root}" "${config_root}/pki"
install -d -m 0700 -o "${service_user}" -g "${service_group}" "${state_root}" "${state_root}/releases"
install -d -m 0700 -o "${service_user}" -g "${service_group}" "$(dirname "${database}")"

umask 0077
install -m 0600 -o "${service_user}" -g "${service_group}" \
  "${bundle_dir}/control.db" "${database}"
install -m 0600 -o "${service_user}" -g "${service_group}" \
  "${bundle_dir}/ca.key" "${config_root}/pki/ca.key"
install -m 0640 -o "${service_user}" -g "${service_group}" \
  "${bundle_dir}/ca.crt" "${config_root}/pki/ca.crt"

openssl ecparam -name prime256v1 -genkey -noout \
  -out "${config_root}/pki/server.key"
chmod 0600 "${config_root}/pki/server.key"
chown "${service_user}:${service_group}" "${config_root}/pki/server.key"
openssl req -new -key "${config_root}/pki/server.key" \
  -subj "/CN=coresome-control-plane" \
  -out "${config_root}/pki/server.csr"
cat > "${config_root}/pki/server.ext" <<EOF
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=IP:${tailnet_ip},IP:127.0.0.1,IP:127.0.0.2,DNS:localhost
EOF
openssl x509 -req -in "${config_root}/pki/server.csr" \
  -CA "${config_root}/pki/ca.crt" -CAkey "${config_root}/pki/ca.key" \
  -CAcreateserial -days 825 -sha256 \
  -extfile "${config_root}/pki/server.ext" \
  -out "${config_root}/pki/server.crt"
chmod 0640 "${config_root}/pki/server.crt" "${config_root}/pki/ca.crt"
chown "${service_user}:${service_group}" "${config_root}/pki/server.crt"
unlink "${config_root}/pki/server.csr"
unlink "${config_root}/pki/server.ext"
openssl rand -hex 32 > "${config_root}/admin.token"
chmod 0600 "${config_root}/admin.token"
chown "${service_user}:${service_group}" "${config_root}/admin.token"

export CORESOME_CFG_AGENT_BIND="${agent_bind}"
export CORESOME_CFG_AGENT_PORT="${agent_local_port}"
export CORESOME_CFG_ADMIN_BIND="${admin_bind}"
export CORESOME_CFG_ADMIN_PORT="${admin_port}"
export CORESOME_CFG_DATABASE="${database}"
export CORESOME_CFG_STATE_ROOT="${state_root}"
export CORESOME_CFG_CONFIG_ROOT="${config_root}"
export CORESOME_CFG_EXTERNAL_URL="${external_url}"
export CORESOME_CFG_FUTURE_DOMAIN="${future_domain}"
export CORESOME_CFG_HEARTBEAT_TIMEOUT_S="${CORESOME_HEARTBEAT_TIMEOUT_S:-30}"
export CORESOME_CFG_COMMAND_TIMEOUT_S="${CORESOME_COMMAND_TIMEOUT_S:-300}"
export CORESOME_CFG_RESERVATION_TIMEOUT_S="${CORESOME_RESERVATION_TIMEOUT_S:-300}"
export CORESOME_CFG_PROVISIONING_TIMEOUT_S="${CORESOME_PROVISIONING_TIMEOUT_S:-900}"
export CORESOME_CFG_ORPHAN_CLAIM_GRACE_S="${CORESOME_ORPHAN_CLAIM_GRACE_S:-300}"
export CORESOME_CFG_REPLAY_WINDOW_S="${CORESOME_REPLAY_WINDOW_S:-300}"
export CORESOME_CFG_REPLAY_REQUIRED="${CORESOME_REPLAY_PROTECTION_REQUIRED:-true}"
export CORESOME_CFG_CERT_OVERLAP_S="${CORESOME_CERTIFICATE_OVERLAP_S:-3600}"
export CORESOME_CFG_ABUSE_CPU_PERCENT="${CORESOME_ABUSE_CPU_PERCENT:-95}"
export CORESOME_CFG_ABUSE_MEMORY_FRACTION="${CORESOME_ABUSE_MEMORY_FRACTION:-0.95}"
export CORESOME_CFG_ABUSE_UPLOAD_MBPS="${CORESOME_ABUSE_UPLOAD_MBPS:-200}"
export CORESOME_CFG_ABUSE_DOWNLOAD_MBPS="${CORESOME_ABUSE_DOWNLOAD_MBPS:-800}"
export CORESOME_CFG_ABUSE_BLOCK_WRITE_MBPS="${CORESOME_ABUSE_BLOCK_WRITE_MBPS:-750}"
export CORESOME_CFG_ABUSE_ALERT_COOLDOWN_S="${CORESOME_ABUSE_ALERT_COOLDOWN_S:-300}"
python3 - <<'PY'
import json
import os
from pathlib import Path

e = os.environ
config_root = Path(e["CORESOME_CFG_CONFIG_ROOT"])
state_root = Path(e["CORESOME_CFG_STATE_ROOT"])
config = {
    "agent_bind": e["CORESOME_CFG_AGENT_BIND"],
    "agent_port": int(e["CORESOME_CFG_AGENT_PORT"]),
    "admin_bind": e["CORESOME_CFG_ADMIN_BIND"],
    "admin_port": int(e["CORESOME_CFG_ADMIN_PORT"]),
    "database": e["CORESOME_CFG_DATABASE"],
    "migrations_dir": "/opt/coresome/current/migrations",
    "admin_html": "/opt/coresome/current/coresome/admin.html",
    "admin_token_file": str(config_root / "admin.token"),
    "releases_dir": str(state_root / "releases"),
    "pki": {
        "ca_cert": str(config_root / "pki/ca.crt"),
        "ca_key": str(config_root / "pki/ca.key"),
        "server_cert": str(config_root / "pki/server.crt"),
        "server_key": str(config_root / "pki/server.key"),
    },
    "deployment": {
        "name": "coresome-vps",
        "environment": "phase2a-private",
        "control_plane_url": e["CORESOME_CFG_EXTERNAL_URL"],
        "future_domain": e["CORESOME_CFG_FUTURE_DOMAIN"],
        "admin_url": f"https://{e['CORESOME_CFG_ADMIN_BIND']}:{e['CORESOME_CFG_ADMIN_PORT']}",
    },
    "heartbeat_timeout_s": float(e["CORESOME_CFG_HEARTBEAT_TIMEOUT_S"]),
    "command_timeout_s": float(e["CORESOME_CFG_COMMAND_TIMEOUT_S"]),
    "reservation_timeout_s": float(e["CORESOME_CFG_RESERVATION_TIMEOUT_S"]),
    "provisioning_timeout_s": float(e["CORESOME_CFG_PROVISIONING_TIMEOUT_S"]),
    "orphan_claim_grace_s": float(e["CORESOME_CFG_ORPHAN_CLAIM_GRACE_S"]),
    "replay_window_s": int(e["CORESOME_CFG_REPLAY_WINDOW_S"]),
    "replay_protection_required": e["CORESOME_CFG_REPLAY_REQUIRED"].lower() == "true",
    "certificate_overlap_s": int(e["CORESOME_CFG_CERT_OVERLAP_S"]),
    "abuse_cpu_percent": float(e["CORESOME_CFG_ABUSE_CPU_PERCENT"]),
    "abuse_memory_fraction": float(e["CORESOME_CFG_ABUSE_MEMORY_FRACTION"]),
    "abuse_upload_mbps": float(e["CORESOME_CFG_ABUSE_UPLOAD_MBPS"]),
    "abuse_download_mbps": float(e["CORESOME_CFG_ABUSE_DOWNLOAD_MBPS"]),
    "abuse_block_write_mbps": float(
        e["CORESOME_CFG_ABUSE_BLOCK_WRITE_MBPS"]
    ),
    "abuse_alert_cooldown_s": int(
        e["CORESOME_CFG_ABUSE_ALERT_COOLDOWN_S"]
    ),
    "instance_port_min": 22000,
    "instance_port_max": 22999,
    "claim_wait_s": 10,
    "host_vcpu_reserve": 4,
    "host_memory_reserve_mb": 8192,
    "host_disk_reserve_gb": 50,
    "storage_infrastructure_reserve_gb": 50,
    "resource_fairness": {"gpu_proportional": True, "max_share_fraction": 1.0},
    "quarantined_gpu_uuids": {
        "GPU-4d894d9b-859c-f833-0513-6f42e8c491be":
        "historical Remapped Rows uncorrectable counter=2; excluded from commercial qualification pending assessment"
    },
}
path = config_root / "config.json"
path.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")
PY
chmod 0600 "${config_root}/config.json"
chown "${service_user}:${service_group}" "${config_root}/config.json"

install -m 0644 "${repo_dir}/systemd/coresome-control-plane-vps.service" \
  /etc/systemd/system/coresome-control-plane.service
systemctl daemon-reload
systemctl enable coresome-control-plane.service
systemctl cat coresome-control-plane.service >/dev/null

printf 'VPS_CONTROL_PLANE_STAGED user=%s release=%s agent_loopback=%s:%s admin_loopback=%s:%s tailnet_ingress_port=%s\n' \
  "${service_user}" "${release_id}" "${agent_bind}" "${agent_local_port}" \
  "${admin_bind}" "${admin_port}" "${agent_tailnet_port}"
