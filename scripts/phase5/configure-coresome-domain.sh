#!/usr/bin/env bash
set -Eeuo pipefail

# Prepare and apply the reviewed coresome.eu ingress after the owner has
# purchased the domain and created DNS. Default mode is non-mutating.
#
# Usage: configure-coresome-domain.sh --apply

apply=false
if [[ ${1:-} == --apply && $# -eq 1 ]]; then
  apply=true
elif [[ $# -ne 0 ]]; then
  echo "usage: $0 [--apply]" >&2
  exit 2
fi

domain=${CORESOME_DOMAIN:-coresome.eu}
www_domain=${CORESOME_WWW_DOMAIN:-www.${domain}}
jupyter_domain=${CORESOME_JUPYTER_DOMAIN:-jupyter.${domain}}
public_ip=${CORESOME_PUBLIC_IP:-31.97.46.227}
public_ipv6=${CORESOME_PUBLIC_IPV6:-2a02:4780:41:78d::1}
caddy_container=zle-prod-caddy-1
caddyfile=/root/zecelaexamene-app/Caddyfile
commercial_config=/etc/coresome-commercial/config.json
gateway_config=/etc/coresome-gateway/config.json
start_marker='# BEGIN CORESOME EU DOMAIN INGRESS'
end_marker='# END CORESOME EU DOMAIN INGRESS'

[[ ${domain} =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ ]] || { echo "invalid domain" >&2; exit 2; }
[[ ${www_domain} =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ ]] || { echo "invalid www domain" >&2; exit 2; }
[[ ${jupyter_domain} =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ ]] || { echo "invalid Jupyter domain" >&2; exit 2; }
[[ ${public_ip} =~ ^[0-9.]+$ ]] || { echo "invalid public IP" >&2; exit 2; }
[[ ${public_ipv6} =~ ^[0-9a-fA-F:]+$ ]] || { echo "invalid public IPv6" >&2; exit 2; }

resolve_a() {
  local host=$1
  if command -v dig >/dev/null 2>&1; then
    # A CNAME chain makes +short emit the target name as well as its address.
    # Keep only actual IPv4 answers so www.coresome.eu validates correctly.
    dig +short A "${host}" | awk '/^([0-9]{1,3}\.){3}[0-9]{1,3}$/' | sort -u
  else
    getent ahostsv4 "${host}" | awk '{print $1}' | sort -u
  fi
}

resolve_aaaa() {
  local host=$1
  if command -v dig >/dev/null 2>&1; then
    # Ignore CNAME target names; they are not AAAA records.
    dig +short AAAA "${host}" | awk '/^[0-9a-fA-F:]+$/' | sort -u
  else
    getent ahostsv6 "${host}" | awk '{print $1}' | sort -u
  fi
}

for host in "${domain}" "${www_domain}" "${jupyter_domain}"; do
  addresses=$(resolve_a "${host}" || true)
  if [[ ${addresses} != "${public_ip}" ]]; then
    echo "DNS_NOT_READY host=${host} expected=${public_ip} actual=${addresses:-none}" >&2
    exit 1
  fi
  addresses6=$(resolve_aaaa "${host}" || true)
  if [[ -n ${addresses6} && ${addresses6} != "${public_ipv6}" ]]; then
    echo "DNS_AAAA_MISMATCH host=${host} expected=${public_ipv6} actual=${addresses6}" >&2
    exit 1
  fi
done

if [[ ${apply} != true ]]; then
  printf 'DRY_RUN domains=%s,%s,%s public_ip=%s public_ipv6=%s target_container=%s changes_not_applied\n' \
    "${domain}" "${www_domain}" "${jupyter_domain}" "${public_ip}" "${public_ipv6}" "${caddy_container}"
  printf 'Required DNS: %s A %s; %s CNAME %s; %s A %s; optional verified AAAA %s\n' \
    "${domain}" "${public_ip}" "${www_domain}" "${domain}" "${jupyter_domain}" "${public_ip}" "${public_ipv6}"
  exit 0
fi

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ -f ${caddyfile} && -s ${commercial_config} && -s ${gateway_config} ]] || {
  echo "existing production configuration is incomplete" >&2
  exit 1
}
docker inspect "${caddy_container}" >/dev/null
[[ $(docker inspect --format '{{.State.Running}}' "${caddy_container}") == true ]]

tailscale_dns=$(python3 - <<'PY'
import json
from pathlib import Path
from urllib.parse import urlsplit
config = json.loads(Path("/etc/coresome-gateway/config.json").read_text())
print(urlsplit(config["workspace_origin"]).hostname)
PY
)

block=$(cat <<EOF

${start_marker}
http://${domain} {
	redir https://${domain}{uri} permanent
}

http://${www_domain} {
	redir https://${domain}{uri} permanent
}

https://${www_domain} {
	redir https://${domain}{uri} permanent
}

