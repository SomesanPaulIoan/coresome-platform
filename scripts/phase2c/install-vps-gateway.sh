#!/usr/bin/env bash
set -Eeuo pipefail

# Install the isolated browser-workspace gateway as an immutable release.
# This script does not restart Docker, Tailscale, zecelaexamene.ro, the
# scheduler, or the commercial service. Separate reviewed scripts update the
# two narrow bearer-token integrations and Tailscale Serve mappings.
#
# Usage: install-vps-gateway.sh <source-dir> <release-id>

source_dir=${1:?release source directory required}
release_id=${2:?release id required}
service_user=${CORESOME_GATEWAY_USER:-coresome-gateway}
service_group=${CORESOME_GATEWAY_GROUP:-coresome-gateway}
app_root=${CORESOME_GATEWAY_APP_ROOT:-/opt/coresome-gateway}
config_root=${CORESOME_GATEWAY_CONFIG_ROOT:-/etc/coresome-gateway}
state_root=${CORESOME_GATEWAY_STATE_ROOT:-/var/lib/coresome-gateway}
tailscale_bin=${CORESOME_TAILSCALE_BIN:-/opt/cloudgaming-tailscale/tailscale}
tailscale_socket=${CORESOME_TAILSCALE_SOCKET:-/run/cloudgaming-tailscale/tailscaled.sock}
tailnet_ip=${CORESOME_TAILNET_IP:-100.119.169.43}
tailnet_dns=${CORESOME_GATEWAY_TAILNET_DNS:-}
workspace_port=${CORESOME_WORKSPACE_TAILNET_PORT:-9444}
jupyter_port=${CORESOME_JUPYTER_TAILNET_PORT:-9445}

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ ${release_id} =~ ^[0-9A-Za-z][0-9A-Za-z._-]{0,63}$ ]] || {
  echo "invalid release id" >&2; exit 1
}
[[ -d ${source_dir}/gateway && -d ${source_dir}/coresome &&
   -d ${source_dir}/web/dist && -d ${source_dir}/web/workspace-dist &&
   -d ${source_dir}/docs ]] || {
  echo "release source is incomplete (build both web bundles first)" >&2
  exit 1
}
[[ -x ${tailscale_bin} && -S ${tailscale_socket} ]] || {
  echo "existing Tailscale daemon is unavailable" >&2; exit 1
}
[[ -f /etc/coresome/config.json && -f /etc/coresome-commercial/config.json ]] || {
  echo "existing control plane and commercial service are required" >&2; exit 1
}

if [[ -z ${tailnet_dns} ]]; then
  status=$("${tailscale_bin}" --socket="${tailscale_socket}" status --json)
  tailnet_dns=$(python3 - "${status}" <<'PY'
import json
import sys
name = str(json.loads(sys.argv[1]).get("Self", {}).get("DNSName") or "")
name = name.rstrip(".")
if not name.endswith(".ts.net"):
    raise SystemExit("Tailscale MagicDNS name is unavailable")
print(name)
PY
)
fi
[[ ${tailnet_dns} =~ ^[A-Za-z0-9.-]+\.ts\.net$ ]] || {
  echo "invalid Tailscale DNS name" >&2; exit 1
}

if ! id "${service_user}" >/dev/null 2>&1; then
  useradd --system --user-group --home-dir /nonexistent \
    --shell /usr/sbin/nologin "${service_user}"
fi
group_name=$(id -gn "${service_user}")
[[ ${group_name} == "${service_group}" ]] || {
  echo "gateway service group mismatch" >&2; exit 1
}

install -d -m 0750 -o root -g "${service_group}" \
  "${app_root}" "${app_root}/releases"
release_dir="${app_root}/releases/${release_id}"
[[ ! -e ${release_dir} ]] || {
  echo "gateway release already exists: ${release_dir}" >&2; exit 1
}
install -d -m 0750 -o root -g "${service_group}" "${release_dir}"
cp -a "${source_dir}/gateway" "${release_dir}/gateway"
cp -a "${source_dir}/coresome" "${release_dir}/coresome"
cp -a "${source_dir}/docs" "${release_dir}/docs"
install -d -m 0750 -o root -g "${service_group}" \
  "${release_dir}/web" "${release_dir}/web/dist" \
  "${release_dir}/web/workspace-dist"
cp -a "${source_dir}/web/dist/." "${release_dir}/web/dist/"
cp -a "${source_dir}/web/workspace-dist/." \
  "${release_dir}/web/workspace-dist/"
