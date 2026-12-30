#!/usr/bin/env bash
set -Eeuo pipefail

# Re-enable an already installed public SSH release after a fail-closed
# disable. The host key, release binary, and customer routes are preserved.
#
# Usage: enable-public-ssh.sh <public-host> <port>

public_host=${1:?public host or IP required}
public_port=${2:?public port required}

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ ${public_host} =~ ^[A-Za-z0-9.-]{1,253}$ ]] || {
  echo "invalid public host" >&2; exit 1
}
[[ ${public_port} =~ ^[0-9]{4,5}$ ]] && (( public_port >= 1024 && public_port <= 65535 )) || {
  echo "invalid public port" >&2; exit 1
}
[[ -x /opt/coresome-public-ssh/current/coresome-public-ssh &&
   -s /etc/coresome-public-ssh/ssh_host_ed25519_key.pub ]] || {
  echo "public SSH release is not installed" >&2; exit 1
}
firewall_unit="coresome-public-ssh-firewall@${public_port}.service"
for property in Requires After; do
  dependencies=$(systemctl show coresome-public-ssh.service -p "${property}" --value)
  [[ " ${dependencies} " == *" ${firewall_unit} "* ]] || {
    echo "install the matching SSH firewall prerequisite before re-enabling" >&2
    exit 1
  }
done

public_uid=$(id -u coresome-public-ssh)
host_fingerprint=$(ssh-keygen -lf /etc/coresome-public-ssh/ssh_host_ed25519_key.pub -E sha256 | awk '{print $2}')

python3 - "${public_uid}" "${public_host}" "${public_port}" "${host_fingerprint}" <<'PY'
import json
import os
from pathlib import Path
import sys

uid, host, port, fingerprint = sys.argv[1:]
gateway_path = Path("/etc/coresome-gateway/config.json")
gateway = json.loads(gateway_path.read_text(encoding="utf-8"))
gateway.update({
    "public_ssh_enabled": True,
    "public_ssh_socket": "/run/coresome-gateway/public-ssh.sock",
    "public_ssh_socket_group": "",
    "public_ssh_client_uid": int(uid),
    "public_ssh_auth_ttl_s": 30,
    "public_ssh_idle_timeout_s": 30,
    "public_ssh_access_ttl_s": 28800,
    "public_ssh_auth_ip_limit": 30,
    "public_ssh_auth_route_limit": 20,
    "public_ssh_auth_window_s": 60,
})
temporary = gateway_path.with_suffix(".json.new")
temporary.write_text(json.dumps(gateway, indent=2, sort_keys=True) + "\n", encoding="utf-8")
os.chmod(temporary, 0o640)
os.replace(temporary, gateway_path)

commercial_path = Path("/etc/coresome-commercial/config.json")
commercial = json.loads(commercial_path.read_text(encoding="utf-8"))
commercial["public_ssh"] = {
    "enabled": True,
    "host": host,
    "port": int(port),
    "host_key_fingerprint": fingerprint,
    "host_key_algorithm": "ssh-ed25519",
}
temporary = commercial_path.with_suffix(".json.new")
temporary.write_text(json.dumps(commercial, indent=2, sort_keys=True) + "\n", encoding="utf-8")
os.chmod(temporary, 0o640)
os.replace(temporary, commercial_path)
PY
chown root:coresome-gateway /etc/coresome-gateway/config.json
chown root:coresome-commercial /etc/coresome-commercial/config.json

systemctl restart coresome-gateway.service coresome-commercial.service
systemctl is-active --quiet coresome-gateway.service
systemctl is-active --quiet coresome-commercial.service

for _ in $(seq 1 30); do
  curl -fsS --max-time 2 http://127.0.0.3:29480/healthz >/dev/null 2>&1 && \
    curl -fsS --max-time 2 http://127.0.0.11:29483/healthz >/dev/null 2>&1 && break
  sleep 0.5
done
curl -fsS --max-time 3 http://127.0.0.3:29480/healthz >/dev/null
curl -fsS --max-time 3 http://127.0.0.11:29483/healthz >/dev/null

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
"${script_dir}/configure-public-ssh-firewall.sh" enable "${public_port}"
systemctl start coresome-public-ssh.service
systemctl is-active --quiet coresome-public-ssh.service
ss -ltn | grep -Fq ":${public_port} "
systemctl enable coresome-public-ssh.service
printf 'PUBLIC_SSH_ENABLED host=%s port=%s host_key_fingerprint=%s\n' \
  "${public_host}" "${public_port}" "${host_fingerprint}"
