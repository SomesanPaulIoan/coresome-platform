#!/usr/bin/env bash
set -Eeuo pipefail

# Install an immutable commercial release on the existing Hostinger VPS.
# This script does not touch Docker, zecelaexamene.ro, firewall tables, DNS,
# Tailscale settings, or the control-plane service state.
#
# Usage: install-vps-commercial.sh <source-dir> <release-id>

source_dir=${1:?release source directory required}
release_id=${2:?release id required}
service_user=${CORESOME_COMMERCIAL_USER:-coresome-commercial}
service_group=${CORESOME_COMMERCIAL_GROUP:-coresome-commercial}
app_root=${CORESOME_COMMERCIAL_APP_ROOT:-/opt/coresome-commercial}
config_root=${CORESOME_COMMERCIAL_CONFIG_ROOT:-/etc/coresome-commercial}
state_root=${CORESOME_COMMERCIAL_STATE_ROOT:-/var/lib/coresome-commercial}
tailnet_ip=${CORESOME_TAILNET_IP:-100.119.169.43}
tailnet_port=${CORESOME_COMMERCIAL_TAILNET_PORT:-8443}
local_port=${CORESOME_COMMERCIAL_LOCAL_PORT:-29480}
local_bind=${CORESOME_COMMERCIAL_BIND:-127.0.0.3}

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ ${release_id} =~ ^[0-9A-Za-z][0-9A-Za-z._-]{0,63}$ ]] || {
  echo "invalid release id" >&2; exit 1
}
[[ -d ${source_dir}/commercial && -d ${source_dir}/coresome &&
   -d ${source_dir}/migrations && -d ${source_dir}/web/dist ]] || {
  echo "release source is incomplete (build web/dist first)" >&2; exit 1
}
[[ -d /opt/coresome/current && -f /etc/coresome/config.json ]] || {
  echo "existing isolated control plane is required" >&2; exit 1
}
[[ -f /etc/coresome/pki/ca.crt ]] || {
  echo "control-plane CA certificate is unavailable" >&2; exit 1
}
[[ ${local_bind} =~ ^127\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$ ]] || {
  echo "commercial listener must use an explicit loopback address" >&2; exit 1
}

if ! id "${service_user}" >/dev/null 2>&1; then
  useradd --system --user-group --home-dir /nonexistent \
    --shell /usr/sbin/nologin "${service_user}"
fi
group_name=$(id -gn "${service_user}")
[[ ${group_name} == "${service_group}" ]] || {
  echo "service user primary group mismatch" >&2; exit 1
}

install -d -m 0750 -o root -g "${service_group}" \
  "${app_root}" "${app_root}/releases"
release_dir="${app_root}/releases/${release_id}"
install -d -m 0750 -o root -g "${service_group}" "${release_dir}"
cp -a "${source_dir}/commercial" "${release_dir}/commercial"
cp -a "${source_dir}/coresome" "${release_dir}/coresome"
cp -a "${source_dir}/migrations" "${release_dir}/migrations"
cp -a "${source_dir}/docs" "${release_dir}/docs"
install -d -m 0750 -o root -g "${service_group}" \
  "${release_dir}/web" "${release_dir}/web/dist"
cp -a "${source_dir}/web/dist/." "${release_dir}/web/dist/"
find "${release_dir}" -type d -exec chmod 0750 {} +
find "${release_dir}" -type f -exec chmod 0640 {} +
chown -R root:"${service_group}" "${release_dir}"
ln -sfn "releases/${release_id}" "${app_root}/current"

install -d -m 0700 -o "${service_user}" -g "${service_group}" \
  "${config_root}" "${state_root}"
install -m 0640 -o root -g "${service_group}" \
  /etc/coresome/pki/ca.crt "${config_root}/control-ca.crt"

# One narrow commercial-scoped bearer grants scheduler inventory and compute
# lifecycle calls only. It is not written to Git, logs, or the browser.
if [[ ! -s ${config_root}/control.token || ! -s /etc/coresome/commercial.token ]]; then
  umask 0077
  token=$(python3 - <<'PY'
import secrets
print(secrets.token_urlsafe(48))
PY
)
  install -m 0600 -o "${service_user}" -g "${service_group}" \
    /dev/null "${config_root}/control.token"
  printf '%s\n' "${token}" > "${config_root}/control.token"
  install -m 0600 -o coresome -g coresome \
    /dev/null /etc/coresome/commercial.token
  printf '%s\n' "${token}" > /etc/coresome/commercial.token
  unset token
