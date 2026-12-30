#!/usr/bin/env bash
set -Eeuo pipefail

# Install and activate the isolated public SSH ingress on the Coresome VPS.
# This script changes only Coresome-owned units/configs and never restarts
# Docker, Tailscale, zle-prod, the control plane, or any rig service.
#
# Usage: install-public-ssh.sh <source-dir> <release-id> <public-host> <port>

source_dir=${1:?release source directory required}
release_id=${2:?release id required}
public_host=${3:?public host or IP required}
public_port=${4:?public port required}

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ ${release_id} =~ ^[0-9A-Za-z][0-9A-Za-z._-]{0,63}$ ]] || {
  echo "invalid release id" >&2; exit 1
}
[[ ${public_host} =~ ^[A-Za-z0-9.-]{1,253}$ ]] || {
  echo "invalid public host" >&2; exit 1
}
[[ ${public_port} =~ ^[0-9]{4,5}$ ]] && (( public_port >= 1024 && public_port <= 65535 )) || {
  echo "invalid public port" >&2; exit 1
}
case ${public_port} in
  22|80|443|8443|9445|29443|29444|29480|29481|29482|29483)
    echo "public SSH port conflicts with an existing Coresome listener" >&2
    exit 1
    ;;
esac

binary=${source_dir}/packaging/public-ssh/coresome-public-ssh
checksum=${binary}.sha256
unit_source=${source_dir}/systemd/coresome-public-ssh.service
firewall_unit=${source_dir}/systemd/coresome-public-ssh-firewall@.service
firewall_script=${source_dir}/scripts/phase3d/configure-public-ssh-firewall.sh
[[ -x ${binary} && -s ${checksum} && -s ${unit_source} &&
   -s ${firewall_unit} && -x ${firewall_script} ]] || {
  echo "public SSH release source is incomplete" >&2
  exit 1
}
(cd "$(dirname "${binary}")" && sha256sum -c "$(basename "${checksum}")")

service_user=coresome-public-ssh
service_group=coresome-public-ssh
gateway_user=coresome-gateway
gateway_group=$(id -gn "${gateway_user}")
[[ ${gateway_group} == coresome-gateway ]] || {
  echo "unexpected gateway group" >&2
  exit 1
}
getent group "${service_group}" >/dev/null || groupadd --system "${service_group}"
id "${service_user}" >/dev/null 2>&1 || useradd --system \
  --gid "${service_group}" --home-dir /nonexistent \
  --shell /usr/sbin/nologin "${service_user}"

state_root=/var/lib/coresome-public-ssh
config_root=/etc/coresome-public-ssh
app_root=/opt/coresome-public-ssh
install -d -m 0750 -o root -g "${service_group}" \
  "${config_root}" "${app_root}" "${app_root}/releases" "${state_root}"

private_key=${config_root}/ssh_host_ed25519_key
public_key=${private_key}.pub
if [[ ! -s ${private_key} ]]; then
  ssh-keygen -q -t ed25519 -N '' -C "coresome-public-ssh-ingress" -f "${private_key}"
fi
chown root:"${service_group}" "${private_key}" "${public_key}"
chmod 0640 "${private_key}"
chmod 0644 "${public_key}"
host_fingerprint=$(ssh-keygen -lf "${public_key}" -E sha256 | awk '{print $2}')
[[ ${host_fingerprint} =~ ^SHA256:[A-Za-z0-9+/]{43}$ ]] || {
  echo "public SSH host key is not valid" >&2
  exit 1
}

backup_root=/var/backups/coresome-public-ssh
stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup_dir=${backup_root}/${stamp}
install -d -m 0700 "${backup_dir}"
cp -a /etc/coresome-gateway/config.json "${backup_dir}/gateway-config.json"
cp -a /etc/coresome-commercial/config.json "${backup_dir}/commercial-config.json"
if [[ -e /etc/systemd/system/coresome-gateway.service.d/10-public-ssh.conf ]]; then
  cp -a /etc/systemd/system/coresome-gateway.service.d/10-public-ssh.conf \
    "${backup_dir}/gateway-public-ssh.conf"
