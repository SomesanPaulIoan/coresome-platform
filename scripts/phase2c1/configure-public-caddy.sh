#!/usr/bin/env bash
set -Eeuo pipefail

# Add only two isolated sites to the existing zle-prod Caddy container:
#   https://31.97.46.227:8443       Coresome public website/workspace
#   https://srv1988733.hstgr.cloud:9445  isolated Jupyter origin
#
# Existing zecelaexamene.ro routes are preserved byte-for-byte before the
# appended marker block. Changes are syntax-validated, backed up, applied with
# Caddy's admin API (no container restart), monitored, and rolled back on error.

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

caddy_container=zle-prod-caddy-1
caddyfile=/root/zecelaexamene-app/Caddyfile
public_ipv4=31.97.46.227
public_jupyter_host=srv1988733.hstgr.cloud
public_jupyter_port=9445
tailscale_dns=cloudgaming-hostinger.tailc9a2e1.ts.net
start_marker='# BEGIN CORESOME PUBLIC INGRESS'
end_marker='# END CORESOME PUBLIC INGRESS'

[[ -f ${caddyfile} ]] || { echo "Caddyfile is unavailable" >&2; exit 1; }
docker inspect "${caddy_container}" >/dev/null
[[ $(docker inspect --format '{{.State.Running}}' "${caddy_container}") == true ]] || {
  echo "Caddy container is not running" >&2
  exit 1
}