find "${release_dir}" -type d -exec chmod 0750 {} +
find "${release_dir}" -type f -exec chmod 0640 {} +
chown -R root:"${service_group}" "${release_dir}"

install -d -m 0750 -o root -g "${service_group}" \
  "${config_root}" "${config_root}/tls"
install -d -m 0700 -o "${service_user}" -g "${service_group}" "${state_root}"

# Trusted private TLS: obtain the publicly trusted Tailscale certificate for
# the node's MagicDNS name. No browser certificate warning or bypass is used.
temporary_tls=$(mktemp -d)
trap 'rm -rf -- "${temporary_tls}"' EXIT
cert_path=${config_root}/tls/access.crt
key_path=${config_root}/tls/access.key
need_cert=true
if [[ -s ${cert_path} && -s ${key_path} ]] &&
   openssl x509 -in "${cert_path}" -noout -checkend 1209600 >/dev/null 2>&1 &&
   openssl x509 -in "${cert_path}" -noout -checkhost "${tailnet_dns}" 2>/dev/null |
     grep -q "does match"; then
  need_cert=false
fi
if [[ ${need_cert} == true ]]; then
  "${tailscale_bin}" --socket="${tailscale_socket}" cert \
    --cert-file "${temporary_tls}/access.crt" \
    --key-file "${temporary_tls}/access.key" \
    "${tailnet_dns}" >/dev/null
  install -m 0644 -o root -g "${service_group}" \
    "${temporary_tls}/access.crt" "${cert_path}"
  install -m 0640 -o root -g "${service_group}" \
    "${temporary_tls}/access.key" "${key_path}"
fi

ensure_pair_token() {
  local first=$1 first_user=$2 first_group=$3
  local second=$4 second_user=$5 second_group=$6
  if [[ ! -s ${first} && ! -s ${second} ]]; then
    umask 0077
    local token
    token=$(python3 - <<'PY'
import secrets
print(secrets.token_urlsafe(48))
PY
)
    install -m 0640 -o "${first_user}" -g "${first_group}" /dev/null "${first}"
    printf '%s\n' "${token}" > "${first}"
    install -m 0640 -o "${second_user}" -g "${second_group}" /dev/null "${second}"
    printf '%s\n' "${token}" > "${second}"
    unset token
  elif [[ ! -s ${first} ]]; then
    install -m 0640 -o "${first_user}" -g "${first_group}" /dev/null "${first}"
    cat "${second}" > "${first}"
  elif [[ ! -s ${second} ]]; then
    install -m 0640 -o "${second_user}" -g "${second_group}" /dev/null "${second}"
    cat "${first}" > "${second}"
  elif ! cmp -s "${first}" "${second}"; then
    echo "paired service token files do not match: ${first} ${second}" >&2
    exit 1
  fi
  chown "${first_user}:${first_group}" "${first}"
  chown "${second_user}:${second_group}" "${second}"
  chmod 0640 "${first}" "${second}"
}

# Commercial -> gateway grants/revocations.
ensure_pair_token \
  "${config_root}/inbound-service.token" "${service_user}" "${service_group}" \
  /etc/coresome-commercial/gateway-client.token coresome-commercial coresome-commercial
# Gateway -> commercial authorization introspection.
ensure_pair_token \
  "${config_root}/commercial-call.token" "${service_user}" "${service_group}" \
  /etc/coresome-commercial/gateway-inbound.token coresome-commercial coresome-commercial
# Gateway -> controller ephemeral SSH-key broker.
ensure_pair_token \
  "${config_root}/control-access.token" "${service_user}" "${service_group}" \
  /etc/coresome/gateway.token coresome coresome

install -m 0640 -o root -g "${service_group}" \
  /etc/coresome/pki/ca.crt "${config_root}/control-ca.crt"

export CORESOME_GATEWAY_CFG_PATH="${config_root}/config.json"
export CORESOME_GATEWAY_CFG_DNS="${tailnet_dns}"
export CORESOME_GATEWAY_CFG_TAILNET_IP="${tailnet_ip}"
export CORESOME_GATEWAY_CFG_WORKSPACE_PORT="${workspace_port}"
export CORESOME_GATEWAY_CFG_JUPYTER_PORT="${jupyter_port}"
python3 - <<'PY'
import json
import os
from pathlib import Path