fi

before_docker=$(docker ps --format '{{.ID}} {{.Names}}' | sort)

rollback() {
  local reason=$1
  echo "PUBLIC_SSH_ROLLBACK reason=${reason}" >&2
  systemctl disable --now coresome-public-ssh.service >/dev/null 2>&1 || true
  if [[ -x ${source_dir}/scripts/phase3d/configure-public-ssh-firewall.sh ]]; then
    "${source_dir}/scripts/phase3d/configure-public-ssh-firewall.sh" disable "${public_port}" >/dev/null 2>&1 || true
  fi
  cp -a "${backup_dir}/gateway-config.json" /etc/coresome-gateway/config.json
  cp -a "${backup_dir}/commercial-config.json" /etc/coresome-commercial/config.json
  chown root:coresome-gateway /etc/coresome-gateway/config.json
  chmod 0640 /etc/coresome-gateway/config.json
  chown root:coresome-commercial /etc/coresome-commercial/config.json
  chmod 0640 /etc/coresome-commercial/config.json
  if [[ -e ${backup_dir}/gateway-public-ssh.conf ]]; then
    install -d -m 0755 /etc/systemd/system/coresome-gateway.service.d
    cp -a "${backup_dir}/gateway-public-ssh.conf" \
      /etc/systemd/system/coresome-gateway.service.d/10-public-ssh.conf
  else
    unlink /etc/systemd/system/coresome-gateway.service.d/10-public-ssh.conf 2>/dev/null || true
  fi
  systemctl daemon-reload
  systemctl restart coresome-gateway.service coresome-commercial.service || true
}
trap 'rollback install_failed' ERR

release_dir=${app_root}/releases/${release_id}
if [[ -e ${release_dir} ]]; then
  echo "public SSH release already exists: ${release_dir}" >&2
  exit 1
fi
install -d -m 0750 -o root -g "${service_group}" "${release_dir}"
install -m 0750 -o root -g "${service_group}" "${binary}" \
  "${release_dir}/coresome-public-ssh"
install -m 0700 -o root -g root "${firewall_script}" \
  "${app_root}/configure-public-ssh-firewall.sh"
install -m 0644 -o root -g root "${firewall_unit}" \
  /etc/systemd/system/coresome-public-ssh-firewall@.service
unit_temporary=$(mktemp)
sed \
  -e "s/coresome-public-ssh-firewall@2222.service/coresome-public-ssh-firewall@${public_port}.service/" \
  -e "s/SocketBindAllow=ipv4:2222/SocketBindAllow=ipv4:${public_port}/" \
  -e "s/SocketBindAllow=ipv6:2222/SocketBindAllow=ipv6:${public_port}/" \
  "${unit_source}" > "${unit_temporary}"
install -m 0440 -o root -g "${service_group}" "${unit_temporary}" \
  /etc/systemd/system/coresome-public-ssh.service
unlink "${unit_temporary}"
ln -sfn "releases/${release_id}" "${app_root}/current"

install -d -m 0755 /etc/systemd/system/coresome-gateway.service.d
cat > /etc/systemd/system/coresome-gateway.service.d/10-public-ssh.conf <<'EOF'
[Service]
RuntimeDirectoryMode=0710
EOF
chmod 0644 /etc/systemd/system/coresome-gateway.service.d/10-public-ssh.conf

python3 - "${config_root}/config.json" "${public_port}" <<'PY'
import json
import os
import sys

path, port = sys.argv[1], int(sys.argv[2])
config = {
    "listen": f":{port}",
    "host_key_file": "/etc/coresome-public-ssh/ssh_host_ed25519_key",
    "broker_socket": "/run/coresome-gateway/public-ssh.sock",
    "max_connections": 256,
    "max_connections_per_ip": 8,
    "connections_per_ip_per_minute": 30,
    "max_auth_failures_per_ip_per_minute": 20,
    "max_sessions_per_connection": 4,
    "handshake_timeout_seconds": 15,
    "status_interval_seconds": 1,
}
temporary = path + ".new"
with open(temporary, "w", encoding="utf-8") as handle:
    json.dump(config, handle, indent=2, sort_keys=True)
    handle.write("\n")
    handle.flush()
    os.fsync(handle.fileno())
