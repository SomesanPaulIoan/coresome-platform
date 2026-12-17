#!/usr/bin/env bash
set -Eeuo pipefail

source_dir=${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}
[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ -d ${source_dir}/coresome && -d ${source_dir}/migrations ]] || {
  echo "invalid source directory: ${source_dir}" >&2
  exit 1
}

install -d -m 0755 /opt/coresome-control
install -d -m 0755 /opt/coresome-control/coresome
install -d -m 0755 /opt/coresome-control/migrations
install -d -m 0700 /etc/coresome-control-plane/pki
install -d -m 0700 /var/lib/coresome-control-plane
install -d -m 0700 /var/lib/coresome-control-plane/releases

cp -a "${source_dir}/coresome/." /opt/coresome-control/coresome/
cp -a "${source_dir}/migrations/." /opt/coresome-control/migrations/
install -m 0644 "${source_dir}/coresome/admin.html" \
  /opt/coresome-control/admin.html

pki=/etc/coresome-control-plane/pki
ca_key=${pki}/ca.key
ca_cert=${pki}/ca.crt
server_key=${pki}/server.key
server_cert=${pki}/server.crt
umask 0077
if [[ ! -s ${ca_key} || ! -s ${ca_cert} ]]; then
  openssl ecparam -name prime256v1 -genkey -noout -out "${ca_key}"
  openssl req -x509 -new -key "${ca_key}" -sha256 -days 3650 \
    -subj "/CN=Coresome Phase 1 CA" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -out "${ca_cert}"
fi
if [[ ! -s ${server_key} || ! -s ${server_cert} ]]; then
  openssl ecparam -name prime256v1 -genkey -noout -out "${server_key}"
  temporary=$(mktemp -d /var/tmp/coresome-server-cert.XXXXXX)
  trap 'rm -rf -- "${temporary}"' EXIT
  openssl req -new -key "${server_key}" \
    -subj "/CN=coresome-control-plane" \
    -out "${temporary}/server.csr"
  cat > "${temporary}/server.ext" <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=IP:100.106.202.56,IP:127.0.0.1,DNS:localhost
EOF
  openssl x509 -req -in "${temporary}/server.csr" \
    -CA "${ca_cert}" -CAkey "${ca_key}" -CAcreateserial \
    -days 825 -sha256 -extfile "${temporary}/server.ext" \
    -out "${server_cert}"
  rm -rf -- "${temporary}"
  trap - EXIT
fi
chmod 0600 "${ca_key}" "${server_key}"
chmod 0644 "${ca_cert}" "${server_cert}"

admin_token=/etc/coresome-control-plane/admin.token
if [[ ! -s ${admin_token} ]]; then
  openssl rand -hex 32 > "${admin_token}"
fi
chmod 0600 "${admin_token}"

cat > /etc/coresome-control-plane/config.json <<'EOF'
{
  "agent_bind": "100.106.202.56",
  "agent_port": 9443,
  "admin_bind": "127.0.0.1",
  "admin_port": 9444,
  "database": "/var/lib/coresome-control-plane/control.db",
  "migrations_dir": "/opt/coresome-control/migrations",
  "admin_html": "/opt/coresome-control/admin.html",
  "admin_token_file": "/etc/coresome-control-plane/admin.token",
  "releases_dir": "/var/lib/coresome-control-plane/releases",
  "pki": {
    "ca_cert": "/etc/coresome-control-plane/pki/ca.crt",
    "ca_key": "/etc/coresome-control-plane/pki/ca.key",
    "server_cert": "/etc/coresome-control-plane/pki/server.crt",
    "server_key": "/etc/coresome-control-plane/pki/server.key"
  },
  "heartbeat_timeout_s": 30,
  "command_timeout_s": 300,
  "reservation_timeout_s": 300,
  "provisioning_timeout_s": 900,
  "orphan_claim_grace_s": 300,
  "instance_port_min": 22000,
  "instance_port_max": 22999,
  "claim_wait_s": 10,
  "host_vcpu_reserve": 4,
  "host_memory_reserve_mb": 8192,
  "host_disk_reserve_gb": 50,
  "storage_infrastructure_reserve_gb": 50,
  "resource_fairness": {
    "gpu_proportional": true,
    "max_share_fraction": 1.0
  },
  "quarantined_gpu_uuids": {
    "GPU-4d894d9b-859c-f833-0513-6f42e8c491be": "historical Remapped Rows uncorrectable counter=2; excluded from commercial qualification pending assessment"
  }
}
EOF
chmod 0600 /etc/coresome-control-plane/config.json

install -m 0644 "${source_dir}/systemd/coresome-control-plane.service" \
  /etc/systemd/system/coresome-control-plane.service
cat > /usr/local/bin/coresome-ctl <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH=/opt/coresome-control
exec /usr/bin/python3 -m coresome.cli "$@"
EOF
chmod 0755 /usr/local/bin/coresome-ctl

systemctl daemon-reload
systemctl enable coresome-control-plane.service
systemctl restart coresome-control-plane.service
sleep 1
if ! curl --silent --show-error --fail --cacert "${ca_cert}" \
  https://127.0.0.1:9444/healthz >/dev/null; then
  echo "control plane failed health check" >&2
  systemctl --no-pager status coresome-control-plane.service >&2 || true
  exit 1
fi
printf 'CONTROL_PLANE_OK host=%s agent=100.106.202.56:9443 admin=127.0.0.1:9444\n' \
  "$(hostname -s)"