fi

python3 - <<PY
import json
import os
import pwd
from pathlib import Path

control_path = Path("/etc/coresome/config.json")
control = json.loads(control_path.read_text(encoding="utf-8"))
control["commercial_token_file"] = "/etc/coresome/commercial.token"
temporary = control_path.with_suffix(".json.phase2b")
temporary.write_text(
    json.dumps(control, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
owner = pwd.getpwnam("coresome")
os.chown(temporary, owner.pw_uid, owner.pw_gid)
os.chmod(temporary, 0o600)
temporary.replace(control_path)
PY

if [[ ! -e ${config_root}/config.json ]]; then
  python3 - "${config_root}/config.json" "${tailnet_ip}" "${tailnet_port}" "${local_port}" "${local_bind}" <<'PY'
import json
import os
import sys

path, tailnet_ip, tailnet_port, local_port, local_bind = sys.argv[1:]
config = {
    "bind": local_bind,
    "port": int(local_port),
    "public_origin": f"http://{tailnet_ip}:{tailnet_port}",
    "admin_origin": f"http://{tailnet_ip}:{tailnet_port}",
    "session_cookie": "coresome_session",
    "csrf_cookie": "coresome_csrf",
    # Tailscale provides the encrypted private transport in userspace mode.
    "cookie_secure": False,
    "session_ttl_s": 28800,
    "session_idle_s": 7200,
    "login_window_s": 900,
    "login_max_attempts": 5,
    "login_lockout_s": 900,
    "registration_mode": "invite",
    "billing_sync_interval_s": 15,
    "balance_enforcement": True,
    "fair_share_fraction": 1.0,
    "database": "/var/lib/coresome-commercial/commercial.db",
    "migrations_dir": "/opt/coresome-commercial/current/commercial/migrations",
    "static_dir": "/opt/coresome-commercial/current/web/dist",
    "infra": {
        "base_url": "https://127.0.0.2:29444",
        "ca_cert": "/etc/coresome-commercial/control-ca.crt",
        "token_file": "/etc/coresome-commercial/control.token",
        "timeout_s": 15,
    },
    "location_labels": {
        "rig1": "Bistrița, Romania",
        "rig2": "Bistrița, Romania",
        "rig3": "Bistrița, Romania",
        "rig4": "Năsăud, Romania",
    },
    "launch_blockers": [
        "Independent security review for shared-kernel native Docker",
        "Verified per-GPU hardware sanitization before CPU/GPU reuse",
        "Production VM/microVM isolation canary",
        "Independent review and explicit approval of the browser workspace ingress",
        "PostgreSQL migration and highly available controller",
        "Second off-site encrypted backup copy",
        "Configured external paging destination and on-call owner",
    ],
}
Path = __import__("pathlib").Path
Path(path).write_text(
    json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
PY
fi
chown root:"${service_group}" "${config_root}/config.json"
chmod 0640 "${config_root}/config.json"
chown "${service_user}:${service_group}" "${config_root}/control.token"
chown root:"${service_group}" "${config_root}/control-ca.crt"
chmod 0600 "${config_root}/control.token"
chmod 0640 "${config_root}/control-ca.crt"
chown -R "${service_user}:${service_group}" "${state_root}"
chmod 0700 "${state_root}"

install -m 0644 -o root -g root \
  "${source_dir}/systemd/coresome-commercial.service" \
  /etc/systemd/system/coresome-commercial.service
systemctl daemon-reload
systemctl enable coresome-commercial.service >/dev/null
systemctl restart coresome-commercial.service

python3 - <<'PY'
import json
import time
import urllib.request

deadline = time.time() + 15
last = None
while time.time() < deadline:
    try:
        with urllib.request.urlopen("http://127.0.0.3:29480/healthz", timeout=2) as response:
            if response.status == 200:
                print("COMMERCIAL_SERVICE_READY private_listener=true")
                raise SystemExit(0)
    except Exception as error:
        last = error
        time.sleep(0.5)
raise SystemExit(f"commercial service health check failed: {last}")
PY

printf 'COMMERCIAL_RELEASE_INSTALLED release=%s user=%s public_listener=false\n' \
  "${release_id}" "${service_user}"
printf 'RESTART_CONTROL_PLANE_REQUIRED to activate the commercial-scoped token route\n'