os.chmod(temporary, 0o640)
os.replace(temporary, path)
PY
chown root:"${service_group}" "${config_root}/config.json"

python3 - "${service_user}" <<'PY'
import json
import os
import pwd
from pathlib import Path
import sys

public_uid = pwd.getpwnam(sys.argv[1]).pw_uid
gateway_path = Path("/etc/coresome-gateway/config.json")
gateway = json.loads(gateway_path.read_text(encoding="utf-8"))
gateway.update({
    "public_ssh_enabled": True,
    "public_ssh_socket": "/run/coresome-gateway/public-ssh.sock",
    "public_ssh_socket_group": "",
    "public_ssh_client_uid": public_uid,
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
PY
chown root:coresome-gateway /etc/coresome-gateway/config.json
chmod 0640 /etc/coresome-gateway/config.json

python3 - "${public_host}" "${public_port}" "${host_fingerprint}" <<'PY'
import json
import os
from pathlib import Path
import sys

host, port, fingerprint = sys.argv[1], int(sys.argv[2]), sys.argv[3]
path = Path("/etc/coresome-commercial/config.json")
config = json.loads(path.read_text(encoding="utf-8"))
config["public_ssh"] = {
    "enabled": True,
    "host": host,
    "port": port,
    "host_key_fingerprint": fingerprint,
    "host_key_algorithm": "ssh-ed25519",
}
temporary = path.with_suffix(".json.new")
temporary.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")
os.chmod(temporary, 0o640)
os.replace(temporary, path)
PY
chown root:coresome-commercial /etc/coresome-commercial/config.json
chmod 0640 /etc/coresome-commercial/config.json

systemctl daemon-reload
systemctl restart coresome-gateway.service
systemctl is-active --quiet coresome-gateway.service
systemctl restart coresome-commercial.service
systemctl is-active --quiet coresome-commercial.service

for _ in $(seq 1 30); do
  if curl -fsS --max-time 2 http://127.0.0.3:29480/healthz >/dev/null 2>&1 && \
     curl -fsS --max-time 2 http://127.0.0.11:29483/healthz >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done
curl -fsS --max-time 3 http://127.0.0.3:29480/healthz >/dev/null
curl -fsS --max-time 3 http://127.0.0.11:29483/healthz >/dev/null

"${firewall_script}" enable "${public_port}"
systemctl enable --now coresome-public-ssh.service
systemctl is-active --quiet coresome-public-ssh.service

scanned=''
for _ in $(seq 1 20); do
  if scanned=$(ssh-keyscan -T 2 -p "${public_port}" 127.0.0.1 2>/dev/null) && \
     printf '%s\n' "${scanned}" | ssh-keygen -lf - -E sha256 | grep -Fq "${host_fingerprint}"; then
    break
  fi
  sleep 0.25
done
printf '%s\n' "${scanned}" | ssh-keygen -lf - -E sha256 | grep -Fq "${host_fingerprint}" || {
  echo "public SSH banner host key could not be verified" >&2
  false
}
ss -ltn | grep -Fq ":${public_port} " || {
  echo "public SSH listener is not active" >&2
  false
}

after_docker=$(docker ps --format '{{.ID}} {{.Names}}' | sort)
[[ ${before_docker} == "${after_docker}" ]] || {
  echo "unrelated Docker container identity changed" >&2
  false
}
trap - ERR

printf 'PUBLIC_SSH_ACTIVE release=%s host=%s port=%s host_key_fingerprint=%s docker_unchanged=true\n' \
  "${release_id}" "${public_host}" "${public_port}" "${host_fingerprint}"
