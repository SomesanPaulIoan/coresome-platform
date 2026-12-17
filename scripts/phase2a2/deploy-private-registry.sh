#!/usr/bin/env bash
set -Eeuo pipefail

# Deploy an authenticated TLS registry bound only to Rig 2's Tailscale address.
# The registry is not attached to the customer workload network.

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

registry_image='registry:3@sha256:d0fc43ca211844e3b8a41aed0c6c5c98306d4766d550d105e75b76b4a3a7c684'
tailnet_ip=${CORESOME_REGISTRY_BIND:-100.106.202.56}
tailnet_port=${CORESOME_REGISTRY_PORT:-9500}
state_root=${CORESOME_REGISTRY_ROOT:-/var/lib/coresome-registry}
config_root=${CORESOME_REGISTRY_CONFIG:-/etc/coresome-registry}
container=coresome-registry
network=coresome-registry

[[ ${tailnet_ip} =~ ^100\.(64|[6-9][4-9]|1[01][0-9]|12[0-7])\.[0-9]{1,3}\.[0-9]{1,3}$ ]] || {
  echo "registry may bind only to a Tailscale IPv4 address" >&2
  exit 1
}
[[ ${tailnet_port} =~ ^[0-9]{4,5}$ ]] || {
  echo "invalid registry port" >&2
  exit 1
}

if docker container inspect "${container}" >/dev/null 2>&1; then
  docker container inspect "${container}" --format \
    'name={{.Name}} image={{.Image}} runtime={{.HostConfig.Runtime}} ports={{json .HostConfig.PortBindings}}' |
    grep -Fq "${tailnet_ip}:${tailnet_port}"
  printf 'REGISTRY_ALREADY_DEPLOYED endpoint=%s:%s\n' "${tailnet_ip}" "${tailnet_port}"
  exit 0
fi

install -d -m 0700 "${config_root}/tls" "${config_root}/auth" \
  "${config_root}/signing" "${config_root}/docker-client"
install -d -m 0700 "${state_root}/data"

if [[ ! -s ${config_root}/tls/ca.crt || ! -s ${config_root}/tls/tls.crt || ! -s ${config_root}/tls/tls.key ]]; then
  openssl ecparam -name prime256v1 -genkey -noout \
    -out "${config_root}/tls/ca.key"
  openssl req -x509 -new -key "${config_root}/tls/ca.key" -sha256 -days 3650 \
    -subj "/CN=Coresome Private Registry CA" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -out "${config_root}/tls/ca.crt"
  openssl ecparam -name prime256v1 -genkey -noout \
    -out "${config_root}/tls/tls.key"
  temporary=$(mktemp -d /var/tmp/coresome-registry-cert.XXXXXX)
  openssl req -new -key "${config_root}/tls/tls.key" \
    -subj "/CN=coresome-registry" -out "${temporary}/registry.csr"
  printf '%s\n' \
    "basicConstraints=critical,CA:FALSE" \
    "keyUsage=critical,digitalSignature,keyEncipherment" \
    "extendedKeyUsage=serverAuth" \
    "subjectAltName=IP:${tailnet_ip}" > "${temporary}/registry.ext"
  openssl x509 -req -in "${temporary}/registry.csr" \
    -CA "${config_root}/tls/ca.crt" -CAkey "${config_root}/tls/ca.key" \
    -CAcreateserial -days 825 -sha256 \
    -extfile "${temporary}/registry.ext" \
    -out "${config_root}/tls/tls.crt"
  rm -rf -- "${temporary}"
fi
chmod 0600 "${config_root}/tls/ca.key" "${config_root}/tls/tls.key"
chmod 0644 "${config_root}/tls/ca.crt" "${config_root}/tls/tls.crt"

if [[ ! -s ${config_root}/auth/password || ! -s ${config_root}/auth/htpasswd ]]; then
  python3 - "${config_root}/auth/password" "${config_root}/auth/htpasswd" <<'PY'
import os
import secrets
import sys
from pathlib import Path

import bcrypt

password = secrets.token_urlsafe(48)
password_path = Path(sys.argv[1])
htpasswd_path = Path(sys.argv[2])
os.umask(0o077)
password_path.write_text(password + "\n", encoding="utf-8")
hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()
htpasswd_path.write_text(f"coresome:{hashed}\n", encoding="utf-8")
PY
fi
chmod 0600 "${config_root}/auth/password" "${config_root}/auth/htpasswd"

registry_secret=$(openssl rand -hex 32)
cat > "${config_root}/config.yml" <<EOF
version: 0.1
log:
  level: warn
  formatter: json
storage:
  filesystem:
    rootdirectory: /var/lib/registry
  delete:
    enabled: false
  maintenance:
    uploadpurging:
      enabled: true
      age: 168h
      interval: 24h
      dryrun: false
auth:
  htpasswd:
    realm: Coresome Private Registry
    path: /auth/htpasswd
http:
  addr: :5000
  secret: ${registry_secret}
  relativeurls: false
  headers:
    X-Content-Type-Options:
      - nosniff
  tls:
    certificate: /certs/tls.crt
    key: /certs/tls.key
EOF
chmod 0600 "${config_root}/config.yml"

install -d -m 0755 "/etc/docker/certs.d/${tailnet_ip}:${tailnet_port}"
install -m 0644 "${config_root}/tls/ca.crt" \
  "/etc/docker/certs.d/${tailnet_ip}:${tailnet_port}/ca.crt"

docker network inspect "${network}" >/dev/null 2>&1 || \
  docker network create --driver bridge --opt \
    com.docker.network.bridge.enable_icc=false "${network}" >/dev/null
docker pull "${registry_image}"
docker run -d --name "${container}" \
  --restart=on-failure \
  --network "${network}" \
  --cpus 0.25 --memory 128m --memory-swap 128m --pids-limit 128 \
  --read-only --tmpfs /tmp:rw,size=16m,mode=1777 \
  --pull=never \
  --cap-drop ALL \
  --security-opt no-new-privileges=true \
  --security-opt seccomp=builtin \
  --security-opt apparmor=docker-default \
  --mount "type=bind,src=${config_root}/config.yml,dst=/etc/distribution/config.yml,readonly" \
  --mount "type=bind,src=${config_root}/auth,dst=/auth,readonly" \
  --mount "type=bind,src=${config_root}/tls,dst=/certs,readonly" \
  --mount "type=bind,src=${state_root}/data,dst=/var/lib/registry" \
  --label coresome.managed=true \
  --label coresome.kind=registry \
  -p "${tailnet_ip}:${tailnet_port}:5000" \
  "${registry_image}" >/dev/null

for _ in $(seq 1 20); do
  if curl --noproxy '*' -sS --cacert "${config_root}/tls/ca.crt" \
    -o /dev/null -w '%{http_code}' \
    "https://${tailnet_ip}:${tailnet_port}/v2/" 2>/dev/null | grep -q '^401$'; then
    printf 'PRIVATE_REGISTRY_READY endpoint=%s:%s auth=required tls=required\n' \
      "${tailnet_ip}" "${tailnet_port}"
    exit 0
  fi
  sleep 1
done
echo "private registry failed authentication/TLS readiness" >&2
exit 1
