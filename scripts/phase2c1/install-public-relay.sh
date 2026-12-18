#!/usr/bin/env bash
set -Eeuo pipefail

# Install narrowly scoped TCP relays used by the isolated public ingress.
# The public sockets expose only 31.97.46.227:8443 and
# 31.97.46.227:9445 / [IPv6]:9445. Caddy runs inside the unchanged zle-prod
# container and remains responsible for TLS, ACME issuance and routing.
#
# Usage: install-public-relay.sh <source-dir>

source_dir=${1:?source directory required}
public_ipv4=31.97.46.227
public_ipv6=2a02:4780:41:78d::1
caddy_container=zle-prod-caddy-1

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ -f ${source_dir}/systemd/coresome-public-proxyd@.service ]] || {
  echo "relay service template is missing" >&2
  exit 1
}
[[ -x /usr/lib/systemd/systemd-socket-proxyd ]] || {
  echo "systemd-socket-proxyd is unavailable" >&2
  exit 1
}
docker inspect "${caddy_container}" >/dev/null
[[ $(docker inspect --format '{{.State.Running}}' "${caddy_container}") == true ]] || {
  echo "existing Caddy container is not running" >&2
  exit 1
}
caddy_ip=$(docker inspect --format \
  '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "${caddy_container}")
python3 - "${caddy_ip}" <<'PY'
import ipaddress
import sys
address = ipaddress.ip_address(sys.argv[1])
if address.version != 4 or not address.is_private:
    raise SystemExit("Caddy container address is invalid")
PY

python3 - "${public_ipv4}" "${public_ipv6}" <<'PY'
import ipaddress
import sys
v4 = ipaddress.ip_address(sys.argv[1])
v6 = ipaddress.ip_address(sys.argv[2])
if v4.version != 4 or not v4.is_global:
    raise SystemExit("public IPv4 is invalid")
if v6.version != 6 or not v6.is_global:
    raise SystemExit("public IPv6 is invalid")
PY
ip -4 -o addr show | grep -F " ${public_ipv4}/" >/dev/null || {
  echo "public IPv4 is not assigned to this VPS" >&2
  exit 1
}
ip -6 -o addr show | grep -F "${public_ipv6}/" >/dev/null || {
  echo "public IPv6 is not assigned to this VPS" >&2
  exit 1
}

if ! id coresome-public-relay >/dev/null 2>&1; then
  useradd --system --user-group --home-dir /nonexistent \
    --shell /usr/sbin/nologin coresome-public-relay
fi

install -d -m 0755 /etc/systemd/system
install -m 0644 "${source_dir}/systemd/coresome-public-proxyd@.service" \
  /etc/systemd/system/coresome-public-proxyd@.service
for unit in \
  coresome-public-edge-v4.socket \
  coresome-public-jupyter-v4.socket \
  coresome-public-jupyter-v6.socket \
  coresome-public-commercial.socket \
  coresome-public-workspace.socket \
  coresome-public-jupyter-bridge.socket; do
  install -m 0644 "${source_dir}/systemd/${unit}" \
    "/etc/systemd/system/${unit}"
done

install -d -m 0750 -o root -g coresome-public-relay \
  /etc/coresome-public-relay
write_target() {
  local name=$1
  local target=$2
  local temporary
  temporary=$(mktemp)
  printf 'CORESOME_PUBLIC_PROXY_TARGET=%s\n' "${target}" > "${temporary}"
  install -m 0640 -o root -g coresome-public-relay \
    "${temporary}" "/etc/coresome-public-relay/${name}.env"
  rm -f -- "${temporary}"
}
write_target public-edge-v4 "${caddy_ip}:8443"
write_target public-jupyter-v4 "${caddy_ip}:9445"
write_target public-jupyter-v6 "${caddy_ip}:9445"
write_target commercial 127.0.0.3:29480
write_target workspace 127.0.0.7:29481
write_target jupyter 127.0.0.8:29482

systemctl daemon-reload
for socket in \
  coresome-public-commercial.socket \
  coresome-public-workspace.socket \
  coresome-public-jupyter-bridge.socket \
  coresome-public-edge-v4.socket \
  coresome-public-jupyter-v4.socket \
  coresome-public-jupyter-v6.socket; do
  systemctl enable --now "${socket}"
  systemctl is-active --quiet "${socket}"
done

curl -fsS --max-time 10 http://172.18.0.1:29484/healthz >/dev/null
tailscale_dns=$(python3 - <<'PY'
from pathlib import Path
import json
config = json.loads(Path("/etc/coresome-gateway/config.json").read_text())
from urllib.parse import urlsplit
print(urlsplit(config["workspace_origin"]).hostname)
PY
)
curl -fsS --max-time 10 \
  --resolve "${tailscale_dns}:29485:172.18.0.1" \
  --cacert /etc/ssl/certs/ca-certificates.crt \
  "https://${tailscale_dns}:29485/healthz" >/dev/null
curl -fsS --max-time 10 \
  --resolve "${tailscale_dns}:29486:172.18.0.1" \
  --cacert /etc/ssl/certs/ca-certificates.crt \
  "https://${tailscale_dns}:29486/healthz" >/dev/null

ss -ltn | grep -Fq '127.0.0.7:29481' || {
  echo "private workspace gateway is unavailable" >&2
  exit 1
}
printf 'PUBLIC_RELAY_READY caddy_ip=%s ipv4=%s:8443 jupyter=%s:9445,%s:9445 public_only=true\n' \
  "${caddy_ip}" "${public_ipv4}" "${public_ipv4}" "[${public_ipv6}]"