https://${domain} {
	encode zstd gzip
	@blocked path /internal*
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

https://${jupyter_domain} {
	encode zstd gzip
	@blocked path /admin* /api/v1/admin* /internal*
	handle @blocked {
		respond "Not found" 404
	}
	handle {
		reverse_proxy https://172.18.0.1:29486 {
			flush_interval -1
			transport http {
				tls_server_name ${tailscale_dns}
				tls_trust_pool file /etc/ssl/certs/ca-certificates.crt
			}
		}
	}
}
${end_marker}
EOF
)

initial_zecela=$(curl -sS -o /dev/null --max-time 15 -w '%{http_code}' https://zecelaexamene.ro/ || true)
[[ ${initial_zecela} == 200 ]] || { echo "zecelaexamene.ro is unhealthy before change" >&2; exit 1; }
initial_zecelainfo=$(curl -sS -o /dev/null --max-time 15 -w '%{http_code}' https://zecelainfo.ro/ || true)
[[ ${initial_zecelainfo} == 200 ]] || { echo "zecelainfo.ro is unhealthy before change" >&2; exit 1; }

temporary=$(mktemp -d)
cleanup() { find "${temporary}" -depth -delete 2>/dev/null || true; }
trap cleanup EXIT
timestamp=$(date -u +%Y%m%dT%H%M%SZ)
backup_dir=/var/backups/coresome-domain/${timestamp}
install -d -m 0700 /var/backups/coresome-domain "${backup_dir}"
cp -a "${caddyfile}" "${backup_dir}/Caddyfile"
cp -a "${commercial_config}" "${backup_dir}/commercial.json"
cp -a "${gateway_config}" "${backup_dir}/gateway.json"
docker ps -q | sort > "${backup_dir}/docker-ids-before.txt"
docker inspect --format 'id={{.Id}} started_at={{.State.StartedAt}}' "${caddy_container}" > "${backup_dir}/caddy-state.txt"

python3 - "${caddyfile}" "${temporary}/Caddyfile.candidate" "${block}" "${start_marker}" "${end_marker}" <<'PY'
import sys
from pathlib import Path
target, output, block, start, end = sys.argv[1:]
original = Path(target).read_text(encoding="utf-8")
if start in original:
    if end not in original:
        raise SystemExit("partial Coresome domain marker found")
    end_index = original.index(end) + len(end)
    before = original[:original.index(start)].rstrip("\n")
    after = original[end_index:].lstrip("\n")
    candidate = before + "\n\n" + block.strip("\n")
    if after:
        candidate += "\n\n" + after
    else:
        candidate += "\n"
    Path(output).write_text(candidate, encoding="utf-8")
else:
    Path(output).write_text(original.rstrip() + block + "\n", encoding="utf-8")
PY

python3 - "${commercial_config}" "${gateway_config}" "${domain}" "${jupyter_domain}" <<'PY'
import json
import os
import sys
from pathlib import Path

commercial_path, gateway_path = map(Path, sys.argv[1:3])
domain, jupyter_domain = sys.argv[3:]
origin = f"https://{domain}"
jupyter = f"https://{jupyter_domain}"
commercial = json.loads(commercial_path.read_text(encoding="utf-8"))
gateway = json.loads(gateway_path.read_text(encoding="utf-8"))
private = str(commercial["public_origin"]).rstrip("/")
workspace = str(gateway["workspace_origin"]).rstrip("/")
private_jupyter = str(gateway["jupyter_origin"]).rstrip("/")

allowed = list(commercial.get("allowed_origins") or [])
for value in (origin,):
    if value not in allowed:
        allowed.append(value)
secure = list(commercial.get("secure_origins") or [])
if origin not in secure:
    secure.append(origin)
trusted = list(commercial.get("trusted_forwarded_hosts") or [])
for value in (domain, jupyter_domain):
    if value not in trusted:
        trusted.append(value)
origin_map = dict(commercial.get("workspace_origin_map") or {})
origin_map[private] = origin_map.get(private) or {"terminal": workspace, "files": workspace, "jupyter": private_jupyter}
origin_map[origin] = {"terminal": origin, "files": origin, "jupyter": jupyter}
commercial.update({"allowed_origins": allowed, "secure_origins": secure, "trusted_forwarded_hosts": trusted, "workspace_origin_map": origin_map, "admin_origin": origin})
payments = dict(commercial.get("payments") or {})
webhook_path = str(payments.get("webhook_path") or "/api/v1/payments/revolut/webhook")
payments.update(
    {
        "webhook_url": f"{origin}{webhook_path}",
        "return_url": f"{origin}/dashboard/billing?payment=return",
        "cancel_url": f"{origin}/dashboard/billing?payment=cancelled",
    }
)
commercial["payments"] = payments
email_delivery = dict(commercial.get("email_delivery") or {})
email_delivery.update(
    {"public_base_url": origin, "allowed_sender_domains": [domain]}
)
commercial["email_delivery"] = email_delivery
public_ssh = commercial.get("public_ssh")
if isinstance(public_ssh, dict):
    public_ssh["host"] = domain
    commercial["public_ssh"] = public_ssh

workspace_origins = list(gateway.get("workspace_origins") or [])
for value in (origin,):
    if value not in workspace_origins:
        workspace_origins.append(value)
jupyter_origins = list(gateway.get("jupyter_origins") or [])
if jupyter not in jupyter_origins:
    jupyter_origins.append(jupyter)
gateway.update({"workspace_origins": workspace_origins, "jupyter_origins": jupyter_origins, "allow_public_origins": True})

for path, value in ((commercial_path, commercial), (gateway_path, gateway)):
    temporary = path.with_name(path.name + ".phase5-domain")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if path == commercial_path:
        os.chmod(temporary, 0o600)
    else:
        os.chmod(temporary, 0o640)
    os.replace(temporary, path)
PY

chown coresome-commercial:coresome-commercial "${commercial_config}"
chown root:coresome-gateway "${gateway_config}"
chmod 0600 "${commercial_config}"
chmod 0640 "${gateway_config}"

PYTHONPATH=/opt/coresome-commercial/current python3 - <<'PY'
from commercial.config import load_config
load_config("/etc/coresome-commercial/config.json")
PY
PYTHONPATH=/opt/coresome-gateway/current python3 - <<'PY'
from gateway.config import load_config
load_config("/etc/coresome-gateway/config.json")
PY

docker exec -i "${caddy_container}" caddy validate --config /dev/stdin --adapter caddyfile < "${temporary}/Caddyfile.candidate"

rollback() {
  local status=$?
  trap - ERR
  echo "ROLLBACK coresome.eu domain ingress" >&2
  cp "${backup_dir}/Caddyfile" "${temporary}/Caddyfile.rollback"
  python3 - "${caddyfile}" "${temporary}/Caddyfile.rollback" <<'PY'
import os, sys
data = open(sys.argv[2], "rb").read()
with open(sys.argv[1], "r+b") as out:
    out.seek(0); out.write(data); out.truncate(); out.flush(); os.fsync(out.fileno())
PY
  docker exec "${caddy_container}" caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile --force >/dev/null 2>&1 || true
  install -m 0600 -o coresome-commercial -g coresome-commercial "${backup_dir}/commercial.json" "${commercial_config}"
  install -m 0640 -o root -g coresome-gateway "${backup_dir}/gateway.json" "${gateway_config}"
  systemctl restart coresome-commercial.service coresome-gateway.service >/dev/null 2>&1 || true
  exit "${status}"
}
trap rollback ERR

cp "${temporary}/Caddyfile.candidate" "${temporary}/Caddyfile.apply"
python3 - "${caddyfile}" "${temporary}/Caddyfile.apply" <<'PY'
import os, sys
data = open(sys.argv[2], "rb").read()
with open(sys.argv[1], "r+b") as out:
    out.seek(0); out.write(data); out.truncate(); out.flush(); os.fsync(out.fileno())
PY
docker exec "${caddy_container}" caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile --force

systemctl restart coresome-commercial.service coresome-gateway.service
systemctl is-active --quiet coresome-commercial.service coresome-gateway.service

for attempt in $(seq 1 90); do
  if curl -fsS --max-time 10 "https://${domain}/" >/dev/null 2>&1 && \
     curl -fsS --max-time 10 "https://${domain}/healthz" >/dev/null 2>&1 && \
     curl -fsS --max-time 10 "https://${jupyter_domain}/healthz" >/dev/null 2>&1; then
    break
  fi
  [[ ${attempt} -eq 90 ]] && { echo "domain TLS health timed out" >&2; false; }
  sleep 2
done

before_state=$(cat "${backup_dir}/caddy-state.txt")
after_state=$(docker inspect --format 'id={{.Id}} started_at={{.State.StartedAt}}' "${caddy_container}")
[[ ${before_state} == "${after_state}" ]]
docker ps -q | sort > "${backup_dir}/docker-ids-after.txt"
diff -u "${backup_dir}/docker-ids-before.txt" "${backup_dir}/docker-ids-after.txt"
[[ $(curl -sS -o /dev/null --max-time 15 -w '%{http_code}' https://zecelaexamene.ro/) == 200 ]]
[[ $(curl -sS -o /dev/null --max-time 15 -w '%{http_code}' https://zecelainfo.ro/) == 200 ]]

for request_url in "http://${domain}/probe" "http://${www_domain}/probe"; do
  redirect=$(curl -sS -o /dev/null --max-time 10 -w '%{http_code} %{redirect_url}' "${request_url}")
  case "${redirect}" in
    "301 https://${domain}/probe"|"308 https://${domain}/probe") ;;
    *) echo "unexpected HTTP redirect: ${request_url} -> ${redirect}" >&2; false ;;
  esac
done
www_redirect=$(curl -sS -o /dev/null --max-time 10 -w '%{http_code} %{redirect_url}' "https://${www_domain}/probe")
case "${www_redirect}" in
  "301 https://${domain}/probe"|"308 https://${domain}/probe") ;;
  *) echo "unexpected www redirect: ${www_redirect}" >&2; false ;;
esac
[[ $(curl -sS -o /dev/null --max-time 15 -w '%{http_code}' "https://${domain}/") == 200 ]]
[[ $(curl -k -sS -o /dev/null --max-time 15 -w '%{http_code}' https://${public_ip}:8443/) == 200 ]]

[[ $(curl -sS -o /dev/null --max-time 10 -w '%{http_code}' "https://${domain}/admin") == 200 ]]
for path in /api/v1/admin/overview /api/v1/admin/financial/overview; do
  code=$(curl -sS -o /dev/null --max-time 10 -w '%{http_code}' "https://${domain}${path}")
  [[ ${code} == 401 ]] || { echo "public admin API did not fail closed: ${path} status=${code}" >&2; false; }
done
for path in /admin /api/v1/admin/overview /internal/v1/workspace/authorize; do
  jcode=$(curl -sS -o /dev/null --max-time 10 -w '%{http_code}' "https://${jupyter_domain}${path}")
  [[ ${jcode} == 404 ]] || { echo "restricted path exposed on Jupyter origin: ${path} status=${jcode}" >&2; false; }
done
legacy_admin=$(curl -k -sS -o /dev/null --max-time 10 -w '%{http_code}' "https://${public_ip}:8443/admin")
[[ ${legacy_admin} == 404 ]] || { echo "legacy IP origin exposed admin: status=${legacy_admin}" >&2; false; }
internal_code=$(curl -sS -o /dev/null --max-time 10 -w '%{http_code}' "https://${domain}/internal/v1/workspace/authorize")
[[ ${internal_code} == 404 ]] || { echo "internal route exposed: status=${internal_code}" >&2; false; }

trap - ERR
printf 'CORESOME_DOMAIN_READY domain=https://%s www=https://%s jupyter=https://%s public_ssh=%s:2222 backup=%s caddy_restarted=false\n' \
  "${domain}" "${www_domain}" "${jupyter_domain}" "${domain}" "${backup_dir}"