block=$(cat <<EOF

${start_marker}
https://${public_ipv4}:8443 {
	tls {
		issuer acme {
			profile shortlived
		}
	}

	@blocked path /admin* /api/v1/admin* /internal*
	handle @blocked {
		respond "Not found" 404
	}

	@workspace path /connect /connect.js /session/consume /w/* /workspace-ui/*
	handle @workspace {
		reverse_proxy https://172.18.0.1:29485 {
			flush_interval -1
			transport http {
				tls_server_name ${tailscale_dns}
				tls_trust_pool file /etc/ssl/certs/ca-certificates.crt
			}
		}
	}

	handle {
		reverse_proxy http://172.18.0.1:29484
	}
}

https://${public_jupyter_host}:${public_jupyter_port} {
	tls {
		issuer acme {
			profile shortlived
		}
	}

	reverse_proxy https://172.18.0.1:29486 {
		flush_interval -1
		transport http {
			tls_server_name ${tailscale_dns}
			tls_trust_pool file /etc/ssl/certs/ca-certificates.crt
		}
	}
}
${end_marker}
EOF
)

initial_zecela=$(curl -sS -o /dev/null --max-time 15 \
  -w '%{http_code}' https://zecelaexamene.ro/ || true)
[[ ${initial_zecela} == 200 ]] || {
  echo "zecelaexamene.ro is not healthy before the change" >&2
  exit 1
}

temporary=$(mktemp -d)
cleanup() {
  find "${temporary}" -depth -delete 2>/dev/null || true
}
trap cleanup EXIT

if grep -Fq "${start_marker}" "${caddyfile}"; then
  if ! grep -Fq "${end_marker}" "${caddyfile}"; then
    echo "partial Coresome Caddy marker found; refusing to modify" >&2
    exit 1
  fi
  docker exec "${caddy_container}" \
    caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
  printf 'PUBLIC_CADDY_ALREADY_CONFIGURED\n'
  exit 0
fi

timestamp=$(date -u +%Y%m%dT%H%M%SZ)
backup_dir=/var/backups/coresome-public-ingress/${timestamp}
install -d -m 0700 /var/backups/coresome-public-ingress "${backup_dir}"
cp -a "${caddyfile}" "${backup_dir}/Caddyfile"
sha256sum "${caddyfile}" | awk '{print $1}' > "${backup_dir}/Caddyfile.sha256"
docker inspect --format 'id={{.Id}} started_at={{.State.StartedAt}}' \
  "${caddy_container}" > "${backup_dir}/container-state.txt"
docker ps -q | sort > "${backup_dir}/docker-ids-before.txt"

cp "${caddyfile}" "${temporary}/Caddyfile.original"
python3 - "${temporary}/Caddyfile.original" "${temporary}/Caddyfile.candidate" \
  "${block}" <<'PY'
import sys
from pathlib import Path
original = Path(sys.argv[1]).read_text(encoding="utf-8")
block = sys.argv[3]
if not original.endswith("\n"):
    original += "\n"
Path(sys.argv[2]).write_text(original + block + "\n", encoding="utf-8")
PY

docker exec -i "${caddy_container}" \
  caddy validate --config /dev/stdin --adapter caddyfile \
  < "${temporary}/Caddyfile.candidate"

candidate_hash=$(sha256sum "${temporary}/Caddyfile.candidate" | awk '{print $1}')
write_in_place() {
  local source=$1
  python3 - "${caddyfile}" "${source}" <<'PY'
import os
import sys
target = sys.argv[1]
source = sys.argv[2]
data = open(source, "rb").read()
with open(target, "r+b") as output:
    output.seek(0)
    output.write(data)
    output.truncate()
    output.flush()
    os.fsync(output.fileno())
PY
}

rollback() {
  local status=$?
  trap - ERR
  echo "ROLLBACK Caddy public ingress" >&2
  write_in_place "${backup_dir}/Caddyfile"
  docker exec "${caddy_container}" \
    caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile --force \
    >/dev/null 2>&1 || true
  for _ in $(seq 1 30); do
    if [[ $(curl -sS -o /dev/null --max-time 10 \
      -w '%{http_code}' https://zecelaexamene.ro/ || true) == 200 ]]; then
      break
    fi
    sleep 1
  done
  exit "${status}"
}
trap rollback ERR

write_in_place "${temporary}/Caddyfile.candidate"
[[ $(sha256sum "${caddyfile}" | awk '{print $1}') == "${candidate_hash}" ]]

docker exec "${caddy_container}" \
  caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile --force

before_state=$(docker inspect --format \
  'id={{.Id}} started_at={{.State.StartedAt}}' "${caddy_container}")
[[ ${before_state} == "$(cat "${backup_dir}/container-state.txt")" ]]
docker ps -q | sort > "${backup_dir}/docker-ids-after.txt"
diff -u "${backup_dir}/docker-ids-before.txt" \
  "${backup_dir}/docker-ids-after.txt"

wait_https() {
  local url=$1
  local label=$2
  local resolve=${3:-}
  for _ in $(seq 1 90); do
    if [[ -n ${resolve} ]]; then
      if curl -fsS --max-time 10 --noproxy '*' \
        --resolve "${resolve}" "${url}" >/dev/null 2>&1; then
        printf '%s_READY url=%s\n' "${label}" "${url}"
        return 0
      fi
    elif curl -fsS --max-time 10 --noproxy '*' \
      "${url}" >/dev/null 2>&1; then
      printf '%s_READY url=%s\n' "${label}" "${url}"
      return 0
    fi
    sleep 2
  done
  echo "${label} HTTPS validation timed out: ${url}" >&2
  return 1
}

wait_https https://zecelaexamene.ro/ ZECELA
wait_https "https://${public_ipv4}:8443/healthz" CORESOME_PUBLIC_IPV4
wait_https \
  "https://${public_jupyter_host}:${public_jupyter_port}/healthz" \
  CORESOME_PUBLIC_JUPYTER \
  "${public_jupyter_host}:${public_jupyter_port}:${public_ipv4}"

python3 - "${public_ipv4}" "${public_jupyter_host}" \
  "${public_jupyter_port}" <<'PY'
import socket
import ssl
import sys

public_ip = sys.argv[1]
jupyter_host = sys.argv[2]
jupyter_port = int(sys.argv[3])
context = ssl.create_default_context()
for host, address, port in (
    (public_ip, public_ip, 8443),
    (jupyter_host, public_ip, jupyter_port),
):
    with socket.create_connection((address, port), timeout=10) as raw:
        with context.wrap_socket(raw, server_hostname=host) as tls:
            certificate = tls.getpeercert()
            if not certificate:
                raise SystemExit(f"missing certificate for {host}")
            print(
                f"PUBLIC_TLS_VERIFIED host={host} connect={address} port={port} "
                f"not_after={certificate['notAfter']}"
            )
PY

trap - ERR
printf 'PUBLIC_CADDY_READY ipv4_url=https://%s:8443 jupyter_url=https://%s:%s backup=%s container_restarted=false\n' \
  "${public_ipv4}" "${public_jupyter_host}" "${public_jupyter_port}" "${backup_dir}"