path = Path(os.environ["CORESOME_GATEWAY_CFG_PATH"])
if not path.exists():
    dns = os.environ["CORESOME_GATEWAY_CFG_DNS"]
    ip = os.environ["CORESOME_GATEWAY_CFG_TAILNET_IP"]
    workspace_port = os.environ["CORESOME_GATEWAY_CFG_WORKSPACE_PORT"]
    jupyter_port = os.environ["CORESOME_GATEWAY_CFG_JUPYTER_PORT"]
    config = {
        "database": "/var/lib/coresome-gateway/gateway.db",
        "migrations_dir": "/opt/coresome-gateway/current/gateway/migrations",
        "static_dir": "/opt/coresome-gateway/current/web/workspace-dist",
        "service_token_file": "/etc/coresome-gateway/inbound-service.token",
        "workspace_bind": "127.0.0.7",
        "workspace_port": 29481,
        "jupyter_bind": "127.0.0.8",
        "jupyter_port": 29482,
        "internal_bind": "127.0.0.11",
        "internal_port": 29483,
        "workspace_origin": f"https://{dns}:{workspace_port}",
        "jupyter_origin": f"https://{dns}:{jupyter_port}",
        "commercial_origin": f"https://{ip}:8443",
        "tls_cert_file": "/etc/coresome-gateway/tls/access.crt",
        "tls_key_file": "/etc/coresome-gateway/tls/access.key",
        "private_only": True,
        "allow_insecure_loopback": False,
        "cookie_secure": True,
        "connect_code_ttl_s": 60,
        "workspace_session_max_s": 28800,
        "authorization_cache_s": 1.0,
        "request_rate_limit": 180,
        "request_rate_window_s": 10,
        "max_websockets_per_user": 24,
        "max_websockets_per_deployment": 8,
        "max_global_uploads": 8,
        "max_connections": 128,
        "upload_chunk_max_bytes": 8388608,
        "json_max_bytes": 262144,
        "ssh_command_timeout_s": 30,
        "ssh_connect_timeout_s": 8,
        "ssh_socks5_proxy": "127.0.0.1:11055",
        "access_ttl_s": 3600,
        "access_prepare_timeout_s": 20,
        "terminal_max_message_bytes": 65536,
        "commercial": {
            "base_url": "http://127.0.0.3:29480",
            "service_token_file": "/etc/coresome-gateway/commercial-call.token",
            "timeout_s": 10,
        },
        "control_plane": {
            "base_url": "https://127.0.0.2:29444",
            "ca_cert": "/etc/coresome-gateway/control-ca.crt",
            "token_file": "/etc/coresome-gateway/control-access.token",
            "timeout_s": 10,
            "access_ttl_s": 3600,
            "access_prepare_timeout_s": 20,
        },
    }
    path.write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
PY
chown "root:${service_group}" "${config_root}/config.json"
chmod 0640 "${config_root}/config.json"

ln -sfn "releases/${release_id}" "${app_root}/current"
install -m 0644 "${source_dir}/systemd/coresome-gateway.service" \
  /etc/systemd/system/coresome-gateway.service
systemctl daemon-reload
systemctl enable coresome-gateway.service
systemctl restart coresome-gateway.service
systemctl is-active --quiet coresome-gateway.service

python3 - "${tailnet_dns}" <<'PY'
import socket
import ssl
import sys
import time

hostname = sys.argv[1]
context = ssl.create_default_context()
for port in (29481, 29482):
    last_error = None
    for attempt in range(30):
        try:
            raw = socket.create_connection(
                ("127.0.0.7" if port == 29481 else "127.0.0.8", port),
                timeout=2,
            )
            with context.wrap_socket(raw, server_hostname=hostname) as tls:
                tls.sendall(
                    f"GET /healthz HTTP/1.1\r\nHost: {hostname}\r\nConnection: close\r\n\r\n".encode()
                )
                line = tls.recv(128)
                if b" 200 " in line:
                    break
                last_error = f"unexpected response {line[:80]!r}"
        except OSError as error:
            last_error = str(error)
        time.sleep(0.5)
    else:
        raise SystemExit(
            f"gateway health check failed on {port}: {last_error}"
        )
PY

printf 'GATEWAY_RELEASE_ACTIVE release=%s tls_dns=%s workspace_port=%s jupyter_port=%s\n' \
  "${release_id}" "${tailnet_dns}" "${workspace_port}" "${jupyter_port}"
