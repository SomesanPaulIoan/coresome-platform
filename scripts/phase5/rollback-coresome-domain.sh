#!/usr/bin/env bash
set -Eeuo pipefail

# Restore the exact Caddy and Coresome configs captured by
# configure-coresome-domain.sh. Does not restart Docker or zle-prod.

backup_dir=${1:?backup directory required}
caddyfile=/root/zecelaexamene-app/Caddyfile
caddy_container=zle-prod-caddy-1
[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ -d ${backup_dir} && -f ${backup_dir}/Caddyfile && -f ${backup_dir}/commercial.json && -f ${backup_dir}/gateway.json ]] || {
  echo "incomplete backup directory" >&2
  exit 1
}

temporary=$(mktemp -d)
trap 'find "${temporary}" -depth -delete 2>/dev/null || true' EXIT
cp "${backup_dir}/Caddyfile" "${temporary}/Caddyfile"
docker exec -i "${caddy_container}" caddy validate --config /dev/stdin --adapter caddyfile < "${temporary}/Caddyfile"
python3 - "${caddyfile}" "${temporary}/Caddyfile" <<'PY'
import os, sys
data = open(sys.argv[2], "rb").read()
with open(sys.argv[1], "r+b") as out:
    out.seek(0); out.write(data); out.truncate(); out.flush(); os.fsync(out.fileno())
PY
docker exec "${caddy_container}" caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile --force
install -m 0600 -o coresome-commercial -g coresome-commercial "${backup_dir}/commercial.json" /etc/coresome-commercial/config.json
install -m 0640 -o root -g coresome-gateway "${backup_dir}/gateway.json" /etc/coresome-gateway/config.json
systemctl restart coresome-commercial.service coresome-gateway.service
systemctl is-active --quiet coresome-commercial.service coresome-gateway.service
printf 'CORESOME_DOMAIN_ROLLED_BACK backup=%s\n' "${backup_dir}"
