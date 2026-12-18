#!/usr/bin/env bash
set -Eeuo pipefail

# Remove the public Coresome listeners and restore the previous zle-prod
# Caddyfile without restarting any container. Existing private Tailscale
# access remains available.
#
# Usage:
#   rollback-public-ingress.sh [caddy-backup-directory]

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

caddy_container=zle-prod-caddy-1
caddyfile=/root/zecelaexamene-app/Caddyfile
backup_dir=${1:-}
if [[ -z ${backup_dir} ]]; then
  backup_dir=$(
    find /var/backups/coresome-public-ingress \
      -mindepth 1 -maxdepth 1 -type d -printf '%T@ %p\n' 2>/dev/null \
      | sort -nr \
      | while read -r _ candidate; do
          if [[ -f ${candidate}/Caddyfile ]] &&
             ! grep -Fq '# BEGIN CORESOME PUBLIC INGRESS' \
               "${candidate}/Caddyfile"; then
            printf '%s\n' "${candidate}"
            break
          fi
        done
  )
fi
[[ -n ${backup_dir} && -s ${backup_dir}/Caddyfile ]] || {
  echo "a Caddy backup directory is required" >&2
  exit 1
}

for socket in \
  coresome-public-edge-v4.socket \
  coresome-public-jupyter-v4.socket \
  coresome-public-jupyter-v6.socket; do
  systemctl disable --now "${socket}" >/dev/null 2>&1 || true
done
for service in \
  coresome-public-proxyd@public-edge-v4.service \
  coresome-public-proxyd@public-jupyter-v4.service \
  coresome-public-proxyd@public-jupyter-v6.service; do
  systemctl stop "${service}" >/dev/null 2>&1 || true
done

python3 - "${caddyfile}" "${backup_dir}/Caddyfile" <<'PY'
import os
import sys
target, source = sys.argv[1:]
data = open(source, "rb").read()
with open(target, "r+b") as output:
    output.seek(0)
    output.write(data)
    output.truncate()
    output.flush()
    os.fsync(output.fileno())
PY

docker exec "${caddy_container}" \
  caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
docker exec "${caddy_container}" \
  caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile --force

for _ in $(seq 1 30); do
  if [[ $(curl -sS -o /dev/null --max-time 10 \
    -w '%{http_code}' https://zecelaexamene.ro/ || true) == 200 ]]; then
    printf 'PUBLIC_INGRESS_ROLLED_BACK backup=%s zecela_http=200 public_sockets_disabled=true container_restarted=false\n' \
      "${backup_dir}"
    exit 0
  fi
  sleep 1
done
echo "zecelaexamene.ro did not recover after rollback" >&2
exit 1
